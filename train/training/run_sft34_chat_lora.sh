#!/usr/bin/env bash
# SFT34 闲聊 LoRA：0.6B/1.7B 在现网底模上补日常对话，保留工具/日期/数学回放。
set -u
cd "$(dirname "$0")/../.."
export MLFLOW_TRACKING_URI=http://127.0.0.1:5000
export MLFLOW_EXPERIMENT_NAME=llm-mobile
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
VENV=/home/ubuntu/Miniconda3/envs/train/bin
NPROC=${NPROC:-2}
export CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-0,1}
SIZE=${SIZE:-1.7b}
NAME=${NAME:-sft34-chat}
EPOCHS=${EPOCHS:-3}
MAX_LEN=${MAX_LEN:-2048}
LR=${LR:-1e-4}
LORA_R=${LORA_R:-16}
LORA_ALPHA=${LORA_ALPHA:-32}

if [ "$SIZE" = "1.7b" ]; then
  BASE=${BASE:-checkpoints/qwen3-1.7b-sft17-20261101/final}
  TOKENIZER=${TOKENIZER:-models/Qwen3-1.7B}
  DATA=${DATA:-data/train_sft34_chat_1.7b}
  BS=${BS:-4}
elif [ "$SIZE" = "0.6b" ]; then
  BASE=${BASE:-checkpoints/qwen3-0.6b-sft3b-20261026/final}
  TOKENIZER=${TOKENIZER:-models/Qwen3-0.6B}
  DATA=${DATA:-data/train_sft34_chat_0.6b}
  BS=${BS:-8}
else
  echo "SIZE 必须是 0.6b 或 1.7b"; exit 1
fi

OUT=checkpoints/qwen3-${SIZE}-${NAME}-$(date +%Y%m%d)
LOG="logs/${NAME}_${SIZE}.log"
: > "$LOG"

SMOKE_OUT="${OUT}-smoke"
"$VENV/torchrun" --nproc_per_node="$NPROC" scripts/train_sft.py \
  --model "$BASE" --tokenizer "$TOKENIZER" \
  --data "$DATA/train.jsonl" --val "$DATA/val.jsonl" \
  --out "$SMOKE_OUT" \
  --deepspeed scripts/ds_zero2.json --epochs 1 --max-len "$MAX_LEN" \
  --per-device-bs "$BS" --grad-accum 4 --max-steps 2 --eval-steps 1 --logging-steps 1 \
  --lr "$LR" --lora-r "$LORA_R" --lora-alpha "$LORA_ALPHA" --lora-dropout 0.05 \
  --no-think --chunked-ce --save-only-model --overwrite >> "$LOG" 2>&1
RC=$?
if [ $RC -ne 0 ] || ! grep -q "LORA_APPLIED" "$LOG" || ! grep -q "'loss'" "$LOG" || ! grep -q "'eval_loss'" "$LOG"; then
  echo "SMOKE_FAILED rc=$RC 冒烟未通过（LoRA/loss/eval_loss 必须都出数），停止" >> "$LOG"; exit 1
fi
echo "SMOKE_OK 冒烟通过" >> "$LOG"
rm -rf "$SMOKE_OUT"
: > "$LOG"
[ "${SMOKE_ONLY:-0}" = "1" ] && exit 0

FREE_G=$(df -Pk . | awk 'NR==2 {print int($4/1024/1024)}')
if [ "$FREE_G" -lt 10 ]; then
  echo "DISK_LOW ${FREE_G}G，停止" >> "$LOG"; exit 1
fi

OW="--overwrite"
for attempt in 1 2; do
  echo "===== SFT34-CHAT ${SIZE} 尝试 $attempt $(date '+%F %T') overwrite=[$OW] =====" >> "$LOG"
  "$VENV/torchrun" --nproc_per_node="$NPROC" scripts/train_sft.py \
    --model "$BASE" --tokenizer "$TOKENIZER" \
    --data "$DATA/train.jsonl" --val "$DATA/val.jsonl" \
    --out "$OUT" \
    --deepspeed scripts/ds_zero2.json --epochs "$EPOCHS" --max-len "$MAX_LEN" \
    --per-device-bs "$BS" --grad-accum 4 --save-steps 50 --logging-steps 5 \
    --eval-steps 25 --lr "$LR" --lora-r "$LORA_R" --lora-alpha "$LORA_ALPHA" --lora-dropout 0.05 \
    --no-think --chunked-ce --save-only-model $OW >> "$LOG" 2>&1
  if grep -q "TRAINING_FINISHED" "$LOG" && grep -q "LORA_MERGED" "$LOG"; then
    echo "$OUT" > "logs/${NAME}_${SIZE}.outdir"
    echo "SFT34_CHAT_ALL_DONE $(date '+%F %T')" >> "$LOG"
    exit 0
  fi
  OW=""
done
echo "SFT34 闲聊线两次尝试均失败，现场保留 $(date '+%F %T')" >> "$LOG"
exit 1
