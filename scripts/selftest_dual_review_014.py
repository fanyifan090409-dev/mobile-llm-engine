#!/usr/bin/env python3
"""014 双评工作台自检：unit 对齐、指标范围、CSV 行数/内容、只读口径。"""
from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "train/eval/private/rubric_as_code_20261129"
OUT = BASE / "dual_review_20261202"
STATUSES = ("met", "wrong", "needsHuman")
NORMALIZE = {"met": "met", "wrong": "wrong", "needsHuman": "needsHuman", "notShown": "needsHuman"}
DISAGREEMENT_FIELDS = [
    "task_id", "page", "unit", "title", "auto", "final", "evidence_source", "evidence_snippet",
]
BLANK_FIELDS = [
    "task_id", "page", "unit", "title", "evidence_source", "evidence_text",
    "reviewer_a", "reviewer_b", "adjudication",
]


def clean_text(value) -> str:
    return " ".join(str(value or "").split())


def main() -> int:
    failures: list[str] = []
    data = json.loads((OUT / "dual_review.json").read_text(encoding="utf-8"))
    auto_report = json.loads((BASE / "real_ocr_report.json").read_text(encoding="utf-8"))
    final_report = json.loads((BASE / "real_ocr_report_final_v12.json").read_text(encoding="utf-8"))
    queue = json.loads((BASE / "review_queue_final_v12.json").read_text(encoding="utf-8"))
    evidence = json.loads(
        (BASE / "evidence_retrieval_20261202/evidence_retrieval.json").read_text(encoding="utf-8"))

    summary = data["summary"]
    rows = data["rows"]
    matrix = data["confusion_matrix"]
    auto_index = {(r["task_id"], u["unit"]): u["status"]
                  for r in auto_report for u in r["actual"]["units"]}
    final_index = {(r["task_id"], u["unit"]): u["status"]
                   for r in final_report for u in r["actual"]["units"]}
    evidence_index = {(t["task_id"], t["unit"]): t for t in evidence["targets"]}
    baseline_tasks = {r["task_id"] for r in auto_report}
    expected_units = sum(1 for key in final_index if key[0] in baseline_tasks)

    # 1) unit 对齐 final v12
    if summary.get("units") != expected_units:
        failures.append(f"units {summary.get('units')} != final_v12 {expected_units}")
    if len(rows) != summary.get("units"):
        failures.append(f"rows {len(rows)} != units {summary.get('units')}")
    if summary.get("ignored_final_tasks"):
        failures.append(f"ignored final tasks: {summary['ignored_final_tasks']}")

    # 2) agreement 0..1，kappa 有限
    agreement = summary.get("agreement")
    matched = sum(1 for row in rows if row["auto"] == row["final"])
    if not isinstance(agreement, (int, float)) or not 0.0 <= agreement <= 1.0:
        failures.append(f"agreement out of range: {agreement}")
    elif abs(agreement - matched / len(rows)) > 1e-6:
        failures.append(f"agreement mismatch: {agreement} vs {matched / len(rows)}")
    kappa = summary.get("kappa")
    if not isinstance(kappa, (int, float)) or not math.isfinite(kappa):
        failures.append(f"kappa not finite: {kappa}")

    # 3) 矩阵/状态计数自洽，且与原始报告一致
    if matrix.get("labels") != list(STATUSES):
        failures.append("matrix labels mismatch")
    if sum(sum(row) for row in matrix["counts"]) != len(rows):
        failures.append("matrix sum != units")
    if sum(matrix["counts"][i][i] for i in range(len(STATUSES))) != matched:
        failures.append("matrix diagonal != matched")
    if summary.get("disagreements") != len(rows) - matched:
        failures.append("summary disagreements mismatch")
    by_status = summary.get("by_status", {})
    if by_status.get("auto_raw", {}).get("notShown") != by_status.get("notShown"):
        failures.append("notShown count mismatch")
    if by_status.get("final") != {s: Counter(final_index.values())[s] for s in STATUSES}:
        failures.append("final by_status mismatch")
    if by_status.get("auto_raw") != {s: Counter(auto_index.values())[s]
                                     for s in ("met", "wrong", "needsHuman", "notShown")}:
        failures.append("auto by_status mismatch")
    if by_status.get("auto") != {s: Counter(NORMALIZE[v] for v in auto_index.values())[s]
                                 for s in STATUSES}:
        failures.append("auto normalized by_status mismatch")

    # 4) 每个 unit 的 auto/final 与源报告一致（只读，未改分）
    for row in rows:
        key = (row["task_id"], row["unit"])
        if key not in auto_index or key not in final_index:
            failures.append(f"unit missing in source: {row['task_id']}/{row['unit']}")
            continue
        if row["auto_raw"] != auto_index[key]:
            failures.append(f"auto changed: {row['task_id']}/{row['unit']}")
        if row["final"] != final_index[key]:
            failures.append(f"final changed: {row['task_id']}/{row['unit']}")
        if row["auto"] != NORMALIZE[auto_index[key]]:
            failures.append(f"auto normalize mismatch: {row['task_id']}/{row['unit']}")

    # 5) disagreement CSV 行数/内容等于统计
    with (OUT / "dual_review_disagreements.csv").open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        disagreement_rows = list(reader)
        if reader.fieldnames != DISAGREEMENT_FIELDS:
            failures.append(f"disagreement header: {reader.fieldnames}")
    expected_disagreements = {(r["task_id"], r["unit"]): r["auto"]
                              for r in rows if r["auto"] != r["final"]}
    if len(disagreement_rows) != summary.get("disagreements"):
        failures.append(f"disagreement csv {len(disagreement_rows)} != {summary.get('disagreements')}")
    seen = set()
    for row in disagreement_rows:
        key = (row["task_id"], row["unit"])
        if key in seen:
            failures.append(f"duplicate disagreement: {key[0]}/{key[1]}")
        seen.add(key)
        if expected_disagreements.get(key) != row["auto"]:
            failures.append(f"disagreement mismatch: {key[0]}/{key[1]}")
        if row["auto"] == row["final"]:
            failures.append(f"non-disagreement row: {key[0]}/{key[1]}")
        if row["evidence_source"] and not row["evidence_snippet"]:
            failures.append(f"source without snippet: {key[0]}/{key[1]}")
    if seen != set(expected_disagreements):
        failures.append("disagreement set mismatch")

    # 6) blank CSV 行数/顺序等于复核队列，证据按 009 join（低证据留空）
    with (OUT / "dual_review_blank.csv").open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        blank_rows = list(reader)
        if reader.fieldnames != BLANK_FIELDS:
            failures.append(f"blank header: {reader.fieldnames}")
    if len(blank_rows) != len(queue):
        failures.append(f"blank csv {len(blank_rows)} != queue {len(queue)}")
    for entry, row in zip(queue, blank_rows):
        key = (entry["task_id"], entry["unit"])
        if (row["task_id"], row["unit"]) != key:
            failures.append(f"blank order mismatch: {key[0]}/{key[1]}")
            continue
        target = evidence_index.get(key)
        low = not target or target.get("low_evidence") or not target.get("evidence")
        expected_source = "" if low else target["evidence"][0].get("source", "")
        expected_text = "" if low else clean_text(target["evidence"][0].get("text", ""))
        if not expected_text and entry.get("evidence"):
            expected_source = "queue:review_queue_final_v12"
            expected_text = clean_text(entry["evidence"])
        if row["evidence_source"] != expected_source or row["evidence_text"] != expected_text:
            failures.append(f"blank evidence mismatch: {key[0]}/{key[1]}")
        if row["reviewer_a"] or row["reviewer_b"] or row["adjudication"]:
            failures.append(f"blank csv not blank: {key[0]}/{key[1]}")

    # 7) 口径标注与离线性
    if summary.get("score_changed") is not False:
        failures.append("score_changed is not false")
    if summary.get("method") != "machine_vs_human_calibration":
        failures.append("method label missing")
    if "不是双盲" not in summary.get("method_note", ""):
        failures.append("double-blind disclaimer missing")
    page_path = OUT / "dual_review.html"
    if not page_path.exists():
        failures.append("dual_review.html missing")
    else:
        page = page_path.read_text(encoding="utf-8")
        if "http://" in page or "https://" in page:
            failures.append("html has external reference")
        for marker in ("不是双盲双人双评", "混淆矩阵", "不一致 unit"):
            if marker not in page:
                failures.append(f"html missing marker: {marker}")

    result = {
        "units": summary.get("units"),
        "agreement": agreement,
        "kappa": kappa,
        "disagreements": summary.get("disagreements"),
        "disagreement_csv_rows": len(disagreement_rows),
        "queue_units": len(queue),
        "blank_csv_rows": len(blank_rows),
        "blank_with_evidence": sum(1 for row in blank_rows if row["evidence_text"]),
        "score_changed": summary.get("score_changed"),
        "failures": failures,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
