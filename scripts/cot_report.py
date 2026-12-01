#!/usr/bin/env python3
"""CoT 阶梯评测报告：按 1 / 2 / 3-4 / 5+ 依赖步数分层统计两个模型。

用法（用带 sympy 的 venv）：
  /tmp/sv/bin/python scripts/cot_report.py \
      4B:/tmp/math_ab_cot_sft4b/outputs.json \
      1.7B:/tmp/math_ab_cot_sft1.7/outputs.json
"""
import importlib.util
import json
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVAL = os.path.join(ROOT, "train/eval/cot_ladder_eval.json")
OUT_MD = os.path.join(ROOT, "docs/评测/CoT阶梯-20261116.md")

spec = importlib.util.spec_from_file_location(
    "score_math_eval", os.path.join(ROOT, "train/eval/score_math_eval.py"))
scorer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scorer)

cases = {c["id"]: c for c in json.load(open(EVAL, encoding="utf-8"))}
tiers = ["L1", "L2", "L3", "L4"]
tier_desc = {"L1": "1 步", "L2": "2 步", "L3": "3-4 步", "L4": "5+ 步"}

models = []
for arg in sys.argv[1:]:
    label, path = arg.split(":", 1)
    data = json.load(open(path, encoding="utf-8"))
    rows = []
    for r in data["results"]:
        case = cases[r["id"]]
        ok, note = scorer.judge(case, r["output"])
        rows.append({"id": r["id"], "tier": case["category"], "ok": ok,
                     "chars": len(r["output"]), "case": case,
                     "output": r["output"], "note": note})
    models.append({"label": label, "model": data.get("model", ""), "rows": rows})

lines = [
    "# CoT 阶梯评测（2026-11-16）\n",
    "> 32 道新题，按**依赖步数**分层：L1 1 步 / L2 2 步 / L3 3-4 步 / L4 5+ 步；每层 8 题。",
    "> gold 由 SymPy 计算；同 prompt、temperature 0、max_tokens 768、纯模型（无 CAS）。",
    "> 题目为本次新造（新数字/新场景），不与 `math_eval.json` 重叠；公开题型的记忆污染无法完全排除。\n",
    "## 分梯正确率\n",
]
header = "| 模型 | " + " | ".join(f"{t}（{tier_desc[t]}）" for t in tiers) + " | 总计 |"
sep = "|---|" + "---:|" * (len(tiers) + 1)
lines += [header, sep]
summary = {}
for m in models:
    cells, total_ok, total_n = [], 0, 0
    summary[m["label"]] = {}
    for t in tiers:
        rs = [r for r in m["rows"] if r["tier"] == t]
        ok = sum(1 for r in rs if r["ok"])
        total_ok += ok
        total_n += len(rs)
        summary[m["label"]][t] = (ok, len(rs))
        cells.append(f"{ok}/{len(rs)}")
    lines.append(f"| {m['label']} | " + " | ".join(cells) + f" | **{total_ok}/{total_n}** |")
lines.append("")
lines.append("## 平均输出长度（字符，反映模型实际写多长）\n")
lines.append("| 模型 | " + " | ".join(tiers) + " |")
lines.append("|---|" + "---:|" * len(tiers))
for m in models:
    vals = []
    for t in tiers:
        xs = [r["chars"] for r in m["rows"] if r["tier"] == t]
        vals.append(f"{statistics.mean(xs):.0f}" if xs else "-")
    lines.append(f"| {m['label']} | " + " | ".join(vals) + " |")
lines.append("")
lines.append("## 失败样例（L3/L4 各取前 2 条）\n")
for m in models:
    lines.append(f"### {m['label']}")
    shown = 0
    for t in ("L3", "L4"):
        fails = [r for r in m["rows"] if r["tier"] == t and not r["ok"]]
        for r in fails[:2]:
            lines.append(f"- **{r['id']}** {r['case']['problem']}")
            lines.append(f"  - 期望：{r['case']['expected']}；{r['note']}")
            lines.append(f"  - 答案段：{scorer.answer_block(r['output'])[:120]}")
            shown += 1
    if shown == 0:
        lines.append("- 无失败")
    lines.append("")
lines.append("## 口径与限制\n")
lines.append("- 每层 8 题，样本小；差异 1-2 题不应过度解读。")
lines.append("- 题目为新造，但公开题型的记忆污染无法完全排除；结论只代表这组题。")
lines.append("- 纯模型无 CAS；工具链形态另测。")
lines.append("- 依赖步数由出题人标注（`steps` 字段），不是模型实际写出的步数。")

open(OUT_MD, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines[:14]))
print("saved", OUT_MD)
