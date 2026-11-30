#!/usr/bin/env python3
"""渲染 manual 证据定位报告（离线 HTML）。"""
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
    meta_path = OUT / "manual_evidence_combined_meta.json"
    results_path = OUT / "manual_evidence_combined_results.jsonl"
    if not meta_path.exists():
        meta_path = OUT / "manual_evidence_meta.json"
    if not results_path.exists():
        results_path = OUT / "manual_evidence_results_v3.jsonl"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    results = {row["id"]: row for row in
               (json.loads(line) for line in
                results_path.read_text(encoding="utf-8").splitlines()
                if line.strip())}
    rows, counts = [], Counter()
    for item in meta:
        candidates = [str(value).strip() for value in
                      results.get(item["id"], {}).get("candidates") or [] if str(value).strip()]
        counts["found" if candidates else "empty"] += 1
        rows.append((item, candidates))
    cards = []
    for item, candidates in rows:
        evidence = "；".join(esc(value) for value in candidates) or "4B 未找到候选"
        cards.append(f"""
        <article class="card" data-found="{1 if candidates else 0}"
                 data-search="{esc((item['rubric_id'] + ' ' + item['unit'] + ' ' + item['title']).lower())}">
          <img loading="lazy" src="manual_evidence_pages/{esc(item['crop'])}" alt="">
          <div>
            <div class="head"><b>{esc(item['rubric_id'])} · {esc(item['unit'])}</b>
              <span>{esc(item['page'])} · {esc(item['evidence_type'])}</span></div>
            <div class="title">{esc(item['title'])}</div>
            <div class="ev {'' if candidates else 'empty'}">{evidence}</div>
          </div>
        </article>""")
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Manual 证据定位</title>
<style>
:root{{--bg:#f5f6f8;--surface:#fff;--text:#1c1c1e;--muted:#6e6e73;--line:rgba(60,60,67,.12);--accent:#0a84ff}}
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
.head{{display:flex;gap:10px;font-size:13px}} .head span{{color:var(--muted);margin-left:auto;font-size:12px}}
.title{{font-size:13px;color:var(--muted);margin-top:3px}}
.ev{{font:12px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;margin-top:6px;word-break:break-word}}
.ev.empty{{color:var(--muted);font-family:inherit}}
</style></head><body><div class="wrap">
<h1>Manual 证据定位</h1>
<div class="sub">4B 只抄学生原句/式子 · 不判分 · 人审决定给不给点</div>
<div class="stats">
  <div class="stat"><b>{len(rows)}</b><span>manual unit</span></div>
  <div class="stat"><b>{counts['found']}</b><span>有候选</span></div>
  <div class="stat"><b>{counts['empty']}</b><span>未找到</span></div>
  <div class="stat"><b>{len(set(item['page'] for item, _ in rows))}</b><span>页</span></div>
</div>
<div class="toolbar">
  <button data-filter="all" class="active">全部 {len(rows)}</button>
  <button data-filter="found">有候选 {counts['found']}</button>
  <button data-filter="empty">未找到 {counts['empty']}</button>
  <input id="search" placeholder="搜索题号 / 得分点 / 类型">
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
    const okFilter = filter === 'all' || (filter === 'found' && card.dataset.found === '1')
      || (filter === 'empty' && card.dataset.found === '0');
    const okSearch = !q || card.dataset.search.includes(q);
    card.hidden = !(okFilter && okSearch);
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
    path = OUT / "manual_evidence_20261129.html"
    path.write_text(page, encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
