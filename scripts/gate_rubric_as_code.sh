#!/usr/bin/env bash
# rubric-as-code 一键门禁：编译 -> selftest -> 回归 -> 真实 OCR -> golden -> Swift。
set -euo pipefail
cd "$(dirname "$0")/.."

PY=${PY:-.venv/bin/python}
echo "== compile (10 v1 rubrics) =="
$PY scripts/compile_rubrics.py

echo "== verifier selftest + missing-evidence queue =="
$PY scripts/rubric_selftest.py

echo "== 10x4 pilot =="
$PY scripts/grade_rubric.py

echo "== paraphrase pilot =="
$PY scripts/rubric_paraphrase_pilot.py

echo "== compile official points (48 tasks) =="
$PY scripts/build_rubrics_from_points.py
$PY scripts/patch_rubrics_20261201.py

echo "== real OCR x rubric =="
$PY scripts/grade_real_ocr_rubric.py > /tmp/rubric_gate_m3.log
tail -20 /tmp/rubric_gate_m3.log

echo "== part-level report =="
$PY scripts/part_report.py > /tmp/rubric_gate_part.log
head -20 /tmp/rubric_gate_part.log

echo "== export golden =="
$PY scripts/export_claim_golden.py > /tmp/rubric_gate_golden.log
tail -4 /tmp/rubric_gate_golden.log

echo "== review queue html =="
$PY scripts/build_review_queue_html.py

echo "== swift tests =="
swift test --package-path engine --filter "ClaimVerifier|FRQReviewQueue"

echo "rubric-as-code gate OK"
