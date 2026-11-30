#!/usr/bin/env python3
"""第二轮 4B 定点重读：对第一轮后仍非 met 的 auto unit 做按 Part 裁剪重读。"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "train/eval/private/ocr_student_answers"
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
PAGES = PRIVATE / "2025/ocr/pages"
RUBRICS = ROOT / "train/eval/private/rubrics_v2_2025.json"
REPORT = OUT / "real_ocr_report_reread_final.json"
AUTO = {"numeric", "symbolic", "equation_value", "value_set", "interval", "shape"}

PROMPT_HEAD = (
    "你只做读数，不解题、不判断对错。这是 AP 微积分学生答卷的局部放大图。"
    "只抄写图中真实出现的字符，不要根据题目推测；空白、划掉或看不清就 found=false。"
    "若不确定，给出最多 3 个候选。只输出 JSON："
    "{\"found\": true 或 false, \"candidates\": [\"...\"]}。"
)


def ask_for(unit: dict) -> str:
    kind = unit["kind"]
    if kind == "numeric":
        return "找到该小题的最终答案行（通常包含 =、≈、boxed，或一个单独数值）；带单位也原样抄。"
    if kind == "equation_value":
        return f"找到包含 `{unit.get('lhs') or '答案'}` 且带等号的整行；如果只看到数值，也抄出该数值。"
    if kind == "value_set":
        return f"找到所有形如 `{unit.get('variable') or 'x'} = ...` 的取值（可能有多个），逐条抄出。"
    if kind == "interval":
        return "找到区间写法（如 a<x<b、[a,b]），原样抄出。"
    if kind == "symbolic":
        return "找到原函数/积分结果/级数项/通项表达式（不是数值），原样抄出，不要化简。"
    if kind == "shape":
        return "找到具有积分、绝对值或导数结构的表达式，原样抄出。"
    return "找到该小题的最终作答，原样抄出。"


def region_for(part: str) -> str:
    return "top" if part in ("A", "C") else "bottom"


def main() -> int:
    rubrics = {task["taskId"]: task for task in
               json.loads(RUBRICS.read_text(encoding="utf-8"))["tasks"]}
    meta = json.loads((PRIVATE / "full_task_meta.json").read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    staging = OUT / "reread_round2_pages"
    staging.mkdir(parents=True, exist_ok=True)
    requests, metas = [], []
    for row in report:
        task_id = row["task_id"]
        info = meta[task_id]
        task = rubrics.get(row["rubric_id"])
        if task is None:
            continue
        page = info["page"]
        part = info["part"]
        region = region_for(part)
        for unit_result in row["actual"]["units"]:
            if unit_result["status"] == "met" or unit_result["kind"] not in AUTO:
                continue
            unit = next((item for item in task["units"] if item["id"] == unit_result["unit"]), None)
            if unit is None:
                continue
            image = Image.open(PAGES / page).convert("RGB")
            width, height = image.size
            if region == "top":
                crop = image.crop((0, 0, width, int(height * 0.62)))
            else:
                crop = image.crop((0, int(height * 0.38), width, height))
            crop_name = f"{Path(page).stem}_{part}_{region}.png"
            crop.save(staging / crop_name)
            request_id = f"{task_id}/{unit['id']}"
            requests.append({"id": request_id, "image": crop_name,
                             "prompt": f"{PROMPT_HEAD}这是 Part {part}。{ask_for(unit)}"})
            metas.append({"id": request_id, "task_id": task_id, "rubric_id": row["rubric_id"],
                          "unit": unit["id"], "kind": unit["kind"], "unit_spec": unit,
                          "page": page, "part": part, "region": region,
                          "crop": crop_name, "before": unit_result["status"]})
    (OUT / "reread_round2_requests.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in requests) + "\n",
        encoding="utf-8")
    (OUT / "reread_round2_meta.json").write_text(
        json.dumps(metas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"requests": len(requests), "unique_pages": len(set(m["page"] for m in metas)),
                      "staging": str(staging)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
