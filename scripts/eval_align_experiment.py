#!/usr/bin/env python3
"""评估 1.7B 对齐结果：selected step -> CAS；NONE/非法 index -> 降为缺证据。"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_reread_experiment import verify_candidate

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def main() -> int:
    tag = sys.argv[1] if len(sys.argv) > 1 else "1p7b"
    meta = json.loads((Path('/tmp/align_meta.json')).read_text(encoding="utf-8"))
    results = {row["id"]: row for row in
               (json.loads(line) for line in
                (Path(f'/tmp/align_results_{tag}.jsonl')).read_text(encoding="utf-8").splitlines()
                if line.strip())}
    rows = []
    stats = Counter()
    for item in meta:
        result = results.get(item["id"], {})
        index = result.get("index")
        found = result.get("found")
        steps = item["steps"]
        selected = None
        if found is True and isinstance(index, int) and 1 <= index <= len(steps):
            selected = steps[index - 1]
        outcome = "none"
        detail = "未找到证据"
        if selected is not None:
            verdict = verify_candidate(item["unit_spec"], selected)
            outcome = verdict.outcome
            detail = verdict.detail
        before = item["before"]
        after = before
        if outcome == "verified":
            after = "met"
        elif outcome == "none":
            after = "notShown"
        rows.append({"id": item["id"], "kind": item["kind"], "before": before,
                     "found": found, "index": index, "selected": selected,
                     "verify": outcome, "detail": detail, "after": after})
        stats[f"verify_{outcome}"] += 1
        stats[f"after_{after}"] += 1
    summary = {"requests": len(meta), "stats": dict(stats),
               "converted_met": sum(1 for row in rows if row["after"] == "met"),
               "downgraded_notShown": sum(1 for row in rows
                                          if row["before"] == "wrong" and row["after"] == "notShown")}
    (OUT / f"align_eval_{tag}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                                                encoding="utf-8")
    (OUT / f"align_summary_{tag}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                                   encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for row in rows:
        print(f"{row['id']} {row['kind']} found={row['found']} idx={row['index']} "
              f"verify={row['verify']} after={row['after']} selected={str(row['selected'])[:50]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
