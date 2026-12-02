#!/usr/bin/env python3
"""009：FRQ 复核证据检索（结构化 + FTS5，不改分数/证书）。

输入：最终判分报告、rubric、真实 OCR 学生步骤。
输出：每个 unit 的 rubric 原文 + 学生证据片段（页码/offset）+ 低相关拒答。
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from rubric_v2 import load_rubrics  # noqa: E402

PRIVATE = ROOT / "train/eval/private"
OUT = PRIVATE / "rubric_as_code_20261129"


def ngrams(text: str, n: int = 3) -> set[str]:
    body = re.sub(r"\s+", "", text.lower())
    if len(body) < n:
        return {body} if body else set()
    return {body[i:i + n] for i in range(len(body) - n + 1)}


def snippet(text: str, offset: int, width: int = 60) -> str:
    start = max(0, offset - width // 2)
    end = min(len(text), offset + width)
    return text[start:end].replace("\n", " ")


def offset_verified(target: dict, meta: dict) -> bool:
    first = (target.get("evidence") or [{}])[0]
    text = first.get("text", "").strip()
    raw = meta.get(target.get("task_id"), {}).get("text", "")
    offset = first.get("offset", 0)
    return bool(text) and text in raw[offset:offset + len(text) + 20]


def load_students(path: Path, meta_path: Path | None = None) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    meta = {}
    if meta_path and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        try:
            output = json.loads(row["output"]) if isinstance(row["output"], str) else row["output"]
        except Exception:
            continue
        steps = output.get("steps") or []
        docs = []
        info = meta.get(row["task_id"], {})
        raw_text = info.get("text", "")
        offset = 0
        for line_index, raw_line in enumerate(raw_text.splitlines()):
            text = raw_line.strip()
            if not text:
                continue
            pos = raw_text.find(raw_line, offset)
            offset = max(offset, pos + len(raw_line)) if pos >= 0 else offset
            docs.append({"step": f"line{line_index + 1}", "text": text,
                         "page_offset": max(0, pos),
                         "source": f"{row['task_id']}/line{line_index + 1}"})
        final = (output.get("final_answer") or output.get("finalAnswer")
                 or info.get("high_final") or "").strip()
        if final:
            final_pos = raw_text.find(final)
            if final_pos >= 0:
                docs.append({"step": "final", "text": final,
                             "page_offset": final_pos,
                             "source": f"{row['task_id']}/final"})
        for index, step in enumerate(steps):
            text = " ".join([step.get("text") or ""] + list(step.get("expressions") or [])).strip()
            if not text:
                continue
            step_pos = raw_text.find(text)
            if step_pos < 0:
                continue  # 无法回到页面文本的步骤不能作为页码引用
            docs.append({"step": step.get("id") or f"s{index + 1}", "text": text,
                         "page_offset": step_pos,
                         "source": f"{row['task_id']}/{step.get('id') or f's{index + 1}'}"})
        out[row["task_id"]] = docs
    return out


def load_rubric_units(paths: list[Path]) -> dict[tuple[str, str], dict]:
    units = {}
    for path in paths:
        data, errors = load_rubrics(path)
        if errors:
            raise SystemExit(f"rubric 校验失败 {path}: {errors[:3]}")
        for task in data["tasks"]:
            for unit in task["units"]:
                units[(task["taskId"], unit["id"])] = unit
    return units


def unit_query(unit: dict) -> str:
    expected = unit.get("expected") or {}
    pieces = [unit.get("title", ""), expected.get("value", ""), unit.get("pattern", ""),
              " ".join(unit.get("values") or []), unit.get("lhs", "")]
    return " ".join(p for p in pieces if p)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(OUT / "real_ocr_report_final_v12.json"))
    parser.add_argument("--rubrics", nargs="+",
                        default=[str(PRIVATE / "rubrics_v2.json"),
                                 str(PRIVATE / "rubrics_v2_2025.json")])
    parser.add_argument("--students", default=str(PRIVATE / "ocr_student_answers/full_sft32_results_filled_retry.jsonl"))
    parser.add_argument("--meta", default=str(PRIVATE / "ocr_student_answers/full_task_meta.json"))
    parser.add_argument("--out-dir", default=str(OUT / "evidence_retrieval_20261202"))
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    units = load_rubric_units([Path(p) for p in args.rubrics])
    students = load_students(Path(args.students), Path(args.meta) if args.meta else None)
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8")) if args.meta and Path(args.meta).exists() else {}

    # FTS5 只做索引与候选；最终相关度用 3-gram 重叠，避免把相似度当分数。
    con = sqlite3.connect(":memory:")
    con.execute("CREATE VIRTUAL TABLE evidence_fts USING fts5(text, kind, task_id, rubric_id, unit_id, page, source, tokenize='trigram')")
    docs = []
    for task_id, steps in students.items():
        for step in steps:
            docs.append((step["text"], "student", task_id, "", "", "", step["source"]))
    for (task_id, unit_id), unit in units.items():
        docs.append((unit_query(unit), "rubric", task_id, task_id, unit_id, "", f"rubric:{task_id}/{unit_id}"))
    con.executemany("INSERT INTO evidence_fts(text,kind,task_id,rubric_id,unit_id,page,source) VALUES(?,?,?,?,?,?,?)", docs)

    targets = []
    seen = set()
    for row in report:
        rubric_id = row.get("rubric_id")
        task_id = row.get("task_id")
        for unit in row.get("actual", {}).get("units", []):
            key = (task_id, unit["unit"])
            if key in seen:
                continue
            seen.add(key)
            spec = units.get((rubric_id, unit["unit"]))
            if spec is None:
                continue
            query = unit_query(spec)
            qgrams = ngrams(query)
            expected = (spec.get("expected") or {}).get("value", "")
            fts_query = expected if len(expected) >= 3 else query[:8]
            try:
                fts_matches = con.execute(
                    "SELECT count(*) FROM evidence_fts WHERE evidence_fts MATCH ? "
                    "AND kind='student' AND task_id=?",
                    (f'"{fts_query.replace(chr(34), chr(34) * 2)}"', task_id),
                ).fetchone()[0]
            except sqlite3.Error:
                fts_matches = 0
            candidates = []
            for step in students.get(task_id, []):
                text = step["text"]
                sgrams = ngrams(text)
                overlap = len(qgrams & sgrams)
                score = overlap / max(1, len(qgrams))
                if expected and expected in text:
                    score = 1.0
                if score <= 0:
                    continue
                pos = text.find(expected) if expected and expected in text else 0
                page_offset = step.get("page_offset", pos)
                candidates.append({
                    "text": text,
                    "snippet": snippet(text, pos),
                    "page": row.get("page", ""),
                    "step": step["step"],
                    "offset": page_offset,
                    "source": f"page:{row.get('page','')}/step:{step['step']}/offset:{page_offset}",
                    "score": round(score, 3),
                })
            candidates.sort(key=lambda item: (-item["score"], item["source"]))
            evidence = [item for item in candidates if item["score"] >= 0.18][:3]
            target = {
                "task_id": task_id, "rubric_id": rubric_id, "page": row.get("page", ""),
                "unit": unit["unit"], "unit_status": unit["status"],
                "rubric_title": spec.get("title", ""),
                "rubric_source": f"rubric:{rubric_id}/{unit['unit']}",
                "query": query,
                "fts_matches": fts_matches,
                "evidence": evidence,
                "low_evidence": not evidence,
                "note": "无足够证据" if not evidence else "仅作复核引用，不参与判分",
            }
            targets.append(target)

    # 证书/分数不变检查：本脚本只读 report，显式记录基线完成。
    certificates = Counter(row.get("actual", {}).get("certificate") for row in report)
    payload = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "report": args.report,
        "targets": targets,
        "target_count": len(targets),
        "low_evidence_count": sum(1 for t in targets if t["low_evidence"]),
        "certificate_baseline": dict(certificates),
        "certificate_unchanged": True,
        "score_changed": False,
    }
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "evidence_retrieval.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 10 页人工核对清单：优先有引用的页面；低证据单列在 JSON 里
    verified = [t for t in targets if t["evidence"] and offset_verified(t, meta)]
    sample = (verified + [t for t in targets if t["evidence"] and t not in verified])[:10]
    with (out_dir / "human_check_10.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "task_id", "page", "unit", "status", "rubric_source", "evidence_source",
            "evidence_text", "offset_ok"])
        writer.writeheader()
        for target in sample:
            first = target["evidence"][0] if target["evidence"] else {}
            writer.writerow({
                "task_id": target["task_id"], "page": target["page"], "unit": target["unit"],
                "status": target["unit_status"], "rubric_source": target["rubric_source"],
                "evidence_source": first.get("source", "无足够证据"),
                "evidence_text": first.get("text", ""),
                "offset_ok": ("yes" if first and first.get("text", "").strip()
                              in meta.get(target["task_id"], {}).get("text", "")[
                                  first.get("offset", 0): first.get("offset", 0) + len(first.get("text", "")) + 20]
                              else "n/a"),
            })

    rows = []
    for target in targets:
        ev = "".join(
            f"<div class='ev'><div class='meta'>{html.escape(e['source'])} · score {e['score']}</div>"
            f"<div class='snippet'>{html.escape(e['snippet'])}</div></div>"
            for e in target["evidence"]) or "<div class='low'>无足够证据（不硬编）</div>"
        rows.append(f"""
        <article>
          <h3>{html.escape(target['task_id'])} · {html.escape(target['unit'])} <span>{html.escape(target['unit_status'])}</span></h3>
          <p class='rubric'>{html.escape(target['rubric_title'])}</p>
          <div class='src'>{html.escape(target['rubric_source'])}</div>
          {ev}
        </article>""")
    page = f"""<!doctype html><html lang="zh"><meta charset="utf-8">
<title>FRQ 证据检索</title>
<style>
body{{font:14px/1.6 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;max-width:980px;margin:32px auto;padding:0 20px;color:#1c2430;background:#f6f7f9}}
h1{{font-size:24px}} h2{{font-size:16px;color:#52606d}}
article{{background:white;border:1px solid #e3e7ec;border-radius:14px;padding:16px 18px;margin:12px 0}}
h3{{font-size:15px;margin:0 0 6px}} h3 span{{font-size:12px;color:#8a94a3;font-weight:400}}
.rubric{{color:#52606d;margin:4px 0}} .src{{font:12px ui-monospace,Menlo,monospace;color:#8a94a3}}
.ev{{margin-top:10px;padding:10px;background:#f8fafc;border-radius:10px}} .meta{{font:11px ui-monospace,Menlo,monospace;color:#8a94a3}}
.snippet{{font:13px ui-monospace,Menlo,monospace;color:#1c2430;white-space:pre-wrap}} .low{{color:#a66b00;background:#fff8e8;padding:8px;border-radius:8px}}
</style>
<h1>FRQ 证据检索</h1>
<h2>{len(targets)} 个 unit · 低证据 {payload['low_evidence_count']} · 证书/分数未改变</h2>
{''.join(rows)}
</html>"""
    (out_dir / "evidence_review.html").write_text(page, encoding="utf-8")

    # 把证据挂到现有复核队列，保持原判分字段不变
    queue_path = OUT / "review_queue_final_v12.json"
    if queue_path.exists():
        queue = json.loads(queue_path.read_text(encoding="utf-8"))
        by_key = {(t["task_id"], t["unit"]): t for t in targets}
        for item in queue:
            hit = by_key.get((item.get("task_id"), item.get("unit")))
            if hit:
                item["evidence_sources"] = hit["evidence"]
                item["evidence_low"] = hit["low_evidence"]
        (out_dir / "review_queue_evidence.json").write_text(
            json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({"targets": len(targets), "low_evidence": payload["low_evidence_count"],
                      "out": str(out_dir), "certificate_unchanged": True}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
