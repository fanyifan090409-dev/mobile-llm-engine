#!/usr/bin/env bash
# iOS 真机 harness A/B：bash scripts/ios-harness.sh on|off
# 触发 Documents/harness.run=go，slots.on=on/off；结果落 harness-results.jsonl
set -uo pipefail

DEV=${DEVICECTL:-/Applications/Xcode.app/Contents/Developer/usr/bin/devicectl}
UDID=${IOS_UDID:-00008160-0005056A22A0000A}
BUNDLE=${IOS_BUNDLE:-com.enginekit.ios-shell}
MODE=${1:-on}
MODEL=${2:-}
OUT=${IOS_HARNESS_OUT:-/tmp/iosharness}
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

# 清掉其他自动触发，避免抢占
for f in bench.run thermal.run harness.run; do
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

printf '%s' "$MODE" > "$OUT/slots.on"
copy_to "$OUT/slots.on" Documents/slots.on >/dev/null
# 第二参数可钉模型文件（harness 自动模式忽略用户手选，但认 quant.txt）
if [ -n "$MODEL" ]; then
  printf '%s' "$MODEL" > "$OUT/quant.txt"
else
  printf '\n' > "$OUT/quant.txt"
fi
copy_to "$OUT/quant.txt" Documents/quant.txt >/dev/null
printf 'go' > "$OUT/harness.run"
copy_to "$OUT/harness.run" Documents/harness.run >/dev/null
printf 'CLEARED-BY-IOS-HARNESS\n' > "$OUT/clear.log"
copy_to "$OUT/clear.log" Documents/engine-shell.log >/dev/null

echo "启动 harness（slots=$MODE）..."
"$DEV" device process launch --device "$UDID" "$BUNDLE" 2>&1 | tail -1

for i in $(seq 1 40); do
  sleep 20
  pull Documents/engine-shell.log "$OUT/latest-$STAMP.log" >/dev/null 2>&1 || true
  if grep -q "HARNESS-DONE" "$OUT/latest-$STAMP.log" 2>/dev/null; then
    cp "$OUT/latest-$STAMP.log" "$OUT/engine-shell-harness-$MODE.log"
    pull Documents/harness-results.jsonl "$OUT/results-$MODE.jsonl" >/dev/null 2>&1 || true
    echo "===== harness 完成（slots=$MODE，第 $i 次轮询）====="
    grep -E "HARNESS-START|HARNESS-DONE|确定性槽位|模型路径|失败|FAIL" "$OUT/engine-shell-harness-$MODE.log" | tail -30
    echo "结果：$OUT/results-$MODE.jsonl"
    printf '\n' > "$OUT/harness.run"
    copy_to "$OUT/harness.run" Documents/harness.run >/dev/null 2>&1 || true
    exit 0
  fi
done
echo "❌ 超时：40 次轮询（约 13 分钟）未完成"
grep -E "HARNESS|失败|错误" "$OUT/latest-$STAMP.log" 2>/dev/null | tail -10
exit 1
