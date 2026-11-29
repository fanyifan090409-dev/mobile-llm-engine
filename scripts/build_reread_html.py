#!/usr/bin/env python3
"""渲染 4B 重读实验报告（离线 HTML）。"""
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
    full = load("reread_full_eval.json")
    crop = load("reread_crop_eval.json")
    symbolic = load("reread_symbolic_eval.json")
    before = load("part_report.json")["summary"]
    after = load("part_report_reread_final.json")["summary"]
    converted = [row for row in full + crop + symbolic
                 if row["after"] == "met" and row["before"] != "met"]
    remaining = [row for row in full + symbolic if row["after"] in ("notShown", "needsHuman")]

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
        converted_rows.append(f"""
        <article class="row">
          <div class="head"><span>{esc(row['id'])}</span>
            <span class="page">{esc(row['page'])}</span></div>
          <div class="cand">{esc(row['verified_by'])}</div>
          <div class="meta">{esc(row['kind'])} · 原状态 {esc(row['before'])}</div>
        </article>""")
    remaining_rows = [f"<li>{esc(row['id'])} · {esc(row['kind'])} · {esc(row['after'])}</li>"
                      for row in remaining]

    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>4B 重读实验</title>
<style>
:root{{--bg:#f5f6f8;--surface:#fff;--text:#1c1c1e;--muted:#6e6e73;--line:rgba(60,60,67,.12);--accent:#0a84ff}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
.wrap{{max-width:960px;margin:0 auto;padding:30px 22px 80px}}
h1{{font-size:24px;font-weight:650;margin:0 0 4px}} .sub{{color:var(--muted);font-size:13px;margin-bottom:20px}}
.stats{{display:flex;gap:28px;margin:12px 0 22px}} .stat b{{font-size:24px;font-variant-numeric:tabular-nums}}
.stat span{{display:block;font-size:12px;color:var(--muted)}}
table{{width:100%;border-collapse:collapse;background:var(--surface);border:1px solid var(--line);
border-radius:10px;overflow:hidden;font-size:13px;margin-bottom:24px}}
th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left}}
th{{color:var(--muted);font-weight:500;font-size:12px}} tr:last-child td{{border-bottom:0}}
.n{{text-align:right;font-variant-numeric:tabular-nums}}
h2{{font-size:16px;margin:22px 0 10px}}
.row{{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:8px}}
.head{{display:flex;gap:10px;font-size:13px}} .page{{color:var(--muted);margin-left:auto;font-size:12px}}
.cand{{font:13px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;margin-top:5px}}
.meta{{color:var(--muted);font-size:12px;margin-top:3px}}
ul{{margin:6px 0 0 18px;color:var(--muted);font-size:13px}}
</style></head><body><div class="wrap">
<h1>4B 重读实验</h1>
<div class="sub">判分器引导读数 · CAS 把关 · 只有 verified 才改 met</div>
<div class="stats">
  <div class="stat"><b>{len(full)+len(crop)+len(symbolic)}</b><span>请求（44 全页 + 4 裁剪 + 18 symbolic）</span></div>
  <div class="stat"><b>{len(converted)}</b><span>转 met</span></div>
  <div class="stat"><b>+{len(converted)}</b><span>验证得分</span></div>
  <div class="stat"><b>0</b><span>false met（16 页人工核）</span></div>
</div>
<table><thead><tr><th>题组</th><th>已验证</th><th>缺证据</th><th>判错</th></tr></thead>
<tbody>{''.join(q_rows)}</tbody></table>
<h2>转 met（{len(converted)}）</h2>{''.join(converted_rows)}
<h2>仍未解决（{len(remaining)}）</h2><ul>{''.join(remaining_rows)}</ul>
</div></body></html>"""
    path = OUT / "reread_report.html"
    path.write_text(page, encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
