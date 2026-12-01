#!/usr/bin/env python3
"""旧 OCR part 文本 + Texo 公式行（压成可读数学）的混合抽取任务。

用于隔离“新增公式结构”本身的作用：不替换原有 Vision 文本，只追加公式行。
"""
import argparse
import csv
import json
import re
from pathlib import Path

from build_merged_gold_tasks import latex_to_plain, load_parts

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "train/eval/private/ocr_student_answers"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old-tasks", default=str(BASE / "gold_review_10_tasks.json"))
    ap.add_argument("--gold", default=str(BASE / "gold_review_10_filled.csv"))
    ap.add_argument("--root", default=str(BASE))
    ap.add_argument("--out", default=str(BASE / "gold_hybrid_tasks.json"))
    args = ap.parse_args()

    rows = {
        f"{r['sample_id']}-{r['part'].upper()}": r
        for r in csv.DictReader(open(args.gold, encoding="utf-8-sig"))
    }
    idx = load_parts(Path(args.root))
    tasks = json.loads(Path(args.old_tasks).read_text(encoding="utf-8"))
    out = []
    for task in tasks:
        tid = task["id"]
        row = rows.get(tid)
        if not row:
            continue
        stem = Path(row["pdf"]).stem
        formulas = []
        for page in row["pages"].split(","):
            if not page.strip():
                continue
            rec = idx.get((row["year"], f"{stem}-p{int(page):02d}.png", row["part"].upper()))
            if not rec:
                continue
            for line in rec["text"].splitlines():
                if line.startswith("[formula]"):
                    plain = latex_to_plain(line[len("[formula]"):].strip())
                    if plain:
                        formulas.append(plain)
        prompt = task["prompt"]
        head, sep, tail = prompt.partition("\n\n输出一个严格 JSON")
        existing = head
        extra = [f for f in dict.fromkeys(formulas) if f not in existing]
        start = head.count("\n[") + 1
        lines = "\n".join(f"[{start + i}] {f}" for i, f in enumerate(extra))
        task["prompt"] = head + ("\n" + lines if lines else "") + sep + tail
        out.append(task)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"tasks": len(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()