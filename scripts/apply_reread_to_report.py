#!/usr/bin/env python3
"""把 4B 重读实验中 CAS verified 的 unit 回填到报告，供题级对比。"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def recompute_certificate(units):
    statuses = {unit["unit"]: unit["status"] for unit in units}
    if any(status == "needsHuman" for status in statuses.values()):
        return "needsReview"
    final = next((unit for unit in units if unit.get("maxPoints")), None)
    final_status = None
    # report unit dicts don't carry evidenceTarget; use last unit as answer proxy only if known
    if final_status in ("notShown", "wrong"):
        return "insufficientEvidence"
    if all(status == "met" for status in statuses.values()):
        return "verified"
    return "partial"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval", default=str(OUT / "reread_eval.json"))
    parser.add_argument("--report", default=str(OUT / "real_ocr_report.json"))
    parser.add_argument("--out", default=str(OUT / "real_ocr_report_reread.json"))
    args = parser.parse_args()
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    evaluations = json.loads(Path(args.eval).read_text(encoding="utf-8"))
    by_task = {row["task_id"]: row for row in report}
    applied = 0
    for evaluation in evaluations:
        if evaluation["after"] != "met" or evaluation["before"] == "met":
            continue
        task_id, unit_id = evaluation["id"].split("/")
        row = by_task[task_id]
        for unit in row["actual"]["units"]:
            if unit["unit"] != unit_id:
                continue
            # 人工项/ECF 项必须走人工复核，不能被 4B 候选直接抬成 met
            if unit.get("kind") == "manual":
                continue
            unit["status"] = "met"
            unit["awardedPoints"] = unit["maxPoints"]
            unit["detail"] = "4B 重读候选通过确定性验证"
            unit["evidence"] = evaluation["verified_by"]
            unit["cert"] = {"source": "4b_reread", "candidate": evaluation["verified_by"]}
            applied += 1
        row["actual"]["statuses"] = {unit["unit"]: unit["status"]
                                     for unit in row["actual"]["units"]}
        statuses = row["actual"]["statuses"]
        if any(status == "needsHuman" for status in statuses.values()):
            certificate = "needsReview"
        elif all(status == "met" for status in statuses.values()):
            certificate = "verified"
        else:
            certificate = "partial"
        row["actual"]["certificate"] = certificate
    (Path(args.out)).write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"applied {applied} verified units -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
