#!/usr/bin/env python3
"""013 自检：manual 覆盖、证据来源、低证据一致性、分数不变。"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "train/eval/private/rubric_as_code_20261129"
REPORT = BASE / "real_ocr_report_final_v12.json"
EVIDENCE = BASE / "evidence_retrieval_20261202/evidence_retrieval.json"
OUT = BASE / "manual_claim_20261202"
REVIEW = OUT / "manual_claim_review.json"
HTML = OUT / "manual_claim_review.html"

REQUIRED_FIELDS = (
    "task_id", "page", "rubric_id", "unit", "status", "title",
    "rubric_source", "evidence_sources", "low_evidence", "suggested_prompt",
)


def main() -> int:
    payload = json.loads(REVIEW.read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    items = payload["items"]
    summary = payload["summary"]
    failures: list[str] = []

    # 1. manual 实例清单必须与报告逐条一致（顺序也一致，防漏/防重）
    expected_keys: list[tuple[str, str]] = []
    report_units: dict[tuple[str, str], dict] = {}
    for row in report:
        for unit in row.get("actual", {}).get("units", []):
            if unit.get("kind") != "manual":
                continue
            key = (row["task_id"], unit["unit"])
            expected_keys.append(key)
            report_units[key] = {"row": row, "unit": unit}
    got_keys = [(item.get("task_id", ""), item.get("unit", "")) for item in items]
    if got_keys != expected_keys:
        failures.append(f"manual 清单不一致：got={len(got_keys)} expected={len(expected_keys)}")
    if len(set(got_keys)) != len(got_keys):
        failures.append("manual 清单有重复 task_id/unit")

    # 2. 逐条字段、页码/状态/标题、证据来源
    ev_by = {(t["task_id"], t["unit"]): t for t in evidence["targets"]}
    low_count = 0
    for item in items:
        key = (item.get("task_id"), item.get("unit"))
        for field in REQUIRED_FIELDS:
            if field not in item:
                failures.append(f"{key} 缺字段 {field}")
        for field in ("task_id", "page", "rubric_id", "unit", "status", "title",
                      "rubric_source", "suggested_prompt"):
            if not str(item.get(field, "")).strip():
                failures.append(f"{key} 字段为空 {field}")
        if key not in report_units:
            failures.append(f"{key} 不在报告中")
            continue
        row = report_units[key]["row"]
        unit = report_units[key]["unit"]
        if item.get("page") != row.get("page"):
            failures.append(f"{key} page 不一致")
        if item.get("rubric_id") != row.get("rubric_id"):
            failures.append(f"{key} rubric_id 不一致")
        if item.get("status") != unit.get("status"):
            failures.append(f"{key} status 不一致")
        if item.get("title") != unit.get("title"):
            failures.append(f"{key} title 不一致")
        if item.get("page") not in str(item.get("suggested_prompt", "")):
            failures.append(f"{key} 复核提示缺少页码")

        target = ev_by.get(key)
        if target is None:
            failures.append(f"{key} 009 无 target")
            continue
        if item.get("rubric_source") != target.get("rubric_source"):
            failures.append(f"{key} rubric_source 不是 009 来源")
        if target.get("page") != item.get("page"):
            failures.append(f"{key} 009 target 页码不一致")
        if target.get("unit_status") != item.get("status"):
            failures.append(f"{key} 009 target 状态不一致")
        if target.get("rubric_title") != item.get("title"):
            failures.append(f"{key} 009 target 标题不一致")

        # low_evidence 同时对齐 009 与 evidence 空
        if bool(item.get("low_evidence")) != bool(target.get("low_evidence")):
            failures.append(f"{key} low_evidence 与 009 不一致")
        if bool(item.get("low_evidence")) != (not item.get("evidence_sources")):
            failures.append(f"{key} low_evidence 与 evidence 空不一致")
        if bool(target.get("low_evidence")) != (not target.get("evidence")):
            failures.append(f"{key} 009 自身低证据标记不一致")
        if item.get("low_evidence"):
            low_count += 1

        # evidence_sources 必须与 009 的 snippet/source/score 完全一致
        expected_ev = [
            (e.get("snippet", ""), e.get("source", ""), e.get("score"))
            for e in target.get("evidence", [])
        ]
        got_ev = [
            (e.get("snippet", ""), e.get("source", ""), e.get("score"))
            for e in item.get("evidence_sources", [])
        ]
        if got_ev != expected_ev:
            failures.append(f"{key} evidence_sources 与 009 不一致")
        allowed_sources = {e.get("source", "") for e in target.get("evidence", [])}
        for ev in item.get("evidence_sources", []):
            if ev.get("source") not in allowed_sources:
                failures.append(f"{key} 证据来源不在 009：{ev.get('source')}")
            if not str(ev.get("snippet", "")).strip() or not str(ev.get("source", "")).strip():
                failures.append(f"{key} 证据缺 snippet/source")

        # 只读：复核项不得携带任何分数/证书字段
        for forbidden in ("awardedPoints", "final", "certificate", "cert", "maxPoints"):
            if forbidden in item:
                failures.append(f"{key} 复核项出现分数/证书字段 {forbidden}")

    # 3. summary 自洽 + 分数/证书基线
    if summary.get("units") != len(expected_keys) or summary.get("units") != len(items):
        failures.append(f"summary.units={summary.get('units')} expected={len(expected_keys)}")
    if summary.get("pages") != len({item.get("page") for item in items}):
        failures.append("summary.pages 不一致")
    if summary.get("low_evidence") != low_count:
        failures.append(f"summary.low_evidence={summary.get('low_evidence')} counted={low_count}")
    if summary.get("score_changed") is not False:
        failures.append("summary.score_changed 不是 false")
    if evidence.get("score_changed") is not False or evidence.get("certificate_unchanged") is not True:
        failures.append("009 基线不是未改动")

    # 4. HTML 离线单文件 + 行数/页数与 JSON 一致
    html_bytes = HTML.stat().st_size if HTML.exists() else 0
    if html_bytes <= 0:
        failures.append("HTML 缺失或为空")
    else:
        page = HTML.read_text(encoding="utf-8")
        if re.search(r'(?:src|href)\s*=\s*["\']https?://', page) or "url(http" in page:
            failures.append("HTML 含外部依赖")
        if page.count('data-low="') != len(items):
            failures.append("HTML 复核行数与 JSON 不一致")
        if page.count('class="page"') != summary.get("pages"):
            failures.append("HTML 页数与 summary 不一致")

    result = {
        "manual_units": len(expected_keys),
        "items": len(items),
        "pages": summary.get("pages"),
        "low_evidence": low_count,
        "evidence_units": sum(1 for item in items if item.get("evidence_sources")),
        "html_bytes": html_bytes,
        "score_changed": summary.get("score_changed"),
        "failures": failures,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
