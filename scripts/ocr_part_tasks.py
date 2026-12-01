#!/usr/bin/env python3
"""把 OCR sample 按 PART/Response 切成 part-level 抽取任务。

真实 FRQ sample 是 A/B/C/D 多小问；单 final_answer schema 会把页眉当成答案。
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAMMAR = ROOT / "engine/Tests/EngineKitTests/Resources/frq_extract.gbnf"
MARKER = re.compile(r"(?:^|\n)\s*(?:PART\s*([A-D])|Response\s+for\s+question\s+\d+\(([a-d])\))\s*", re.I)
NOISE = [
    r"^Q\s*\d+", r"^Sample\s+", r"^Page\s+\d+", r"^Use a pencil",
    r"^Answer QUESTION", r"^Response\s+for\s+question", r"^PART\s+[A-D]",
    r"^\d+\s+of\s+\d+", r"^0\d{4,}$", r"^Q5\d+$", r"^[A-Z]?\d{5,}$",
    r"^\d{4,}/\d+$",
]
NOISE_RE = [re.compile(p, re.I) for p in NOISE]


def clean_lines(text):
    out = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if not line or any(r.search(line) for r in NOISE_RE):
            continue
        if len(re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", line)) < 2:
            continue
        out.append(line)
    return "\n".join(out)


def split_parts(text):
    marks = list(MARKER.finditer(text))
    if not marks:
        return []
    out = []
    for i, mark in enumerate(marks):
        letter = (mark.group(1) or mark.group(2) or "").upper()
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = clean_lines(text[mark.end():end])
        if letter and body:
            out.append((letter, body))
    return out


def question_map(frq_path, year):
    data = json.loads(frq_path.read_text(encoding="utf-8"))
    out = {}
    for q in data.get("questions", []):
        if q.get("year") != year:
            continue
        out[int(q["num"])] = {
            "statement": q.get("statement", ""),
            "parts": {p.get("id", "").upper(): p.get("prompt", "") for p in q.get("parts", [])},
        }
    return out


def prompt(question, part, ocr):
    numbered = "\n".join(f"[{i + 1}] {line}" for i, line in enumerate(ocr.splitlines()) if line.strip())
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
    ap.add_argument("--year", type=int, default=2024)
    ap.add_argument("--ocr-dir", default="")
    ap.add_argument("--frq", default="")
    args = ap.parse_args()
    base = Path(args.ocr_dir) if args.ocr_dir else ROOT / "train/eval/private/ocr_student_answers" / str(args.year)
    frq = Path(args.frq) if args.frq else ROOT / ("train/eval/private/ap_calc_bc_frq_2022_2024.json"
                                                  if args.year <= 2024 else "train/eval/private/ap_calc_bc_frq_2025_2026.json")
    samples = json.loads((base / "ocr_samples.json").read_text(encoding="utf-8"))
    qmap = question_map(frq, args.year)
    grammar = GRAMMAR.read_text(encoding="utf-8")
    tasks = []
    report = []
    for sample in samples:
        q = qmap.get(sample["number"])
        parts = split_parts(sample["ocr"])
        if not q or not parts:
            report.append({"id": sample["id"], "parts": 0, "reason": "no marker"})
            continue
        report.append({"id": sample["id"], "parts": [p for p, _ in parts]})
        for part, body in parts:
            tasks.append({
                "id": f"{sample['id']}-{part}",
                "year": sample["year"], "number": sample["number"],
                "part": part, "topic": f"AP Calculus BC {sample['year']} sample {sample['sample']} part {part}",
                "mode": "extract", "maxTokens": 512, "grammar": grammar,
                "prompt": prompt(q, part, body),
            })
    (base / "tasks_part.json").write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    (base / "part_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"tasks": len(tasks), "samples": len(samples), "with_parts": sum(1 for x in report if x.get("parts"))}, ensure_ascii=False))


if __name__ == "__main__":
    main()