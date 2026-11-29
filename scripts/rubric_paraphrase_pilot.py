#!/usr/bin/env python3
"""等价改写 pilot：把 10×4 回归集里的正确表达式换成同义写法再判分。

目的：证明 rubric-as-code 不是字符串对拍。
- setup/answer 的正确表达式全部改写成等价形式（分数、重排、LaTeX 排版、展开式）；
- 错误答案保持原样，验证仍判 wrong；
- 期望状态不变，unit 一致率必须仍为 100%。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade_rubric import DEFAULT_CASES, DEFAULT_OUT, DEFAULT_RUBRICS, compare, grade_task
from rubric_v2 import load_rubrics

PARAPHRASE = {
    "0.2": "2/10",
    "0.0323": "323/10000",
    "10.556": "10.5560",
    "∫₁⁴ |x′(t)| dt": "\\int_{1}^{4} \\left|x'(t)\\right| dt",
    "30·0.15+30·0.10+15·0.05": "4.5+3+0.75",
    "8.25": "33/4",
    "144/3": "288/6",
    "48": "96/2",
    "(69−85)/4": "-(85-69)/4",
    "-4": "-8/2",
    "√(x′(2)²+y′(2)²)": "\\sqrt{(x'(2))^{2}+(y'(2))^{2}}",
    "12.305": "12.3050",
    "1+6²": "1+36",
    "37": "74/2",
    "(1/4)∫₀⁴ C(t)dt": "\\frac{1}{4}\\int_{0}^{4} C(t) dt",
    "2.778": "2.7780",
    "190+750+312": "312+750+190",
    "1252": "626·2",
    "∫₂^∞ e^(4−2x)dx": "\\int_{2}^{\\infty} e^{4-2x} dx",
    "1/2": "0.5",
}


def paraphrase_solution(solution: dict) -> tuple[dict, int]:
    replaced = 0
    steps = []
    for step in solution.get("steps", []):
        expressions = []
        for expr in step.get("expressions", []):
            new = PARAPHRASE.get(expr, expr)
            replaced += int(new != expr)
            expressions.append(new)
        steps.append({**step, "expressions": expressions})
    final = solution.get("finalAnswer")
    if final is not None and final in PARAPHRASE:
        final = PARAPHRASE[final]
        replaced += 1
    return {"steps": steps, "finalAnswer": final}, replaced


def main() -> int:
    data, errors = load_rubrics(DEFAULT_RUBRICS)
    if errors:
        for error in errors:
            print("RUBRIC ERROR:", error)
        return 1
    tasks = {task["taskId"]: task for task in data["tasks"]}
    cases = json.loads(DEFAULT_CASES.read_text(encoding="utf-8"))

    report = []
    unit_total = unit_hit = case_pass = replaced_total = 0
    for case in cases:
        transformed, replaced = paraphrase_solution(case["solution"])
        replaced_total += replaced
        actual = grade_task(tasks[case["rubricID"]], transformed,
                            subjective=case["variant"] == "subjective")
        checks = compare(actual, case["expected"])
        for ok in checks["unit_checks"].values():
            unit_total += 1
            unit_hit += int(ok)
        if all(checks[key] for key in ("unit_match", "cert_match", "points_match", "missing_match")):
            case_pass += 1
        report.append({"id": case["id"], "variant": case["variant"], "replaced": replaced,
                       "actual": actual, "expected": case["expected"], "checks": checks})

    summary = {
        "cases": len(cases),
        "case_pass": case_pass,
        "unit_total": unit_total,
        "unit_hit": unit_hit,
        "unit_rate": unit_hit / unit_total if unit_total else 0.0,
        "expressions_replaced": replaced_total,
        "failures": [
            {"id": row["id"], "checks": row["checks"],
             "actual_statuses": row["actual"]["statuses"],
             "expected_statuses": row["expected"]["statuses"],
             "unit_certs": row["actual"]["units"]}
            for row in report
            if not all(row["checks"][key] for key in ("unit_match", "cert_match", "points_match", "missing_match"))
        ],
    }
    out = Path(DEFAULT_OUT)
    out.mkdir(parents=True, exist_ok=True)
    (out / "paraphrase_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "paraphrase_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["unit_rate"] == 1.0 and summary["case_pass"] == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
