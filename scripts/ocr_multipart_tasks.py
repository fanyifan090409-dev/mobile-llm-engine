#!/usr/bin/env python3
"""官方 OCR sample -> 一次输出 parts[A-D] 的 part-level 抽取任务。"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ocr_part_tasks import MARKER, clean_lines, question_map, split_parts

ROOT = Path(__file__).resolve().parents[1]
GRAMMAR = ROOT / "engine/Tests/EngineKitTests/Resources/frq_extract_parts.gbnf"


def prompt(question, sections):
    body = "\n\n".join(f"PART {part}:\n{text}" for part, text in sections)
    return (
        "你是 OCR 结构抽取器，不是解题者。只抽取学生解答中已经写出的步骤，"
        "不要补步骤、不要改答案、不要判分。\n\n"
        f"题目背景：{question['statement']}\n\n"
        "小题：\n" + "\n".join(f"({k}) {v}" for k, v in question["parts"].items()) + "\n\n"
        f"学生解答（OCR，按 PART 分段；可能有识别错误，只按可见文字抽取）：\n{body}\n\n"
        "输出一个严格 JSON 对象，只包含 parts 数组。\n"
        "parts 中每个元素包含 part、steps、final_answer：\n"
        "- part：A/B/C/D；\n"
        "- steps：只复制该 PART 下学生实际写出的有效行，页眉、题号、PART、Response 不要；\n"
        "- expressions：只放该行出现的数学表达式/数值，没有写 []；\n"
        "- final_answer：只放该 PART 学生最后给出的答案；没有写 null。\n"
        "缺少某一部分就省略该 part；不要输出 markdown、解释或 JSON 之外的内容。"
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
    for sample in samples:
        q = qmap.get(sample["number"])
        sections = split_parts(sample["ocr"])
        if not q or not sections:
            continue
        tasks.append({
            "id": sample["id"], "year": sample["year"], "number": sample["number"],
            "part": "ALL", "topic": f"AP Calculus BC {sample['year']} sample {sample['sample']}",
            "mode": "extract", "maxTokens": 2048, "grammar": grammar,
            "prompt": prompt(q, sections),
        })
    out = base / "tasks_multipart.json"
    out.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"year": args.year, "tasks": len(tasks), "grammar": str(GRAMMAR)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
