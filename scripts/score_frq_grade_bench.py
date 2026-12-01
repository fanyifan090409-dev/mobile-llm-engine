#!/usr/bin/env python3
"""给 10×2 FRQ 批改基准打分：解析模型总分，和正确/错误标签对比。

判定：
- correct 题：总分 >= 6 算通过（允许小扣分）；
- wrong 题：总分 <= 3 算通过（必须识别关键错误）；
- 总分解析不到算 fail，并单独统计 unparsed。
"""
import argparse
import json
import re
from pathlib import Path

SCORE_PATTERNS = [
    re.compile(r"总分\s*[：:]\s*(\d+(?:\.\d+)?)\s*(?:/\s*9)?"),
    re.compile(r"得分\s*[：:]\s*(\d+(?:\.\d+)?)"),
    re.compile(r"score\s*[：:]\s*(\d+(?:\.\d+)?)", re.I),
    re.compile(r"(\d+(?:\.\d+)?)\s*/\s*9"),
    re.compile(r"(\d+(?:\.\d+)?)\s*分"),
]


def parse_score(text):
    for pattern in SCORE_PATTERNS:
        match = pattern.search(text)
        if match:
            try:
                score = float(match.group(1))
            except ValueError:
                continue
            return max(0.0, min(9.0, score))
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels", default="/tmp/iosthermal/frq_grade_bench.labels.json")
    parser.add_argument("--results", default="/tmp/iosthermal/grade-results.jsonl")
    parser.add_argument("--correct-threshold", type=float, default=6.0)
    parser.add_argument("--wrong-threshold", type=float, default=3.0)
    parser.add_argument("--run-name", default="")
    parser.add_argument("--json-out", help="把汇总指标写到 JSON，便于实验归档")
    args = parser.parse_args()

    labels = json.loads(Path(args.labels).read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in Path(args.results).read_text(encoding="utf-8").splitlines() if line.strip()]
    by_id = {r.get("task_id"): r for r in rows}

    parsed = 0
    passed = 0
    correct_scores = []
    wrong_scores = []
    details = []
    for task_id, meta in labels.items():
        record = by_id.get(task_id)
        output = record.get("output", "") if record else ""
        score = parse_score(output) if output else None
        if score is not None:
            parsed += 1
            if meta["label"] == "correct":
                correct_scores.append(score)
            else:
                wrong_scores.append(score)
        if score is not None:
            ok = (score >= args.correct_threshold) if meta["label"] == "correct" else (score <= args.wrong_threshold)
        else:
            ok = False
        passed += 1 if ok else 0
        details.append((task_id, meta["label"], score, ok))

    total = len(labels)
    name = args.run_name or Path(args.results).stem
    correct_mean = sum(correct_scores) / len(correct_scores) if correct_scores else None
    wrong_mean = sum(wrong_scores) / len(wrong_scores) if wrong_scores else None
    separation = (correct_mean - wrong_mean) if correct_mean is not None and wrong_mean is not None else None

    print(f"== {name} ==")
    print(f"items={total} parsed={parsed} unparsed={total - parsed} pass={passed}/{total} accuracy={passed / total * 100:.1f}%")
    if correct_mean is not None:
        print(f"correct mean={correct_mean:.2f} n={len(correct_scores)}")
    if wrong_mean is not None:
        print(f"wrong   mean={wrong_mean:.2f} n={len(wrong_scores)}")
    if separation is not None:
        print(f"separation={separation:.2f}")
    print()
    print("task_id,label,score,pass")
    for task_id, label, score, ok in details:
        print(f"{task_id},{label},{'' if score is None else f'{score:.0f}'},{'PASS' if ok else 'FAIL'}")

    if args.json_out:
        summary = {
            "run": name,
            "items": total,
            "parsed": parsed,
            "unparsed": total - parsed,
            "pass": passed,
            "accuracy": passed / total,
            "correct_mean": correct_mean,
            "wrong_mean": wrong_mean,
            "separation": separation,
            "details": [
                {"task_id": task_id, "label": label, "score": score, "pass": ok}
                for task_id, label, score, ok in details
            ],
        }
        output = Path(args.json_out)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\njson summary -> {output}")


if __name__ == "__main__":
    main()
