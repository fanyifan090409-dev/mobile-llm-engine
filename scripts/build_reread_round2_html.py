#!/usr/bin/env python3
"""渲染第二轮 4B 裁图重读报告（离线 HTML，图片用相对路径）。"""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def esc(value) -> str:
    return html.escape(str(value or ""))


def load(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def main() -> int:
    rows = load("reread_round2_eval.json")
    meta = {item["id"]: item for item in load("reread_round2_meta.json")}
    before = load("part_report_reread_final.json")["summary"]
    after = load("part_report_reread_round2.json")["summary"]
    converted = [row for row in rows if row["after"] == "met" and row["before"] != "met"]
    remaining = [row for row in rows if row["after"] != "met"]

    q_rows = []
    for key in ["2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4", "2025-Q5", "2025-Q6"]:
        a, b = before["questions"][key], after["questions"][key]
        q_rows.append(f"""
        <tr><td>{key}</td>
          <td class="n">{a['verified_points']:.0f} → <b>{b['verified_points']:.0f}</b></td>
          <td class="n">{a['missing_points']:.0f} → {b['missing_points']:.0f}</td>
          <td class="n">{a['wrong_points']:.0f} → {b['wrong_points']:.0f}</td>
        </tr>""")

    converted_rows = []
    for row in converted:
        item = meta[row["id"]]
        converted_rows.append(f"""
        <article class="card">
          <img src="reread_round2_pages/{esc(item['crop'])}" alt="">
          <div>
            <div class="head"><b>{esc(row['id'])}</b><span>{esc(row['page'])}</span></div>
            <div class="cand">{esc(row['verified_by'])}</div>
            <div class="meta">期望 {esc(row['expected'])} · 原状态 {esc(row['before'])} · CAS verified</div>
          </div>
        </article>""")

    remaining_rows = []
    for row in remaining:
        item = meta[row["id"]]
        verdicts = "；".join(
            f"{esc(v['outcome'])}: {esc(str(v['candidate']))[:80]}" for v in row["verdicts"]
        ) or "无候选"
        remaining_rows.append(f"""
        <tr>
          <td>{esc(row['id'])}<div class="small">{esc(item['kind'])} · 期望 {esc(row['expected'])}</div></td>
          <td>{esc(verdicts)}<div class="small">原状态 {esc(row['before'])}</div></td>
        </tr>""")

    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>4B 定点重读 · 第二轮</title>
<style>
:root{{--bg:#f5f6f8;--surface:#fff;--text:#1c1c1e;--muted:#6e6e73;--line:rgba(60,60,67,.12)}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
.wrap{{max-width:1000px;margin:0 auto;padding:30px 22px 80px}}
h1{{font-size:24px;font-weight:650;margin:0 0 4px}} .sub{{color:var(--muted);font-size:13px;margin-bottom:20px}}
.stats{{display:flex;gap:28px;margin:12px 0 22px;flex-wrap:wrap}} .stat b{{font-size:24px;font-variant-numeric:tabular-nums}}
.stat span{{display:block;font-size:12px;color:var(--muted)}}
table{{width:100%;border-collapse:collapse;background:var(--surface);border:1px solid var(--line);
border-radius:10px;overflow:hidden;font-size:13px;margin-bottom:24px}}
th,td{{padding:9px 11px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{color:var(--muted);font-weight:500;font-size:12px}} tr:last-child td{{border-bottom:0}}
.n{{text-align:right;font-variant-numeric:tabular-nums}}
h2{{font-size:16px;margin:24px 0 10px}} .small{{color:var(--muted);font-size:12px;margin-top:3px}}
.card{{display:grid;grid-template-columns:300px 1fr;gap:14px;background:var(--surface);
border:1px solid var(--line);border-radius:10px;padding:12px;margin-bottom:10px}}
.card img{{width:100%;border-radius:6px;border:1px solid var(--line)}}
.head{{display:flex;gap:10px;font-size:13px}} .head span{{color:var(--muted);margin-left:auto;font-size:12px}}
.cand{{font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;margin-top:6px;word-break:break-word}}
.meta{{color:var(--muted);font-size:12px;margin-top:6px}}
.note{{background:#fff8e6;border:1px solid #f0d9a8;border-radius:10px;padding:12px 14px;font-size:13px;margin:16px 0}}
</style></head><body><div class="wrap">
<h1>4B 定点重读 · 第二轮</h1>
<div class="sub">按 Part 裁图 · 只看图读数 · CAS 把关 · 只有 verified 才改 met</div>
<div class="stats">
  <div class="stat"><b>{len(rows)}</b><span>请求（{len(set(m['page'] for m in meta.values()))} 页）</span></div>
  <div class="stat"><b>{len(converted)}</b><span>转 met</span></div>
  <div class="stat"><b>+{len(converted)}</b><span>验证得分</span></div>
  <div class="stat"><b>0</b><span>false met（{len(converted)} 页人工核）</span></div>
</div>
<table><thead><tr><th>题组</th><th>已验证</th><th>缺证据</th><th>判错</th></tr></thead>
<tbody>{''.join(q_rows)}</tbody></table>
<h2>转 met（{len(converted)}）</h2>{''.join(converted_rows)}
<div class="note">
人工待判：<br>
· <b>2025-Q2-D/P9</b> 学生写 <code>≈ 1.031·15</code>，数值等于 15.465，但未算出三位小数；当前未自动 met。<br>
· <b>2025-Q5-B/P4、P5</b> 学生写完整 T₂ 多项式，含正确前两项和余项；当前 symbolic 严格等价不认“包含子项”，留人工。
</div>
<h2>仍未解决（{len(remaining)}）</h2>
<table><thead><tr><th>unit</th><th>4B 候选 / CAS 判定</th></tr></thead>
<tbody>{''.join(remaining_rows)}</tbody></table>
</div></body></html>"""
    path = OUT / "reread_round2_report.html"
    path.write_text(page, encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
