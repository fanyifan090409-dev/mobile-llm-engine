#!/usr/bin/env bash
# SFT28 抽取 LoRA：SFT27e final + LoRA r16；数据=train_sft28_extract（真实 FRQ 解答派生）
# 目标：让学生解答 → 严格 JSON（steps/text/expressions/final_answer），只复制不改写。
set -u
cd "$(dirname "$0")/.."
export MLFLOW_TRACKING_URI=http://127.0.0.1:5000
export MLFLOW_EXPERIMENT_NAME=llm-mobile
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
VENV=/home/ubuntu/Miniconda3/envs/train/bin
NAME=${NAME:-sft28}
MAX_LEN=${MAX_LEN:-2048}
EPOCHS=${EPOCHS:-2}
PER_DEVICE_BS=${PER_DEVICE_BS:-4}
GRAD_ACCUM=${GRAD_ACCUM:-4}
BASE=${BASE:-checkpoints/qwen3-1.7b-sft27e-cas-20261109/final}
DATA=${DATA:-data/train_sft28_extract}
LR=${LR:-1e-4}
LORA_R=${LORA_R:-16}
LORA_ALPHA=${LORA_ALPHA:-32}
OUT=checkpoints/qwen3-1.7b-${NAME}-extract-$(date +%Y%m%d)
LOG="logs/${NAME}_extract.log"
: > "$LOG"

SMOKE_OUT="${OUT}-smoke"
"$VENV/torchrun" --nproc_per_node=2 scripts/train_sft.py \
  --model "$BASE" --tokenizer models/Qwen3-1.7B \
  --data "$DATA/train.jsonl" --val "$DATA/val.jsonl" \
  --out "$SMOKE_OUT" \
  --deepspeed scripts/ds_zero2.json --epochs 1 --max-len "$MAX_LEN" \
  --per-device-bs "$PER_DEVICE_BS" --grad-accum "$GRAD_ACCUM" --max-steps 3 --eval-steps 1 --logging-steps 1 \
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
  echo "===== SFT28-EXTRACT-LORA 尝试 $attempt $(date '+%F %T') overwrite=[$OW] =====" >> "$LOG"
  "$VENV/torchrun" --nproc_per_node=2 scripts/train_sft.py \
    --model "$BASE" --tokenizer models/Qwen3-1.7B \
    --data "$DATA/train.jsonl" --val "$DATA/val.jsonl" \
    --out "$OUT" \
    --deepspeed scripts/ds_zero2.json --epochs "$EPOCHS" --max-len "$MAX_LEN" \
    --per-device-bs "$PER_DEVICE_BS" --grad-accum "$GRAD_ACCUM" --save-steps 20 --logging-steps 2 \
    --eval-steps 10 --lr "$LR" --lora-r "$LORA_R" --lora-alpha "$LORA_ALPHA" --lora-dropout 0.05 \
    --no-think --chunked-ce --save-only-model $OW >> "$LOG" 2>&1
  if grep -q "TRAINING_FINISHED" "$LOG" && grep -q "LORA_MERGED" "$LOG"; then
    echo "$OUT" > logs/${NAME}_extract.outdir
    echo "SFT28_EXTRACT_ALL_DONE $(date '+%F %T')" >> "$LOG"
    exit 0
  fi
  OW=""
done
echo "SFT28 抽取 LoRA 两次尝试均失败，现场保留 $(date '+%F %T')" >> "$LOG"
exit 1