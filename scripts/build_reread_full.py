#!/usr/bin/env python3
"""扩大 4B 定点重读：覆盖全部 auto unit 的 notShown/needsHuman/wrong。"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "train/eval/private/ocr_student_answers"
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
PAGES = PRIVATE / "2025/ocr/pages"
RUBRICS = ROOT / "train/eval/private/rubrics_v2_2025.json"
REPORT = OUT / "real_ocr_report.json"
AUTO = {"numeric", "symbolic", "equation_value", "value_set", "interval", "shape"}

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
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    staging = OUT / "reread_full_pages"
    staging.mkdir(parents=True, exist_ok=True)
    requests, metas = [], []
    copied = set()
    for row in report:
        task_id = row["task_id"]
        info = meta[task_id]
        rubric_id = row["rubric_id"]
        task = rubrics.get(rubric_id)
        if task is None:
            continue
        page = info["page"]
        for unit_result in row["actual"]["units"]:
            unit = next((item for item in task["units"] if item["id"] == unit_result["unit"]), None)
            if unit is None or unit["kind"] not in AUTO:
                continue
            if unit_result["status"] not in ("notShown", "needsHuman", "wrong"):
                continue
            if page not in copied:
                shutil.copy2(PAGES / page, staging / page)
                copied.add(page)
            request_id = f"{task_id}/{unit['id']}"
            requests.append({"id": request_id, "image": page, "prompt": build_prompt(unit)})
            metas.append({"id": request_id, "task_id": task_id, "rubric_id": rubric_id,
                          "unit": unit["id"], "kind": unit["kind"], "unit_spec": unit,
                          "page": page, "before": unit_result["status"]})
    (OUT / "reread_full_requests.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in requests) + "\n",
        encoding="utf-8")
    (OUT / "reread_full_meta.json").write_text(
        json.dumps(metas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"requests": len(requests), "unique_pages": len(copied),
                      "staging": str(staging)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
