#!/usr/bin/env python3
"""构建 1.7B claim 对齐实验：给评分点形式 + 学生步骤编号，让模型选证据或 NONE。"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
REPORT = OUT / "real_ocr_report_reread_final.json"
RESULTS = ROOT / "train/eval/private/ocr_student_answers/full_sft32_results_filled_retry.jsonl"
RUBRIC_OFFICIAL = Path(os.environ.get("RUBRIC_OFFICIAL", str(ROOT / "train/eval/private/rubrics_v2_2025.json")))
RUBRIC_V1 = Path(os.environ.get("RUBRIC_V1", str(ROOT / "train/eval/private/rubrics_v2.json")))
AUTO = {"numeric", "symbolic", "equation_value", "value_set", "interval", "shape"}

SYSTEM = ("你是证据对齐器，不是解题者。只判断学生步骤中哪一条最可能对应给定评分点；"
          "不要计算、不要判断对错、不要补步骤。没有对应证据就回答 found=false。")


def form_description(unit: dict) -> str:
    kind = unit["kind"]
    if kind == "numeric":
        return "学生写出的最终数值（可带单位）。"
    if kind == "equation_value":
        return f"包含 `{unit.get('lhs') or '答案'}` 且带等号的式子。"
    if kind == "value_set":
        return f"所有形如 `{unit.get('variable') or 'x'} = ...` 的取值。"
    if kind == "interval":
        return "区间写法（如 a<x<b、[a,b]）。"
    if kind == "symbolic":
        return "目标表达式/原函数/级数项。"
    if kind == "shape":
        return "具有指定结构的数学表达式。"
    return "该得分点对应的学生作答。"


def main() -> int:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    outputs = {}
    for line in RESULTS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        outputs[row["task_id"]] = json.loads(row["output"])

    rubric_tasks = {}
    for path in (RUBRIC_OFFICIAL, RUBRIC_V1):
        for task in json.loads(path.read_text(encoding="utf-8"))["tasks"]:
            rubric_tasks[task["taskId"]] = task
    print(f"rubrics: {len(rubric_tasks)}", flush=True)
    requests, metas = [], []
    for row in report:
        output = outputs.get(row["task_id"], {})
        steps = []
        for step in output.get("steps") or []:
            for expression in step.get("expressions") or []:
                text = str(expression).strip()
                if text and text not in steps:
                    steps.append(text)
        if not steps:
            continue
        for unit_result in row["actual"]["units"]:
            if unit_result["kind"] not in AUTO or unit_result["status"] != "wrong":
                continue
            task = rubric_tasks.get(row["rubric_id"])
            if task is None:
                continue
            unit = next((item for item in task["units"] if item["id"] == unit_result["unit"]), None)
            if unit is None:
                continue
            numbered = "\n".join(f"{index}. {expression}"
                                 for index, expression in enumerate(steps[:24], start=1))
            prompt = (f"评分点：{form_description(unit)}\n\n学生步骤：\n{numbered}\n\n"
                      "请选出最可能是该评分点证据的步骤编号。没有就 found=false。\n"
                      "只输出 JSON：{\"found\": true 或 false, \"index\": 编号或 0, \"reason\": \"...\"}")
            request_id = f"{row['task_id']}/{unit['id']}"
            requests.append({"id": request_id, "prompt": prompt})
            metas.append({"id": request_id, "task_id": row["task_id"],
                          "rubric_id": row["rubric_id"], "unit": unit["id"],
                          "kind": unit["kind"], "unit_spec": unit,
                          "steps": steps[:24], "before": unit_result["status"],
                          "page": row.get("page", "")})
    (OUT / "align_requests.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in requests) + "\n",
        encoding="utf-8")
    (OUT / "align_meta.json").write_text(
        json.dumps(metas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"requests": len(requests)}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
