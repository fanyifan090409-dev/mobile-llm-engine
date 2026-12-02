#!/usr/bin/env python3
"""把 review_queue.json 渲染成离线复核工作台（单文件 HTML，无外部依赖）。

只读私有数据，产物留在 private 目录；用于早上人工过队列。
"""
from __future__ import annotations

import argparse
import html
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "train/eval/private/rubric_as_code_20261129/review_queue.json"
PART_REPORT = ROOT / "train/eval/private/rubric_as_code_20261129/part_report.json"
OUT = QUEUE.with_suffix(".html")

PRIORITY_LABEL = {
    "needsReview": "待复核",
    "wrong": "判错",
    "missingEvidence": "缺证据",
}


def esc(value) -> str:
    return html.escape(str(value or ""))


FLAG_LABEL = {
    "fully_verified": "完全验证",
    "has_wrong": "含判错",
    "needs_review": "待复核",
    "missing_evidence": "缺证据",
}


def part_overview(part_report: Path) -> str:
    if not part_report.exists():
        return ""
    data = json.loads(part_report.read_text(encoding="utf-8"))
    summary = data.get("summary", {})
    parts = data.get("parts", [])
    question_rows = []
    for key, bucket in summary.get("questions", {}).items():
        if not key.startswith("2025"):
            continue
        question_rows.append(f"""
        <tr>
          <td>{esc(key)}</td>
          <td class="n">{bucket['pages']}</td>
          <td class="n">{bucket['points_total']:.0f}</td>
          <td class="n">{bucket['verified_points']:.0f}</td>
          <td class="n">{bucket['review_points']:.0f}</td>
          <td class="n">{bucket['missing_points']:.0f}</td>
          <td class="n">{bucket['wrong_points']:.0f}</td>
          <td class="n">{bucket['verified_rate']*100:.0f}%</td>
        </tr>""")
    part_rows = []
    for part in sorted(parts, key=lambda item: (item["rubric_id"], item["task_id"])):
        flags = " · ".join(FLAG_LABEL.get(flag, flag) for flag in part["flags"])
        part_rows.append(f"""
        <tr>
          <td>{esc(part['rubric_id'])} · {esc(part['page'])}</td>
          <td class="n">{part['score_low']:.0f}–{part['score_high']:.0f} / {part['points_total']:.0f}</td>
          <td class="n">{part['verified_points']:.0f}</td>
          <td class="n">{part['review_points']:.0f}</td>
          <td class="n">{part['missing_points']:.0f}</td>
          <td class="n">{part['wrong_points']:.0f}</td>
          <td>{esc(flags)}</td>
        </tr>""")
    return f"""
  <section class="overview">
    <h2>题级概览</h2>
    <div class="stats">
      <div><span class="stat-n">{summary.get('pages', 0)}</span><span class="stat-l">页</span></div>
      <div><span class="stat-n">{summary.get('fully_verified_pages', 0)}</span><span class="stat-l">完全验证</span></div>
      <div><span class="stat-n">{summary.get('pages_with_wrong', 0)}</span><span class="stat-l">含判错</span></div>
      <div><span class="stat-n">{summary.get('pages_needing_review', 0)}</span><span class="stat-l">待复核</span></div>
      <div><span class="stat-n">{summary.get('pages_missing_evidence', 0)}</span><span class="stat-l">缺证据</span></div>
    </div>
    <table class="qtable">
      <thead><tr><th>题组</th><th>页数</th><th>总分</th><th>已验证</th><th>待复核</th><th>缺证据</th><th>判错</th><th>验证率</th></tr></thead>
      <tbody>{''.join(question_rows)}</tbody>
    </table>
    <details>
      <summary>逐页分数区间（{len(parts)} 页）</summary>
      <table class="qtable parttable">
        <thead><tr><th>页 / 题</th><th>分数区间</th><th>已验证</th><th>待复核</th><th>缺证据</th><th>判错</th><th>标记</th></tr></thead>
        <tbody>{''.join(part_rows)}</tbody>
      </table>
    </details>
  </section>"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", default=str(QUEUE))
    parser.add_argument("--part-report", default=str(PART_REPORT))
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    queue_path, part_report_path, out_path = Path(args.queue), Path(args.part_report), Path(args.out)
    items = json.loads(queue_path.read_text(encoding="utf-8"))
    counts = Counter(item["priority"] for item in items)
    rows = []
    for index, item in enumerate(items, start=1):
        priority = item["priority"]
        evidence = item.get("evidence", "")
        evidence_html = (f"<div class='evidence'>{esc(evidence)}</div>"
                         if evidence else "")
        sources = item.get("evidence_sources") or []
        if sources:
            hits = "".join(
                f"<div class='cand'>{esc(src.get('snippet'))} "
                f"<span class='verdict'>· {esc(src.get('source'))} · {src.get('score')}</span></div>"
                for src in sources)
            evidence_html += f"""
          <div class='reread'>
            <div>
              <div class='reread-label'>009 证据检索（只引用，不判分）</div>
              {hits}
            </div>
          </div>"""
        elif item.get("evidence_low"):
            evidence_html += "<div class='evidence'>009 证据检索：无足够证据</div>"
        ecf = item.get("ecf") or {}
        ecf_html = ""
        if ecf.get("prerequisites"):
            review = ecf.get("review") or {}
            review_text = f" · 审查：{review.get('status')}" if review.get("status") else ""
            chain = "；".join(
                f"{esc(p['unit'])} [{esc(p['status'])}] {esc(p.get('title',''))[:70]}"
                for p in ecf["prerequisites"])
            ecf_html = f"""
          <div class='reread ecf'>
            <div>
              <div class='reread-label'>ECF 候选（{esc(ecf.get('confidence'))}{esc(review_text)}）</div>
              <div class='cand'>上游：{chain}</div>
              <div class='verdict'>上游未 met，先不直接判错；交人审确认是否沿用{esc(' · ' + review.get('reason','') if review.get('reason') else '')}</div>
            </div>
          </div>"""
        manual = item.get("manual_evidence") or {}
        manual_html = ""
        if manual.get("candidates"):
            candidates = "；".join(esc(candidate) for candidate in manual["candidates"])
            crop = manual.get("crop", "")
            crop_html = (f"<img loading='lazy' src='manual_evidence_pages/{esc(crop)}' alt=''>"
                         if crop else "")
            manual_html = f"""
          <div class='reread manual'>
            {crop_html}
            <div>
              <div class='reread-label'>4B 证据定位（manual）</div>
              <div class='cand'>{candidates}</div>
              <div class='verdict'>只作证据，不判分 · 类型 {esc(manual.get('evidence_type'))}</div>
            </div>
          </div>"""
        reread = item.get("reread") or {}
        reread_html = ""
        if reread.get("candidates"):
            candidates = "；".join(esc(candidate) for candidate in reread["candidates"])
            verdicts = "；".join(
                f"{esc(v['outcome'])}: {esc(str(v['candidate']))[:70]}"
                for v in reread.get("verdicts", []))
            crop = reread.get("crop", "")
            crop_html = (f"<img loading='lazy' src='reread_round2_pages/{esc(crop)}' alt=''>"
                         if crop else "")
            reread_html = f"""
          <div class='reread'>
            {crop_html}
            <div>
              <div class='reread-label'>4B 重读候选</div>
              <div class='cand'>{candidates}</div>
              <div class='verdict'>CAS：{verdicts or '无判定'} · 期望 {esc(reread.get('expected'))}</div>
            </div>
          </div>"""
        rows.append(f"""
        <article class="row" data-priority="{esc(priority)}"
                 data-search="{esc((item.get('rubric_id','') + ' ' + item.get('unit','') + ' ' + item.get('title','') + ' ' + item.get('prompt','')).lower())}">
          <div class="row-head">
            <span class="num">{index:03d}</span>
            <span class="where">{esc(item.get('rubric_id'))} · {esc(item.get('unit'))}</span>
            <span class="page">{esc(item.get('page'))}</span>
            <span class="kind">{esc(item.get('kind'))}</span>
            <span class="priority {esc(priority)}">{esc(PRIORITY_LABEL.get(priority, priority))}</span>
            <label class="done"><input type="checkbox" data-id="{esc(item.get('task_id'))}/{esc(item.get('unit'))}"> 已处理</label>
          </div>
          <div class="title">{esc(item.get('title'))}</div>
          <div class="prompt">{esc(item.get('prompt'))}</div>
          {evidence_html}
          {reread_html}
          {manual_html}
          {ecf_html}
        </article>""")

    summary = " · ".join(f"{counts.get(key, 0)} {label}"
                         for key, label in PRIORITY_LABEL.items())
    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>复核队列</title>
<style>
  :root {{
    --bg: #f5f6f8; --surface: #ffffff; --text: #1c1c1e; --muted: #6e6e73;
    --line: rgba(60,60,67,.12); --accent: #0a84ff; --warn: #a35a00;
    --danger: #c62828; --missing: #5f6368;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--bg); color: var(--text);
         font: 15px/1.55 -apple-system, BlinkMacSystemFont, "SF Pro Text", "PingFang SC", sans-serif; }}
  .wrap {{ max-width: 980px; margin: 0 auto; padding: 28px 22px 80px; }}
  h1 {{ font-size: 24px; font-weight: 650; margin: 0 0 4px; letter-spacing: .2px; }}
  .summary {{ color: var(--muted); font-size: 13px; margin-bottom: 18px; }}
  .toolbar {{ position: sticky; top: 0; z-index: 2; background: var(--bg);
              display: flex; gap: 10px; flex-wrap: wrap; align-items: center;
              padding: 10px 0 14px; border-bottom: 1px solid var(--line); margin-bottom: 14px; }}
  .filters {{ display: flex; gap: 6px; }}
  .filters button {{ border: 1px solid var(--line); background: var(--surface);
                     color: var(--text); border-radius: 8px; padding: 7px 12px;
                     font-size: 13px; cursor: pointer; }}
  .filters button.active {{ border-color: var(--accent); color: var(--accent); }}
  input[type="search"] {{ flex: 1; min-width: 180px; border: 1px solid var(--line);
                          border-radius: 8px; padding: 8px 11px; font-size: 13px;
                          background: var(--surface); color: var(--text); }}
  .hide-done {{ font-size: 13px; color: var(--muted); display: flex; gap: 6px; align-items: center; }}
  .overview {{ margin: 10px 0 22px; }}
  .overview h2 {{ font-size: 16px; font-weight: 600; margin: 0 0 10px; }}
  .stats {{ display: flex; gap: 26px; flex-wrap: wrap; margin-bottom: 12px; }}
  .stats div {{ display: flex; align-items: baseline; gap: 6px; }}
  .stat-n {{ font-size: 22px; font-weight: 650; font-variant-numeric: tabular-nums; }}
  .stat-l {{ font-size: 12px; color: var(--muted); }}
  .qtable {{ width: 100%; border-collapse: collapse; background: var(--surface);
             border: 1px solid var(--line); border-radius: 10px; overflow: hidden;
             font-size: 13px; margin-bottom: 10px; }}
  .qtable th, .qtable td {{ padding: 8px 10px; border-bottom: 1px solid var(--line); text-align: left; }}
  .qtable th {{ font-weight: 500; color: var(--muted); font-size: 12px; }}
  .qtable tr:last-child td {{ border-bottom: 0; }}
  .qtable .n {{ text-align: right; font-variant-numeric: tabular-nums; }}
  details summary {{ cursor: pointer; font-size: 13px; color: var(--muted); margin: 6px 0 10px; }}
  .parttable td:first-child {{ font-size: 12px; color: var(--muted); }}
  .row {{ background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
          padding: 14px 16px 12px; margin-bottom: 10px; }}
  .row.done {{ opacity: .45; }}
  .row-head {{ display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }}
  .num {{ font-variant-numeric: tabular-nums; color: var(--muted); font-size: 12px; }}
  .where {{ font-size: 12px; color: var(--muted); letter-spacing: .2px; }}
  .page {{ font-size: 12px; color: var(--muted); }}
  .kind {{ font-size: 11px; color: var(--muted); border: 1px solid var(--line);
           border-radius: 4px; padding: 1px 5px; }}
  .priority {{ margin-left: auto; font-size: 12px; font-weight: 600; }}
  .priority.needsReview {{ color: var(--warn); }}
  .priority.wrong {{ color: var(--danger); }}
  .priority.missingEvidence {{ color: var(--missing); }}
  .done {{ font-size: 12px; color: var(--muted); display: flex; gap: 5px; align-items: center; }}
  .title {{ margin-top: 7px; font-size: 14px; }}
  .prompt {{ margin-top: 4px; font-size: 13px; color: var(--muted); }}
  .evidence {{ margin-top: 8px; font: 12px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace;
               color: #3a3a3c; background: rgba(120,120,128,.08); border-radius: 7px;
               padding: 7px 9px; white-space: pre-wrap; word-break: break-word; }}
  .reread {{ display: flex; gap: 12px; margin-top: 10px; padding: 9px; border: 1px dashed var(--line);
             border-radius: 8px; background: rgba(10,132,255,.03); }}
  .reread img {{ width: 170px; height: auto; border-radius: 5px; border: 1px solid var(--line); flex: none; }}
  .reread-label {{ font-size: 11px; color: var(--accent); font-weight: 600; letter-spacing: .3px; }}
  .cand {{ font: 12px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; margin-top: 3px;
           word-break: break-word; }}
  .verdict {{ font-size: 12px; color: var(--muted); margin-top: 4px; }}
  .empty {{ color: var(--muted); text-align: center; padding: 40px 0; font-size: 13px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>复核队列</h1>
  <div class="summary">{esc(summary)}</div>
  {part_overview(part_report_path)}
  <div class="toolbar">
    <div class="filters">
      <button data-filter="all" class="active">全部 {len(items)}</button>
      <button data-filter="needsReview">待复核 {counts.get("needsReview", 0)}</button>
      <button data-filter="wrong">判错 {counts.get("wrong", 0)}</button>
      <button data-filter="missingEvidence">缺证据 {counts.get("missingEvidence", 0)}</button>
    </div>
    <input type="search" id="search" placeholder="搜索题号 / 得分点 / 提示">
    <label class="hide-done"><input type="checkbox" id="hideDone"> 隐藏已处理</label>
  </div>
  <main id="list">
    {''.join(rows)}
    <div class="empty" id="empty" hidden>没有匹配项</div>
  </main>
</div>
<script>
  const rows = Array.from(document.querySelectorAll('.row'));
  const search = document.getElementById('search');
  const hideDone = document.getElementById('hideDone');
  const empty = document.getElementById('empty');
  let filter = 'all';
  const key = 'frq-review-done-v1';
  const done = new Set(JSON.parse(localStorage.getItem(key) || '[]'));

  document.querySelectorAll('.done input').forEach(box => {{
    const id = box.dataset.id;
    if (done.has(id)) {{ box.checked = true; box.closest('.row').classList.add('done'); }}
    box.addEventListener('change', () => {{
      if (box.checked) done.add(id); else done.delete(id);
      box.closest('.row').classList.toggle('done', box.checked);
      localStorage.setItem(key, JSON.stringify([...done]));
      apply();
    }});
  }});

  function apply() {{
    const q = search.value.trim().toLowerCase();
    let visible = 0;
    rows.forEach(row => {{
      const okFilter = filter === 'all' || row.dataset.priority === filter;
      const okSearch = !q || row.dataset.search.includes(q);
      const okDone = !hideDone.checked || !row.classList.contains('done');
      const show = okFilter && okSearch && okDone;
      row.hidden = !show;
      if (show) visible += 1;
    }});
    empty.hidden = visible !== 0;
  }}
  document.querySelectorAll('.filters button').forEach(button => {{
    button.addEventListener('click', () => {{
      filter = button.dataset.filter;
      document.querySelectorAll('.filters button').forEach(b => b.classList.remove('active'));
      button.classList.add('active');
      apply();
    }});
  }});
  search.addEventListener('input', apply);
  hideDone.addEventListener('change', apply);
</script>
</body>
</html>"""
    out_path.write_text(page, encoding="utf-8")
    print(f"wrote {out_path} ({len(items)} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
