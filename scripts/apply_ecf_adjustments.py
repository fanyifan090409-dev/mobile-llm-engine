#!/usr/bin/env python3
"""把已确认的 ECF 结论回填成计分预览，不改动基线报告。"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
AUTO_KINDS = {"numeric", "symbolic", "shape", "interval", "equation_value", "value_set"}


def recompute_certificate(units: list[dict]) -> str:
    # 与 apply_review_decisions.py 保持同一口径：待人工优先，其次全 met 才算 verified
    statuses = [unit["status"] for unit in units]
    if any(status == "needsHuman" for status in statuses):
        return "needsReview"
    if all(status == "met" for status in statuses):
        return "verified"
    return "partial"


def count_units(report: list[dict]) -> dict:
    overall = Counter()
    auto = Counter()
    manual = Counter()
    certificates = Counter()
    total_points = verified_points = wrong_points = needs_points = 0.0
    for row in report:
        certificates[row["actual"]["certificate"]] += 1
        for unit in row["actual"]["units"]:
            status = unit["status"]
            points = float(unit.get("maxPoints", 1))
            overall[status] += 1
            (auto if unit.get("kind") in AUTO_KINDS else manual)[status] += 1
            total_points += points
            if status == "met":
                verified_points += float(unit.get("awardedPoints", 0))
            elif status == "wrong":
                wrong_points += points
            elif status == "needsHuman":
                needs_points += points
    total = sum(overall.values())
    return {
        "units": total,
        "unit_status": dict(overall),
        "auto_unit_status": dict(auto),
        "manual_unit_status": dict(manual),
        "certificates": dict(certificates),
        "points": {
            "total": total_points,
            "verified": verified_points,
            "wrong": wrong_points,
            "needsHuman": needs_points,
        },
        "met_rate": overall["met"] / total if total else 0.0,
        "wrong_rate": overall["wrong"] / total if total else 0.0,
        "needs_rate": (overall["needsHuman"] + overall["notShown"]) / total if total else 0.0,
        "decided_rate": (overall["met"] + overall["wrong"]) / total if total else 0.0,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(OUT / "real_ocr_report_final.json"))
    parser.add_argument("--candidates", default=str(OUT / "ecf_candidates_2025.json"))
    parser.add_argument("--decisions", default=str(OUT / "ecf_review_decisions_20261130.json"))
    parser.add_argument("--out-report", default=str(OUT / "real_ocr_report_ecf.json"))
    parser.add_argument("--out-summary", default=str(OUT / "real_ocr_summary_ecf.json"))
    args = parser.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    candidates = json.loads(Path(args.candidates).read_text(encoding="utf-8"))["candidates"]
    decisions = json.loads(Path(args.decisions).read_text(encoding="utf-8"))["decisions"]
    by_candidate = {f"{item['task_id']}/{item['unit']}": item for item in candidates}
    by_task = {row["task_id"]: row for row in report}
    baseline = count_units(report)

    changes = []
    for key, decision in decisions.items():
        if decision.get("status") != "confirmed":
            continue
        task_id, unit_id = key.split("/", 1)
        row = by_task.get(task_id)
        if row is None:
            raise SystemExit(f"confirmed ECF 找不到页面：{key}")
        unit = next((item for item in row["actual"]["units"] if item["unit"] == unit_id), None)
        if unit is None:
            raise SystemExit(f"confirmed ECF 找不到评分点：{key}")
        candidate = by_candidate.get(key)
        if candidate is None:
            raise SystemExit(f"confirmed ECF 找不到候选：{key}")
        if unit["status"] == "met":
            continue
        before = {"status": unit["status"], "awardedPoints": unit["awardedPoints"],
                  "detail": unit.get("detail", ""), "certificate": row["actual"]["certificate"]}
        basis = decision.get("basis", "reviewer_inferred")
        unit["status"] = "met"
        unit["awardedPoints"] = float(unit.get("maxPoints", 1))
        unit["detail"] = f"ECF：沿用上游错误值，按一致错误给分；原判 {before['status']}"
        unit["cert"] = {
            "source": "ecf_review",
            "reviewer": "Qoder",
            "decision": "confirmed",
            "basis": basis,
            "confidence": candidate["confidence"],
            "prerequisites": [
                {"unit": item["unit"], "status": item["status"], "title": item.get("title", "")}
                for item in candidate["prerequisites"]
            ],
            "reason": decision.get("reason", ""),
        }
        row["actual"]["statuses"] = {item["unit"]: item["status"]
                                     for item in row["actual"]["units"]}
        row["actual"]["awardedPoints"] = sum(float(item.get("awardedPoints", 0))
                                             for item in row["actual"]["units"])
        row["actual"]["certificate"] = recompute_certificate(row["actual"]["units"])
        changes.append({
            "task_id": task_id, "rubric_id": row["rubric_id"], "page": row.get("page", ""),
            "unit": unit_id, "title": unit.get("title", ""),
            "before": before, "after": {"status": "met",
                                        "awardedPoints": unit["awardedPoints"],
                                        "certificate": row["actual"]["certificate"]},
            "confidence": candidate["confidence"],
            "basis": basis,
            "prerequisites": candidate["prerequisites"],
            "reason": decision.get("reason", ""),
            "evidence": unit.get("evidence", ""),
        })

    adjusted = count_units(report)
    summary = {
        "baseline_report": str(Path(args.report)),
        "ecf_report": str(Path(args.out_report)),
        "confirmed_applied": len(changes),
        "by_basis": dict(Counter(item["basis"] for item in changes)),
        "official_explicit_applied": sum(1 for item in changes
                                         if item["basis"] == "official_explicit"),
        "baseline": baseline,
        "adjusted": adjusted,
        "changes": changes,
    }
    Path(args.out_report).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
    Path(args.out_summary).write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    print(json.dumps({"applied": len(changes), "by_basis": summary["by_basis"],
                      "baseline": baseline["unit_status"],
                      "adjusted": adjusted["unit_status"],
                      "met_rate_before": baseline["met_rate"],
                      "met_rate_after": adjusted["met_rate"]}, ensure_ascii=False))
    print(f"report: {args.out_report}\nsummary: {args.out_summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
