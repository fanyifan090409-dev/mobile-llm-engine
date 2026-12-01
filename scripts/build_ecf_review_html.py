#!/usr/bin/env python3
"""渲染 ECF 候选逐条审查结论。"""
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
    cands = json.loads((OUT / "ecf_candidates_2025.json").read_text(encoding="utf-8"))["candidates"]
    decisions = json.loads((OUT / "ecf_review_decisions_20261130.json").read_text(encoding="utf-8"))["decisions"]
    label = {"confirmed": "ECF 成立", "rejected": "ECF 不成立", "needsHuman": "证据不足"}
    cards, counts = [], Counter()
    for item in cands:
        key = f"{item['task_id']}/{item['unit']}"
        decision = decisions.get(key, {})
        status = decision.get("status", "needsHuman")
        counts[status] += 1
        upstream = "；".join(
            f"{esc(p['unit'])} [{esc(p['status'])}]" for p in item["prerequisites"])
        cards.append(f"""
        <article class="card" data-status="{esc(status)}"
                 data-search="{esc((key + ' ' + item['title']).lower())}">
          <div class="head"><b>{esc(key)}</b>
            <span class="badge {esc(status)}">{esc(label.get(status, status))}</span>
            <span class="fit">{esc(item['confidence'])}</span></div>
          <div class="title">{esc(item['title'])}</div>
          <div class="chain">上游：{upstream}</div>
          <div class="why">{esc(decision.get('reason'))}</div>
        </article>""")
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ECF 审查</title>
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
.card{{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:9px}}
.head{{display:flex;gap:10px;align-items:baseline;font-size:13px}} .fit{{margin-left:auto;font-size:12px;color:var(--muted)}}
.badge{{font-size:11px;font-weight:600;border-radius:4px;padding:1px 5px}}
.badge.confirmed{{background:#e6f4ea;color:#1f7a3f}} .badge.rejected{{background:#fdecea;color:#c62828}}
.badge.needsHuman{{background:#fff4e5;color:#a35a00}}
.title{{font-size:13px;color:var(--muted);margin-top:4px}} .chain{{font-size:13px;margin-top:5px}}
.why{{font-size:13px;color:var(--muted);margin-top:4px}}
</style></head><body><div class="wrap">
<h1>ECF 逐条审查</h1>
<div class="sub">{len(cands)} 条候选 · confirmed 可沿用上游错误值 · rejected 独立错误 · needsHuman 证据不足</div>
<div class="stats">
  <div class="stat"><b>{len(cands)}</b><span>候选</span></div>
  <div class="stat"><b>{counts['confirmed']}</b><span>ECF 成立</span></div>
  <div class="stat"><b>{counts['rejected']}</b><span>不成立</span></div>
  <div class="stat"><b>{counts['needsHuman']}</b><span>证据不足</span></div>
</div>
<div class="toolbar">
  <button data-filter="all" class="active">全部 {len(cands)}</button>
  <button data-filter="confirmed">成立 {counts['confirmed']}</button>
  <button data-filter="rejected">不成立 {counts['rejected']}</button>
  <button data-filter="needsHuman">证据不足 {counts['needsHuman']}</button>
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
    path = OUT / "ecf_review_20261130.html"
    path.write_text(page, encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
