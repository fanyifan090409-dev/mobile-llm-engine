#!/usr/bin/env python3
"""导出端侧验证器 golden 集：Python 参考实现 -> Swift 测试资源。

只覆盖已移植的 numeric / interval / manual 三类；symbolic/shape/justification
在 Swift 侧明确返回 unknown（未移植），单测单独断言，不混进 golden。

输出：engine/Tests/EngineKitTests/Resources/claim_verifier_golden.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rubric_verifiers as rv

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "engine/Tests/EngineKitTests/Resources/claim_verifier_golden.json"

NUMERIC_CASES = [
    ("numeric-exact", "0.0323", "0.0323", 5e-4),
    ("numeric-rounding", "0.03230004", "0.0323", 5e-4),
    ("numeric-last-digit-wrong", "0.0328", "0.0323", 5e-4),
    ("numeric-fraction", "1/2", "0.5", 5e-4),
    ("numeric-negative", "−0.47", "-0.47", 5e-4),
    ("numeric-multiply", "626·2", "1252", 5e-4),
    ("numeric-unit-tail", "12.305 厘米/秒", "12.305", 5e-4),
    ("numeric-trailing-ascii", "8.25 gallons", "8.25", 5e-4),
    ("numeric-tuple", "4.5, 1.5", "4.5", 5e-4),
    ("numeric-unparsable", "不会做", "1", 5e-4),
    ("numeric-ocr-form", "2.7780", "2.778", 5e-4),
    ("numeric-ocr-wrong", "2.787", "2.778", 5e-4),
]

INTERVAL_SPEC = {"lo": "5.2218", "hi": "8", "loClosed": False, "hiClosed": True}
INTERVAL_CASES = [
    ("interval-bracket", "(5.2218, 8]", INTERVAL_SPEC),
    ("interval-inequality", "5.2218 < t <= 8", INTERVAL_SPEC),
    ("interval-closing", "[5.2218, 8]", INTERVAL_SPEC),
    ("interval-right-open", "(5.2218, 8)", INTERVAL_SPEC),
    ("interval-endpoint", "(5.2219, 8]", INTERVAL_SPEC),
    ("interval-unparsable", "差不多", INTERVAL_SPEC),
    ("interval-optional-open", "(1,3)",
     {"lo": "1", "hi": "3", "loClosed": False, "hiClosed": False, "closedOptional": True}),
    ("interval-optional-closed", "[1,3]",
     {"lo": "1", "hi": "3", "loClosed": False, "hiClosed": False, "closedOptional": True}),
]

EQUATION_CASES = [
    ("equation-numeric", "t=11.442", "t", "11.442", 5e-4, True),
    ("equation-wrong", "t=11.440", "t", "11.442", 5e-4, True),
    ("equation-bare", "11.442", "t", "11.442", 5e-4, True),
    ("equation-lhs-mismatch", "x=1", "g′(8)", "1", 5e-4, True),
    ("equation-multi-value", "x=0,6", "x", "0", 5e-4, True),
]

VALUE_SET_CASES = [
    ("set-exact", "x=−3, x=3, x=6", "x", ["-3", "3", "6"], "exact", None),
    ("set-missing", "x=−3, x=3", "x", ["-3", "3", "6"], "exact", None),
    ("set-anyof", "θ=0.553", "θ", ["0.554", "0.553"], "anyOf", None),
    ("set-allowed", "x=1, x=−3", "x", ["1"], "allowedExtra", ["1", "-3", "3"]),
    ("set-allowed-bad", "x=1, x=2", "x", ["1"], "allowedExtra", ["1", "-3", "3"]),
]


def main() -> int:
    cases = []
    for name, student, expected, tol in NUMERIC_CASES:
        verdict = rv.verify_numeric(student, expected, tol_abs=tol)
        cases.append({"name": name, "kind": "numeric", "student": student,
                      "expectedValue": expected, "toleranceAbs": tol,
                      "expectedOutcome": verdict.outcome})
    for name, student, spec in INTERVAL_CASES:
        verdict = rv.verify_interval(student, spec)
        cases.append({"name": name, "kind": "interval", "student": student,
                      "interval": spec, "expectedOutcome": verdict.outcome})
    for name, student, lhs, expected, tol, allow_bare in EQUATION_CASES:
        verdict = rv.verify_equation_value(student, expected, lhs=lhs,
                                           allow_bare=allow_bare, tol_abs=tol)
        cases.append({"name": name, "kind": "equation_value", "student": student,
                      "lhs": lhs, "expectedValue": expected, "toleranceAbs": tol,
                      "allowBareValue": allow_bare,
                      "expectedOutcome": verdict.outcome})
    for name, student, variable, values, mode, allowed in VALUE_SET_CASES:
        verdict = rv.verify_value_set(student, values, mode=mode,
                                      variable=variable, allowed=allowed)
        cases.append({"name": name, "kind": "value_set", "student": student,
                      "variable": variable, "values": values, "mode": mode,
                      "allowed": allowed, "toleranceAbs": 5e-4,
                      "expectedOutcome": verdict.outcome})
    payload = {"generatedBy": "scripts/export_claim_golden.py",
               "pythonVerifier": "scripts/rubric_verifiers.py",
               "cases": cases}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"cases": len(cases),
                      "outcomes": {c["name"]: c["expectedOutcome"] for c in cases}},
                     ensure_ascii=False, indent=2))
    print(f"\ngolden: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
