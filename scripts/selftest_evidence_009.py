#!/usr/bin/env python3
"""009 证据检索自检：引用可回查、低证据拒答、证书/分数不变。"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129/evidence_retrieval_20261202"
REPORT = ROOT / "train/eval/private/rubric_as_code_20261129/real_ocr_report_final_v12.json"
META = ROOT / "train/eval/private/ocr_student_answers/full_task_meta.json"


def main() -> int:
    data = json.loads((OUT / "evidence_retrieval.json").read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    meta = json.loads(META.read_text(encoding="utf-8"))
    targets = data["targets"]
    failures: list[str] = []

    if len(targets) != 192:
        failures.append(f"targets={len(targets)}")
    if data.get("certificate_unchanged") is not True or data.get("score_changed") is not False:
        failures.append("certificate/score changed flag")
    if data["certificate_baseline"] != dict(Counter(row["actual"]["certificate"] for row in report)):
        failures.append("certificate baseline mismatch")

    evidence_targets = [t for t in targets if t["evidence"]]
    if len(evidence_targets) < 10:
        failures.append(f"evidence_targets={len(evidence_targets)}")
    for target in targets:
        if target["low_evidence"] and target["evidence"]:
            failures.append(f"low evidence not empty: {target['task_id']}/{target['unit']}")
        for item in target["evidence"]:
            if not item.get("text") or not item.get("source"):
                failures.append(f"empty evidence: {target['task_id']}/{target['unit']}")
            raw = meta.get(target["task_id"], {}).get("text", "")
            text = item.get("text", "")
            offset = int(item.get("offset", 0))
            if raw and text and text not in raw[offset:offset + len(text) + 20]:
                failures.append(f"offset mismatch: {item['source']}")

    sample = list(csv.DictReader((OUT / "human_check_10.csv").open(encoding="utf-8")))
    if len(sample) != 10 or any(row["offset_ok"] != "yes" for row in sample):
        failures.append("human_check_10 not 10/10 verified")

    print(json.dumps({"targets": len(targets), "evidence_targets": len(evidence_targets),
                      "low_evidence": data["low_evidence_count"], "sample": len(sample),
                      "failures": failures}, ensure_ascii=False, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
