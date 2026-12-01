#!/usr/bin/env python3
"""用两层合并 OCR（Vision + Texo）重建人工金标的 part-level 抽取任务。

金标 CSV 固定了 sample / pages / part；这里只替换“学生解答”文本为 merged OCR，
题目背景和小问文字仍来自 FRQ 题库，保证与上一轮 gold_review_10_tasks 同分布。
"""
import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAMMAR = ROOT / "engine/Tests/EngineKitTests/Resources/frq_extract.gbnf"


def load_questions():
    out = {}
    for name in ("ap_calc_bc_frq_2022_2024.json", "ap_calc_bc_frq_2025_2026.json"):
        path = ROOT / "train/eval/private" / name
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for q in data.get("questions", []):
            out[(int(q["year"]), int(q["num"]))] = {
                "statement": (q.get("statement") or "").strip(),
                "parts": {
                    p.get("id", "").upper(): (p.get("prompt") or "").strip()
                    for p in q.get("parts", [])
                },
            }
    return out


def load_parts(root):
    idx = {}
    for year in ("2023", "2024", "2025"):
        path = root / year / "ocr" / "parts_merged.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                idx[(year, rec["page"], rec["part"])] = rec
    return idx


def student_text(idx, year, pdf, pages, part):
    stem = Path(pdf).stem
    texts = []
    for p in pages.split(","):
        if not p.strip():
            continue
        name = f"{stem}-p{int(p):02d}.png"
        rec = idx.get((year, name, part))
        if rec and rec["text"].strip():
            texts.append(rec["text"].strip())
    return "\n".join(texts)


def latex_to_plain(tex):
    """把 Texo 的 LaTeX 压成接近训练数据的可读数学，而不是直接喂反斜杠。"""
    s = tex
    # 只处理一层花括号，足够覆盖学生作答里的常见分式/根式
    s = re.sub(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"((\1)/(\2))", s)
    s = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"sqrt(\1)", s)
    s = s.replace("\\int", "∫").replace("\\sum", "Σ").replace("\\lim", "lim")
    s = s.replace("\\approx", "≈").replace("\\infty", "∞")
    s = s.replace("\\to", "→").replace("\\rarr", "→")
    s = s.replace("\\cdot", "*").replace("\\times", "*")
    s = re.sub(
        r"\\(?:left|right|boxed|underbrace|textcircled|mathsf|mathrm|mathbf|text|overline|underline)\s*",
        "", s,
    )
    s = re.sub(r"\\[a-zA-Z]+", "", s)
    s = s.replace("{", "(").replace("}", ")").replace("~", " ")
    # Texo 会把数字拆成 "1 . 9 9 9"，压回去
    s = re.sub(r"(?<=\d)\s+(?=\d)", "", s)
    s = re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", s)
    return re.sub(r"\s+", " ", s).strip()


def prompt(question, part, ocr):
    numbered = "\n".join(
        f"[{i + 1}] {line}" for i, line in enumerate(ocr.splitlines()) if line.strip()
    )
    return (
        "你是 OCR 结构抽取器，不是解题者。只抽取学生解答中已经写出的步骤，"
        "不要补步骤、不要改答案、不要判分。\n\n"
        f"题目背景：{question['statement']}\n\n"
        f"当前小问：({part}) {question['parts'].get(part, '')}\n\n"
        f"学生解答（OCR 行；[n] 只是行号，不是内容）：\n{numbered}\n\n"
        "输出一个严格 JSON 对象，字段顺序固定为 steps、final_answer。\n"
        "steps 是数组；每个元素包含 id、text、expressions。\n"
        "- 逐行处理上面有实际内容的 OCR 行；每个有效行生成一个 step，按原顺序，不能合并、不能只输出 PART/Response。\n"
        "- text：从对应 OCR 行逐字复制（去掉 [n] 行号），不能是页眉、题号、PART、Response 标题。\n"
        "- expressions：只放这一行里实际出现的数学表达式/数值；没有就写 []。\n"
        "- final_answer：只能从学生 OCR 行复制；找不到完整答案就写 null。禁止复制题目或小问文字。\n\n"
        "规则：\n"
        "- 不要输出 markdown、解释或 JSON 之外的任何字符。\n"
        "- 不要把 PART/Response/Page/Q1 当成学生步骤。\n"
        "- 禁止补全、改错、把题目内容当成学生步骤。"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=str(ROOT / "train/eval/private/ocr_student_answers/gold_review_10_filled.csv"))
    ap.add_argument("--root", default=str(ROOT / "train/eval/private/ocr_student_answers"))
    ap.add_argument("--out", default=str(ROOT / "train/eval/private/ocr_student_answers/gold_merged_tasks.json"))
    ap.add_argument("--labels", default=str(ROOT / "train/eval/private/ocr_student_answers/gold_merged_labels.json"))
    ap.add_argument("--plain-formulas", action="store_true")
    args = ap.parse_args()

    root = Path(args.root)
    questions = load_questions()
    idx = load_parts(root)
    grammar = GRAMMAR.read_text(encoding="utf-8")
    rows = list(csv.DictReader(open(args.gold, encoding="utf-8-sig")))

    tasks, labels, report = [], {}, []
    for row in rows:
        sid = row["sample_id"]
        year = row["year"]
        part = row["part"].upper()
        pdf = row["pdf"]
        m = re.search(r"q(\d+)", pdf)
        if not m:
            report.append({"id": sid, "part": part, "reason": "no question num"})
            continue
        qnum = int(m.group(1))
        question = questions.get((int(year), qnum))
        if not question:
            report.append({"id": sid, "part": part, "reason": "question missing"})
            continue
        ocr = student_text(idx, year, pdf, row["pages"], part)
        # [formula] 只是层标记；默认把 LaTeX 压成可读数学，避免反斜杠噪声
        lines = []
        for line in ocr.splitlines():
            if line.startswith("[formula]"):
                body = line[len("[formula]"):].strip()
                line = latex_to_plain(body) if args.plain_formulas else body
            lines.append(line)
        ocr = "\n".join(lines).strip()
        if not ocr:
            report.append({"id": sid, "part": part, "reason": "empty merged ocr"})
            continue
        task_id = f"{sid}-{part}"
        tasks.append(
            {
                "id": task_id,
                "year": int(year),
                "number": qnum,
                "part": part,
                "topic": f"AP Calculus BC {year} sample {sid.split('-')[-1]} part {part}",
                "mode": "extract",
                "maxTokens": 512,
                "grammar": grammar,
                "prompt": prompt(question, part, ocr),
            }
        )
        labels[task_id] = {
            "sample_id": sid,
            "year": year,
            "part": part,
            "gold_final": row["final_answer_TO_FILL"],
            "part_ok": row["part_ok_TO_FILL"],
            "ocr_text": ocr,
        }
        report.append({"id": task_id, "lines": len(ocr.splitlines())})

    Path(args.out).write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.labels).write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"tasks": len(tasks), "rows": len(rows), "skipped": [r for r in report if "reason" in r]}, ensure_ascii=False))


if __name__ == "__main__":
    main()