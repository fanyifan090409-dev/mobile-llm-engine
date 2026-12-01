#!/usr/bin/env python3
"""用官方答案 key 评“参考解”模型（SFT31/33）的解答正确率。"""
import argparse
import json
import re
from pathlib import Path

NUM = re.compile(r"-?\d+(?:\.\d+)?")


def norm(text):
    t = str(text or "")
    t = t.replace("−", "-").replace("–", "-").replace("′", "'")
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    return re.sub(r"\s+", "", t).lower()


def nums(text):
    return NUM.findall(re.sub(r"(?<=\d),(?=\d)", ".", str(text or "")))


def has_num(text, key):
    if "π" in key:
        return norm(key) in norm(text)
    return bool(re.search(r"(?<![\d.])" + re.escape(key) + r"(?![\d.])", str(text or "")))


def judge(key, final):
    if not final:
        return "wrong", "final null"
    nf = norm(final)
    kind = key.get("kind")
    nums_hit = [n for n in key.get("nums", []) if has_num(final, n)]
    kw_hit = [k for k in key.get("kws", []) if norm(k) in nf]
    if kind == "graph":
        ok = any(x in nf for x in ("草图", "图像", "graph"))
        return ("correct" if ok else "wrong"), "graph"
    if kind == "expr":
        need = key.get("need", [])
        hit = [n for n in need if norm(n) in nf]
        if need and len(hit) == len(need):
            return "correct", f"expr hits {hit}"
        return ("partial" if hit else "wrong"), f"expr hits {hit}"
    required_nums = key.get("nums", [])
    required_kws = key.get("kws", [])
    num_ok = bool(required_nums) and len(nums_hit) == len(required_nums)
    kw_ok = bool(required_kws) and len(kw_hit) == len(required_kws)
    if (required_nums or required_kws) and (not required_nums or num_ok) and (not required_kws or kw_ok):
        return "correct", f"nums {nums_hit} kws {kw_hit}"
    if nums_hit or kw_hit:
        return "partial", f"nums {nums_hit} kws {kw_hit}"
    return "wrong", "no key match"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keys", required=True)
    ap.add_argument("--results", required=True, nargs="+")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    keys = json.loads(Path(args.keys).read_text(encoding="utf-8"))
    report = {}
    for path in args.results:
        name = Path(path).stem.replace("_structured_results", "")
        rows = {}
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            try:
                obj = json.loads(rec["output"]) if rec.get("output") else None
            except Exception:
                obj = None
            rows[rec["task_id"]] = obj
        detail, c = [], {"correct": 0, "partial": 0, "wrong": 0}
        for tid, key in keys.items():
            obj = rows.get(tid)
            final = obj.get("final_answer") if isinstance(obj, dict) else None
            verdict, why = judge(key, final)
            c[verdict] += 1
            detail.append({"task_id": tid, "verdict": verdict, "why": why, "final": final,
                           "official_note": key.get("note", "")})
        report[name] = {"summary": c, "detail": detail}
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, r in report.items():
        print(name, r["summary"])


if __name__ == "__main__":
    main()
