#!/usr/bin/env python3
"""从定点二次 OCR 结果里选最终答案数字：Vision/Texo 双引擎一致才采信。"""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

NUM = re.compile(r"-?\d*\.\d+|\d{3,}")
YEAR = {"2022", "2023", "2024", "2025", "2026"}


def norm_num(s):
    s = s.replace("−", "-").replace("–", "-")
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    s = re.sub(r"(?<![\d.])\.(?=\d)", "0.", s)
    return s


def numbers(text):
    s = str(text or "")
    s = re.sub(r"(?<=\d)\s+(?=\d)", "", s)
    s = re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", s)
    out = []
    for m in NUM.findall(norm_num(s)):
        if m in YEAR:
            continue
        if m not in out:
            out.append(m)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reocr", required=True)
    ap.add_argument("--gold", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    rows = [json.loads(l) for l in Path(args.reocr).read_text(encoding="utf-8").splitlines() if l.strip()]
    by = defaultdict(list)
    for r in rows:
        by[r["task_id"]].append(r)
    gold = {
        f"{r['sample_id']}-{r['part'].upper()}": r["final_answer_TO_FILL"]
        for r in csv.DictReader(open(args.gold, encoding="utf-8-sig"))
    }

    detail, summary = [], {"tasks": 0, "chosen": 0, "old_hit": 0, "consensus_hit": 0, "coverage_hit": 0, "recovered": 0}
    for tid, rs in by.items():
        support = defaultdict(set)
        for r in rs:
            for src, text in (("o", r.get("part_text", "")), ("v", r["vision"]), ("t", r["texo"])):
                for n in numbers(text):
                    support[n].add(src)
        # 双引擎一致（v+t）是最可信的新数字；旧 part 文本只作覆盖兜底
        consensus = [n for n, s in support.items() if {"v", "t"} <= s]
        old_nums = numbers(rs[0].get("part_text", ""))
        coverage = list(dict.fromkeys(consensus + old_nums))
        cands = sorted(
            ((len(s), len(n.replace("-", "").replace(".", "")), n, "".join(sorted(s))) for n, s in support.items()),
            reverse=True,
        )
        gold_nums = [n for n in numbers(gold.get(tid, "")) if "." in n or len(n) >= 3]
        old_hit = bool(gold_nums) and all(n in old_nums for n in gold_nums)
        consensus_hit = bool(gold_nums) and all(n in consensus for n in gold_nums)
        coverage_hit = bool(gold_nums) and all(n in coverage for n in gold_nums)
        summary["tasks"] += 1
        summary["old_hit"] += old_hit
        summary["consensus_hit"] += consensus_hit
        summary["coverage_hit"] += coverage_hit
        summary["chosen"] += bool(consensus)
        if not old_hit and coverage_hit:
            summary["recovered"] += 1
        detail.append({
            "task_id": tid,
            "gold_numbers": gold_nums,
            "old_hit": old_hit,
            "consensus_hit": consensus_hit,
            "coverage_hit": coverage_hit,
            "consensus": consensus,
            "coverage": coverage[:10],
            "ranked": [f"{n}({s})" for _, _, n, s in cands[:8]],
            "crops": [(r["original"], r["vision"], r["texo"]) for r in rs],
        })
    Path(args.out).write_text(json.dumps({"summary": summary, "detail": detail}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    for d in detail:
        if d["gold_numbers"]:
            print(d["task_id"], "gold", d["gold_numbers"], "old", d["old_hit"], "cons", d["consensus_hit"], "cov", d["coverage_hit"], "consensus", d["consensus"])


if __name__ == "__main__":
    main()
