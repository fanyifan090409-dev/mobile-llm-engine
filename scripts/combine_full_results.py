#!/usr/bin/env python3
"""合并全量 SFT32 分片，并用 high 双引擎 final 覆盖；输出覆盖率摘要。"""
import argparse
import json
import re
from pathlib import Path

NUM = re.compile(r"-?\d*\.\d+|\d{3,}")


def nums(t):
    t = str(t or "").replace("−", "-")
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    t = re.sub(r"(?<=\d)\s+(?=\d)", "", t)
    return NUM.findall(t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shards", nargs="+", required=True)
    ap.add_argument("--meta", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    rows = {}
    for path in args.shards:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                rows[r["task_id"]] = r
    stats = {"tasks": 0, "schema": 0, "final_nonnull": 0, "high_override": 0, "steps": 0}
    out = []
    for tid, r in rows.items():
        if tid not in meta:
            continue
        stats["tasks"] += 1
        try:
            obj = json.loads(r["output"]) if r.get("output") else None
        except Exception:
            obj = None
        ok = isinstance(obj, dict) and isinstance(obj.get("steps"), list) and "final_answer" in obj
        stats["schema"] += ok
        stats["steps"] += len(obj.get("steps", [])) if ok else 0
        m = meta.get(tid, {})
        if ok and m.get("final_confidence") in ("high", "medium", "low") and m.get("high_final"):
            obj["_model_final"] = obj.get("final_answer")
            obj["final_answer"] = m["high_final"]
            obj["_final_source"] = f"ocr_{m.get('final_confidence')}"
            stats["high_override"] += 1
        stats["final_nonnull"] += bool(ok and obj.get("final_answer") is not None)
        r["output"] = json.dumps(obj, ensure_ascii=False) if obj is not None else r.get("output", "")
        out.append(r)
    Path(args.out).write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()