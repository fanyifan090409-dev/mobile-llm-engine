#!/usr/bin/env python3
"""汇总 iOS grade.csv：延迟分位、tok/s、热状态、电量、每题目明细。"""
import argparse
import csv
import statistics
from collections import Counter
from pathlib import Path

THERMAL = {0: "nominal", 1: "fair", 2: "serious", 3: "critical"}
BATTERY_STATE = {0: "unknown", 1: "unplugged", 2: "charging", 3: "full"}


def pct(values, q):
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * q))))
    return ordered[idx]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", nargs="?", default="/tmp/iosthermal/grade.csv")
    args = parser.parse_args()

    path = Path(args.csv)
    if not path.exists():
        print(f"missing: {path}")
        return 1
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    if not rows:
        print(f"empty: {path}")
        return 1

    def f(row, key, default=0.0):
        try:
            return float(row.get(key) or default)
        except ValueError:
            return default

    latencies = [f(r, "latency_ms") for r in rows]
    decodes = [f(r, "decode_tps") for r in rows if f(r, "decode_tps") > 0]
    prefills = [f(r, "prefill_tps") for r in rows if f(r, "prefill_tps") > 0]
    tokens = [int(f(r, "output_tokens")) for r in rows]
    thermals = Counter(THERMAL.get(int(f(r, "thermal")), str(r.get("thermal"))) for r in rows)
    statuses = Counter(r.get("status", "") for r in rows)
    ok = statuses.get("ok", 0)

    print(f"rows={len(rows)} ok={ok} errors={len(rows) - ok}")
    print(f"exp={sorted({r.get('exp_id', '') for r in rows})} policy={sorted({r.get('policy', '') for r in rows})}")
    print(f"models={sorted({r.get('model', '') for r in rows})}")
    print(f"latency_ms P50={pct(latencies, .5):.0f} P90={pct(latencies, .9):.0f} P99={pct(latencies, .99):.0f}")
    if decodes:
        print(f"decode_tps median={statistics.median(decodes):.1f} min={min(decodes):.1f} max={max(decodes):.1f}")
    if prefills:
        print(f"prefill_tps median={statistics.median(prefills):.1f}")
    print(f"output_tokens median={statistics.median(tokens):.0f} total={sum(tokens)}")
    print("thermal=" + ", ".join(f"{k}:{v}" for k, v in sorted(thermals.items())))
    print("status=" + ", ".join(f"{k}:{v}" for k, v in statuses.most_common()))
    if any("sched_mode" in r for r in rows):
        sched_modes = Counter(r.get("sched_mode", "") for r in rows)
        sched_models = Counter(r.get("sched_model", "") for r in rows)
        print("sched_mode=" + ", ".join(f"{k}:{v}" for k, v in sched_modes.most_common()))
        print("sched_model=" + ", ".join(f"{k}:{v}" for k, v in sched_models.most_common()))

    first, last = rows[0], rows[-1]
    b0, b1 = f(first, "battery"), f(last, "battery")
    if b0 > 0 and b1 > 0:
        print(f"battery {b0 * 100:.0f}% -> {b1 * 100:.0f}% (drop {(b0 - b1) * 100:.0f}pct)")
        print(f"battery_state {BATTERY_STATE.get(int(f(first, 'battery_state')), '?')} -> "
              f"{BATTERY_STATE.get(int(f(last, 'battery_state')), '?')}")
    print()

    print("task_id,latency_ms,decode_tps,tokens,thermal,peak_mb,status")
    for row in rows:
        print(",".join([
            row.get("task_id", ""),
            f"{f(row, 'latency_ms'):.0f}",
            f"{f(row, 'decode_tps'):.1f}",
            f"{f(row, 'output_tokens'):.0f}",
            THERMAL.get(int(f(row, "thermal")), "?"),
            f"{f(row, 'peak_mb'):.0f}",
            row.get("status", ""),
        ]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
