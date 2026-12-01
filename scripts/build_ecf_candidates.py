#!/usr/bin/env python3
"""ECF 候选层：依赖图上，上游未 met 的下游 wrong/needsHuman 标成候选。"""
from __future__ import annotations

import argparse
import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def esc(value) -> str:
    return html.escape(str(value or ""))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(OUT / "real_ocr_report_final.json"))
    parser.add_argument("--graph", default=str(OUT / "ecf_dependencies_2025.json"))
    parser.add_argument("--out", default=str(OUT / "ecf_candidates_2025.json"))
    parser.add_argument("--html", default=str(OUT / "ecf_candidates_20261130.html"))
    args = parser.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    graph = json.loads(Path(args.graph).read_text(encoding="utf-8"))["edges"]

    # 同一学生的 A/B 页和 C/D 页按页号排序后一一对应
    grouped = defaultdict(list)
    for row in report:
        question, part = row["rubric_id"].rsplit("-", 1)
        half = "AB" if part in ("A", "B") else "CD"
        grouped[(question, half)].append(row)
    sample_index = {}
    for rows in grouped.values():
        pages = sorted({row["page"] for row in rows},
                       key=lambda page: int(re.search(r"-p(\d+)\.png$", page).group(1)))
        page_index = {page: index for index, page in enumerate(pages)}
        for row in rows:
            sample_index[row["task_id"]] = page_index[row["page"]]
    rubric_rows = {(row["rubric_id"], sample_index[row["task_id"]]): row for row in report}

    candidates = []
    skipped_unmapped = 0
    for row in report:
        by_unit = {unit["unit"]: unit for unit in row["actual"]["units"]}
        sample = sample_index[row["task_id"]]
        for edge in graph:
            if not edge["unit"].startswith(row["rubric_id"] + "/"):
                continue
            unit_id = edge["unit"].rsplit("/", 1)[1]
            downstream = by_unit.get(unit_id)
            if downstream is None or downstream["status"] not in ("wrong", "needsHuman", "notShown"):
                continue
            prereqs = []
            for prereq in edge["prerequisites"]:
                prereq_rubric, prereq_id = prereq["unit"].rsplit("/", 1)
                upstream_row = row if prereq_rubric == row["rubric_id"] else rubric_rows.get((prereq_rubric, sample))
                if upstream_row is None:
                    skipped_unmapped += 1
                    continue
                upstream = next((item for item in upstream_row["actual"]["units"]
                                 if item["unit"] == prereq_id), None)
                if upstream is None or upstream["status"] == "met":
                    continue
                prereqs.append({**prereq, "status": upstream["status"],
                                "task_id": upstream_row["task_id"],
                                "title": upstream.get("title", ""),
                                "detail": upstream.get("detail", "")})
            if not prereqs:
                continue
            confidence = "explicit" if any(p["confidence"] == "explicit" for p in prereqs) else "structural"
            candidates.append({
                "task_id": row["task_id"], "rubric_id": row["rubric_id"],
                "page": row.get("page", ""), "unit": unit_id, "sample": sample,
                "kind": downstream["kind"], "status": downstream["status"],
                "title": downstream.get("title", ""), "detail": downstream.get("detail", ""),
                "evidence": downstream.get("evidence", ""),
                "prerequisites": prereqs, "confidence": confidence})
    summary = {"candidates": len(candidates),
               "by_status": dict(Counter(c["status"] for c in candidates)),
               "by_confidence": dict(Counter(c["confidence"] for c in candidates)),
               "skipped_unmapped_prerequisites": skipped_unmapped}
    Path(args.out).write_text(
        json.dumps({"summary": summary, "candidates": candidates}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    rows = []
    for index, item in enumerate(candidates, start=1):
        chain = "；".join(
            f"{esc(p['unit'])} [{esc(p['status'])}] {esc(p['title'])[:80]}" for p in item["prerequisites"])
        rows.append(f"""
        <article class="card">
          <div class="head"><span class="num">{index:02d}</span>
            <b>{esc(item['task_id'])}/{esc(item['unit'])}</b>
            <span class="badge {esc(item['confidence'])}">{esc(item['confidence'])}</span>
            <span class="status">{esc(item['status'])}</span></div>
          <div class="title">{esc(item['title'])}</div>
          <div class="chain">上游：{chain}</div>
          <div class="detail">{esc(item['detail'])}</div>
        </article>""")
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ECF 候选</title>
<style>
:root{{--bg:#f5f6f8;--surface:#fff;--text:#1c1c1e;--muted:#6e6e73;--line:rgba(60,60,67,.12);--accent:#0a84ff}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--text);
font:15px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}}
.wrap{{max-width:1000px;margin:0 auto;padding:30px 22px 80px}}
h1{{font-size:24px;font-weight:650;margin:0 0 4px}} .sub{{color:var(--muted);font-size:13px;margin-bottom:16px}}
.stats{{display:flex;gap:26px;margin:12px 0 20px}} .stat b{{font-size:24px}}
.stat span{{display:block;font-size:12px;color:var(--muted)}}
.card{{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:9px}}
.head{{display:flex;gap:10px;align-items:baseline;font-size:13px}} .num{{color:var(--muted);font-size:12px}}
.badge{{font-size:11px;font-weight:600;border-radius:4px;padding:1px 5px}}
.badge.explicit{{background:#e8f0ff;color:#0a4fbf}} .badge.structural{{background:#f0f0f2;color:#555}}
.status{{margin-left:auto;font-size:12px;color:var(--muted)}}
.title{{font-size:13px;color:var(--muted);margin-top:4px}}
.chain{{font-size:13px;margin-top:6px}} .detail{{font:12px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;
color:var(--muted);margin-top:4px;word-break:break-word}}
</style></head><body><div class="wrap">
<h1>ECF 候选</h1>
<div class="sub">2025 · 上游未 met 时，下游 wrong/needsHuman 先不直接判错</div>
<div class="stats">
  <div class="stat"><b>{summary['candidates']}</b><span>候选</span></div>
  <div class="stat"><b>{summary['by_confidence'].get('explicit',0)}</b><span>显式依赖</span></div>
  <div class="stat"><b>{summary['by_confidence'].get('structural',0)}</b><span>结构依赖</span></div>
  <div class="stat"><b>{summary['by_status'].get('wrong',0)}</b><span>原判错</span></div>
  <div class="stat"><b>{summary['by_status'].get('needsHuman',0)}</b><span>原待人工</span></div>
</div>
{''.join(rows)}
</div></body></html>"""
    Path(args.html).write_text(page, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    print(f"out: {args.out}\nhtml: {args.html}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
