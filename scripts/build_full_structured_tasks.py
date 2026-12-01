#!/usr/bin/env python3
"""从 126 页 page-part 元数据构建全量结构化抽取任务（与 SFT32 同格式）。"""
import argparse
import json
import re
from pathlib import Path

from build_merged_gold_tasks import latex_to_plain

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "train/eval/private/ocr_student_answers"
BOILER = re.compile(
    r"^(q\s*\d|sample\b|page\s*\d|answer question|part\s+[a-d]|response for question|use a pencil|"
    r"\d+\s+of\s+\d+|[A-Z]?\d{4,}\s*[/•])",
    re.I,
)
COMMENTARY = re.compile(r"scoring commentary|the response earned|earned p\d|sample:\s*\w|score:\s*\d|points in part", re.I)
PROMPT = """你是 OCR 结构抽取器，不是解题者。只抽取学生解答中已经写出的步骤，不要补步骤、不要改答案、不要判分。

题目背景：{background}
当前小问：({part}) {part_prompt}

学生解答（OCR 行；[n] 是正文行，[F] 是公式结构行，只帮助理解结构，不要写成步骤）：
{lines}

输出一个严格 JSON 对象，字段顺序固定为 steps、final_answer。
steps 是数组；每个元素包含 id、text、expressions。
- 只处理 [n] 正文行；[F] 行不是学生步骤，不要写进 steps。
- text：从对应 [n] 行逐字复制（去掉 [n] 标记），不能是页眉、题号、PART 标题。
- expressions：只放这一行里实际出现的数学表达式/数值；没有就写 []。
- final_answer：只能从 [n] 行复制；找不到完整答案就写 null。公式结构行的数字不可信，不能拿来当 final_answer。

规则：
- 不要输出 markdown、解释或 JSON 之外的任何字符。
- 数字以 [n] 正文行为准；[F] 行里的 ? 只是结构占位符。
- 禁止补全、改错、把题目内容当成学生步骤。"""


def load_questions():
    out = {}
    for name in ("ap_calc_bc_frq_2022_2024.json", "ap_calc_bc_frq_2025_2026.json"):
        p = ROOT / "train/eval/private" / name
        if not p.exists():
            continue
        for q in json.loads(p.read_text(encoding="utf-8")).get("questions", []):
            out[(int(q["year"]), int(q["num"]))] = q
    return out


def mask_digits(s):
    return re.sub(r"\d", "?", s)


def section_from_merged(merged, year, page, part):
    rec = merged.get((year, page))
    if not rec:
        return None
    return rec.get("sections", {}).get(part)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(BASE))
    ap.add_argument("--out", default=str(BASE / "full_structured_tasks.json"))
    ap.add_argument("--meta", default=str(BASE / "full_task_meta.json"))
    args = ap.parse_args()
    root = Path(args.root)
    merged = {}
    for year in ("2023", "2024", "2025"):
        p = root / year / "ocr" / "merged_ocr_final.jsonl"
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                merged[(year, r["page"])] = r
    questions = load_questions()
    commentary = set()
    for year in ("2023", "2024", "2025"):
        p = root / year / "ocr" / "ocr_pages.jsonl"
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    if COMMENTARY.search(r.get("text", "")):
                        commentary.add((year, r["image"]))
    tasks, meta = [], {}
    for year in ("2023", "2024", "2025"):
        p = root / year / "ocr" / "parts_merged_final.jsonl"
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            page, part = rec["page"], rec["part"].upper()
            if (year, page) in commentary:
                continue
            m = re.search(r"q(\d+)", rec.get("pdf", ""))
            if not m:
                continue
            qnum = int(m.group(1))
            q = questions.get((int(year), qnum))
            if not q:
                continue
            sec = section_from_merged(merged, year, page, part)
            if not sec:
                continue
            lines, seen = [], set()
            for item in sec.get("items", []):
                if item["type"] == "vision":
                    text = re.sub(r"\s+", " ", item.get("text", "")).strip()
                    if not text or BOILER.match(text) or text in seen:
                        continue
                    seen.add(text)
                    lines.append(f"[{len(lines) + 1}] {text}")
                else:
                    tex = item.get("latex", "").strip()
                    if not tex:
                        continue
                    plain = mask_digits(latex_to_plain(tex))
                    if len(plain) < 3:
                        continue
                    lines.append(f"[F{sum(1 for x in lines if x.startswith('[F')) + 1}] {plain}")
            if not any(x.startswith("[") and not x.startswith("[F") for x in lines):
                continue
            parts = {x.get("id", "").upper(): x.get("prompt", "") for x in q.get("parts", [])}
            if part not in parts:
                continue
            tid = f"{year}-Q{qnum}-{page.replace('.png', '')}-{part}"
            tasks.append({
                "id": tid,
                "year": year,
                "number": qnum,
                "part": part,
                "page": page,
                "topic": q.get("topic", ""),
                "mode": "extract",
                "maxTokens": 1024,
                "prompt": PROMPT.format(
                    background=q.get("statement", "").strip(),
                    part=part,
                    part_prompt=parts.get(part, ""),
                    lines="\n".join(lines),
                ),
            })
            meta[tid] = {
                "year": year,
                "number": qnum,
                "part": part,
                "page": page,
                "high_final": rec.get("final_answer"),
                "final_confidence": rec.get("final_confidence"),
                "text": rec.get("text", ""),
            }
    Path(args.out).write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.meta).write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"tasks": len(tasks)}, ensure_ascii=False))


if __name__ == "__main__":
    main()