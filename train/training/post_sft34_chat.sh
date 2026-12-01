#!/usr/bin/env bash
# SFT34 闲聊收尾：HF final -> F16 -> Q5_K_M / Q4_K_M
set -u
cd /home/ubuntu/llm-mobile
CONV=/home/ubuntu/Miniconda3/envs/train/bin/python
CVT=tools/llama_convert/convert_hf_to_gguf.py
QUANT=tools/llama_cpp_src/build/bin/llama-quantize
SIZE=${SIZE:-1.7b}
RUN_NAME=${RUN_NAME:-sft34-chat}
OUT=tools/llama_convert/${RUN_NAME}_gguf
LOG=logs/${RUN_NAME}_convert_${SIZE}.log
mkdir -p "$OUT"
: > "$LOG"
run() { echo "=== $* ===" >> "$LOG"; "$@" >> "$LOG" 2>&1 || { echo "FAILED: $*" >> "$LOG"; exit 1; }; }

NAME=${NAME:-${RUN_NAME}}
# 0.6B/1.7B 必须使用各自的中间文件名；共享 F16 会静默复用上一档权重
case "$NAME" in
  qwen3-${SIZE}-*) ;;
  *) NAME=qwen3-${SIZE}-${NAME} ;;
esac
dir=$(cat "logs/${RUN_NAME}_${SIZE}.outdir")/final
[ -d "$dir" ] || { echo "MISSING $dir" >> "$LOG"; exit 1; }
F16=$OUT/${NAME}-F16.gguf
[ -s "$F16" ] || run $CONV $CVT "$dir" --outfile "$F16" --outtype f16
for q in Q5_K_M Q4_K_M; do
  [ -s "$OUT/${NAME}-${q}.gguf" ] || run $QUANT "$F16" "$OUT/${NAME}-${q}.gguf" $q
done
rm -f "$F16"
echo "MODEL_DONE $NAME" >> "$LOG"
echo POST_DONE >> "$LOG"
