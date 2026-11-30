#!/usr/bin/env python3
"""把 4B manual 证据定位结果合并进复核队列。"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="/tmp/manual_evidence_results_v3.jsonl")
    parser.add_argument("--meta", default=str(OUT / "manual_evidence_meta.json"))
    parser.add_argument("--queue", default=str(OUT / "review_queue_reviewed.json"))
    parser.add_argument("--out", default=str(OUT / "review_queue_manual.json"))
    args = parser.parse_args()

    results = {row["id"]: row for row in
               (json.loads(line) for line in Path(args.results).read_text(encoding="utf-8").splitlines()
                if line.strip())}
    meta = {row["id"]: row for row in
            json.loads(Path(args.meta).read_text(encoding="utf-8"))}
    queue = json.loads(Path(args.queue).read_text(encoding="utf-8"))
    stats, by_type, found_by_type = Counter(), Counter(), Counter()
    for item in queue:
        key = f"{item['task_id']}/{item['unit']}"
        info = meta.get(key)
        if info is None:
            continue
        candidates = [str(value).strip() for value in
                      results.get(key, {}).get("candidates") or [] if str(value).strip()]
        stats["units"] += 1
        stats["found" if candidates else "empty"] += 1
        by_type[info["evidence_type"]] += 1
        if candidates:
            found_by_type[info["evidence_type"]] += 1
            item["manual_evidence"] = {
                "candidates": candidates,
                "crop": info["crop"],
                "evidence_type": info["evidence_type"],
            }
    Path(args.out).write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {"units": stats["units"], "found": stats["found"], "empty": stats["empty"],
               "by_type": dict(by_type), "found_by_type": dict(found_by_type),
               "out": args.out}
    (OUT / "manual_evidence_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
