#!/usr/bin/env bash
# SFT34 双模型串行：1.7B -> 0.6B -> GGUF。训练前需确认两张卡已空闲。
set -u
cd "$(dirname "$0")/../.."
export CUDA_VISIBLE_DEVICES=0,1
SIZE=1.7b bash train/training/run_sft34_chat_lora.sh || exit 1
SIZE=0.6b bash train/training/run_sft34_chat_lora.sh || exit 1
SIZE=1.7b bash train/training/post_sft34_chat.sh || exit 1
SIZE=0.6b bash train/training/post_sft34_chat.sh || exit 1
echo "SFT34_BOTH_DONE $(date '+%F %T')"
