#!/usr/bin/env python3
"""构建 4B 定点重读实验：20 个 unit 的请求与评分元数据（不含标准答案）。"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "train/eval/private/ocr_student_answers"
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
PAGES = PRIVATE / "2025/ocr/pages"
RUBRICS = ROOT / "train/eval/private/rubrics_v2_2025.json"

# (task_id, unit) 20 个：12 个缺证据/无法确认 + 8 个疑似 OCR 误判
TARGETS = [
    ("2025-Q2-ap25-q2-p09-B", "P4"),
    ("2025-Q4-ap25-q4-p10-C", "P5"),
    ("2025-Q4-ap25-q4-p10-C", "P6"),
    ("2025-Q2-ap25-q2-p12-C", "P7"),
    ("2025-Q4-ap25-q4-p12-D", "P9"),
    ("2025-Q4-ap25-q4-p09-A", "P2"),
    ("2025-Q4-ap25-q4-p11-A", "P2"),
    ("2025-Q1-ap25-q1-p06-A", "P2"),
    ("2025-Q1-ap25-q1-p10-A", "P2"),
    ("2025-Q4-ap25-q4-p07-B", "P3"),
    ("2025-Q4-ap25-q4-p09-B", "P3"),
    ("2025-Q4-ap25-q4-p11-B", "P3"),
    ("2025-Q4-ap25-q4-p08-C", "P5"),
    ("2025-Q4-ap25-q4-p08-C", "P6"),
    ("2025-Q4-ap25-q4-p12-C", "P5"),
    ("2025-Q4-ap25-q4-p12-C", "P6"),
    ("2025-Q2-ap25-q2-p08-C", "P7"),
    ("2025-Q2-ap25-q2-p10-C", "P7"),
    ("2025-Q4-ap25-q4-p08-D", "P9"),
    ("2025-Q4-ap25-q4-p10-D", "P9"),
]

PROMPT_HEAD = ("你只做读数，不解题、不判断对错。看这张 AP 微积分学生答卷，只找指定形式的内容，"
               "原样抄出；不要补全、不要计算。若不确定，给出最多 3 个候选。"
               "只输出 JSON：{\"found\": true 或 false, \"candidates\": [\"...\"]}。")


def build_prompt(unit: dict) -> str:
    kind = unit["kind"]
    if kind == "numeric":
        ask = "找到这道小题的最终答案行（通常包含 =、≈、boxed，或一个单独数值）。"
    elif kind == "equation_value":
        lhs = unit.get("lhs") or "答案"
        ask = f"找到包含 `{lhs}` 且带等号的式子；如果只看到数值，也抄出该数值。"
    elif kind == "value_set":
        variable = unit.get("variable") or "x"
        ask = f"找到所有形如 `{variable} = ...` 的取值（可能有多个），每一条都抄出。"
    elif kind == "interval":
        ask = "找到区间写法（如 a<x<b、[a,b]），原样抄出。"
    else:
        ask = "找到这道小题的最终作答。"
    return PROMPT_HEAD + ask


def main() -> int:
    rubrics = {task["taskId"]: task for task in
               json.loads(RUBRICS.read_text(encoding="utf-8"))["tasks"]}
    meta = json.loads((PRIVATE / "full_task_meta.json").read_text(encoding="utf-8"))
    staging = OUT / "reread_pages"
    staging.mkdir(parents=True, exist_ok=True)
    requests, metas = [], []
    copied = set()
    for task_id, unit_id in TARGETS:
        info = meta[task_id]
        rubric_id = f"{info['year']}-Q{int(info['number'])}-{str(info['part']).upper()}"
        task = rubrics[rubric_id]
        unit = next(item for item in task["units"] if item["id"] == unit_id)
        page = info["page"]
        source = PAGES / page
        if page not in copied:
            shutil.copy2(source, staging / page)
            copied.add(page)
        requests.append({"id": f"{task_id}/{unit_id}", "image": page,
                         "prompt": build_prompt(unit)})
        metas.append({"id": f"{task_id}/{unit_id}", "task_id": task_id,
                      "rubric_id": rubric_id, "unit": unit_id, "kind": unit["kind"],
                      "unit_spec": unit, "page": page})
    (OUT / "reread_requests.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in requests) + "\n",
        encoding="utf-8")
    (OUT / "reread_meta.json").write_text(
        json.dumps(metas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"requests": len(requests), "unique_pages": len(copied),
                      "staging": str(staging)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
