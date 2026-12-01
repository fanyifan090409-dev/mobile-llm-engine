#!/usr/bin/env python3
"""把 high 置信度的双引擎最终答案覆盖到抽取结果上（只改 final_answer，不动 steps）。"""
import argparse
import csv
import json
import re
from pathlib import Path


def load_finals(root, levels):
    out = {}
    for year in ("2023", "2024", "2025"):
        base = Path(root) / year / "ocr" / "final_answers.jsonl"
        if not base.exists():
            continue
        for line in base.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("final_confidence") in levels and r.get("final_answer"):
                out[(year, r["page"], r["part"])] = (r["final_answer"], r["final_confidence"])
    return out


def task_pages(gold_csv):
    out = {}
    for r in csv.DictReader(open(gold_csv, encoding="utf-8-sig")):
        tid = f"{r['sample_id']}-{r['part'].upper()}"
        stem = Path(r["pdf"]).stem
        out[tid] = (
            r["year"],
            [f"{stem}-p{int(p):02d}.png" for p in r["pages"].split(",") if p.strip()],
            r["part"].upper(),
        )
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--gold", required=True)
    ap.add_argument("--root", default="train/eval/private/ocr_student_answers")
    ap.add_argument("--out", required=True)
    ap.add_argument("--levels", default="high")
    args = ap.parse_args()

    levels = {x.strip() for x in args.levels.split(",") if x.strip()}
    high = load_finals(args.root, levels)
    meta = task_pages(args.gold)
    stats = {"rows": 0, "overridden": 0, "kept": 0}
    out_rows = []
    for line in Path(args.results).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        stats["rows"] += 1
        try:
            obj = json.loads(rec["output"]) if rec.get("output") else None
        except Exception:
            obj = None
        final = None
        if rec["task_id"] in meta:
            year, pages, part = meta[rec["task_id"]]
            for page in pages:
                if (year, page, part) in high:
                    final, conf = high[(year, page, part)]
                    break
        if isinstance(obj, dict) and final:
            obj["_model_final"] = obj.get("final_answer")
            obj["final_answer"] = final
            obj["_final_source"] = "ocr_final"
            obj["_final_confidence"] = conf
            stats["overridden"] += 1
        else:
            stats["kept"] += 1
        rec["output"] = json.dumps(obj, ensure_ascii=False) if obj is not None else rec.get("output", "")
        out_rows.append(rec)
    Path(args.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out_rows) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()