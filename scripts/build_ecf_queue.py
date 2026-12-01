#!/usr/bin/env python3
"""把 ECF 候选挂到最终复核队列。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", default=str(OUT / "review_queue_final.json"))
    parser.add_argument("--ecf", default=str(OUT / "ecf_candidates_2025.json"))
    parser.add_argument("--review", default=str(OUT / "ecf_review_decisions_20261130.json"))
    parser.add_argument("--out", default=str(OUT / "review_queue_ecf.json"))
    args = parser.parse_args()
    queue = json.loads(Path(args.queue).read_text(encoding="utf-8"))
    candidates = json.loads(Path(args.ecf).read_text(encoding="utf-8"))["candidates"]
    review = {}
    if Path(args.review).exists():
        review = json.loads(Path(args.review).read_text(encoding="utf-8"))["decisions"]
    by_key = {f"{item['task_id']}/{item['unit']}": item for item in candidates}
    attached = 0
    for item in queue:
        found = by_key.get(f"{item['task_id']}/{item['unit']}")
        if found:
            item["ecf"] = {"confidence": found["confidence"],
                           "prerequisites": found["prerequisites"]}
            decision = review.get(f"{item['task_id']}/{item['unit']}")
            if decision:
                item["ecf"]["review"] = {"status": decision["status"], "reason": decision["reason"]}
            attached += 1
    Path(args.out).write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"items": len(queue), "ecf_attached": attached}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
