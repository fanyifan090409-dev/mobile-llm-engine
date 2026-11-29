#!/usr/bin/env python3
"""对全量重读后仍缺证据的 4 个 unit 做半页裁剪重读。"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
PAGES = ROOT / "train/eval/private/ocr_student_answers/2025/ocr/pages"
META = OUT / "reread_full_meta.json"

TARGET_IDS = {
    "2025-Q2-ap25-q2-p09-B/P4": "bottom",
    "2025-Q2-ap25-q2-p12-C/P7": "top",
    "2025-Q4-ap25-q4-p12-D/P9": "bottom",
    "2025-Q3-ap25-q3-p07-D/P8": "bottom",
}

PROMPT_HEAD = ("你只做读数，不解题、不判断对错。这是 AP 微积分学生答卷的局部放大图，"
               "只找指定形式的内容，原样抄出；不要补全、不要计算。若不确定，给出最多 3 个候选。"
               "只输出 JSON：{\"found\": true 或 false, \"candidates\": [\"...\"]}。")


def build_prompt(unit: dict, part: str) -> str:
    kind = unit["kind"]
    if kind == "numeric":
        ask = "找到最终答案行（=、≈、boxed 或单独数值）。"
    elif kind == "equation_value":
        ask = f"找到包含 `{unit.get('lhs') or '答案'}` 且带等号的式子。"
    elif kind == "value_set":
        ask = f"找到所有形如 `{unit.get('variable') or 'x'} = ...` 的取值。"
    elif kind == "interval":
        ask = "找到区间写法（如 a<x<b、[a,b]）。"
    elif kind == "symbolic":
        ask = "找到原函数/积分结果表达式（不是数值），原样抄出。"
    else:
        ask = "找到这道小题的最终作答。"
    return f"{PROMPT_HEAD}这是 Part {part}。{ask}"


def main() -> int:
    meta = {item["id"]: item for item in json.loads(META.read_text(encoding="utf-8"))}
    staging = OUT / "reread_crop_pages"
    staging.mkdir(parents=True, exist_ok=True)
    requests, metas = [], []
    for request_id, region in TARGET_IDS.items():
        item = meta[request_id]
        image = Image.open(PAGES / item["page"]).convert("RGB")
        width, height = image.size
        if region == "top":
            crop = image.crop((0, 0, width, int(height * 0.56)))
        else:
            crop = image.crop((0, int(height * 0.44), width, height))
        crop_name = f"{Path(item['page']).stem}_{region}.png"
        crop.save(staging / crop_name)
        part = item["rubric_id"].split("-")[-1]
        requests.append({"id": request_id, "image": crop_name,
                         "prompt": build_prompt(item["unit_spec"], part)})
        metas.append({**item, "crop": crop_name, "region": region})
    (OUT / "reread_crop_requests.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in requests) + "\n",
        encoding="utf-8")
    (OUT / "reread_crop_meta.json").write_text(
        json.dumps(metas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"requests": len(requests)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
