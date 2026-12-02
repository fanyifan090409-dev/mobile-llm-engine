#!/usr/bin/env bash
# 009：重建 FRQ 证据检索并校验引用/低证据/证书不变。
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-python3}
$PY scripts/build_evidence_retrieval_20261202.py
$PY scripts/selftest_evidence_009.py
echo "evidence gate OK"
