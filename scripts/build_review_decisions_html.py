#!/usr/bin/env python3
"""渲染 25 条 4B 候选的人工复核结论。"""
from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def esc(value) -> str:
    return html.escape(str(value or ""))


def main() -> int:
    decisions = json.loads((OUT / "review_decisions_20261129.json").read_text(encoding="utf-8"))["decisions"]
    before = {row["task_id"]: row for row in
              json.loads((OUT / "real_ocr_report_reread_round2.json").read_text(encoding="utf-8"))}
    after = {row["task_id"]: row for row in
             json.loads((OUT / "real_ocr_report_reviewed.json").read_text(encoding="utf-8"))}
    meta = {row["id"]: row for row in
            json.loads((OUT / "reread_round2_meta.json").read_text(encoding="utf-8"))}
    rows = []
    for key, decision in decisions.items():
        task_id, unit_id = key.split("/")
        old = next(unit["status"] for unit in before[task_id]["actual"]["units"]
                   if unit["unit"] == unit_id)
        new = decision["status"]
        crop = meta.get(key, {}).get("crop", "")
        image = (f"<img loading='lazy' src='reread_round2_pages/{esc(crop)}' alt=''>"
                 if crop else "")
        rows.append(f"""
        <article class="row">
          <div class="head"><b>{esc(key)}</b><span>{esc(old)} → {esc(new)}</span></div>
          <div class="body">{image}<div>
            <div class="ev">{esc(decision.get('evidence'))}</div>
            <div class="why">{esc(decision.get('reason'))}</div>
          </div></div>
        </article>""")
    counts = {}
    for decision in decisions.values():
        counts[decision["status"]] = counts.get(decision["status"], 0) + 1
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>4B 候选人工复核</title>
<style>
:root{{--bg:#f5f6f8;--surface:#fff;--text:#1c1c1e;--muted:#6e6e73;--line:rgba(60,60,67,.12)}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
.wrap{{max-width:980px;margin:0 auto;padding:30px 22px 80px}}
h1{{font-size:24px;font-weight:650;margin:0 0 4px}} .sub{{color:var(--muted);font-size:13px;margin-bottom:18px}}
.stats{{display:flex;gap:26px;margin:12px 0 22px}} .stat b{{font-size:24px}}
.stat span{{display:block;font-size:12px;color:var(--muted)}}
.row{{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:9px}}
.head{{display:flex;gap:10px;font-size:13px}} .head span{{color:var(--muted);margin-left:auto;font-size:12px}}
.body{{display:flex;gap:12px;margin-top:7px}} .body img{{width:180px;border-radius:5px;border:1px solid var(--line);flex:none}}
.ev{{font:12px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;word-break:break-word}}
.why{{font-size:13px;color:var(--muted);margin-top:4px}}
</style></head><body><div class="wrap">
<h1>4B 候选人工复核</h1>
<div class="sub">25 条候选逐页看图 · CAS 已判的保留 · 人审只处理灰区</div>
<div class="stats">
  <div class="stat"><b>{len(decisions)}</b><span>复核条数</span></div>
  <div class="stat"><b>{counts.get('met', 0)}</b><span>升 met</span></div>
  <div class="stat"><b>{counts.get('wrong', 0)}</b><span>确认判错</span></div>
  <div class="stat"><b>{counts.get('needsHuman', 0)}</b><span>保留人工</span></div>
  <div class="stat"><b>{counts.get('notShown', 0)}</b><span>无证据</span></div>
</div>
{''.join(rows)}
</div></body></html>"""
    path = OUT / "review_20261129.html"
    path.write_text(page, encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
