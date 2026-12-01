#!/usr/bin/env python3
"""合并 84 个无 final 任务的 OmniEdu 两轮读数：整页 + 局部。

只做读数合并，不判对错。两轮一致且非空才标记 accepted；
否则保留候选，交人工复核。
"""
import argparse
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

NUM = re.compile(r"-?\d+(?:\.\d+)?")


def norm(s):
    s = str(s or "").replace("−", "-").replace("–", "-").replace(",", ".")
    s = re.sub(r"\s+", "", s).lower()
    return s


def nums(s):
    return NUM.findall(str(s or "").replace("−", "-").replace(",", "."))


def agree(a, b):
    if a is None or b is None:
        return False
    na, nb = nums(a), nums(b)
    if na or nb:
        return bool(na) and na == nb
    return SequenceMatcher(None, norm(a), norm(b)).ratio() >= 0.9


def load(path):
    out = {}
    if not Path(path).exists():
        return out
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        p = r.get("parsed") or {}
        out[r["task_id"]] = {
            "value": p.get("student_final") if isinstance(p, dict) else None,
            "confidence": p.get("confidence") if isinstance(p, dict) else None,
            "error": r.get("error"),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", required=True)
    ap.add_argument("--crop", required=True)
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    tasks = {json.loads(l)["task_id"]: json.loads(l) for l in Path(args.tasks).read_text(encoding="utf-8").splitlines() if l.strip()}
    full, crop = load(args.full), load(args.crop)
    rows = []
    for tid, t in tasks.items():
        a, b = full.get(tid, {}), crop.get(tid, {})
        va, vb = a.get("value"), b.get("value")
        same = agree(va, vb)
        status = "accepted" if same else ("conflict" if va is not None and vb is not None else "review")
        rows.append({
            "task_id": tid, "page": t.get("page"), "part": t.get("part"),
            "full_final": va, "crop_final": vb,
            "full_conf": a.get("confidence"), "crop_conf": b.get("confidence"),
            "agree": same, "status": status,
            "candidate_final": va if same else None,
        })
    summary = {
        "tasks": len(rows),
        "accepted": sum(1 for r in rows if r["status"] == "accepted"),
        "conflict": sum(1 for r in rows if r["status"] == "conflict"),
        "review": sum(1 for r in rows if r["status"] == "review"),
    }
    Path(args.out).write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()