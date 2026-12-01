#!/usr/bin/env python3
"""rubric-as-code 判分运行时（M2 pilot）。

链路：证据候选 -> 验证器 -> unit 状态 + 证书 -> 聚合证书/分值。
unit 语义沿用 v1：met/partial/notShown/wrong/needsHuman；
只有解析成功且比对失败才判 wrong，解析失败一律 needsHuman。

用法：
  python3 scripts/grade_rubric.py
  python3 scripts/grade_rubric.py --gate 0.8
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rubric_verifiers as rv
from rubric_v2 import load_rubrics

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUBRICS = ROOT / "train/eval/private/rubrics_v2.json"
DEFAULT_CASES = ROOT / "train/eval/private/frq_grade_10x4_20261116/cases.json"
DEFAULT_OUT = ROOT / "train/eval/private/rubric_as_code_20261129"


def _candidate_score(text: str) -> int:
    """队列展示用：优先含等式/数字、长度合理的候选，少展示 (s) 这类噪声。"""
    body = str(text or "")
    score = min(4, sum(ch.isdigit() for ch in body))
    if "=" in body:
        score += 3
    if 0 < len(body) <= 48:
        score += 1
    return score


def missing_evidence_hint(unit: dict) -> str:
    kind = unit.get("kind")
    target = unit.get("evidenceTarget", "any")
    where = "最终答案" if target == "finalAnswer" else ("过程步骤" if target == "steps" else "答案或步骤")
    if kind == "numeric":
        return f"需要{where}中的目标值（期望 {unit.get('expected', {}).get('value', '')}）"
    if kind == "equation_value":
        lhs = unit.get("lhs") or "答案"
        return (f"需要含「{lhs} =」的{where}（期望 "
                f"{unit.get('expected', {}).get('value', '')}）；可查答案行或局部放大图")
    if kind == "value_set":
        values = "、".join(unit.get("values") or [])
        variable = unit.get("variable") or "答案"
        return f"需要 {variable} 的完整取值集合（期望 {values}）；可查答案行或多值列表"
    if kind == "interval":
        spec = unit.get("interval") or {}
        return f"需要区间作答（期望 {spec.get('lo')} 到 {spec.get('hi')}）"
    if kind == "shape":
        return f"需要含指定结构的表达式（{unit.get('pattern', '')}）"
    if kind == "symbolic":
        return f"需要等价表达式（{unit.get('expected', {}).get('value', '')}）"
    return "需要相关步骤或最终答案"


def evidence_candidates(unit, solution) -> list[str]:
    step_exprs = [e for step in solution.get("steps", []) for e in step.get("expressions", [])]
    final = solution.get("finalAnswer")
    target = unit.get("evidenceTarget", "any")
    if target == "steps":
        candidates = list(step_exprs)
    elif target == "finalAnswer":
        candidates = [] if final is None else [final]
    else:
        candidates = step_exprs + ([] if final is None else [final])

    # 题目按 part 切分，final 就是该小题的答案；用“左侧=final”替换裸 final，
    # 避免裸数值（复杂左侧无法确认）的 unknown 盖过方程候选的 refuted。
    if unit.get("kind") == "equation_value" and unit.get("lhs") and final is not None:
        candidates = [f"{unit['lhs']}={final}"] + [c for c in candidates if c != final]
    if unit.get("kind") == "value_set" and unit.get("variable") and final is not None:
        candidates = [f"{unit['variable']}={final}"] + [c for c in candidates if c != final]
    return candidates


def solution_text(solution) -> str:
    parts = []
    for step in solution.get("steps", []):
        parts.append(step.get("text", ""))
        parts.extend(step.get("expressions", []))
    if solution.get("finalAnswer"):
        parts.append(solution["finalAnswer"])
    return "\n".join(parts)


def verify_claim(unit, candidate: str) -> rv.Verdict:
    kind = unit["kind"]
    if kind == "numeric":
        tol = unit.get("tolerance") or {}
        return rv.verify_numeric(candidate, unit["expected"]["value"],
                                 tol_abs=float(tol.get("abs", 5e-4)),
                                 tol_rel=float(tol.get("rel", 0.0)))
    if kind == "symbolic":
        tol = unit.get("tolerance") or {}
        return rv.verify_symbolic(candidate, unit["expected"]["value"],
                                  tol_abs=float(tol.get("abs", 1e-9)),
                                  tol_rel=float(tol.get("rel", 1e-6)),
                                  mode=unit.get("mode", "exact"),
                                  basis=unit.get("basis", "x"))
    if kind == "shape":
        return rv.verify_shape(candidate, unit["pattern"])
    if kind == "equation_value":
        tol = unit.get("tolerance") or {}
        return rv.verify_equation_value(
            candidate, unit["expected"]["value"],
            lhs=unit.get("lhs"),
            compare=unit.get("compare", "numeric"),
            allow_bare=unit.get("allowBareValue", True),
            tol_abs=float(tol.get("abs", 5e-4)),
            tol_rel=float(tol.get("rel", 0.0)))
    if kind == "value_set":
        tol = unit.get("tolerance") or {}
        return rv.verify_value_set(
            candidate, unit.get("values") or [],
            mode=unit.get("mode", "exact"),
            variable=unit.get("variable"),
            allowed=unit.get("allowed"),
            tol_abs=float(tol.get("abs", 5e-4)))
    if kind == "interval":
        return rv.verify_interval(candidate, unit["interval"])
    return rv.Verdict("unknown", "none", f"未知 kind：{kind}", {})


def evaluate_unit(unit, solution) -> dict:
    unit_id = unit["id"]
    points = float(unit.get("points", 1))
    low_confidence_final = solution.get("finalSource") == "omniedu_consensus"
    result = {"unit": unit_id, "title": unit.get("title", ""), "kind": unit["kind"],
              "maxPoints": points}

    if unit["kind"] == "manual" or unit.get("requiresManualReview"):
        result.update(status="needsHuman", awardedPoints=0.0,
                      detail="人工项，需老师复核", verifier="manual", cert={})
        return result

    if unit["kind"] == "justification":
        verdict = rv.verify_justification(solution_text(solution), unit.get("keywords") or [])
        status = {"unknown": "needsHuman", "partial": "partial",
                  "notShown": "notShown"}.get(verdict.outcome, "needsHuman")
        result.update(status=status,
                      awardedPoints=points / 2 if status == "partial" else 0.0,
                      detail=verdict.detail, verifier="justification", cert=verdict.cert)
        if status in ("notShown", "needsHuman"):
            result["missingEvidence"] = missing_evidence_hint(unit)
        return result

    candidates = evidence_candidates(unit, solution)
    if not candidates:
        result.update(status="notShown", awardedPoints=0.0,
                      detail="未找到相关步骤或答案", verifier=unit["kind"], cert={},
                      missingEvidence=missing_evidence_hint(unit) + "；未读到相关作答")
        return result

    refuted, unknown = [], []
    for candidate in candidates:
        verdict = verify_claim(unit, candidate)
        if verdict.outcome == "verified":
            result.update(status="met", awardedPoints=points, detail=verdict.detail,
                          verifier=verdict.verifier, cert=verdict.cert, evidence=candidate)
            if low_confidence_final:
                result["cert"] = {**verdict.cert, "source": "omniedu_consensus"}
            return result
        if verdict.outcome == "unknown":
            unknown.append((candidate, verdict))
        else:
            refuted.append((candidate, verdict))

    if unknown:
        candidate, verdict = max(unknown, key=lambda item: _candidate_score(item[0]))
        if (unit.get("kind") == "numeric"
                and all(not any(ch.isdigit() for ch in str(text)) for text, _ in unknown)):
            result.update(status="notShown", awardedPoints=0.0,
                          detail="未读到可解析的数值证据",
                          verifier=verdict.verifier, cert=verdict.cert, evidence=candidate,
                          missingEvidence=missing_evidence_hint(unit) + "；现有候选不含数字")
            return result
        if low_confidence_final and unit.get("evidenceTarget") == "finalAnswer":
            result.update(status="notShown", awardedPoints=0.0,
                          detail="低置信候选无法自动确认，未自动判分",
                          verifier=verdict.verifier,
                          cert={**verdict.cert, "source": "omniedu_consensus"},
                          evidence=candidate,
                          missingEvidence=missing_evidence_hint(unit) + "；候选无法自动确认")
            return result
        result.update(status="needsHuman", awardedPoints=0.0, detail=verdict.detail,
                      verifier=verdict.verifier, cert=verdict.cert, evidence=candidate,
                      missingEvidence=missing_evidence_hint(unit) + "；已有候选但无法自动确认")
        return result

    candidate, verdict = max(refuted, key=lambda item: _candidate_score(item[0]))
    if low_confidence_final and unit.get("evidenceTarget") == "finalAnswer":
        result.update(status="notShown", awardedPoints=0.0,
                      detail="低置信候选与标准不一致，未自动判错",
                      verifier=verdict.verifier, cert={**verdict.cert, "source": "omniedu_consensus"},
                      evidence=candidate,
                      missingEvidence=missing_evidence_hint(unit) + "；候选答案与标准不一致，建议人工核对")
        return result
    result.update(status="wrong", awardedPoints=0.0, detail=verdict.detail,
                  verifier=verdict.verifier, cert=verdict.cert, evidence=candidate)
    if len(refuted) > 1:
        result["otherRefuted"] = [c for c, _ in refuted[1:]]
    return result


def grade_task(task: dict, solution: dict, subjective: bool = False) -> dict:
    units = list(task["units"])
    if subjective:
        # 与既有 10×4 回归集/ Swift 测试一致：subjective 变体临时追加人工解释项
        units.append({"id": "explanation", "kind": "manual", "title": "解释/建模说明",
                      "points": 1, "evidenceTarget": "any"})

    results = [evaluate_unit(unit, solution) for unit in units]
    statuses = {row["unit"]: row["status"] for row in results}
    # mustHaveEarned 是硬门槛：前置评分点未拿到时，后续点不能自动给分
    for unit, row in zip(units, results):
        required = unit.get("mustHaveEarned") or []
        if not required:
            continue
        row["mustHaveEarned"] = list(required)
        unmet = [dep for dep in required if statuses.get(dep) != "met"]
        if unmet and row["status"] != "needsHuman":
            row.update(gateBaseStatus=row["status"],
                       gateBaseAwardedPoints=row["awardedPoints"],
                       gateBaseDetail=row["detail"],
                       gateBaseVerifier=row["verifier"],
                       gateBaseCert=row.get("cert", {}),
                       status="needsHuman", awardedPoints=0.0,
                       detail=f"前置评分点未拿到：{', '.join(unmet)}",
                       verifier="prerequisiteGate")
    statuses = {row["unit"]: row["status"] for row in results}
    awarded = sum(row["awardedPoints"] for row in results)
    max_points = sum(row["maxPoints"] for row in results)

    missing = []
    for unit in units:
        for dep in (unit.get("dependsOn") or []) + (unit.get("mustHaveEarned") or []):
            if statuses.get(dep) in ("notShown", "wrong", "needsHuman"):
                missing.append(dep)
    missing = sorted(set(missing))

    final_unit = next((u for u in units if u.get("evidenceTarget") == "finalAnswer"), None)
    if any(status == "needsHuman" for status in statuses.values()):
        certificate = "needsReview"
    elif final_unit is not None and statuses.get(final_unit["id"]) in ("notShown", "wrong"):
        certificate = "insufficientEvidence"
    elif all(status == "met" for status in statuses.values()):
        certificate = "verified"
    else:
        certificate = "partial"

    return {"statuses": statuses, "certificate": certificate,
            "awardedPoints": awarded, "maxPoints": max_points,
            "missingPrerequisites": missing, "units": results}


def refresh_prerequisite_gates(units: list[dict]) -> int:
    """人工回填后重算 mustHaveEarned：前置 met 则恢复自动结论，否则保持 gate。"""
    changed = 0
    statuses = {unit["unit"]: unit["status"] for unit in units}
    for unit in units:
        required = unit.get("mustHaveEarned") or []
        if not required:
            continue
        # 人审结论优先于自动 gate，不能被前置状态覆盖
        if (unit.get("cert") or {}).get("source") == "human_review":
            continue
        unmet = [dep for dep in required if statuses.get(dep) != "met"]
        if unmet:
            if unit["status"] != "needsHuman":
                unit.setdefault("gateBaseStatus", unit["status"])
                unit.setdefault("gateBaseAwardedPoints", unit["awardedPoints"])
                unit.setdefault("gateBaseDetail", unit.get("detail", ""))
                unit.setdefault("gateBaseVerifier", unit.get("verifier", ""))
                unit.setdefault("gateBaseCert", unit.get("cert", {}))
                unit.update(status="needsHuman", awardedPoints=0.0,
                            detail=f"前置评分点未拿到：{', '.join(unmet)}",
                            verifier="prerequisiteGate")
                changed += 1
        elif unit.get("verifier") == "prerequisiteGate" and "gateBaseStatus" in unit:
            unit.update(status=unit["gateBaseStatus"],
                        awardedPoints=unit.get("gateBaseAwardedPoints", 0.0),
                        detail=unit.get("gateBaseDetail", ""),
                        verifier=unit.get("gateBaseVerifier", ""),
                        cert=unit.get("gateBaseCert", {}))
            changed += 1
        if "mustHaveEarned" in unit:
            statuses[unit["unit"]] = unit["status"]
    return changed


def compare(actual: dict, expected: dict) -> dict:
    unit_checks = {key: actual["statuses"].get(key) == value
                   for key, value in expected["statuses"].items()}
    return {
        "unit_match": all(unit_checks.values()),
        "unit_checks": unit_checks,
        "cert_match": actual["certificate"] == expected["certificate"],
        "points_match": abs(actual["awardedPoints"] - expected["awardedPoints"]) < 1e-9,
        "missing_match": sorted(actual["missingPrerequisites"]) == sorted(expected["missingPrerequisites"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rubrics", default=str(DEFAULT_RUBRICS))
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--gate", type=float, default=0.8)
    args = parser.parse_args()

    data, errors = load_rubrics(args.rubrics)
    if errors:
        for error in errors:
            print("RUBRIC ERROR:", error)
        return 1
    tasks = {task["taskId"]: task for task in data["tasks"]}
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))

    report = []
    unit_total = unit_hit = 0
    case_pass = 0
    for case in cases:
        task = tasks.get(case["rubricID"])
        if task is None:
            print("缺少 rubric:", case["rubricID"])
            return 1
        actual = grade_task(task, case["solution"], subjective=case["variant"] == "subjective")
        checks = compare(actual, case["expected"])
        for key, ok in checks["unit_checks"].items():
            unit_total += 1
            unit_hit += int(ok)
        if all(checks[key] for key in ("unit_match", "cert_match", "points_match", "missing_match")):
            case_pass += 1
        report.append({"id": case["id"], "variant": case["variant"],
                       "actual": actual, "expected": case["expected"], "checks": checks})

    unit_rate = unit_hit / unit_total if unit_total else 0.0
    summary = {
        "cases": len(cases),
        "case_pass": case_pass,
        "case_pass_rate": case_pass / len(cases) if cases else 0.0,
        "unit_total": unit_total,
        "unit_hit": unit_hit,
        "unit_rate": unit_rate,
        "gate": args.gate,
        "gate_pass": unit_rate >= args.gate,
        "variants": dict(Counter(case["variant"] for case in cases)),
        "cert_match": sum(1 for row in report if row["checks"]["cert_match"]),
        "points_match": sum(1 for row in report if row["checks"]["points_match"]),
        "missing_match": sum(1 for row in report if row["checks"]["missing_match"]),
        "failures": [
            {"id": row["id"], "checks": row["checks"],
             "actual_statuses": row["actual"]["statuses"],
             "expected_statuses": row["expected"]["statuses"],
             "actual_certificate": row["actual"]["certificate"],
             "expected_certificate": row["expected"]["certificate"]}
            for row in report
            if not all(row["checks"][key] for key in ("unit_match", "cert_match", "points_match", "missing_match"))
        ],
    }

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nreport: {out / 'report.json'}")
    return 0 if summary["gate_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
