#!/usr/bin/env python3
"""训练机版 1.7B 对齐对拍（读取 /tmp/align_meta.json 与 /tmp/align_results_*.jsonl）。"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_reread_experiment import verify_candidate

tag = sys.argv[1] if len(sys.argv) > 1 else "1p7b"
meta = json.loads(Path("/tmp/align_meta.json").read_text(encoding="utf-8"))
results = {row["id"]: row for row in
           (json.loads(line) for line in
            Path(f"/tmp/align_results_{tag}.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip())}
rows, stats = [], Counter()
for item in meta:
    result = results.get(item["id"], {})
    index = result.get("index")
    found = result.get("found")
    steps = item["steps"]
    selected = steps[index - 1] if found is True and isinstance(index, int) and 1 <= index <= len(steps) else None
    outcome, detail = "none", "未找到证据"
    if selected is not None:
        verdict = verify_candidate(item["unit_spec"], selected)
        outcome, detail = verdict.outcome, verdict.detail
    after = "met" if outcome == "verified" else ("notShown" if outcome == "none" else item["before"])
    rows.append({"id": item["id"], "kind": item["kind"], "before": item["before"],
                 "found": found, "index": index, "selected": selected,
                 "verify": outcome, "detail": detail, "after": after})
    stats[f"verify_{outcome}"] += 1
    stats[f"after_{after}"] += 1
summary = {"requests": len(meta), "stats": dict(stats),
           "converted_met": sum(1 for row in rows if row["after"] == "met"),
           "downgraded_notShown": sum(1 for row in rows if row["before"] == "wrong" and row["after"] == "notShown")}
Path("/tmp/align_eval.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2))
for row in rows:
    print(f"{row['id']} {row['kind']} found={row['found']} idx={row['index']} "
          f"verify={row['verify']} after={row['after']} selected={str(row['selected'])[:60]}")
