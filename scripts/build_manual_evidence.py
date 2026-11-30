#!/usr/bin/env python3
"""manual 证据层：为复核队列里的 manual unit 生成 4B 证据定位请求。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "train/eval/private/ocr_student_answers"
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
PAGES = PRIVATE / "2025/ocr/pages"
REPORT = OUT / "real_ocr_report_reviewed.json"

PROMPT_HEAD = (
    "你只做证据定位，不解题、不判分。看这张 AP 微积分学生答卷局部图。"
    "请找出与下面类型相关的学生原句、式子或论证句，原样抄出 1-3 条；"
    "不要补全、不要计算、不要判断对错；没有就 found=false。"
    "只输出 JSON：{\"found\": true 或 false, \"candidates\": [\"...\"]}。"
)

TYPE_RULES = [
    ("unit", ("单位",), "单位标注（如 per second、units、words/minute²）"),
    ("euler_step", ("欧拉", "初值", "步长"), "欧拉法的初值、步长、导数代入步骤"),
    ("trapezoid_sum", ("梯形", "乘积项", "求和"), "表格、梯形和、乘积项或求和式"),
    ("error_bound", ("误差",), "误差界/误差估计的式子或比较句（如 max|f‴|/(3!)·|Δx|³ ≤ 0.01）"),
    ("series_test", ("级数", "收敛", "判别", "比值"), "级数收敛判别、比值或端点测试的步骤"),
    ("interval_endpoint", ("区间", "端点"), "区间或端点检查的式子/结论"),
    ("limit_expression", ("极限", "lim"), "极限表达式或极限值"),
    ("integral_setup", ("定积分", "被积", "积分"), "定积分/被积函数的设置（积分号、上下限、被积表达式）"),
    ("justification", ("说明", "理由", "论证", "连续", "可微", "符号变化", "图像", "IVT", "分析"),
     "说明/理由/论证句（because、since、连续、可微、符号变化、图像引用）"),
    ("equation_setup", ("方程", "求导", "链式", "建立", "考虑", "给出", "乘积法则", "支撑过程", "差与商"),
     "建立方程、求导、链式法则或积分步骤"),
]


def classify(title: str) -> tuple[str, str]:
    for name, words, desc in TYPE_RULES:
        if any(word in title for word in words):
            return name, desc
    return "generic", "与评分点相关的学生作答句或式子"


def region_for(part: str) -> str:
    return "top" if part in ("A", "C") else "bottom"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="",
                        help="上一轮结果；给了就只重跑没有候选的 unit")
    parser.add_argument("--suffix", default="", help="输出文件名后缀，如 round2")
    args = parser.parse_args()
    previous = {}
    if args.results:
        previous = {row["id"]: row for row in
                    (json.loads(line) for line in
                     Path(args.results).read_text(encoding="utf-8").splitlines()
                     if line.strip())}
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    meta = json.loads((PRIVATE / "full_task_meta.json").read_text(encoding="utf-8"))
    staging = OUT / "manual_evidence_pages"
    staging.mkdir(parents=True, exist_ok=True)
    requests, metas, crops = [], [], set()
    for row in report:
        info = meta[row["task_id"]]
        page = info["page"]
        part = info["part"]
        region = region_for(part)
        for unit in row["actual"]["units"]:
            if unit["kind"] != "manual":
                continue
            title = unit.get("title", "")
            evidence_type, description = classify(title)
            crop_name = f"{Path(page).stem}_{part}_{region}.png"
            if crop_name not in crops:
                image = Image.open(PAGES / page).convert("RGB")
                width, height = image.size
                if region == "top":
                    crop = image.crop((0, 0, width, int(height * 0.62)))
                else:
                    crop = image.crop((0, int(height * 0.38), width, height))
                crop.save(staging / crop_name)
                crops.add(crop_name)
            request_id = f"{row['task_id']}/{unit['unit']}"
            if previous.get(request_id, {}).get("candidates"):
                continue
            requests.append({"id": request_id, "image": crop_name,
                             "prompt": f"{PROMPT_HEAD}类型：{description}"})
            metas.append({"id": request_id, "task_id": row["task_id"],
                          "rubric_id": row["rubric_id"], "unit": unit["unit"],
                          "title": title, "page": page, "part": part,
                          "crop": crop_name, "evidence_type": evidence_type})
    requests_path = OUT / f"manual_evidence{args.suffix}_requests.jsonl"
    meta_path = OUT / f"manual_evidence{args.suffix}_meta.json"
    requests_path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in requests) + "\n",
        encoding="utf-8")
    meta_path.write_text(json.dumps(metas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"requests": len(requests), "unique_pages": len(set(m["page"] for m in metas)),
                      "crops": len(crops), "staging": str(staging)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
