#!/usr/bin/env python3
"""012：真实 OCR 页级证据覆盖审计。

只读：final v12 报告、214 行 OCR 结果、full_task_meta、rubric。
输出：每页/每 unit 的 raw text 行数、expected 命中、final 命中、offset；不改分数。
"""
from __future__ import annotations

import argparse
import html
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from rubric_v2 import load_rubrics  # noqa: E402

PRIVATE = ROOT / "train/eval/private"
OUT = PRIVATE / "rubric_as_code_20261129"


def load_rubric_units(paths):
    units = {}
    for path in paths:
        data, errors = load_rubrics(path)
        if errors:
            raise SystemExit(f"rubric 校验失败 {path}: {errors[:3]}")
        for task in data["tasks"]:
            for unit in task["units"]:
                units[(task["taskId"], unit["id"])] = unit
    return units


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(OUT / "real_ocr_report_final_v12.json"))
    parser.add_argument("--results", default=str(PRIVATE / "ocr_student_answers/full_sft32_results_filled_retry.jsonl"))
    parser.add_argument("--meta", default=str(PRIVATE / "ocr_student_answers/full_task_meta.json"))
    parser.add_argument("--rubrics", nargs="+",
                        default=[str(PRIVATE / "rubrics_v2.json"),
                                 str(PRIVATE / "rubrics_v2_2025.json")])
    parser.add_argument("--out-dir", default=str(OUT / "ocr_evidence_20261202"))
    args = parser.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    results = [json.loads(line) for line in Path(args.results).read_text(encoding="utf-8").splitlines()
               if line.strip()]
    units = load_rubric_units([Path(p) for p in args.rubrics])
    raw_by_task = {}
    for row in results:
        try:
            output = json.loads(row["output"]) if isinstance(row["output"], str) else row["output"]
        except Exception:
            output = {}
        raw_by_task[row["task_id"]] = {
            "final": (output.get("final_answer") or output.get("finalAnswer") or "").strip(),
            "steps": len(output.get("steps") or []),
            "confidence": output.get("_final_source", ""),
        }

    rows = []
    for row in report:
        task_id = row["task_id"]
        page_text = meta.get(task_id, {}).get("text", "")
        raw = raw_by_task.get(task_id, {})
        for unit in row["actual"]["units"]:
            spec = units.get((row["rubric_id"], unit["unit"]), {})
            expected = (spec.get("expected") or {}).get("value", "")
            final = raw.get("final", "")
            rows.append({
                "task_id": task_id, "page": row.get("page", ""), "rubric_id": row["rubric_id"],
                "unit": unit["unit"], "status": unit["status"], "kind": unit["kind"],
                "page_text_lines": len(page_text.splitlines()),
                "page_text_chars": len(page_text),
                "structured_steps": raw.get("steps", 0),
                "structured_final": final,
                "final_in_page": bool(final and final in page_text),
                "expected": expected,
                "expected_in_page": bool(expected and expected in page_text),
            })

    by_status = Counter(row["status"] for row in rows)
    by_kind = Counter(row["kind"] for row in rows)
    summary = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "pages": len(report), "units": len(rows),
        "pages_with_text": len({row["task_id"] for row in rows if row["page_text_chars"] > 0}),
        "units_expected_hit": sum(1 for row in rows if row["expected_in_page"]),
        "units_final_hit": sum(1 for row in rows if row["final_in_page"]),
        "units_with_structured_final": sum(1 for row in rows if row["structured_final"]),
        "empty_page_text": sorted({row["task_id"] for row in rows if row["page_text_chars"] == 0}),
        "by_status": dict(by_status), "by_kind": dict(by_kind),
        "score_changed": False,
    }
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ocr_evidence_coverage.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")

    # 轻量页级报告
    trs = "".join(
        f"<tr><td>{html.escape(r['task_id'])}</td><td>{html.escape(r['page'])}</td>"
        f"<td>{r['page_text_lines']}</td><td>{r['structured_steps']}</td>"
        f"<td>{'✓' if r['final_in_page'] else '—'}</td>"
        f"<td>{'✓' if r['expected_in_page'] else '—'}</td>"
        f"<td>{html.escape(r['unit'])}</td><td>{html.escape(r['status'])}</td></tr>"
        for r in rows)
    page = f"""<!doctype html><html lang="zh"><meta charset="utf-8"><title>OCR 证据覆盖</title>
<style>body{{font:14px/1.6 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;max-width:1100px;margin:32px auto;padding:0 20px;color:#1c2430;background:#f6f7f9}}h1{{font-size:24px}}table{{width:100%;border-collapse:collapse;background:white;font-size:12px}}td,th{{padding:6px 8px;border-bottom:1px solid #e3e7ec;text-align:left}}th{{background:#eef2f6}}</style>
<h1>OCR 页级证据覆盖</h1>
<p>{summary['pages']} 页 / {summary['units']} unit · 有页文本 {summary['pages_with_text']} · expected 命中 {summary['units_expected_hit']} · final 命中 {summary['units_final_hit']} · 分数未改</p>
<table><thead><tr><th>task</th><th>page</th><th>行</th><th>steps</th><th>final∈页</th><th>expected∈页</th><th>unit</th><th>status</th></tr></thead><tbody>{trs}</tbody></table></html>"""
    (out_dir / "ocr_evidence_coverage.html").write_text(page, encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
