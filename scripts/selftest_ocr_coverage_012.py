#!/usr/bin/env python3
"""012 OCR 证据覆盖自检：页面文本齐全、统计自洽、分数不变。"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
COVER = OUT / "ocr_evidence_20261202/ocr_evidence_coverage.json"
REPORT = OUT / "real_ocr_report_final_v12.json"


def main() -> int:
    data = json.loads(COVER.read_text(encoding="utf-8"))
    summary, rows = data["summary"], data["rows"]
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    failures = []
    expected_units = sum(len(row["actual"]["units"]) for row in report)
    if summary["pages"] != len(report):
        failures.append(f"pages={summary['pages']} report={len(report)}")
    if summary["units"] != expected_units or len(rows) != expected_units:
        failures.append(f"units={summary['units']} rows={len(rows)} report={expected_units}")
    if summary["pages_with_text"] != len(report):
        failures.append("some pages lack raw text")
    if summary["score_changed"] is not False:
        failures.append("score_changed")
    status = Counter(row["status"] for row in rows)
    if dict(status) != summary["by_status"]:
        failures.append("status summary mismatch")
    if sum(1 for row in rows if row["expected_in_page"]) != summary["units_expected_hit"]:
        failures.append("expected hit count mismatch")
    if sum(1 for row in rows if row["final_in_page"]) != summary["units_final_hit"]:
        failures.append("final hit count mismatch")
    print(json.dumps({"pages": summary["pages"], "units": summary["units"],
                      "expected_hit": summary["units_expected_hit"],
                      "final_hit": summary["units_final_hit"],
                      "failures": failures}, ensure_ascii=False, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
