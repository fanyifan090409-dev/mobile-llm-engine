#!/usr/bin/env bash
# SFT34 v2：更强工具/翻译回放，修复 v1 的工具退化。
set -u
cd "$(dirname "$0")/../.."
export CUDA_VISIBLE_DEVICES=0,1
export NAME=sft34-chat-v2
SIZE=1.7b DATA=data/train_sft34_chat_1.7b_v2 bash train/training/run_sft34_chat_lora.sh || exit 1
SIZE=0.6b DATA=data/train_sft34_chat_0.6b_v2 bash train/training/run_sft34_chat_lora.sh || exit 1
RUN_NAME=sft34-chat-v2 SIZE=1.7b bash train/training/post_sft34_chat.sh || exit 1
RUN_NAME=sft34-chat-v2 SIZE=0.6b bash train/training/post_sft34_chat.sh || exit 1
echo "SFT34_V2_BOTH_DONE $(date '+%F %T')"
