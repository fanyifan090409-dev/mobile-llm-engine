#!/usr/bin/env bash
# 两层 OCR 一条命令：Vision 文本层 + Texo 公式层，输出按 PART 合并的 merged_ocr.jsonl。
#
# 用法：scripts/ocr_two_layer.sh <pdf 目录> [输出目录]
# 依赖：macOS Vision/PDFKit；Texo 权重与 Python 环境（默认读 ~/.cache/ocr-compare）。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PDF_DIR="${1:?用法: ocr_two_layer.sh <pdf 目录> [输出目录]}"
OUT="${2:-$PDF_DIR/ocr}"
PY="${PYTHON:-$HOME/.cache/ocr-compare/venv/bin/python}"
BIN="${OCR_BIN:-/tmp/ocr_student_answers}"
CROP_BIN="${CROP_OCR_BIN:-/tmp/ocr_one}"

if [[ -e "$OUT" ]]; then
    echo "输出目录已存在：$OUT" >&2
    echo "先把旧目录移走或换一个输出目录，避免旧页面混进本次结果。" >&2
    exit 2
fi

swiftc -O "$ROOT/scripts/ocr_student_answers.swift" -o "$BIN"
swiftc -O "$ROOT/scripts/ocr.swift" -o "$CROP_BIN"
"$BIN" "$PDF_DIR" "$OUT"
"$PY" "$ROOT/scripts/texo_ocr_batch.py" --pages "$OUT/pages" --out "$OUT/texo"
"$PY" "$ROOT/scripts/merge_ocr_layers.py" \
    --vision "$OUT/ocr_pages.jsonl" \
    --texo "$OUT/texo/texo_pages.jsonl" \
    --out "$OUT/merged_ocr.jsonl" \
    --with-text \
    --parts-out "$OUT/parts_merged.jsonl"
"$PY" "$ROOT/scripts/final_answer_consensus.py" --ocr-dir "$OUT" --ocr-bin "$CROP_BIN"

echo "完成：$OUT/merged_ocr.jsonl（逐页文本 $OUT/merged_text/，逐 part $OUT/parts_merged.jsonl）"