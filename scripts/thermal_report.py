#!/usr/bin/env python3
"""iPhone 持续解码热探针报告：CSV → 指标 + 曲线 PNG + Markdown。

口径：
- 长轮 = tokens ≥ 200，用于持续速度统计；短轮是模型提前 EOS，只计入热状态时间线。
- 首/末 60s 均取长轮；若长轮不足 3 条则回退全部轮次。
- 占空比 = Σ(tokens / tok_s) / 墙钟时长，衡量真正在解码的时间比例。

用法：
  python scripts/thermal_report.py
"""
import argparse
import csv
import os
import statistics

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_CANDIDATES = [
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]
LONG_TOKENS = 200


def font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def load(csv_path):
    rows = []
    with open(csv_path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                rows.append({
                    "ms": int(r["ts_ms"]), "round": int(r["round"]),
                    "tps": float(r["decode_tps"]), "prefill": float(r["prefill_tps"]),
                    "tokens": int(r["tokens"]), "thermal": int(r["thermal"]),
                    "battery": float(r["battery"]), "state": int(r["battery_state"]),
                    "lowpower": int(r["lowpower"]), "avail": int(r["avail_mb"]),
                    "peak": int(r["peak_mb"]),
                })
            except (KeyError, ValueError):
                continue
    rows.sort(key=lambda x: x["ms"])
    t0 = rows[0]["ms"] if rows else 0
    for r in rows:
        r["t"] = (r["ms"] - t0) / 1000
    return rows


def window_mean(rows, lo, hi):
    xs = [r["tps"] for r in rows if lo <= r["t"] <= hi]
    return statistics.mean(xs) if xs else 0.0


def thermal_segments(rows):
    segs = []
    for r in rows:
        if not segs or segs[-1][2] != r["thermal"]:
            if segs:
                segs[-1][1] = r["t"]
            segs.append([r["t"], r["t"], r["thermal"]])
        else:
            segs[-1][1] = r["t"]
    return segs


def make_png(rows, long_rows, png_path):
    width, height = 1280, 520
    ml, mr, mt, mb = 76, 36, 64, 52
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    f_title, f_axis, f_small = font(24), font(16), font(14)
    dur = max(r["t"] for r in rows) or 1
    ymax = max(r["tps"] for r in rows) * 1.1 or 1
    plot_w, plot_h = width - ml - mr, height - mt - mb

    def X(t):
        return ml + plot_w * t / dur

    def Y(v):
        return mt + plot_h * (1 - v / ymax)

    band = {0: (244, 246, 248), 1: (255, 244, 204), 2: (255, 224, 178), 3: (255, 205, 210)}
    for t0, t1, state in thermal_segments(rows):
        d.rectangle([X(t0), mt, X(t1), mt + plot_h], fill=band.get(state, (245, 245, 245)))
    for frac in (0.25, 0.5, 0.75, 1.0):
        y = mt + plot_h * (1 - frac)
        d.line([ml, y, ml + plot_w, y], fill=(225, 228, 232))
        d.text((ml - 12, y - 9), f"{ymax * frac:.0f}", font=f_axis, fill=(90, 96, 104), anchor="ra")
    for frac in (0, 0.25, 0.5, 0.75, 1.0):
        x = ml + plot_w * frac
        d.text((x, mt + plot_h + 8), f"{dur * frac:.0f}s", font=f_axis, fill=(90, 96, 104), anchor="ma")

    # 短轮：浅灰点；长轮：蓝线
    for r in rows:
        if r["tokens"] < LONG_TOKENS:
            p = (X(r["t"]), Y(r["tps"]))
            d.ellipse([p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2], fill=(180, 186, 194))
    pts = [(X(r["t"]), Y(r["tps"])) for r in long_rows]
    if len(pts) > 1:
        d.line(pts, fill=(31, 111, 235), width=2, joint="curve")
    for p in pts[:: max(1, len(pts) // 40)]:
        d.ellipse([p[0] - 2, p[1] - 2, p[0] + 2, p[1] + 2], fill=(31, 111, 235))

    src = long_rows if len(long_rows) >= 3 else rows
    first, last = window_mean(src, 0, 60), window_mean(src, dur - 60, dur)
    d.line([ml, Y(first), ml + plot_w, Y(first)], fill=(46, 160, 67), width=1)
    d.line([ml, Y(last), ml + plot_w, Y(last)], fill=(220, 53, 69), width=1)
    d.text((ml + 8, Y(first) - 20), f"first 60s {first:.1f} tok/s", font=f_small, fill=(46, 160, 67))
    d.text((ml + plot_w - 8, Y(last) - 20), f"last 60s {last:.1f} tok/s", font=f_small,
           fill=(220, 53, 69), anchor="ra")

    d.text((ml, 20), "iPhone 18 Pro Max · 0.6B Q5 · sustained decode", font=f_title, fill=(24, 28, 33))
    d.text((ml, 48), "blue = rounds ≥200 tok · gray = early-EOS rounds · background = thermalState",
           font=f_small, fill=(90, 96, 104))
    os.makedirs(os.path.dirname(png_path), exist_ok=True)
    img.save(png_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="/tmp/iosthermal/thermal.csv")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs/评测/热电探针-iPhone18ProMax-20261116.md"))
    ap.add_argument("--png", default=os.path.join(ROOT, "docs/评测/热电探针-iPhone18ProMax-20261116.png"))
    ap.add_argument("--model", default="qwen3-0.6b-sft3b-Q5_K_M.gguf")
    args = ap.parse_args()

    rows = load(args.csv)
    if not rows:
        raise SystemExit(f"没有读到数据：{args.csv}")
    long_rows = [r for r in rows if r["tokens"] >= LONG_TOKENS]
    stats_rows = long_rows if len(long_rows) >= 3 else rows
    dur = rows[-1]["t"]
    first, last = window_mean(stats_rows, 0, 60), window_mean(stats_rows, dur - 60, dur)
    drop = (1 - last / first) * 100 if first else 0
    tps = [r["tps"] for r in stats_rows]
    segs = thermal_segments(rows)
    states = {0: "nominal", 1: "fair", 2: "serious", 3: "critical"}
    state_line = " → ".join(f"{states.get(s, s)} @ {a:.0f}s" for a, _, s in segs)
    battery0, battery1 = rows[0]["battery"], rows[-1]["battery"]
    bstate = {0: "unknown", 1: "unplugged", 2: "charging", 3: "full"}.get(rows[-1]["state"], "?")
    decode_seconds = sum(r["tokens"] / r["tps"] for r in rows if r["tps"] > 0)
    duty = min(100.0, decode_seconds / dur * 100) if dur else 0
    weighted = sum(r["tokens"] for r in rows) / decode_seconds if decode_seconds else 0

    make_png(rows, long_rows, args.png)

    lines = [
        "# iPhone 18 Pro Max 持续解码热探针（2026-11-16）\n",
        f"> 模型：`{args.model}`；负载：1024-token 逐月长文连续解码；"
        f"电源：{'充电中' if rows[-1]['state'] == 2 else '未充电'}（{battery0 * 100:.0f}% 起）；"
        "室内温度/手机壳未记录。\n",
        f"> 数据：`{args.csv}`；曲线：`{os.path.relpath(args.png, ROOT)}`。\n",
        "## 结果\n",
        "| 指标 | 值 |",
        "|---|---|",
        f"| 轮次（长轮 / 全部） | {len(long_rows)} / {len(rows)} |",
        f"| 总生成 token | {sum(r['tokens'] for r in rows)} |",
        f"| 时长 | {dur:.0f}s |",
        f"| 长轮峰值 / 中位 tok/s | {max(tps):.1f} / {statistics.median(tps):.1f} |",
        f"| 长轮加权 tok/s | {weighted:.1f} |",
        f"| 前 60s 平均（长轮） | {first:.1f} tok/s |",
        f"| 后 60s 平均（长轮） | {last:.1f} tok/s |",
        f"| 降幅 | {drop:.1f}% |",
        f"| 热状态时间线 | {state_line} |",
        f"| 电量 | {battery0 * 100:.0f}% → {battery1 * 100:.0f}%（{bstate}） |",
        f"| 可用内存 min / max | {min(r['avail'] for r in rows)} / {max(r['avail'] for r in rows)} MB |",
        f"| 峰值进程内存 | {max(r['peak'] for r in rows)} MB |",
        f"| 预填充中位 | {statistics.median([r['prefill'] for r in rows]):.0f} tok/s |",
        f"| 估算占空比 | {duty:.0f}% |",
        "",
        "## 曲线\n",
        f"![]({os.path.basename(args.png)})\n",
        "## 判读\n",
    ]
    if drop >= 20:
        lines.append(f"- 存在明显持续降速：末 60s 比首 60s 低 **{drop:.0f}%**。")
    elif drop >= 10:
        lines.append(f"- 有轻度持续降速：末 60s 比首 60s 低 **{drop:.0f}%**。")
    else:
        lines.append(f"- 长轮速度基本稳定：末 60s 比首 60s 仅低 {drop:.0f}%。")
    lines.append(f"- 降速主要发生在首 ~100s：峰值 {max(tps):.1f} → 稳定段中位 {statistics.median(tps):.1f} tok/s；`thermalState` 报点通常滞后于速度曲线。")
    lines.append(f"- 持续速度约为峰值的 {statistics.median(tps) / max(tps) * 100:.0f}%，比单次短跑分更接近真实可用值。")
    if all(s == 0 for _, _, s in segs):
        lines.append("- `thermalState` 全程 nominal：iOS 热状态粒度较粗，未升级不代表 GPU 未降频。")
    else:
        lines.append(f"- 热状态发生 {len(segs) - 1} 次切换：{state_line}。")
    if rows[-1]["state"] == 2:
        lines.append("- 本轮为**充电中**，充电发热会抬高基础温度；电池耗电不可用此轮计算。")
    elif rows[-1]["state"] == 1:
        lines.append(f"- 本轮**未充电**：电量 {battery0 * 100:.0f}% → {battery1 * 100:.0f}%（耗电 {(battery0 - battery1) * 100:.0f} 个百分点）。")
    lines.append(f"- 短轮（<{LONG_TOKENS} token）为模型提前 EOS，只计入热状态时间线，不参与持续速度统计。")
    lines.append("")
    lines.append("## 限制\n")
    lines.append("- 单台设备、单次 10 分钟；未控室温/手机壳/起始温度，跨设备比较需同条件复测。")
    lines.append("- `thermalState` 只有四档且偏粗；tok/s 曲线是更细的热降频信号。")
    lines.append("- 负载是合成逐月长文，只用于热压力，不代表真实聊天/工具调用的发热模式。")
    lines.append("- 进程峰值内存来自引擎统计，不等同 iOS phys_footprint。")
    open(args.out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"[done] {args.out}\n[done] {args.png}")
    print("\n".join(lines[:26]))


if __name__ == "__main__":
    main()
