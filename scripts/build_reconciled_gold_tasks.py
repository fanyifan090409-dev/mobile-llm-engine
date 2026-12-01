#!/usr/bin/env python3
"""确定性合并：Vision 数字为准，Texo 只保留公式结构。

规则：
- 公式行里的数字若与 Vision 数字完全一致 -> 保留；
- 若与某个 Vision 数字编辑距离 <=2 -> 换成 Vision 的数字；
- 找不到对应 -> 换成 "?"，不允许 Texo 独占数字进入提示词。
"""
import argparse
import csv
import json
import re
from pathlib import Path

from build_merged_gold_tasks import latex_to_plain, load_parts

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "train/eval/private/ocr_student_answers"
NUM = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def norm_num(tok):
    return tok.replace(",", ".").lstrip("+")


def edit_distance(a, b):
    if abs(len(a) - len(b)) > 3:
        return 99
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def nearest(token, canon):
    if token in canon:
        return token
    best, best_d = None, 99
    for cand in canon:
        d = edit_distance(token, cand)
        if d < best_d:
            best, best_d = cand, d
    # 阈值随长度收紧，避免 "1" 被换成 "4"
    limit = 2 if len(token) >= 3 else 0
    return best if best is not None and best_d <= limit else "?"


def reconcile_line(formula, canon):
    return NUM.sub(lambda m: nearest(norm_num(m.group(0)), canon), formula)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old-tasks", default=str(BASE / "gold_review_10_tasks.json"))
    ap.add_argument("--gold", default=str(BASE / "gold_review_10_filled.csv"))
    ap.add_argument("--root", default=str(BASE))
    ap.add_argument("--out", default=str(BASE / "gold_reconciled_tasks.json"))
    args = ap.parse_args()

    rows = {
        f"{r['sample_id']}-{r['part'].upper()}": r
        for r in csv.DictReader(open(args.gold, encoding="utf-8-sig"))
    }
    idx = load_parts(Path(args.root))
    tasks = json.loads(Path(args.old_tasks).read_text(encoding="utf-8"))
    out, stats = [], {"formulas": 0, "replaced": 0, "masked": 0}
    for task in tasks:
        tid = task["id"]
        row = rows.get(tid)
        if not row:
            continue
        stem = Path(row["pdf"]).stem
        canon = {norm_num(t) for t in NUM.findall(row.get("ocr_text", ""))}
        formulas = []
        for page in row["pages"].split(","):
            if not page.strip():
                continue
            rec = idx.get((row["year"], f"{stem}-p{int(page):02d}.png", row["part"].upper()))
            if not rec:
                continue
            for line in rec["text"].splitlines():
                if not line.startswith("[formula]"):
                    continue
                plain = latex_to_plain(line[len("[formula]"):].strip())
                if not plain:
                    continue
                rec_line = reconcile_line(plain, canon)
                stats["formulas"] += 1
                stats["masked"] += rec_line.count("?") - plain.count("?")
                formulas.append(rec_line)

        prompt = task["prompt"]
        head, sep, tail = prompt.partition("\n\n输出一个严格 JSON")
        start = head.count("\n[") + 1
        extra = [f for f in dict.fromkeys(formulas) if f not in head]
        lines = "\n".join(f"[{start + i}] {f}" for i, f in enumerate(extra))
        task["prompt"] = head + ("\n" + lines if lines else "") + sep + tail
        out.append(task)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"tasks": len(out), **stats}, ensure_ascii=False))


if __name__ == "__main__":
    main()