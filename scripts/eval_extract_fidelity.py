#!/usr/bin/env python3
"""抽取保真度：模型是否真的复制学生步骤，而不是补题/占位。

和 eval_frq_extract 的 schema/final 指标分开：这里只看“有步骤”的 case，
统计文字完整复制、表达式全部等价、步骤数一致。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from eval_frq_extract import extract_solution, norm, parse_json_output, sympy_equiv

LABELS = ROOT / "train/eval/private/frq_extract_10x4_20261116/labels.json"
RUNS = [
    ROOT / "train/eval/private/frq_extract_gbnf_10x4_20261116",
    ROOT / "train/eval/private/frq_extract_gbnf2_10x4_20261116",
    ROOT / "train/eval/private/frq_extract_gbnf3_10x4_20261116",
    ROOT / "train/eval/private/frq_extract_sft28_10x4_20261116",
    ROOT / "train/eval/private/frq_extract_sft28b_10x4_20261116",
    ROOT / "train/eval/private/frq_extract_sft28c_10x4_20261116",
    ROOT / "train/eval/private/frq_extract_sft29_10x4_20261116",
]


def main():
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    summary = {}
    for run in RUNS:
        by_id = {
            json.loads(line)["task_id"]: json.loads(line)
            for line in (run / "results.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        stats = {"content_cases": 0, "text_copy_ok": 0, "expr_all_match": 0,
                 "step_count_match": 0, "schema_ok": 0}
        for task_id, meta in labels.items():
            expected = meta["expected_solution"]
            obj = parse_json_output(by_id.get(task_id, {}).get("output", ""))
            got = extract_solution(obj)
            if not got:
                continue
            stats["schema_ok"] += 1
            if not expected["steps"]:
                continue
            stats["content_cases"] += 1
            exp_texts = [norm(s.get("text", "")) for s in expected["steps"] if norm(s.get("text", ""))]
            got_text = norm(" ".join(s["text"] for s in got["steps"]))
            if exp_texts and all(t in got_text for t in exp_texts):
                stats["text_copy_ok"] += 1
            exp_exprs = [x for s in expected["steps"] for x in s.get("expressions", [])]
            got_exprs = [x for s in got["steps"] for x in s.get("expressions", [])]
            if not exp_exprs or all(
                any(sympy_equiv(g, e) == "verified" for g in got_exprs) for e in exp_exprs
            ):
                stats["expr_all_match"] += 1
            if len(got["steps"]) == len(expected["steps"]):
                stats["step_count_match"] += 1
        summary[run.name] = stats
    out = ROOT / "train/eval/private/frq_extract_fidelity_20261116"
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()