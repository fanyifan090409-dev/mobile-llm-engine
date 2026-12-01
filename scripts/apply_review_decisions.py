#!/usr/bin/env python3
"""把人工复核结论回填到判分报告。"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from grade_rubric import refresh_prerequisite_gates

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(OUT / "real_ocr_report_reread_round2.json"))
    parser.add_argument("--decisions", default=str(OUT / "review_decisions_20261129.json"))
    parser.add_argument("--out", default=str(OUT / "real_ocr_report_reviewed.json"))
    args = parser.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    decisions = json.loads(Path(args.decisions).read_text(encoding="utf-8"))["decisions"]
    by_task = {row["task_id"]: row for row in report}
    applied, before, after = 0, Counter(), Counter()
    for key, decision in decisions.items():
        task_id, unit_id = key.split("/")
        row = by_task.get(task_id)
        if row is None:
            print(f"missing task: {task_id}")
            continue
        unit = next((item for item in row["actual"]["units"] if item["unit"] == unit_id), None)
        if unit is None:
            print(f"missing unit: {key}")
            continue
        before[unit["status"]] += 1
        status = decision["status"]
        unit["status"] = status
        unit["awardedPoints"] = unit["maxPoints"] if status == "met" else 0.0
        unit["detail"] = f"人审：{decision['reason']}"
        unit["evidence"] = decision.get("evidence", "")
        unit["cert"] = {"source": "human_review", "reviewer": "Qoder",
                        "evidence": decision.get("evidence", "")}
        after[status] += 1
        applied += 1
        statuses = {item["unit"]: item["status"] for item in row["actual"]["units"]}
        row["actual"]["statuses"] = statuses
        row["actual"]["awardedPoints"] = sum(item["awardedPoints"]
                                             for item in row["actual"]["units"])
        if any(value == "needsHuman" for value in statuses.values()):
            row["actual"]["certificate"] = "needsReview"
        elif all(value == "met" for value in statuses.values()):
            row["actual"]["certificate"] = "verified"
        else:
            row["actual"]["certificate"] = "partial"

    gate_changed = 0
    for row in report:
        units = row["actual"]["units"]
        gate_changed += refresh_prerequisite_gates(units)
        statuses = {item["unit"]: item["status"] for item in units}
        row["actual"]["statuses"] = statuses
        row["actual"]["awardedPoints"] = sum(item["awardedPoints"] for item in units)
        if any(value == "needsHuman" for value in statuses.values()):
            row["actual"]["certificate"] = "needsReview"
        elif all(value == "met" for value in statuses.values()):
            row["actual"]["certificate"] = "verified"
        else:
            row["actual"]["certificate"] = "partial"

    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"applied": applied, "before": dict(before), "after": dict(after),
                      "gates_refreshed": gate_changed, "out": args.out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
