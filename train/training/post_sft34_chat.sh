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

NAME=${NAME:-qwen3-${SIZE}-${RUN_NAME}}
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
