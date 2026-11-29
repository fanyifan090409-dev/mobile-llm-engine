#!/usr/bin/env python3
"""对 symbolic claim 做 4B 定点重读（Q5/Q6 公式点）。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "train/eval/private/ocr_student_answers"
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
PAGES = PRIVATE / "2025/ocr/pages"
RUBRICS = ROOT / "train/eval/private/rubrics_v2_2025.json"
REPORT = OUT / "real_ocr_report.json"

PROMPT_HEAD = ("你只做读数，不解题、不判断对错。看这张 AP 微积分学生答卷，只找指定形式的内容，"
               "原样抄出；不要补全、不要计算。若不确定，给出最多 3 个候选。"
               "只输出 JSON：{\"found\": true 或 false, \"candidates\": [\"...\"]}。")


def ask_for(title: str) -> str:
    if "原函数" in title:
        return "找到原函数表达式（不是数值），原样抄出。"
    if "通项" in title:
        return "找到级数通项公式，原样抄出。"
    if "两项" in title or "剩余项" in title:
        return "找到该级数对应的项/表达式，原样抄出。"
    if "比值的极限" in title:
        return "找到比值极限表达式，原样抄出。"
    if "验证" in title:
        return "找到题目要求验证所给出的那个表达式，原样抄出。"
    return "找到这道小题中的目标表达式，原样抄出。"


def main() -> int:
    rubrics = {task["taskId"]: task for task in
               json.loads(RUBRICS.read_text(encoding="utf-8"))["tasks"]}
    meta = json.loads((PRIVATE / "full_task_meta.json").read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    staging = OUT / "reread_symbolic_pages"
    staging.mkdir(parents=True, exist_ok=True)
    requests, metas = [], []
    copied = set()
    for row in report:
        task = rubrics.get(row["rubric_id"])
        if task is None:
            continue
        info = meta[row["task_id"]]
        page = info["page"]
        for unit_result in row["actual"]["units"]:
            unit = next((item for item in task["units"] if item["id"] == unit_result["unit"]), None)
            if unit is None or unit["kind"] != "symbolic":
                continue
            if unit_result["status"] == "met":
                continue
            if page not in copied:
                import shutil
                shutil.copy2(PAGES / page, staging / page)
                copied.add(page)
            request_id = f"{row['task_id']}/{unit['id']}"
            requests.append({"id": request_id, "image": page,
                             "prompt": PROMPT_HEAD + ask_for(unit["title"])})
            metas.append({"id": request_id, "task_id": row["task_id"],
                          "rubric_id": row["rubric_id"], "unit": unit["id"],
                          "kind": "symbolic", "unit_spec": unit,
                          "page": page, "before": unit_result["status"]})
    (OUT / "reread_symbolic_requests.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in requests) + "\n",
        encoding="utf-8")
    (OUT / "reread_symbolic_meta.json").write_text(
        json.dumps(metas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"requests": len(requests), "unique_pages": len(copied)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
