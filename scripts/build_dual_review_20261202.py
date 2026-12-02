#!/usr/bin/env python3
"""014：双评一致性 / 复核工作台（只读审计）。

口径：机器自动判分 vs 人审最终结论的校准，不是双盲双人双评。
只读自动基线、final v12、复核队列、009 证据；不重算分数、不改证书。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "train/eval/private/rubric_as_code_20261129"
STATUSES = ("met", "wrong", "needsHuman")
# notShown 是“页面没出现该评分点”，归 needsHuman 参与矩阵，但在 by_status 单列
NORMALIZE = {"met": "met", "wrong": "wrong", "needsHuman": "needsHuman", "notShown": "needsHuman"}

DISAGREEMENT_FIELDS = [
    "task_id", "page", "unit", "title", "auto", "final", "evidence_source", "evidence_snippet",
]
BLANK_FIELDS = [
    "task_id", "page", "unit", "title", "evidence_source", "evidence_text",
    "reviewer_a", "reviewer_b", "adjudication",
]

CSS = """
body{font:14px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB",sans-serif;
max-width:1280px;margin:32px auto;padding:0 24px;color:#1c2430;background:#f6f7f9}
h1{font-size:26px;margin:0 0 6px}h2{font-size:18px;margin:30px 0 10px}
.sub{color:#5d6b7a;margin:0 0 18px}
.notice{background:#fff4e5;border-left:4px solid #e08a00;padding:12px 14px;border-radius:6px;margin:14px 0}
.cards{display:flex;flex-wrap:wrap;gap:12px;margin:18px 0}
.card{background:white;border:1px solid #e3e7ec;border-radius:8px;padding:12px 16px;min-width:130px}
.card .k{color:#5d6b7a;font-size:12px}.card .v{font-size:22px;font-weight:600;margin-top:2px}
table{width:100%;border-collapse:collapse;background:white;font-size:13px;margin:8px 0 4px}
td,th{padding:7px 9px;border-bottom:1px solid #e3e7ec;text-align:left;vertical-align:top}
th{background:#eef2f6;font-weight:600}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tr.diag td{background:#eaf6ee}
.tot{color:#5d6b7a;font-weight:600}
.badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;background:#eef2f6}
.badge.met{background:#e3f2e8;color:#1e6b37}.badge.wrong{background:#fbe7e7;color:#8f2323}
.badge.warn{background:#fff1d6;color:#8a5a00}
.muted{color:#5d6b7a}.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;
word-break:break-all}.note{font-size:12px;color:#5d6b7a;margin-top:6px}
footer{margin:34px 0 20px;color:#5d6b7a;font-size:12px;border-top:1px solid #e3e7ec;padding-top:12px}
"""


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def clean_text(value) -> str:
    return " ".join(str(value or "").split())


def build_auto_index(report: list) -> dict:
    index = {}
    for row in report:
        for unit in row["actual"]["units"]:
            index[(row["task_id"], unit["unit"])] = {
                "status": unit["status"],
                "title": unit.get("title", ""),
                "page": row.get("page", ""),
            }
    return index


def pick_evidence(entry: dict | None) -> tuple[str, str, str, bool]:
    """009 join：低证据或无证据一律留空，不硬编。"""
    if not entry or entry.get("low_evidence"):
        return "", "", "", True
    items = entry.get("evidence") or []
    if not items:
        return "", "", "", True
    first = items[0]
    return first.get("source", ""), first.get("text", ""), first.get("snippet", ""), False


def cohen_kappa(pairs: list[tuple[str, str]]) -> float:
    """3 类 Cohen's kappa；样本单一类别时无定义，退化为 0。"""
    n = len(pairs)
    if n == 0:
        return 0.0
    observed = sum(1 for a, b in pairs if a == b) / n
    counts_a = Counter(a for a, _ in pairs)
    counts_b = Counter(b for _, b in pairs)
    expected = sum(counts_a[s] * counts_b[s] for s in STATUSES) / (n * n)
    if math.isclose(expected, 1.0, abs_tol=1e-12):
        return 0.0
    return (observed - expected) / (1.0 - expected)


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    # utf-8-sig 方便老师直接用 Excel 打开中文
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def status_badge(status: str) -> str:
    cls = {"met": "met", "wrong": "wrong", "needsHuman": "warn"}.get(status, "")
    return f'<span class="badge {cls}">{html.escape(status)}</span>'


def build_html(summary: dict, matrix: dict, disagreements: list[dict], by_status: dict) -> str:
    labels = matrix["labels"]
    counts = matrix["counts"]
    row_totals = [sum(row) for row in counts]
    col_totals = [sum(counts[i][j] for i in range(len(labels))) for j in range(len(labels))]

    cards = "".join(
        f'<div class="card"><div class="k">{html.escape(k)}</div><div class="v">{v}</div></div>'
        for k, v in [
            ("units", summary["units"]),
            ("agreement", summary["agreement"]),
            ("kappa", summary["kappa"]),
            ("一致 / 不一致", f'{summary["matched"]} / {summary["disagreements"]}'),
            ("复核队列 / 空白表", f'{summary["queue_units"]} / {summary["blank_rows"]}'),
            ("score_changed", str(summary["score_changed"]).lower()),
        ])

    status_rows = "".join(
        f"<tr><td>{html.escape(name)}</td>"
        + "".join(f'<td class="num">{by_status[name].get(s, 0)}</td>' for s in STATUSES)
        + f'<td class="num">{by_status[name].get("notShown", 0)}</td>'
        + f'<td class="num tot">{sum(by_status[name].values())}</td></tr>'
        for name in ("auto_raw", "auto", "final"))

    matrix_rows = []
    for i, auto_status in enumerate(labels):
        cells = []
        for j, final_status in enumerate(labels):
            cls = ' class="num diag"' if i == j else ' class="num"'
            cells.append(f"<td{cls}>{counts[i][j]}</td>")
        matrix_rows.append(
            f"<tr><td>{html.escape(auto_status)}（机器）</td>{''.join(cells)}"
            f'<td class="num tot">{row_totals[i]}</td></tr>')
    matrix_rows.append(
        "<tr><td class=\"tot\">合计（人审）</td>"
        + "".join(f'<td class="num tot">{total}</td>' for total in col_totals)
        + f'<td class="num tot">{sum(col_totals)}</td></tr>')

    disagreement_rows = []
    for idx, row in enumerate(disagreements[:50], 1):
        snippet = html.escape(row["evidence_snippet"] or "—")
        evidence_cell = (
            f'<div class="mono">{html.escape(row["evidence_source"])}</div>'
            f'<div class="muted">{snippet}</div>'
            if row["evidence_source"] else '<span class="muted">低证据/无证据，留空</span>')
        disagreement_rows.append(
            f"<tr><td class=\"num\">{idx}</td><td>{html.escape(row['task_id'])}</td>"
            f"<td>{html.escape(row['page'])}</td><td>{html.escape(row['unit'])}</td>"
            f"<td>{html.escape(row['title'])}</td><td>{status_badge(row['auto'])}</td>"
            f"<td>{status_badge(row['final'])}</td><td>{evidence_cell}</td></tr>")

    return f"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>双评一致性工作台 · 014</title><style>{CSS}</style></head>
<body>
<h1>双评一致性工作台 · 014</h1>
<p class="sub">自动基线 real_ocr_report.json × 人审 final v12 × 复核队列 77 条 × 009 证据（只读）</p>
<div class="notice"><strong>口径说明：</strong>这是“机器自动判分 vs 人审最终结论”的校准，
<strong>不是双盲双人双评</strong>。Cohen's kappa 在这里只描述机器与人的系统性偏差，不代表评分者间信度。
自动层 <code>notShown</code> 在矩阵中计入 <code>needsHuman</code>，并在状态表中单列。</div>

<div class="cards">{cards}</div>

<h2>状态分布</h2>
<table><thead><tr><th>口径</th><th class="num">met</th><th class="num">wrong</th>
<th class="num">needsHuman</th><th class="num">notShown</th><th class="num">合计</th></tr></thead>
<tbody>{status_rows}</tbody></table>
<p class="note">auto_raw 单列 notShown={by_status["notShown"]}；矩阵中 notShown 并入 needsHuman（即 auto 行）。</p>

<h2>混淆矩阵（行：机器 / 列：人审）</h2>
<table><thead><tr><th>auto</th><th class="num">met</th><th class="num">wrong</th>
<th class="num">needsHuman</th><th class="num">合计</th></tr></thead>
<tbody>{''.join(matrix_rows)}</tbody></table>
<p class="note">对角线和={summary["matched"]}，一致率={summary["agreement"]}，kappa={summary["kappa"]}。</p>

<h2>不一致 unit（共 {summary["disagreements"]} 条，展示前 {min(50, len(disagreements))} 条）</h2>
<table><thead><tr><th class="num">#</th><th>task</th><th>page</th><th>unit</th><th>title</th>
<th>auto</th><th>final</th><th>009 证据</th></tr></thead>
<tbody>{''.join(disagreement_rows) or '<tr><td colspan="8" class="muted">无不一致</td></tr>'}</tbody></table>
<p class="note">auto 列已把 notShown 并入 needsHuman；证据只引用、不参与判分，低证据留空。</p>

<footer>生成时间：{html.escape(summary["generated_at"])} · 数据只读 ·
本页不修改任何 unit 状态、分数或证书（score_changed={str(summary["score_changed"]).lower()}）</footer>
</body></html>"""


def main() -> int:
    parser = argparse.ArgumentParser(description="014 双评一致性/复核工作台")
    parser.add_argument("--auto", default=str(BASE / "real_ocr_report.json"))
    parser.add_argument("--final", default=str(BASE / "real_ocr_report_final_v12.json"))
    parser.add_argument("--queue", default=str(BASE / "review_queue_final_v12.json"))
    parser.add_argument("--evidence",
                        default=str(BASE / "evidence_retrieval_20261202/evidence_retrieval.json"))
    parser.add_argument("--out-dir", default=str(BASE / "dual_review_20261202"))
    args = parser.parse_args()

    auto_report = load_json(Path(args.auto))
    final_report = load_json(Path(args.final))
    queue = load_json(Path(args.queue))
    evidence = load_json(Path(args.evidence))

    auto_index = build_auto_index(auto_report)
    baseline_tasks = {row["task_id"] for row in auto_report}
    evidence_index = {(target["task_id"], target["unit"]): target
                      for target in evidence.get("targets", [])}

    # final 中不在自动基线的 task 不参与（本次预期为空）
    ignored_final_tasks = sorted({row["task_id"] for row in final_report} - baseline_tasks)
    rows: list[dict] = []
    missing_units: list[str] = []
    for row in final_report:
        if row["task_id"] not in baseline_tasks:
            continue
        for unit in row["actual"]["units"]:
            key = (row["task_id"], unit["unit"])
            base_unit = auto_index.get(key)
            if base_unit is None:
                missing_units.append(f"{key[0]}/{key[1]}")
                continue
            final_status = unit["status"]
            if final_status not in STATUSES:
                raise SystemExit(f"final 出现未知状态：{key[0]}/{key[1]}={final_status}")
            auto_raw = base_unit["status"]
            auto_status = NORMALIZE.get(auto_raw)
            if auto_status is None:
                raise SystemExit(f"自动基线出现未知状态：{key[0]}/{key[1]}={auto_raw}")
            source, text, snippet, low_evidence = pick_evidence(evidence_index.get(key))
            rows.append({
                "task_id": row["task_id"],
                "page": row.get("page", ""),
                "unit": unit["unit"],
                "title": unit.get("title", base_unit.get("title", "")),
                "auto_raw": auto_raw,
                "auto": auto_status,
                "final": final_status,
                "matched": auto_status == final_status,
                "evidence_source": source,
                "evidence_text": text,
                "evidence_snippet": snippet,
                "low_evidence": low_evidence,
            })

    if missing_units:
        raise SystemExit("自动基线缺少 unit：" + ", ".join(missing_units[:10]))

    units = len(rows)
    matrix_counts = {a: {f: 0 for f in STATUSES} for a in STATUSES}
    for row in rows:
        matrix_counts[row["auto"]][row["final"]] += 1
    counts = [[matrix_counts[a][f] for f in STATUSES] for a in STATUSES]

    matched = sum(1 for row in rows if row["matched"])
    agreement = matched / units if units else 0.0
    kappa = cohen_kappa([(row["auto"], row["final"]) for row in rows])

    auto_raw_counts = Counter(row["auto_raw"] for row in rows)
    auto_counts = Counter(row["auto"] for row in rows)
    final_counts = Counter(row["final"] for row in rows)
    by_status = {
        "auto_raw": {s: auto_raw_counts.get(s, 0)
                     for s in ("met", "wrong", "needsHuman", "notShown")},
        "auto": {s: auto_counts.get(s, 0) for s in STATUSES},
        "final": {s: final_counts.get(s, 0) for s in STATUSES},
        "notShown": auto_raw_counts.get("notShown", 0),
        "notShown_note": "notShown 在矩阵中计入 needsHuman，此处单列",
    }

    summary = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "method": "machine_vs_human_calibration",
        "method_note": "机器自动判分 vs 人审最终结论的校准，不是双盲双人双评；kappa 不代表评分者间信度",
        "units": units,
        "baseline_tasks": len(baseline_tasks),
        "final_tasks": len({row["task_id"] for row in final_report}),
        "ignored_final_tasks": ignored_final_tasks,
        "matched": matched,
        "disagreements": units - matched,
        "agreement": round(agreement, 6),
        "kappa": round(kappa, 6),
        "by_status": by_status,
        "queue_units": len(queue),
        "blank_rows": len(queue),
        "score_changed": False,
    }
    matrix = {
        "labels": list(STATUSES),
        "rows": "auto (machine, normalized: notShown->needsHuman)",
        "cols": "final (human v12)",
        "counts": counts,
    }
    payload = {"summary": summary, "confusion_matrix": matrix, "rows": rows}

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "dual_review.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    disagreements = [row for row in rows if not row["matched"]]
    write_csv(out_dir / "dual_review_disagreements.csv", DISAGREEMENT_FIELDS, [
        {
            "task_id": row["task_id"],
            "page": row["page"],
            "unit": row["unit"],
            "title": row["title"],
            "auto": row["auto"],
            "final": row["final"],
            "evidence_source": row["evidence_source"],
            "evidence_snippet": clean_text(row["evidence_snippet"]),
        }
        for row in disagreements
    ])

    blank_rows = []
    for entry in queue:
        source, text, _, _ = pick_evidence(evidence_index.get((entry["task_id"], entry["unit"])))
        # 009 没有引用时，用复核队列已有的自动证据兜底；两者都没有才留空
        if not text and entry.get("evidence"):
            source = "queue:review_queue_final_v12"
            text = entry["evidence"]
        blank_rows.append({
            "task_id": entry["task_id"],
            "page": entry.get("page", ""),
            "unit": entry["unit"],
            "title": entry.get("title", ""),
            "evidence_source": source,
            "evidence_text": clean_text(text),
            "reviewer_a": "",
            "reviewer_b": "",
            "adjudication": "",
        })
    write_csv(out_dir / "dual_review_blank.csv", BLANK_FIELDS, blank_rows)

    (out_dir / "dual_review.html").write_text(
        build_html(summary, matrix, disagreements, by_status), encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
