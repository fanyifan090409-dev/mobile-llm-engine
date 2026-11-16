#!/usr/bin/env bash
# iPhone 持续解码热探针：钉 0.6B → 触发 thermal.run → 连跑 10 分钟 → 拉 thermal.csv + 日志
# 用法: bash scripts/ios-thermal.sh [模型文件] [UDID]
# 证据: /tmp/iosthermal/thermal.csv、engine-shell-thermal.log
set -uo pipefail

DEV=${DEVICECTL:-/Applications/Xcode.app/Contents/Developer/usr/bin/devicectl}
UDID=${2:-${IOS_UDID:-00008160-0005056A22A0000A}}
BUNDLE=${IOS_BUNDLE:-com.enginekit.ios-shell}
MODEL_FILE=${1:-qwen3-0.6b-sft3b-Q5_K_M.gguf}
OUT=${IOS_THERMAL_OUT:-/tmp/iosthermal}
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
  printf '\n' > "$OUT/thermal.run"
  copy_to "$OUT/thermal.run" Documents/thermal.run >/dev/null 2>&1 || true
  printf '\n' > "$OUT/quant.txt"
  copy_to "$OUT/quant.txt" Documents/quant.txt >/dev/null 2>&1 || true
}
trap cleanup EXIT

# 清掉其他自动触发，避免 bench/harness 优先
for f in bench.run harness.run thermal.run; do
  printf '\n' > "$OUT/$f"
  copy_to "$OUT/$f" "Documents/$f" >/dev/null 2>&1 || true
done

PID=$("$DEV" device info processes --device "$UDID" 2>/dev/null \
  | awk '/EngineShell.app/ && $1 ~ /^[0-9]+$/ {print $1; exit}')
if [ -n "${PID:-}" ]; then
  "$DEV" device process signal --device "$UDID" --pid "$PID" --signal SIGKILL >/dev/null 2>&1 || true
  echo "已终止旧实例 PID=$PID"
  sleep 2
fi

printf '%s' "$MODEL_FILE" > "$OUT/quant.txt"
copy_to "$OUT/quant.txt" Documents/quant.txt >/dev/null
pull Documents/quant.txt "$OUT/quant.check.$STAMP"
grep -q "$MODEL_FILE" "$OUT/quant.check.$STAMP" || { echo "❌ 档位钉选失败"; exit 1; }

printf 'CLEARED-BY-IOS-THERMAL\n' > "$OUT/clear.log"
copy_to "$OUT/clear.log" Documents/engine-shell.log >/dev/null
pull Documents/engine-shell.log "$OUT/clear.check.$STAMP"
head -1 "$OUT/clear.check.$STAMP" | grep -q "CLEARED-BY-IOS-THERMAL" || { echo "❌ 日志清空失败"; exit 1; }

printf 'go' > "$OUT/thermal.run"
copy_to "$OUT/thermal.run" Documents/thermal.run >/dev/null
pull Documents/thermal.run "$OUT/thermal.check.$STAMP"
grep -q "go" "$OUT/thermal.check.$STAMP" || { echo "❌ 热探针触发失败"; exit 1; }

echo "启动 $MODEL_FILE 持续解码热探针（10 分钟，请保持 App 在前台、不要按电源键）..."
"$DEV" device process launch --device "$UDID" "$BUNDLE" 2>&1 | tail -1

for i in $(seq 1 30); do
  sleep 30
  pull Documents/engine-shell.log "$OUT/latest-$STAMP.log" >/dev/null 2>&1 || true
  pull Documents/thermal.csv "$OUT/thermal.csv" >/dev/null 2>&1 || true
  if grep -q "THERMAL-DONE" "$OUT/latest-$STAMP.log" 2>/dev/null; then
    grep -q "$MODEL_FILE" "$OUT/latest-$STAMP.log" || {
      echo "❌ 实际加载模型与钉选不符："
      grep "模型路径" "$OUT/latest-$STAMP.log" | tail -1
      exit 1
    }
    cp "$OUT/latest-$STAMP.log" "$OUT/engine-shell-thermal.log"
    echo "===== 热探针完成（第 $i 次轮询）====="
    grep -E "THERMAL-START|THERMAL 轮次|THERMAL-DONE|模型路径|设备：" "$OUT/engine-shell-thermal.log"
    echo "CSV: $OUT/thermal.csv"
    exit 0
  fi
done
echo "❌ 超时：30 次轮询（15 分钟）未完成"
grep -E "THERMAL|失败|错误" "$OUT/latest-$STAMP.log" 2>/dev/null | tail -10
exit 1
