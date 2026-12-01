#!/usr/bin/env python3
"""渲染 ECF 计分预览：基线 vs 3 条 confirmed 计入后的变体。"""
from __future__ import annotations

import html
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
FLAG = {"fully_verified": "完全验证", "has_wrong": "含判错",
        "needs_review": "待复核", "missing_evidence": "缺证据"}


def esc(value) -> str:
    return html.escape(str(value or ""))


def sample_index(report: list[dict]) -> dict[str, int]:
    grouped = defaultdict(list)
    for row in report:
        question, part = row["rubric_id"].rsplit("-", 1)
        half = "AB" if part in ("A", "B") else "CD"
        grouped[(question, half)].append(row)
    index = {}
    for rows in grouped.values():
        pages = sorted({row["page"] for row in rows},
                       key=lambda page: int(re.search(r"-p(\d+)\.png$", page).group(1)))
        page_index = {page: position for position, page in enumerate(pages, start=1)}
        for row in rows:
            index[row["task_id"]] = page_index[row["page"]]
    return index


def main() -> int:
    summary = json.loads((OUT / "real_ocr_summary_ecf.json").read_text(encoding="utf-8"))
    report = json.loads((OUT / "real_ocr_report_ecf.json").read_text(encoding="utf-8"))
    baseline_parts = {item["task_id"]: item for item in
                      json.loads((OUT / "part_report_final.json").read_text(encoding="utf-8"))["parts"]}
    adjusted_parts = {item["task_id"]: item for item in
                      json.loads((OUT / "part_report_ecf.json").read_text(encoding="utf-8"))["parts"]}
    decisions = json.loads((OUT / "ecf_review_decisions_20261130.json").read_text(encoding="utf-8"))["decisions"]
    review_counts = defaultdict(int)
    for decision in decisions.values():
        review_counts[decision["status"]] += 1
    official_explicit = summary.get("official_explicit_applied", 0)
    inferred = summary.get("by_basis", {}).get("reviewer_inferred", 0)
    samples = sample_index(report)

    change_rows = []
    affected_tasks = []
    for item in summary["changes"]:
        if item["task_id"] not in affected_tasks:
            affected_tasks.append(item["task_id"])
        upstream = "；".join(f"{esc(p['unit'])} [{esc(p['status'])}]"
                            for p in item["prerequisites"])
        basis = "官方明示" if item.get("basis") == "official_explicit" else "评审推断"
        change_rows.append(f"""
        <tr><td>{esc(item['rubric_id'])}<span class="sub">{esc(item['page'])}</span></td>
          <td class="n">样卷 {samples.get(item['task_id'], '—')}</td>
          <td>{esc(item['unit'])}<span class="sub">{esc(item['title'])}</span></td>
          <td><span class="from">{esc(item['before']['status'])}</span> → <b>met</b></td>
          <td>{upstream}</td>
          <td>{basis}；{esc(item['reason'])}</td></tr>""")

    page_rows = []
    for task_id in affected_tasks:
        before = baseline_parts[task_id]
        after = adjusted_parts[task_id]
        page_rows.append(f"""
        <tr><td>{esc(before['rubric_id'])}<span class="sub">{esc(before['page'])}</span></td>
          <td class="n">{before['verified_points']:.0f} → <b>{after['verified_points']:.0f}</b>
            <span class="sub">/ {before['points_total']:.0f}</span></td>
          <td class="n">{before['wrong_points']:.0f} → <b>{after['wrong_points']:.0f}</b></td>
          <td class="n">{before['score_low']:.0f} → <b>{after['score_low']:.0f}</b></td>
          <td>{esc(' · '.join(FLAG.get(flag, flag) for flag in before['flags']))}</td></tr>""")

    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ECF 计分预览</title>
<style>
:root{{--bg:#f5f6f8;--surface:#fff;--text:#1c1c1e;--muted:#6e6e73;--line:rgba(60,60,67,.12);
--accent:#0a84ff;--good:#1f7a3f;--bad:#c62828}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
.wrap{{max-width:1080px;margin:0 auto;padding:32px 22px 80px}}
h1{{font-size:25px;font-weight:650;margin:0 0 4px;letter-spacing:-.01em}}
.lead{{color:var(--muted);font-size:13px;margin-bottom:20px}}
.stats{{display:flex;gap:34px;margin:10px 0 22px;flex-wrap:wrap}}
.stat b{{font-size:27px;font-weight:650;font-variant-numeric:tabular-nums}}
.stat span{{display:block;font-size:12px;color:var(--muted);margin-top:1px}}
.delta{{font-size:12px;color:var(--good);margin-left:5px;font-variant-numeric:tabular-nums}}
.note{{background:#fff8e6;border:1px solid #f0d9a8;border-radius:10px;padding:11px 13px;
font-size:13px;margin:14px 0 22px}}
h2{{font-size:16px;margin:24px 0 10px;font-weight:600}}
table{{width:100%;border-collapse:collapse;background:var(--surface);border:1px solid var(--line);
border-radius:10px;overflow:hidden;font-size:13px;margin-bottom:10px}}
th,td{{padding:9px 11px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{color:var(--muted);font-weight:500;font-size:12px}} tr:last-child td{{border-bottom:0}}
.n{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
.sub{{display:block;color:var(--muted);font-size:11px;font-weight:400;margin-top:2px}}
.from{{color:var(--bad)}} .ok{{color:var(--good)}}
.links{{margin-top:18px;font-size:13px}} .links a{{color:var(--accent);text-decoration:none;margin-right:18px}}
.foot{{color:var(--muted);font-size:12px;margin-top:8px}}
</style></head><body><div class="wrap">
<h1>ECF 计分预览</h1>
<div class="lead">3 条评审推断 ECF 计入后的变体；基线报告不改。</div>
<div class="stats">
  <div class="stat"><b>{summary['adjusted']['unit_status']['met']}</b>
    <span>met（{summary['baseline']['unit_status']['met']} → {summary['adjusted']['unit_status']['met']}，推断）</span></div>
  <div class="stat"><b>{summary['adjusted']['unit_status']['wrong']}</b><span>wrong</span></div>
  <div class="stat"><b>{summary['adjusted']['unit_status']['needsHuman']}</b><span>needsHuman</span></div>
  <div class="stat"><b>{summary['adjusted']['points']['verified']:.0f}/{summary['adjusted']['points']['total']:.0f}</b><span>已验证分</span></div>
  <div class="stat"><b>{summary['adjusted']['met_rate']*100:.1f}%</b><span>met 率</span></div>
</div>
<div class="note">基线 122 met / 48 wrong / 22 needsHuman。官方评分标准明示的 ECF 为
<b>{official_explicit}</b> 条；本页另计入 <b>{inferred}</b> 条评审推断的 confirmed——3 条评分点原文
均未明示 ECF，只按“错误值/错误区间一致”推断。因此这是推断上限，不是正式口径。
另 {review_counts['rejected']} 条 rejected、{review_counts['needsHuman']} 条证据不足，均不计分。
两条受影响页面仍各有一个上游判错点，所以页面证书仍是 partial，证书总数不变。</div>
<h2>改判明细</h2>
<table><thead><tr><th>page / part</th><th>样卷</th><th>评分点</th><th>状态</th><th>ECF 上游</th><th>依据</th></tr></thead>
<tbody>{''.join(change_rows)}</tbody></table>
<h2>受影响页面</h2>
<table><thead><tr><th>page / part</th><th>已验证</th><th>判错分</th><th>低值</th><th>flags</th></tr></thead>
<tbody>{''.join(page_rows)}</tbody></table>
<div class="links">
  <a href="frq_grading_report_20261130.html">基线评分报告</a>
  <a href="ecf_review_20261130.html">ECF 逐条审查</a>
  <a href="ecf_candidates_20261130.html">ECF 候选</a>
</div>
<div class="foot">分数为 rubric-as-code 推断，不是官方 AP 分数；3 条 ECF 均为评审推断，正式判分需教师签核。</div>
</div></body></html>"""
    path = OUT / "frq_grading_report_ecf.html"
    path.write_text(page, encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
