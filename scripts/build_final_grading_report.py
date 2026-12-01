#!/usr/bin/env python3
"""渲染最终样卷判分报告（离线 HTML）。"""
from __future__ import annotations

import html
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def esc(value) -> str:
    return html.escape(str(value or ""))


FLAG = {
    "fully_verified": "完全验证",
    "has_wrong": "含判错",
    "needs_review": "待复核",
    "missing_evidence": "缺证据",
}


def main() -> int:
    part = json.loads((OUT / "part_report_final.json").read_text(encoding="utf-8"))
    summary = part["summary"]
    units = json.loads((OUT / "real_ocr_summary_final.json").read_text(encoding="utf-8"))
    ecf_path = OUT / "ecf_candidates_2025.json"
    ecf = json.loads(ecf_path.read_text(encoding="utf-8"))["summary"] if ecf_path.exists() else {"candidates": 0}
    review_path = OUT / "ecf_review_decisions_20261130.json"
    ecf_review = {}
    if review_path.exists():
        for item in json.loads(review_path.read_text(encoding="utf-8"))["decisions"].values():
            ecf_review[item["status"]] = ecf_review.get(item["status"], 0) + 1
    queue_path = OUT / "review_queue_final.json"
    queue_count = len(json.loads(queue_path.read_text(encoding="utf-8"))) if queue_path.exists() else 0
    ecf_preview = OUT / "frq_grading_report_ecf.html"
    ecf_preview_link = (f"<a href=\"{ecf_preview.name}\">ECF 计分预览（{ecf_review.get('confirmed', 0)} 条评审推断）</a>"
                        if ecf_preview.exists() else "")
    # 同一学生的 A/B 页与 C/D 页按页号排序后配对
    grouped = defaultdict(list)
    for item in part["parts"]:
        question, part_id = item["rubric_id"].rsplit("-", 1)
        half = "AB" if part_id in ("A", "B") else "CD"
        grouped[(question, half)].append(item)
    sample_index = {}
    for rows in grouped.values():
        pages = sorted({row["page"] for row in rows},
                       key=lambda page: int(re.search(r"-p(\d+)\.png$", page).group(1)))
        page_index = {page: index for index, page in enumerate(pages)}
        for row in rows:
            sample_index[row["task_id"]] = page_index[row["page"]]
    sample_scores = defaultdict(lambda: {"points": 0.0, "verified": 0.0,
                                         "low": 0.0, "high": 0.0, "pages": 0})
    for item in part["parts"]:
        key = (item["question"], sample_index[item["task_id"]])
        bucket = sample_scores[key]
        bucket["points"] += item["points_total"]
        bucket["verified"] += item["verified_points"]
        bucket["low"] += item["score_low"]
        bucket["high"] += item["score_high"]
        bucket["pages"] += 1
    sample_rows = []
    for question in summary["questions"]:
        cells = []
        for index in range(3):
            bucket = sample_scores.get((question, index))
            if bucket is None:
                cells.append("<td class='n'>—</td>")
            else:
                cells.append(f"<td class='n'>{bucket['verified']:.0f}/{bucket['points']:.0f}"
                             f"<span class='range'>（{bucket['low']:.0f}–{bucket['high']:.0f}）</span></td>")
        sample_rows.append(f"<tr><td>{esc(question)}</td>{''.join(cells)}</tr>")

    q_rows = []
    for key, bucket in summary["questions"].items():
        q_rows.append(f"""
        <tr><td>{esc(key)}</td><td class="n">{bucket['pages']}</td>
          <td class="n">{bucket['points_total']:.0f}</td>
          <td class="n"><b>{bucket['verified_points']:.0f}</b></td>
          <td class="n">{bucket['review_points']:.0f}</td>
          <td class="n">{bucket['wrong_points']:.0f}</td>
          <td class="n">{bucket['missing_points']:.0f}</td>
          <td class="n">{bucket['verified_rate']*100:.0f}%</td></tr>""")
    page_rows = []
    for item in sorted(part["parts"], key=lambda x: (x["question"], x["rubric_id"], x["page"])):
        flags = " · ".join(FLAG.get(flag, flag) for flag in item["flags"])
        page_rows.append(f"""
        <tr><td>{esc(item['rubric_id'])}</td><td>{esc(item['page'])}</td>
          <td class="n">{item['score_low']:.0f}–{item['score_high']:.0f} / {item['points_total']:.0f}</td>
          <td class="n">{item['verified_points']:.0f}</td>
          <td class="n">{item['review_points']:.0f}</td>
          <td class="n">{item['wrong_points']:.0f}</td>
          <td>{esc(flags)}</td></tr>""")
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>FRQ 判分报告</title>
<style>
:root{{--bg:#f5f6f8;--surface:#fff;--text:#1c1c1e;--muted:#6e6e73;--line:rgba(60,60,67,.12);--accent:#0a84ff}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
.wrap{{max-width:1020px;margin:0 auto;padding:30px 22px 80px}}
h1{{font-size:24px;font-weight:650;margin:0 0 4px}} .sub{{color:var(--muted);font-size:13px;margin-bottom:18px}}
.stats{{display:flex;gap:24px;margin:12px 0 20px;flex-wrap:wrap}} .stat b{{font-size:24px;font-variant-numeric:tabular-nums}}
.stat span{{display:block;font-size:12px;color:var(--muted)}}
table{{width:100%;border-collapse:collapse;background:var(--surface);border:1px solid var(--line);
border-radius:10px;overflow:hidden;font-size:13px;margin-bottom:22px}}
th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left}}
th{{color:var(--muted);font-weight:500;font-size:12px}} tr:last-child td{{border-bottom:0}}
.n{{text-align:right;font-variant-numeric:tabular-nums}}
h2{{font-size:16px;margin:22px 0 10px}} .note{{background:#fff8e6;border:1px solid #f0d9a8;border-radius:10px;
padding:11px 13px;font-size:13px;margin:14px 0}} .links a{{color:var(--accent);margin-right:16px}}
</style></head><body><div class="wrap">
<h1>FRQ 判分报告</h1>
<div class="sub">2023–2025 样卷 · 87 页 · 确定性验证 + 人工证据复核</div>
<div class="stats">
  <div class="stat"><b>{units['unit_status'].get('met', 0)}</b><span>met</span></div>
  <div class="stat"><b>{units['unit_status'].get('wrong', 0)}</b><span>wrong</span></div>
  <div class="stat"><b>{units['unit_status'].get('needsHuman', 0)}</b><span>needsHuman</span></div>
  <div class="stat"><b>{units['unit_status'].get('notShown', 0)}</b><span>notShown</span></div>
  <div class="stat"><b>{summary['fully_verified_pages']}</b><span>完全验证页</span></div>
  <div class="stat"><b>{units['intervention_rate']*100:.0f}%</b><span>介入率</span></div>
</div>
<div class="note">分数区间：低值 = 已验证得分；高值 = 总分 − 判错。manual {units['manual_unit_status'].get('met', 0)}/{sum(units['manual_unit_status'].values())} 已由人审 met，但仍是
human_review，不是确定性验证器；这不是官方 AP 分数。当前另有 <b>{ecf.get('candidates', 0)}</b> 条 ECF 候选
（显式 {ecf.get('by_confidence', {}).get('explicit', 0)} / 结构 {ecf.get('by_confidence', {}).get('structural', 0)}）；
已审 {sum(ecf_review.values())} 条：成立 {ecf_review.get('confirmed', 0)} / 不成立 {ecf_review.get('rejected', 0)} / 证据不足 {ecf_review.get('needsHuman', 0)}；confirmed 3 条均为评审推断，只进预览，不改本报告。</div>
<h2>样卷分数</h2>
<table><thead><tr><th>题组</th><th>样卷 1</th><th>样卷 2</th><th>样卷 3</th></tr></thead>
<tbody>{''.join(sample_rows)}</tbody></table>
<div class="sub">每格为 已验证/总分（分数区间）；同一学生的 A/B 页与 C/D 页配对。</div>
<h2>题组</h2>
<table><thead><tr><th>题组</th><th>页</th><th>总分</th><th>已验证</th><th>待复核</th><th>判错</th><th>缺证据</th><th>验证率</th></tr></thead>
<tbody>{''.join(q_rows)}</tbody></table>
<h2>逐页</h2>
<table><thead><tr><th>part</th><th>页</th><th>分数区间</th><th>已验证</th><th>待复核</th><th>判错</th><th>状态</th></tr></thead>
<tbody>{''.join(page_rows)}</tbody></table>
<div class="links">
  <a href="review_queue_final.html">复核队列（{queue_count} 条）</a>
  <a href="manual_review_20261130.html">manual 证据卡复核（71 条）</a>
  <a href="ecf_candidates_20261130.html">ECF 候选（{ecf.get('candidates', 0)} 条）</a>
  <a href="ecf_review_20261130.html">ECF 逐条审查</a>
  {ecf_preview_link}
</div>
</div></body></html>"""
    path = OUT / "frq_grading_report_20261130.html"
    path.write_text(page, encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
