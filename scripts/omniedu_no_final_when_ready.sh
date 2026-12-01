#!/bin/bash
# 训练机恢复后自动跑 84 个无 final 任务的 OmniEdu 双读数。
# 只在训练机 TCP 可用时动作；结束后恢复 isef 8002/8003。
set -u
ROOT="/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2"
LOCAL="$ROOT/train/eval/private/ocr_student_answers/omniedu_no_final_20261123"
TAR="/tmp/omniedu_no_final_20261123.tgz"
REMOTE="/tmp/omniedu_no_final_20261123"
LOG="/tmp/omniedu_no_final_watch.log"
SSH="ssh -o ConnectTimeout=15 -o ServerAliveInterval=15 trainer"

log() { echo "[$(date '+%F %T')] $*" | tee -a "$LOG"; }

# 打包本地产物（含客户端脚本，避免训练机 /tmp 被清空）
tar -czf "$TAR" -C "$LOCAL" tasks_full.jsonl tasks_crop.jsonl images_full images_crop
log "packed $(du -h "$TAR" | cut -f1)"

# 等训练机 TCP 可用，最多等 6 小时
READY=0
for i in $(seq 1 360); do
  if $SSH 'echo ok' >/dev/null 2>&1; then READY=1; break; fi
  log "trainer not ready ($i/360)"
  sleep 60
done
if [ "$READY" != 1 ]; then log "give up: trainer still offline"; exit 2; fi
log "trainer reachable"

# 上传并解包
scp -q "$TAR" scripts/omniedu_image_diag.py trainer:/tmp/ || { log "upload failed"; exit 3; }
$SSH "mkdir -p $REMOTE && tar -xzf $TAR -C $REMOTE && ls $REMOTE | tr '\n' ' '" >>"$LOG" 2>&1 || { log "extract failed"; exit 4; }
log "uploaded/extracted"

# 临时停 isef；记录原状态，失败也恢复
$SSH "pkill -f 'vllm serve /home/ubuntu/isef' 2>/dev/null || true; pkill -f 'serve_qwen3' 2>/dev/null || true; sleep 10; nvidia-smi --query-gpu=index,memory.used --format=csv,noheader" >>"$LOG" 2>&1

# 启动 OmniEdu
$SSH "tmux kill-session -t omniedu84 2>/dev/null || true; cd /home/ubuntu/llm-mobile && tmux new-session -d -s omniedu84 'cd /home/ubuntu/llm-mobile && CUDA_VISIBLE_DEVICES=0 VLLM_USE_FLASHINFER_SAMPLER=0 TORCH_CUDA_ARCH_LIST=12.0 /home/ubuntu/Miniconda3/envs/vlm/bin/vllm serve models/Omni-Edu-4B-FP8 --served-model-name omniedu-4b --host 127.0.0.1 --port 8010 --max-model-len 8192 --gpu-memory-utilization 0.85 --enforce-eager > /tmp/omniedu84.log 2>&1'" >>"$LOG" 2>&1

# 等 health
OK=0
for i in $(seq 1 36); do
  if $SSH 'curl -fsS http://127.0.0.1:8010/health >/dev/null 2>&1'; then OK=1; break; fi
  sleep 5
done
if [ "$OK" != 1 ]; then
  log "OmniEdu health failed; restoring isef"
  $SSH "tmux kill-session -t omniedu84 2>/dev/null || true"
  $SSH "cd /home/ubuntu/isef && tmux new-session -d -s isef27 'cd /home/ubuntu/isef && bash scripts/serve_qwen3_8_27b.sh > logs/vlm27-omniedu84-restore.log 2>&1'; tmux new-session -d -s isef30 'cd /home/ubuntu/isef && bash scripts/serve_qwen3_coder_30b.sh > logs/vllm-8003-omniedu84-restore.log 2>&1'"
  exit 5
fi
log "OmniEdu healthy"

# 两轮读数：整页 + 局部；结果落训练机
$SSH "cd $REMOTE && /home/ubuntu/Miniconda3/envs/vlm/bin/python /tmp/omniedu_image_diag.py --tasks tasks_full.jsonl --root . --out results_full.jsonl --workers 2 --max-tokens 320 > run_full.log 2>&1" >>"$LOG" 2>&1
FULL_RC=$?
$SSH "cd $REMOTE && /home/ubuntu/Miniconda3/envs/vlm/bin/python /tmp/omniedu_image_diag.py --tasks tasks_crop.jsonl --root . --out results_crop.jsonl --workers 2 --max-tokens 320 > run_crop.log 2>&1" >>"$LOG" 2>&1
CROP_RC=$?
log "runs full_rc=$FULL_RC crop_rc=$CROP_RC"

# 下载结果（即使某轮失败也尝试）
scp -q trainer:$REMOTE/results_full.jsonl "$LOCAL/results_full.jsonl" 2>>"$LOG" || log "download full failed"
scp -q trainer:$REMOTE/results_crop.jsonl "$LOCAL/results_crop.jsonl" 2>>"$LOG" || log "download crop failed"

# 停 OmniEdu，恢复 isef
$SSH "tmux kill-session -t omniedu84 2>/dev/null || true; cd /home/ubuntu/isef && tmux new-session -d -s isef27 'cd /home/ubuntu/isef && bash scripts/serve_qwen3_8_27b.sh > logs/vlm27-omniedu84-restore.log 2>&1'; tmux new-session -d -s isef30 'cd /home/ubuntu/isef && bash scripts/serve_qwen3_coder_30b.sh > logs/vllm-8003-omniedu84-restore.log 2>&1'" >>"$LOG" 2>&1

# 等 isef 恢复
for i in $(seq 1 36); do
  H2=$($SSH 'curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8002/health' 2>/dev/null || true)
  H3=$($SSH 'curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8003/health' 2>/dev/null || true)
  if [ "$H2" = "200" ] && [ "$H3" = "200" ]; then log "isef restored 8002=200 8003=200"; exit 0; fi
  sleep 5
done
log "isef restore health not confirmed"
exit 6