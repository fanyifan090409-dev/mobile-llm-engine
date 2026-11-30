#!/usr/bin/env python3
"""4B 定点重读实验对拍：候选 -> 确定性验证 -> before/after。

只有 verified 才把 notShown/wrong 改成 met；其余保持原状态。
输出转 met 清单，供人工看图核 false met。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rubric_verifiers as rv

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
META = OUT / "reread_meta.json"
REPORT = OUT / "real_ocr_report.json"


def normalize_numeric_candidate(text: str) -> str:
    value = str(text or "").strip()
    value = re.sub(r"^[≈=约]\s*", "", value)
    approx = re.search(r"≈\s*([-+]?\d+(?:\.\d+)?(?:/\d+)?)", value)
    if approx:
        value = approx.group(1)
    match = re.match(r"^([-+]?\d+(?:\.\d+)?(?:/\d+)?)\s*[A-Za-z%°].*$", value)
    if match:
        value = match.group(1)
    return value


def normalize_symbolic_candidate(text: str) -> str:
    value = str(text or "")
    if "=" in value:
        value = value.split("=")[-1]
    bracket = re.search(r"\[([^\[\]]+)\]", value)
    if bracket:
        value = bracket.group(1)
    return value.strip()


def verify_candidate(spec: dict, candidate: str):
    kind = spec["kind"]
    tol = spec.get("tolerance", {}).get("abs", 5e-4)
    if kind == "symbolic":
        return rv.verify_symbolic(normalize_symbolic_candidate(candidate),
                                  spec["expected"]["value"],
                                  mode=spec.get("mode", "exact"),
                                  basis=spec.get("basis", "x"))
    if kind == "numeric":
        return rv.verify_numeric(normalize_numeric_candidate(candidate),
                                 spec["expected"]["value"], tol_abs=tol)
    if kind == "equation_value":
        text = candidate
        lhs = spec.get("lhs")
        if lhs and "=" not in text:
            text = f"{lhs}={text}"
        return rv.verify_equation_value(
            text, spec["expected"]["value"], lhs=lhs,
            compare=spec.get("compare", "numeric"),
            allow_bare=spec.get("allowBareValue", True), tol_abs=tol)
    if kind == "value_set":
        return rv.verify_value_set(
            candidate, spec.get("values") or [], mode=spec.get("mode", "exact"),
            variable=spec.get("variable"), allowed=spec.get("allowed"), tol_abs=tol)
    if kind == "interval":
        return rv.verify_interval(candidate, spec["interval"])
    return rv.Verdict("unknown", kind, "未支持的类型", {})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--meta", default=str(META))
    parser.add_argument("--results", default=str(OUT / "reread_results_v3.jsonl"))
    parser.add_argument("--report", default=str(REPORT))
    parser.add_argument("--out-dir", default=str(OUT))
    parser.add_argument("--tag", default="reread")
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    report = {row["task_id"]: row for row in
              json.loads(Path(args.report).read_text(encoding="utf-8"))}
    results_path = Path(args.results)
    results = {row["id"]: row for row in
               (json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines()
                if line.strip())}

    rows = []
    before_counts, after_counts = Counter(), Counter()
    converted = []
    for item in meta:
        before_unit = next(unit for unit in report[item["task_id"]]["actual"]["units"]
                           if unit["unit"] == item["unit"])
        before = before_unit["status"]
        before_counts[before] += 1
        candidates = results.get(item["id"], {}).get("candidates") or []
        verdicts = []
        verified_by = None
        if item["kind"] == "value_set" and candidates:
            joined = "; ".join(str(candidate) for candidate in candidates)
            verdict = verify_candidate(item["unit_spec"], joined)
            verdicts.append({"candidate": joined, "outcome": verdict.outcome,
                             "detail": verdict.detail})
            if verdict.outcome == "verified":
                verified_by = joined
        else:
            for candidate in candidates:
                verdict = verify_candidate(item["unit_spec"], str(candidate))
                verdicts.append({"candidate": candidate, "outcome": verdict.outcome,
                                 "detail": verdict.detail})
                if verdict.outcome == "verified" and verified_by is None:
                    verified_by = candidate
        after = "met" if verified_by is not None else before
        after_counts[after] += 1
        row = {"id": item["id"], "page": item["page"], "kind": item["kind"],
               "expected": item["unit_spec"].get("expected")
               or item["unit_spec"].get("values") or item["unit_spec"].get("interval"),
               "before": before, "after": after, "verified_by": verified_by,
               "candidates": candidates, "verdicts": verdicts}
        rows.append(row)
        if after == "met" and before != "met":
            converted.append(row)

    summary = {
        "requests": len(meta),
        "before": dict(before_counts),
        "after": dict(after_counts),
        "converted_to_met": len(converted),
        "points_gained": sum(float(next(unit["maxPoints"] for unit in
                                         report[item["task_id"]]["actual"]["units"]
                                         if unit["unit"] == item["unit"]))
                             for item in meta
                             if any(row["id"] == f"{item['task_id']}/{item['unit']}"
                                    for row in converted)),
        "converted_ids": [row["id"] for row in converted],
    }
    (out_dir / f"{args.tag}_eval.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / f"{args.tag}_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print("\nconverted to met (need visual false-met check):")
    for row in converted:
        print(f"{row['id']} page={row['page']} kind={row['kind']} "
              f"expected={row['expected']} candidate={row['verified_by']}")
    print(f"\nfull: {out_dir / (args.tag + '_eval.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
