#!/usr/bin/env python3
"""013：manual claim 复核工作台（只读，不改分数/证书）。

输入：final v12 人审报告、009 证据检索、rubric 定义。
输出：manual_claim_review.json + manual_claim_review.html（离线单文件）。
"""
from __future__ import annotations

import html
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "train/eval/private"
BASE = PRIVATE / "rubric_as_code_20261129"
REPORT = BASE / "real_ocr_report_final_v12.json"
EVIDENCE = BASE / "evidence_retrieval_20261202/evidence_retrieval.json"
RUBRICS = (PRIVATE / "rubrics_v2.json", PRIVATE / "rubrics_v2_2025.json")
OUT_DIR = BASE / "manual_claim_20261202"

STATUS_CN = {
    "met": "已给分",
    "wrong": "未给分",
    "needsHuman": "待人工",
    "partial": "部分",
}


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def load_rubrics(paths: tuple[Path, ...]) -> dict[tuple[str, str], dict]:
    """(rubric_id, unit_id) -> 文件 / 任务 / unit 定义。"""
    index: dict[tuple[str, str], dict] = {}
    for path in paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        for task in data["tasks"]:
            for unit in task["units"]:
                index[(task["taskId"], unit["id"])] = {
                    "file": rel(path),
                    "task": task,
                    "unit": unit,
                }
    return index


def focus_hint(spec: dict) -> str:
    """按 rubric compileNote 给出该点该看什么；顺序即优先级。"""
    note = spec.get("compileNote") or ""
    if "论证" in note or "语义" in note:
        return "看过程文字：论证/理由/条件是否成立"
    if "单位" in note:
        return "看最终答案：数值与单位写法是否完整正确"
    if "ECF" in note or "沿用" in note or "导入" in note:
        return "看是否可沿用上游部分的一致值（ECF），并核对一致性"
    if "支撑过程" in note or "前置" in note:
        return "看答案及其支撑过程是否满足前置条件"
    if any(k in note for k in ("数值", "表达式", "式子", "展开式", "结构", "FTC")):
        return "看过程书写：对应式子/表达式是否出现且正确"
    return "看过程书写是否符合该评分点要求"


def suggested_prompt(row: dict, spec: dict, evidence: list[dict]) -> str:
    """给老师看的一句话复核提示；低证据时明确要求回整页。"""
    title = (spec.get("title") or "").strip()
    prefix = f"{spec.get('id', '')} "
    if prefix.strip() and title.startswith(prefix):
        title = title[len(prefix):]
    points = spec.get("points", "")
    tail = (
        "自动证据不足，请回整页原文人工核对。"
        if not evidence
        else f"009 已给出 {len(evidence)} 条页面片段，请核对是否足以支撑该点。"
    )
    return (
        f"第 {row['page']} 页（{row['rubric_id']}）：{focus_hint(spec)}；"
        f"评分点「{title}」，{points} 分；{tail}"
    )


def build_items(report: list[dict], evidence_data: dict, rubrics: dict) -> list[dict]:
    ev_by = {(t["task_id"], t["unit"]): t for t in evidence_data["targets"]}
    items: list[dict] = []
    missing: list[str] = []
    for row in report:
        for unit in row.get("actual", {}).get("units", []):
            if unit.get("kind") != "manual":
                continue
            key = (row["task_id"], unit["unit"])
            target = ev_by.get(key)
            if target is None:
                missing.append(f"{key[0]}/{key[1]}")
                continue
            spec_entry = rubrics.get((row["rubric_id"], unit["unit"]))
            if spec_entry is None:
                raise SystemExit(f"rubric 缺定义：{row['rubric_id']}/{unit['unit']}")
            spec = spec_entry["unit"]
            evidence = [
                {
                    "snippet": e.get("snippet", ""),
                    "source": e.get("source", ""),
                    "score": e.get("score"),
                    "text": e.get("text", ""),
                }
                for e in target.get("evidence", [])
            ]
            items.append({
                "task_id": row["task_id"],
                "page": row["page"],
                "rubric_id": row["rubric_id"],
                "unit": unit["unit"],
                "status": unit.get("status", ""),
                "title": unit.get("title", ""),
                "rubric_source": target.get("rubric_source", ""),
                "rubric_file": spec_entry["file"],
                "rubric_task_title": spec_entry["task"].get("title", ""),
                "rubric_points": spec.get("points"),
                "evidence_sources": evidence,
                "low_evidence": bool(target.get("low_evidence")),
                "suggested_prompt": suggested_prompt(row, spec, evidence),
            })
    if missing:
        raise SystemExit(f"009 缺 target：{missing[:5]}（共 {len(missing)}）")
    return items


def fmt_score(score) -> str:
    if isinstance(score, float):
        return f"{score:g}"
    return str(score)


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def evidence_html(item: dict) -> str:
    if not item["evidence_sources"]:
        return '<div class="lowbox">低证据：009 无足够证据（不硬编引用）</div>'
    blocks = []
    for ev in item["evidence_sources"]:
        body = ev.get("text") or ev.get("snippet") or ""
        if len(body) > 320:
            body = body[:320] + "…"
        blocks.append(
            '<div class="ev">'
            f'<div class="srcline">{esc(ev.get("source"))} · score {esc(fmt_score(ev.get("score")))}</div>'
            f'<div class="snippet">{esc(body)}</div>'
            "</div>"
        )
    return "".join(blocks)


CSS = """
:root{color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:#f4f6f8;color:#1c2430;font:14px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB",sans-serif}
header{max-width:1180px;margin:0 auto;padding:28px 18px 8px}
h1{font-size:22px;margin:0 0 10px;letter-spacing:.2px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}
.chip{display:inline-block;padding:3px 10px;border-radius:999px;background:#e9edf2;color:#334155;font-size:12px}
.chip.warn{background:#fff1d6;color:#8a5300}
.chip.ok{background:#e6f6ec;color:#17663a}
.readonly{margin:0 0 14px;color:#64748b;font-size:12px}
.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center;background:#fff;border:1px solid #e2e7ed;border-radius:12px;padding:10px 12px}
.controls input[type=search]{flex:1 1 260px;min-width:200px;padding:7px 10px;border:1px solid #d7dee7;border-radius:8px;font:inherit;background:#fbfcfe}
.controls label{font-size:13px;color:#475569;white-space:nowrap}
.controls select{padding:7px 8px;border:1px solid #d7dee7;border-radius:8px;font:inherit;background:#fbfcfe}
#count{font-size:12px;color:#64748b;margin-left:auto}
.page-nav{max-width:1180px;margin:12px auto 0;padding:0 18px;display:flex;flex-wrap:wrap;gap:6px 8px}
.page-nav a{font:11px ui-monospace,Menlo,monospace;color:#3b5b7a;text-decoration:none;background:#e9eff6;border-radius:6px;padding:2px 7px}
.page-nav a:hover{background:#dbe7f3}
main{max-width:1180px;margin:0 auto;padding:0 18px 48px}
section.page{background:#fff;border:1px solid #e2e7ed;border-radius:12px;margin:14px 0;padding:14px 16px}
section.page h2{font-size:16px;margin:0 0 10px;display:flex;align-items:baseline;gap:10px}
section.page h2 .meta{font-size:12px;color:#64748b;font-weight:400}
.table-wrap{overflow-x:auto}
table{width:100%;min-width:960px;border-collapse:collapse;table-layout:fixed}
th,td{padding:9px 10px;border-top:1px solid #edf1f5;vertical-align:top;text-align:left}
th{font-size:12px;color:#52606d;background:#f7f9fb;border-top:0;font-weight:600}
td{font-size:13px}
tr.low td:first-child{box-shadow:inset 3px 0 0 #d99a00}
td.unit .uid{font:600 13px ui-monospace,Menlo,monospace;margin-right:6px}
td.unit .ttl{color:#1c2430;margin-top:3px}
.status{display:inline-block;padding:2px 8px;border-radius:999px;font-size:12px;white-space:nowrap}
.status.met{background:#e6f6ec;color:#17663a}
.status.wrong{background:#fdecec;color:#a12b2b}
.status.needsHuman{background:#fff1d6;color:#8a5300}
.status.partial{background:#eaf0fb;color:#37548a}
.statuscode{display:block;font:11px ui-monospace,Menlo,monospace;color:#94a3b8;margin-top:4px}
.warnbadge{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:999px;background:#fff1d6;color:#8a5300;font-size:11px;font-weight:600;white-space:nowrap}
td.rubric code{font:12px ui-monospace,Menlo,monospace;color:#274b6d;word-break:break-all}
td.rubric .meta{font-size:11px;color:#64748b;margin-top:4px}
td.rubric .task{font-size:11px;color:#94a3b8;margin-top:4px}
.ev{margin:0 0 8px;padding:8px 9px;background:#f8fafc;border:1px solid #eef2f6;border-radius:8px}
.ev:last-child{margin-bottom:0}
.srcline{font:11px ui-monospace,Menlo,monospace;color:#7b8a9c;word-break:break-all}
.snippet{font:12px/1.55 ui-monospace,Menlo,monospace;color:#1c2430;white-space:pre-wrap;word-break:break-word;margin-top:3px}
.lowbox{background:#fff8e8;color:#8a5300;border:1px solid #f3dfb5;border-radius:8px;padding:8px 9px;font-size:12px}
td.prompt{color:#334155;font-size:12px}
tr[hidden],section[hidden]{display:none}
footer{max-width:1180px;margin:0 auto;padding:0 18px 40px;color:#94a3b8;font-size:11px}
footer code{font-family:ui-monospace,Menlo,monospace}
@media (max-width:720px){header{padding-top:20px}h1{font-size:19px}#count{margin-left:0}}
"""

JS = """
(function(){
  var rows = Array.prototype.slice.call(document.querySelectorAll('tbody tr'));
  var q = document.getElementById('q');
  var low = document.getElementById('low');
  var status = document.getElementById('status');
  var count = document.getElementById('count');
  function apply(){
    var needle = q.value.trim().toLowerCase();
    var onlyLow = low.checked;
    var st = status.value;
    var visible = 0;
    rows.forEach(function(tr){
      var ok = (!needle || tr.getAttribute('data-search').indexOf(needle) >= 0)
        && (!onlyLow || tr.getAttribute('data-low') === '1')
        && (!st || tr.getAttribute('data-status') === st);
      tr.hidden = !ok;
      if (ok) visible++;
    });
    document.querySelectorAll('section.page').forEach(function(sec){
      sec.hidden = !sec.querySelector('tbody tr:not([hidden])');
    });
    count.textContent = '显示 ' + visible + ' / ' + rows.length + ' 条';
  }
  [q, low, status].forEach(function(el){
    el.addEventListener('input', apply);
    el.addEventListener('change', apply);
  });
  apply();
})();
"""


def render_html(items: list[dict], summary: dict, generated_at: str) -> str:
    by_page: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        by_page[item["page"]].append(item)
    page_names = sorted(by_page)
    status_count = Counter(item["status"] for item in items)

    page_links = "".join(
        f'<a href="#page-{index}">{esc(page)}</a>'
        for index, page in enumerate(page_names, start=1)
    )

    sections = []
    for index, page in enumerate(page_names, start=1):
        # 页内展示顺序：待人工优先，其次未给分；低证据在同类内靠前
        page_items = sorted(
            by_page[page],
            key=lambda item: (
                {"needsHuman": 0, "wrong": 1, "met": 2, "partial": 3}.get(item["status"], 9),
                0 if item["low_evidence"] else 1,
            ),
        )
        low_count = sum(1 for item in page_items if item["low_evidence"])
        rows = []
        for item in page_items:
            status = item["status"]
            status_cn = STATUS_CN.get(status, status)
            low_badge = '<span class="warnbadge">低证据</span>' if item["low_evidence"] else ""
            search = " ".join([
                item["task_id"], item["page"], item["rubric_id"], item["unit"],
                item["title"], item["status"], status_cn, item["rubric_source"],
                item["rubric_file"], item["rubric_task_title"],
                item["suggested_prompt"],
                " ".join(e.get("text", "") + " " + e.get("snippet", "") + " " + e.get("source", "")
                         for e in item["evidence_sources"]),
            ]).lower()
            rows.append(
                f'<tr class="{"low" if item["low_evidence"] else ""}"'
                f' data-low="{1 if item["low_evidence"] else 0}"'
                f' data-status="{esc(status)}"'
                f' data-search="{esc(search)}">'
                f'<td class="unit"><span class="uid">{esc(item["unit"])}</span>{low_badge}'
                f'<div class="ttl">{esc(item["title"])}</div></td>'
                f'<td><span class="status {esc(status)}">{esc(status_cn)}</span>'
                f'<span class="statuscode">{esc(status)}</span></td>'
                f'<td class="rubric"><code>{esc(item["rubric_source"])}</code>'
                f'<div class="meta">{esc(item["rubric_file"])} · {esc(item["rubric_points"])} 分</div>'
                f'<div class="task">{esc(item["rubric_task_title"])}</div></td>'
                f'<td>{evidence_html(item)}</td>'
                f'<td class="prompt">{esc(item["suggested_prompt"])}</td>'
                "</tr>"
            )
        sections.append(
            f'<section class="page" id="page-{index}">'
            f'<h2>{esc(page)}<span class="meta">{len(page_items)} 条 · 低证据 {low_count}</span></h2>'
            '<div class="table-wrap"><table>'
            "<thead><tr><th style=\"width:19%\">评分点</th><th style=\"width:8%\">状态</th>"
            "<th style=\"width:21%\">rubric 来源</th><th style=\"width:29%\">009 证据</th>"
            "<th style=\"width:23%\">复核提示</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div></section>"
        )

    chips = [
        f'<span class="chip">{summary["units"]} 条</span>',
        f'<span class="chip">{summary["pages"]} 页</span>',
        f'<span class="chip warn">低证据 {summary["low_evidence"]}</span>',
    ]
    chips += [
        f'<span class="chip">{esc(STATUS_CN.get(status, status))} {count}</span>'
        for status, count in sorted(status_count.items())
    ]
    chips.append('<span class="chip ok">分数未改动</span>')

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Manual Claim 复核工作台 · 013</title>
<style>{CSS}</style>
</head>
<body>
<header>
<h1>Manual Claim 复核工作台</h1>
<div class="chips">{''.join(chips)}</div>
<p class="readonly">只读复核：不参与判分，不改 unit 状态 / certificate / 分数。证据来自 009 检索，低证据请回整页 OCR 原文核对。</p>
<div class="controls">
<input id="q" type="search" placeholder="搜索页面 / 题目 / 评分点 / 证据">
<label><input id="low" type="checkbox"> 只看低证据</label>
<select id="status">
<option value="">全部状态</option>
<option value="met">已给分</option>
<option value="wrong">未给分</option>
<option value="needsHuman">待人工</option>
<option value="partial">部分</option>
</select>
<span id="count"></span>
</div>
</header>
<nav class="page-nav">{page_links}</nav>
<main>{''.join(sections)}</main>
<footer>生成于 {esc(generated_at)} · 输入 <code>{esc(rel(REPORT))}</code> + <code>{esc(rel(EVIDENCE))}</code> · 只读快照</footer>
<script>{JS}</script>
</body>
</html>"""


def main() -> int:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    evidence_data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    rubrics = load_rubrics(RUBRICS)

    items = build_items(report, evidence_data, rubrics)
    summary = {
        "units": len(items),
        "pages": len({item["page"] for item in items}),
        "low_evidence": sum(1 for item in items if item["low_evidence"]),
        "score_changed": False,
    }
    generated_at = datetime.now().astimezone().isoformat(timespec="seconds")
    payload = {
        "generated_at": generated_at,
        "report": rel(REPORT),
        "evidence_retrieval": rel(EVIDENCE),
        "rubric_files": [rel(path) for path in RUBRICS],
        "summary": summary,
        "items": items,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "manual_claim_review.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "manual_claim_review.html").write_text(
        render_html(items, summary, generated_at), encoding="utf-8")

    print(json.dumps({
        "units": summary["units"],
        "pages": summary["pages"],
        "low_evidence": summary["low_evidence"],
        "score_changed": summary["score_changed"],
        "out": rel(OUT_DIR),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
