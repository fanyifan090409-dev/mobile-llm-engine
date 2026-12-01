#!/usr/bin/env bash
# iPhone FRQ 批改采集：生成/推送任务 → 钉模型 → 触发 grade.run → 拉 grade.csv/jsonl/log
# 用法: bash scripts/ios-grade-collect.sh [模型文件] [UDID] [任务JSON]
# 环境变量: EXP_ID POLICY MAX_TOKENS DELAY_MS LIMIT MODE OUT
# 注意: 起始温度/是否充电由人工控制；脚本只记录 thermal/battery，不假装控温。
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
DEV=${DEVICECTL:-/Applications/Xcode.app/Contents/Developer/usr/bin/devicectl}
UDID=${2:-${IOS_UDID:-00008160-0005056A22A0000A}}
BUNDLE=${IOS_BUNDLE:-com.enginekit.ios-shell}
MODEL_FILE=${1:-qwen3-1.7b-sft19-Q5_K_M.gguf}
TASKS_JSON=${3:-${TASKS_JSON:-}}
OUT=${IOS_GRADE_OUT:-/tmp/iosthermal}
EXP_ID=${EXP_ID:-e1-fixed-1.7b-cool}
POLICY=${POLICY:-fixed}
MAX_TOKENS=${MAX_TOKENS:-512}
DELAY_MS=${DELAY_MS:-0}
WAIT_UNPLUGGED=${WAIT_UNPLUGGED:-0}
WAIT_NOMINAL=${WAIT_NOMINAL:-0}
SCHEDULER=${SCHEDULER:-0}
LIMIT=${LIMIT:-20}
MODE=${MODE:-solve}
STAMP=$(date +%s)
mkdir -p "$OUT"

copy_to() {
  "$DEV" device copy to --device "$UDID" --domain-type appDataContainer \
    --domain-identifier "$BUNDLE" --source "$1" --destination "$2"
}
pull() {
  rm -f "$2"
  "$DEV" device copy from --device "$UDID" --domain-type appDataContainer \
    --domain-identifier "$BUNDLE" --source "$1" --destination "$2"
}
cleanup() {
  # 清掉自动触发，避免下次启动重复跑；任务/配置留在容器里供排查
  printf '\n' > "$OUT/grade.run"
  copy_to "$OUT/grade.run" Documents/grade.run >/dev/null 2>&1 || true
  printf '\n' > "$OUT/quant.txt"
  copy_to "$OUT/quant.txt" Documents/quant.txt >/dev/null 2>&1 || true
}
trap cleanup EXIT

# 清掉其他自动触发，避免 harness/bench/thermal 抢先
for f in bench.run harness.run thermal.run grade.run; do
  printf '\n' > "$OUT/$f"
  copy_to "$OUT/$f" "Documents/$f" >/dev/null 2>&1 || true
done

# 任务集：默认从私有 FRQ 数据生成；也可传第三个参数指定 JSON
if [ -z "${TASKS_JSON:-}" ]; then
  python3 "$ROOT/scripts/frq_grade_tasks.py" \
    --out "$OUT/grade.tasks.json" --limit "$LIMIT" --mode "$MODE" --max-tokens "$MAX_TOKENS"
  TASKS_JSON="$OUT/grade.tasks.json"
fi
[ -f "$TASKS_JSON" ] || { echo "❌ 任务文件不存在：$TASKS_JSON"; exit 1; }

python3 - "$OUT/grade.config.json" "$EXP_ID" "$POLICY" "$MAX_TOKENS" "$DELAY_MS" "$WAIT_UNPLUGGED" "$WAIT_NOMINAL" "$SCHEDULER" <<'PY'
import json
import sys

out, exp_id, policy, max_tokens, delay_ms, wait_unplugged, wait_nominal, scheduler = sys.argv[1:9]
json.dump({
    "expId": exp_id,
    "policy": policy,
    "maxTokens": int(max_tokens),
    "temperature": 0.0,
    "delayMs": int(delay_ms),
    "spec": False,
    "waitUnplugged": wait_unplugged.lower() in ("1", "true", "yes", "on"),
    "waitNominal": wait_nominal.lower() in ("1", "true", "yes", "on"),
    "scheduler": scheduler.lower() in ("1", "true", "yes", "on"),
}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
PY

copy_to "$TASKS_JSON" Documents/grade.tasks.json >/dev/null
copy_to "$OUT/grade.config.json" Documents/grade.config.json >/dev/null

# 钉模型，保证本次采集口径
printf '%s' "$MODEL_FILE" > "$OUT/quant.txt"
copy_to "$OUT/quant.txt" Documents/quant.txt >/dev/null
pull Documents/quant.txt "$OUT/quant.check.$STAMP" >/dev/null 2>&1 || true
grep -q "$MODEL_FILE" "$OUT/quant.check.$STAMP" 2>/dev/null || { echo "❌ 档位钉选失败"; exit 1; }

# 清日志
printf 'CLEARED-BY-IOS-GRADE\n' > "$OUT/clear.log"
copy_to "$OUT/clear.log" Documents/engine-shell.log >/dev/null
pull Documents/engine-shell.log "$OUT/clear.check.$STAMP" >/dev/null 2>&1 || true
head -1 "$OUT/clear.check.$STAMP" 2>/dev/null | grep -q "CLEARED-BY-IOS-GRADE" || { echo "❌ 日志清空失败"; exit 1; }

# 触发
rm -f "$OUT/grade.done" "$OUT/grade.csv" "$OUT/grade-results.jsonl"
printf 'go' > "$OUT/grade.run"
copy_to "$OUT/grade.run" Documents/grade.run >/dev/null
pull Documents/grade.run "$OUT/grade.check.$STAMP" >/dev/null 2>&1 || true
grep -q "go" "$OUT/grade.check.$STAMP" 2>/dev/null || { echo "❌ grade.run 触发失败"; exit 1; }

# 杀掉旧实例，确保冷启动读新任务/新配置
PID=$("$DEV" device info processes --device "$UDID" 2>/dev/null \
  | awk '/EngineShell.app/ && $1 ~ /^[0-9]+$/ {print $1; exit}')
if [ -n "${PID:-}" ]; then
  "$DEV" device process signal --device "$UDID" --pid "$PID" --signal SIGKILL >/dev/null 2>&1 || true
  echo "已终止旧实例 PID=$PID"
  sleep 2
fi

echo "开始 FRQ 采集：模型=$MODEL_FILE exp=$EXP_ID policy=$POLICY limit=$LIMIT mode=$MODE"
echo "请保持 App 在前台、不要按电源键；起始温度/充电状态由你控制，脚本只记录。"
"$DEV" device process launch --device "$UDID" "$BUNDLE" 2>&1 | tail -1

for i in $(seq 1 90); do
  sleep 20
  pull Documents/engine-shell.log "$OUT/latest-$STAMP.log" >/dev/null 2>&1 || true
  pull Documents/grade.csv "$OUT/grade.csv" >/dev/null 2>&1 || true
  pull Documents/grade-results.jsonl "$OUT/grade-results.jsonl" >/dev/null 2>&1 || true
  pull Documents/grade.done "$OUT/grade.done" >/dev/null 2>&1 || true
  if [ -f "$OUT/grade.done" ]; then
    DONE_TEXT=$(cat "$OUT/grade.done" 2>/dev/null || true)
    cp "$OUT/latest-$STAMP.log" "$OUT/engine-shell-grade.log" 2>/dev/null || true
    echo "===== GRADE 完成（第 $i 次轮询，done=$DONE_TEXT）====="
    grep -E "GRADE-START|GRADE-DONE|GRADE-ABORT|模型路径|设备：" "$OUT/engine-shell-grade.log" 2>/dev/null || true
    if ! grep -q "$MODEL_FILE" "$OUT/engine-shell-grade.log" 2>/dev/null; then
      echo "❌ 实际加载模型与钉选不符："
      grep "模型路径" "$OUT/engine-shell-grade.log" 2>/dev/null | tail -1 || true
      exit 1
    fi
    echo "CSV: $OUT/grade.csv"
    echo "JSONL: $OUT/grade-results.jsonl"
    python3 "$ROOT/scripts/grade_report.py" "$OUT/grade.csv" || true
    [ "$DONE_TEXT" = "done" ] || echo "⚠️ 本次为部分完成/中止：$DONE_TEXT"
    exit 0
  fi
done

echo "❌ 超时：90 次轮询（30 分钟）未完成"
grep -E "GRADE|失败|错误" "$OUT/latest-$STAMP.log" 2>/dev/null | tail -10 || true
exit 1
