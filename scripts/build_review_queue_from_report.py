#!/usr/bin/env python3
"""按最新判分报告重建复核队列，并挂上第二轮 4B 重读候选。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(OUT / "real_ocr_report_reread_round2.json"))
    parser.add_argument("--reread-eval", default=str(OUT / "reread_round2_eval.json"))
    parser.add_argument("--reread-meta", default=str(OUT / "reread_round2_meta.json"))
    parser.add_argument("--out", default=str(OUT / "review_queue_round2.json"))
    args = parser.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    evaluations = {row["id"]: row for row in
                   json.loads(Path(args.reread_eval).read_text(encoding="utf-8"))}
    metas = {row["id"]: row for row in
             json.loads(Path(args.reread_meta).read_text(encoding="utf-8"))}

    items = []
    for row in report:
        for unit in row["actual"]["units"]:
            status = unit["status"]
            if status not in ("needsHuman", "wrong", "notShown"):
                continue
            if status == "needsHuman":
                priority = "needsReview"
                prompt = unit.get("missingEvidence") or "人工评分点，需老师复核"
            elif status == "wrong":
                priority = "wrong"
                prompt = unit.get("detail") or "判定不一致，需复核"
            else:
                priority = "missingEvidence"
                prompt = unit.get("missingEvidence") or "缺证据，需补充作答"
            item = {
                "task_id": row["task_id"], "rubric_id": row["rubric_id"],
                "page": row.get("page", ""), "unit": unit["unit"],
                "kind": unit["kind"], "title": unit.get("title", ""),
                "status": status, "priority": priority, "prompt": prompt,
                "evidence": unit.get("evidence", ""),
            }
            evaluation = evaluations.get(f"{row['task_id']}/{unit['unit']}")
            if evaluation and evaluation.get("candidates"):
                item["reread"] = {
                    "candidates": evaluation["candidates"],
                    "verdicts": evaluation["verdicts"],
                    "expected": evaluation["expected"],
                    "crop": metas.get(evaluation["id"], {}).get("crop", ""),
                }
            items.append(item)

    order = {"needsReview": 0, "wrong": 1, "missingEvidence": 2}
    items.sort(key=lambda item: (order.get(item["priority"], 9), item["rubric_id"], item["unit"]))
    Path(args.out).write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = {key: sum(1 for item in items if item["priority"] == key) for key in order}
    print(json.dumps({"items": len(items), "by_priority": counts,
                      "with_reread": sum(1 for item in items if item.get("reread"))},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
