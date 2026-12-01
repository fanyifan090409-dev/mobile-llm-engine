#!/usr/bin/env python3
"""rubric-as-code selftest：验证器语义 + v2 编译门。

覆盖：
- numeric 容差边界与单位尾巴；
- symbolic 化简与抽样反例；
- shape 正例/负例（逐步去掉绝对值、改上下限、改结构）；
- interval 端点与开闭；
- justification 永不自动 verified；
- 10 题 v2 rubric 编译全绿。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rubric_verifiers as rv
from rubric_v2 import load_rubrics

ROOT = Path(__file__).resolve().parents[1]
RUBRICS = ROOT / "train/eval/private/rubrics_v2.json"

CASES = []


def check(name, condition, detail=""):
    CASES.append((name, bool(condition), detail))


def expect(name, verdict, outcome):
    check(name, verdict.outcome == outcome, f"expected={outcome} got={verdict.outcome} ({verdict.detail})")


def run_verifier_cases():
    expect("numeric/exact", rv.verify_numeric("0.0323", "0.0323", 5e-4), "verified")
    expect("numeric/rounding", rv.verify_numeric("0.03230004", "0.0323", 5e-4), "verified")
    expect("numeric/last-digit-wrong", rv.verify_numeric("0.0328", "0.0323", 5e-4), "refuted")
    expect("numeric/unit-tail", rv.verify_numeric("12.305 厘米/秒", "12.305", 5e-4), "verified")
    expect("numeric/decimal-comma", rv.verify_numeric("8,25", "8.25", 5e-4), "verified")
    expect("numeric/leading-dot", rv.verify_numeric(".15", "0.15", 5e-4), "verified")
    expect("numeric/sqrt-ascii", rv.verify_numeric("sqrt(37)", "37^(1/2)"), "verified")
    expect("numeric/sqrt-unicode", rv.verify_numeric("√37", "37^(1/2)"), "verified")
    expect("numeric/sqrt-not-plain", rv.verify_numeric("37", "37^(1/2)"), "refuted")
    expect("numeric/thousands-comma", rv.verify_numeric("1,252", "1252", 5e-4), "unknown")
    expect("numeric/stated-at", rv.verify_numeric("C'(t)=1.282 at t=2.154", "2.154", 5e-4), "verified")
    expect("numeric/unparsable", rv.verify_numeric("不会做", "1", 5e-4), "unknown")

    # parse_latex 依赖 antlr4；缺库时纯数字必须走 sympy 兜底，而不是整条链 unknown
    original_parse_latex = rv.parse_latex
    rv.parse_latex = lambda *_: (_ for _ in ()).throw(RuntimeError("no antlr"))
    try:
        plain, plain_err = rv.parse_expr("1.282")
        check("parse/plain-fallback", plain is not None and plain_err is None, str(plain_err))
        check("parse/plain-reject-space-digits", rv.parse_expr("2 2")[0] is None)
    finally:
        rv.parse_latex = original_parse_latex

    expect("symbolic/div", rv.verify_symbolic("144/3", "48"), "verified")
    expect("symbolic/sign", rv.verify_symbolic("(69−85)/4", "-4"), "verified")
    expect("symbolic/simplify", rv.verify_symbolic("x+x", "2*x"), "verified")
    expect("symbolic/refute", rv.verify_symbolic("x²", "x³"), "refuted")
    expect("symbolic/fraction-decimal", rv.verify_symbolic("1/2", "0.5"), "verified")
    expect("symbolic/parenthesized-exponent",
           rv.verify_symbolic("(x-1)^(4/3)", "(x-1)^(4/3)"), "verified")
    expect("symbolic/sqrt-ftc", rv.verify_symbolic("√(1+6²)", "37^(1/2)"), "verified")
    full_t2 = "-1 + 2*(x-1) - (9/2)*(x-1)^2"
    expect("symbolic/subset-full-poly",
           rv.verify_symbolic(full_t2, "-1 + 2*(x-1)", mode="subset", basis="x-1"),
           "verified")
    expect("symbolic/subset-remainder",
           rv.verify_symbolic(full_t2, "-(9/2)*(x-1)^2", mode="subset", basis="x-1"),
           "verified")
    expect("symbolic/subset-missing",
           rv.verify_symbolic("-1 + 2*(x-1)", "-(9/2)*(x-1)^2", mode="subset", basis="x-1"),
           "refuted")

    expect("equation/numeric", rv.verify_equation_value("t=11.442", "11.442", lhs="t"), "verified")
    expect("equation/wrong", rv.verify_equation_value("t=11.440", "11.442", lhs="t"), "refuted")
    expect("equation/lhs-mismatch", rv.verify_equation_value("x=1", "1", lhs="g′(8)"), "unknown")
    expect("equation/bare", rv.verify_equation_value("11.442", "11.442", lhs="t"), "verified")
    expect("equation/pi", rv.verify_equation_value("g(0)=−9π/2", "−9π/2", lhs="g(0)"), "verified")
    expect("equation/symbolic",
           rv.verify_equation_value("H(t)=20+55e^(−t/15)", "20 + 55e^(−t/15)",
                                    lhs="H(t)", compare="symbolic"), "verified")
    expect("equation/multi-value",
           rv.verify_equation_value("x=0,6", "0", lhs="x"), "unknown")

    expect("set/exact", rv.verify_value_set("x=−3, x=3, x=6", ["-3", "3", "6"],
                                            mode="exact", variable="x"), "verified")
    expect("set/exact-missing", rv.verify_value_set("x=−3, x=3", ["-3", "3", "6"],
                                                    mode="exact", variable="x"), "refuted")
    expect("set/exact-extra", rv.verify_value_set("x=−3, x=3, x=6, x=9", ["-3", "3", "6"],
                                                  mode="exact", variable="x"), "refuted")
    expect("set/anyof", rv.verify_value_set("θ=0.553", ["0.554", "0.553"],
                                            mode="anyOf", variable="θ"), "verified")
    expect("set/allowed", rv.verify_value_set("x=1", ["1"], mode="allowedExtra",
                                              variable="x", allowed=["1", "-3", "3"]), "verified")
    expect("set/allowed-extra", rv.verify_value_set("x=1, x=−3", ["1"], mode="allowedExtra",
                                                    variable="x", allowed=["1", "-3", "3"]), "verified")
    expect("set/allowed-bad", rv.verify_value_set("x=1, x=2", ["1"], mode="allowedExtra",
                                                  variable="x", allowed=["1", "-3", "3"]), "refuted")

    abs_pattern = "integral(abs(diff(x, t)), t, 1, 4)"
    expect("shape/abs-integral", rv.verify_shape("∫₁⁴ |x′(t)| dt", abs_pattern), "verified")
    expect("shape/abs-integral-latex", rv.verify_shape("\\int_{1}^{4} |x'(t)| dt", abs_pattern), "verified")
    expect("shape/no-abs", rv.verify_shape("∫₁⁴ x′(t) dt", abs_pattern), "refuted")
    expect("shape/wrong-bounds", rv.verify_shape("∫₀⁴ |x′(t)| dt", abs_pattern), "refuted")

    speed_pattern = "sqrt(prime(x, 2)**2 + prime(y, 2)**2)"
    expect("shape/speed", rv.verify_shape("√(x′(2)²+y′(2)²)", speed_pattern), "verified")
    expect("shape/speed-minus", rv.verify_shape("√(x′(2)²−y′(2)²)", speed_pattern), "refuted")

    avg_pattern = "integral(C(t), t, 0, 4) / 4"
    expect("shape/average", rv.verify_shape("(1/4)∫₀⁴ C(t)dt", avg_pattern), "verified")
    expect("shape/average-no-div", rv.verify_shape("∫₀⁴ C(t)dt", avg_pattern), "refuted")

    improper_pattern = "integral(exp(4 - 2*x), x, 2, oo)"
    expect("shape/improper", rv.verify_shape("∫₂^∞ e^(4−2x)dx", improper_pattern), "verified")
    expect("shape/improper-exponent", rv.verify_shape("∫₂^∞ e^(4−x)dx", improper_pattern), "refuted")

    spec = {"lo": "5.2218", "hi": "8", "loClosed": False, "hiClosed": True}
    expect("interval/bracket", rv.verify_interval("(5.2218, 8]", spec), "verified")
    expect("interval/inequality", rv.verify_interval("5.2218 < t <= 8", spec), "verified")
    expect("interval/closing", rv.verify_interval("[5.2218, 8]", spec), "refuted")
    expect("interval/right-open", rv.verify_interval("(5.2218, 8)", spec), "refuted")
    expect("interval/endpoint", rv.verify_interval("(5.2219, 8]", spec), "refuted")
    expect("interval/unparsable", rv.verify_interval("差不多", spec), "unknown")

    optional_spec = {"lo": "1", "hi": "3", "loClosed": False, "hiClosed": False,
                     "closedOptional": True}
    expect("interval/optional-open", rv.verify_interval("(1,3)", optional_spec), "verified")
    expect("interval/optional-closed", rv.verify_interval("[1,3]", optional_spec), "verified")
    expect("interval/optional-endpoint", rv.verify_interval("[1,4]", optional_spec), "refuted")

    verdict = rv.verify_justification("因为 f 连续且可导", ["连续", "可导"])
    expect("justification/full-is-not-verified", verdict, "unknown")
    expect("justification/partial", rv.verify_justification("因为 f 连续", ["连续", "可导"]), "partial")
    expect("justification/none", rv.verify_justification("不会", ["连续", "可导"]), "notShown")


def run_compile_gate():
    data, errors = load_rubrics(RUBRICS)
    tasks = data.get("tasks") or []
    units = sum(len(t.get("units") or []) for t in tasks)
    check("compile/no-errors", not errors, "; ".join(errors[:5]))
    check("compile/task-count", len(tasks) == 10, f"got {len(tasks)}")
    check("compile/unit-count", units == 20, f"got {units}")


def run_missing_evidence_cases():
    from grade_rubric import grade_task
    task = {
        "taskId": "TEST-MISSING",
        "title": "缺证据队列回归",
        "units": [
            {"id": "P1", "kind": "equation_value", "title": "方程答案",
             "points": 1, "evidenceTarget": "finalAnswer", "lhs": "t",
             "expected": {"ref": "literal", "value": "11.442"},
             "tolerance": {"abs": 5e-4}, "dependsOn": []},
            {"id": "P2", "kind": "value_set", "title": "多值集合",
             "points": 1, "evidenceTarget": "finalAnswer", "variable": "x",
             "values": ["-3", "3", "6"], "mode": "exact",
             "tolerance": {"abs": 5e-4}, "dependsOn": []},
        ],
    }
    report = grade_task(task, {"steps": [], "finalAnswer": None})
    first, second = report["units"]
    check("missing/equation-status", first["status"] == "notShown", first["status"])
    check("missing/equation-hint", "t =" in first.get("missingEvidence", ""),
          first.get("missingEvidence", ""))
    check("missing/set-status", second["status"] == "notShown", second["status"])
    check("missing/set-hint", "x" in second.get("missingEvidence", "")
          and "3" in second.get("missingEvidence", ""), second.get("missingEvidence", ""))

    numeric_task = {
        "taskId": "TEST-NUMERIC-NOISE",
        "title": "文字噪声不算待复核",
        "units": [
            {"id": "P1", "kind": "numeric", "title": "过程值", "points": 1,
             "evidenceTarget": "steps", "expected": {"ref": "literal", "value": "8.25"},
             "tolerance": {"abs": 5e-4}, "dependsOn": []},
        ],
    }
    noise = grade_task(numeric_task,
                       {"steps": [{"id": "s1", "text": "(s)", "expressions": ["(s)"]}],
                        "finalAnswer": None})
    check("missing/numeric-noise-notShown", noise["statuses"]["P1"] == "notShown",
          noise["statuses"]["P1"])
    check("missing/numeric-noise-hint", "不含数字" in noise["units"][0].get("missingEvidence", ""),
          noise["units"][0].get("missingEvidence", ""))


def run_candidate_policy_cases():
    from grade_rubric import grade_task
    task = {
        "taskId": "TEST-CANDIDATE",
        "title": "低置信候选策略",
        "units": [
            {"id": "P1", "kind": "numeric", "title": "答案", "points": 1,
             "evidenceTarget": "finalAnswer",
             "expected": {"ref": "literal", "value": "8.25"},
             "tolerance": {"abs": 5e-4}, "dependsOn": []},
        ],
    }
    hit = grade_task(task, {"steps": [], "finalAnswer": "8.25",
                            "finalSource": "omniedu_consensus"})
    check("candidate/verified-met", hit["statuses"]["P1"] == "met",
          hit["statuses"]["P1"])
    check("candidate/source-tag",
          hit["units"][0].get("cert", {}).get("source") == "omniedu_consensus",
          str(hit["units"][0].get("cert")))

    miss = grade_task(task, {"steps": [], "finalAnswer": "9.99",
                             "finalSource": "omniedu_consensus"})
    check("candidate/refuted-not-wrong", miss["statuses"]["P1"] == "notShown",
          miss["statuses"]["P1"])
    check("candidate/refuted-hint", "候选" in miss["units"][0].get("missingEvidence", ""),
          miss["units"][0].get("missingEvidence", ""))

    strict = grade_task(task, {"steps": [], "finalAnswer": "9.99",
                               "finalSource": "ocr_low"})
    check("candidate/strict-wrong", strict["statuses"]["P1"] == "wrong",
          strict["statuses"]["P1"])


def run_part_report_cases():
    from part_report import summarize_part
    task = {"taskId": "2025-Q1-A", "units": [{"id": "P1"}, {"id": "P2"},
                                             {"id": "P3"}, {"id": "P4"}]}
    actual = {"units": [
        {"unit": "P1", "kind": "numeric", "status": "met",
         "awardedPoints": 1, "maxPoints": 1},
        {"unit": "P2", "kind": "manual", "status": "needsHuman",
         "awardedPoints": 0, "maxPoints": 1},
        {"unit": "P3", "kind": "numeric", "status": "wrong",
         "awardedPoints": 0, "maxPoints": 1},
        {"unit": "P4", "kind": "numeric", "status": "notShown",
         "awardedPoints": 0, "maxPoints": 1},
    ]}
    part = summarize_part(actual, task, "t1", "p1.png", "topic", "official")
    check("part/total", part["points_total"] == 4, str(part))
    check("part/verified", part["verified_points"] == 1, str(part))
    check("part/range", part["score_low"] == 1 and part["score_high"] == 3, str(part))
    check("part/manual", part["manual_points"] == 1, str(part))
    check("part/missing", part["missing_points"] == 1, str(part))
    check("part/flags", set(part["flags"]) == {"has_wrong", "needs_review", "missing_evidence"},
          str(part["flags"]))


def run_prerequisite_gate_cases():
    from grade_rubric import grade_task
    task = {
        "taskId": "TEST-GATE",
        "title": "mustHaveEarned 硬门槛",
        "units": [
            {"id": "P5", "kind": "numeric", "title": "过程", "points": 1,
             "evidenceTarget": "steps", "expected": {"ref": "literal", "value": "1252"},
             "tolerance": {"abs": 5e-4}, "dependsOn": []},
            {"id": "P6", "kind": "numeric", "title": "答案", "points": 1,
             "evidenceTarget": "finalAnswer", "expected": {"ref": "literal", "value": "1252"},
             "tolerance": {"abs": 5e-4}, "dependsOn": [], "mustHaveEarned": ["P5"]},
        ],
    }
    blocked = grade_task(task, {"steps": [], "finalAnswer": "1252"})
    check("gate/prerequisite-unmet", blocked["statuses"]["P6"] == "needsHuman",
          blocked["statuses"]["P6"])
    check("gate/prerequisite-zero", blocked["units"][1]["awardedPoints"] == 0,
          str(blocked["units"][1]))
    blocked["units"][0].update(status="met", awardedPoints=1.0,
                               cert={"source": "human_review"})
    from grade_rubric import refresh_prerequisite_gates
    refresh_prerequisite_gates(blocked["units"])
    check("gate/human-decision-restores", blocked["units"][1]["status"] == "met",
          blocked["units"][1]["status"])
    allowed = grade_task(task, {"steps": [{"id": "s1", "text": "1252", "expressions": ["1252"]}],
                                "finalAnswer": "1252"})
    check("gate/prerequisite-met", allowed["statuses"]["P6"] == "met",
          allowed["statuses"]["P6"])


def main() -> int:
    run_verifier_cases()
    run_compile_gate()
    run_missing_evidence_cases()
    run_prerequisite_gate_cases()
    run_candidate_policy_cases()
    run_part_report_cases()
    failed = [row for row in CASES if not row[1]]
    for name, ok, detail in CASES:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ---- {detail}" if not ok else ""))
    print(f"\n{len(CASES) - len(failed)}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
