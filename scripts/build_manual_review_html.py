#!/usr/bin/env python3
"""渲染 manual 证据卡人工复核结论（71 条）。"""
from __future__ import annotations

import html
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def esc(value) -> str:
    return html.escape(str(value or ""))


def main() -> int:
    payload = json.loads((OUT / "manual_review_decisions_20261130.json").read_text(encoding="utf-8"))
    decisions = payload["decisions"]
    meta = {row["id"]: row for row in
            json.loads((OUT / "manual_evidence_combined_meta.json").read_text(encoding="utf-8"))}
    label = {"met": "met", "needsHuman": "待人工", "wrong": "判错"}
    cards, counts = [], Counter()
    for key, decision in decisions.items():
        status = decision["status"]
        counts[status] += 1
        info = meta.get(key, {})
        crop = info.get("crop", "")
        image = (f"<img loading='lazy' src='manual_evidence_pages/{esc(crop)}' alt=''>"
                 if crop else "")
        cards.append(f"""
        <article class="card" data-status="{esc(status)}"
                 data-search="{esc((key + ' ' + info.get('title', '')).lower())}">
          {image}
          <div>
            <div class="head"><b>{esc(key)}</b><span class="badge {esc(status)}">{esc(label[status])}</span></div>
            <div class="title">{esc(info.get('title'))}</div>
            <div class="ev">{esc(decision.get('evidence'))}</div>
            <div class="why">{esc(decision.get('reason'))}</div>
          </div>
        </article>""")
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Manual 证据卡复核</title>
<style>
:root{{--bg:#f5f6f8;--surface:#fff;--text:#1c1c1e;--muted:#6e6e73;--line:rgba(60,60,67,.12);
--accent:#0a84ff;--ok:#1f7a3f;--warn:#a35a00;--bad:#c62828}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
.wrap{{max-width:1000px;margin:0 auto;padding:30px 22px 80px}}
h1{{font-size:24px;font-weight:650;margin:0 0 4px}} .sub{{color:var(--muted);font-size:13px;margin-bottom:16px}}
.stats{{display:flex;gap:26px;margin:12px 0 18px}} .stat b{{font-size:24px}}
.stat span{{display:block;font-size:12px;color:var(--muted)}}
.toolbar{{display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap}}
button{{border:1px solid var(--line);background:var(--surface);border-radius:8px;padding:6px 12px;font:inherit;font-size:13px;cursor:pointer}}
button.active{{border-color:var(--accent);color:var(--accent)}}
input{{border:1px solid var(--line);background:var(--surface);border-radius:8px;padding:6px 12px;font:inherit;font-size:13px;flex:1;min-width:180px}}
.card{{display:grid;grid-template-columns:210px 1fr;gap:13px;background:var(--surface);
border:1px solid var(--line);border-radius:10px;padding:12px;margin-bottom:9px}}
.card img{{width:100%;border-radius:5px;border:1px solid var(--line)}}
.head{{display:flex;gap:10px;font-size:13px}} .badge{{margin-left:auto;font-size:12px;font-weight:600}}
.badge.met{{color:var(--ok)}} .badge.needsHuman{{color:var(--warn)}} .badge.wrong{{color:var(--bad)}}
.title{{font-size:13px;color:var(--muted);margin-top:3px}}
.ev{{font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;margin-top:6px;word-break:break-word}}
.why{{font-size:13px;color:var(--muted);margin-top:4px}}
</style></head><body><div class="wrap">
<h1>Manual 证据卡复核</h1>
<div class="sub">71 条有候选的 manual unit · 逐条判 met / 待人工 / 判错</div>
<div class="stats">
  <div class="stat"><b>{len(decisions)}</b><span>复核条数</span></div>
  <div class="stat"><b>{counts['met']}</b><span>met</span></div>
  <div class="stat"><b>{counts['needsHuman']}</b><span>待人工</span></div>
  <div class="stat"><b>{counts['wrong']}</b><span>判错</span></div>
</div>
<div class="toolbar">
  <button data-filter="all" class="active">全部 {len(decisions)}</button>
  <button data-filter="met">met {counts['met']}</button>
  <button data-filter="needsHuman">待人工 {counts['needsHuman']}</button>
  <button data-filter="wrong">判错 {counts['wrong']}</button>
  <input id="search" placeholder="搜索题号 / 评分点">
</div>
<main>{''.join(cards)}</main>
</div>
<script>
const cards = [...document.querySelectorAll('.card')];
const search = document.getElementById('search');
let filter = 'all';
function apply() {{
  const q = search.value.trim().toLowerCase();
  for (const card of cards) {{
    const okFilter = filter === 'all' || card.dataset.status === filter;
    card.hidden = !(okFilter && (!q || card.dataset.search.includes(q)));
  }}
}}
document.querySelectorAll('button[data-filter]').forEach(button => {{
  button.addEventListener('click', () => {{
    filter = button.dataset.filter;
    document.querySelectorAll('button[data-filter]').forEach(item => item.classList.remove('active'));
    button.classList.add('active');
    apply();
  }});
}});
search.addEventListener('input', apply);
</script></body></html>"""
    path = OUT / "manual_review_20261130.html"
    path.write_text(page, encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
