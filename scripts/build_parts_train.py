#!/usr/bin/env python3
"""构建 part-level 适配器 SFT 数据。

train: 2024 官方 OCR samples（按 PART 切段，OCR 行 -> step）
val: 2025 官方 OCR samples（跨年留出）
target: {"parts":[{"part":"A","steps":[...],"final_answer":null}, ...]}
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from ocr_multipart_tasks import prompt
from ocr_part_tasks import question_map, split_parts
from latex_cas_grader import extract_steps

OUT = ROOT / "train/eval/private/ocr_student_answers/parts_sft_v2_20261117"


def build(year, frq_path):
    base = ROOT / "train/eval/private/ocr_student_answers" / str(year)
    samples = json.loads((base / "ocr_samples.json").read_text(encoding="utf-8"))
    qmap = question_map(frq_path, year)
    rows = []
    for sample in samples:
        q = qmap.get(sample["number"])
        sections = split_parts(sample["ocr"])
        if not q or not sections:
            continue
        parts = []
        for part, body in sections:
            steps = []
            for line in body.splitlines():
                line = line.strip()
                if not line:
                    continue
                steps.append({
                    "id": f"s{len(steps) + 1}",
                    "text": line,
                    "expressions": extract_steps(line),
                })
            if steps:
                parts.append({"part": part, "steps": steps, "final_answer": None})
        if not parts:
            continue
        target = json.dumps({"parts": parts}, ensure_ascii=False)
        user = prompt(q, sections)
        if len(user) + len(target) > 7000:
            continue
        rows.append({"messages": [
            {"role": "user", "content": user},
            {"role": "assistant", "content": target},
        ]})
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    train = build(2023, ROOT / "train/eval/private/ap_calc_bc_frq_2022_2024.json")
    train += build(2024, ROOT / "train/eval/private/ap_calc_bc_frq_2022_2024.json")
    val = build(2025, ROOT / "train/eval/private/ap_calc_bc_frq_2025_2026.json")
    (OUT / "train.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in train) + "\n", encoding="utf-8")
    (OUT / "val.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in val) + "\n", encoding="utf-8")
    print(json.dumps({"train": len(train), "val": len(val), "dir": str(OUT)}, ensure_ascii=False, indent=2))
    if train:
        print(train[0]["messages"][1]["content"][:1200])


if __name__ == "__main__":
    main()