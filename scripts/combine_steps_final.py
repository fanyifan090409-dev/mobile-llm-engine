#!/usr/bin/env python3
"""产品组合：steps 来自忠实模型（SFT32），final 优先 high 双引擎共识，否则回退旧管线 final。"""
import argparse
import json
from pathlib import Path


def load_results(path):
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        try:
            obj = json.loads(r["output"]) if r.get("output") else None
        except Exception:
            obj = None
        out[r["task_id"]] = obj
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", required=True, help="SFT32 结果（steps 来源）")
    ap.add_argument("--final", required=True, help="旧管线结果（final 回退）")
    ap.add_argument("--high", required=True, help="apply_final_consensus 后的结果（high 覆盖）")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    steps = load_results(args.steps)
    finals = load_results(args.final)
    high = load_results(args.high)
    rows, stats = [], {"rows": 0, "high": 0, "old_final": 0, "null": 0}
    for tid, obj in steps.items():
        stats["rows"] += 1
        out = dict(obj) if isinstance(obj, dict) else {"steps": [], "final_answer": None}
        ho = high.get(tid) if isinstance(high.get(tid), dict) else None
        hf = ho.get("final_answer") if ho and ho.get("_final_confidence") in ("high", "medium", "low") else None
        of = (finals.get(tid) or {}).get("final_answer") if isinstance(finals.get(tid), dict) else None
        if hf:
            out["final_answer"] = hf
            out["_final_source"] = f"ocr_{ho.get('_final_confidence')}"
            stats["high"] += 1
        elif of:
            out["final_answer"] = of
            out["_final_source"] = "old_pipeline"
            stats["old_final"] += 1
        else:
            out["final_answer"] = None
            out["_final_source"] = "null"
            stats["null"] += 1
        rows.append({"task_id": tid, "output": json.dumps(out, ensure_ascii=False)})
    Path(args.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()