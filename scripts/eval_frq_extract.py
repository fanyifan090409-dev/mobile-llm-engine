#!/usr/bin/env python3
"""评测 LLM 结构抽取 + SymPy rubric 判分原型。

输入：
- labels.json（期望学生解答）
- results.jsonl（模型抽取输出）
- rubrics_v1.json（rubric）
- cases.json（10×4 期望证书/状态）

输出：
- report.json（逐 case 抽取/判分结果）
- summary.json（抽取与判分汇总）
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

import sympy as sp

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "train/eval/private/frq_extract_10x4_20261116"
RUBRICS = ROOT / "train/eval/private/frq_rubrics_v1.json"
CASES = ROOT / "train/eval/private/frq_grade_10x4_20261116/cases.json"


def norm(value):
    if value is None:
        return None
    text = str(value).strip()
    text = text.replace(" ", "").replace("　", "")
    text = text.replace("−", "-").replace("·", "*").replace("×", "*")
    return text.lower()


def num(value):
    try:
        return float(sp.N(sp.sympify(str(value).replace("^", "**"))))
    except Exception:
        return None


def sympy_equiv(student, expected):
    s, e = norm(student), norm(expected)
    if s is None or e is None:
        return "unknown"
    if s == e:
        return "verified"
    # 纯数字/分数先走数值比较，避免 parse_expr 对格式敏感
    sn, en = num(student), num(expected)
    if sn is not None and en is not None:
        return "verified" if abs(sn - en) <= 1e-4 * max(1.0, abs(en)) else "refuted"
    def prep(text):
        return (text.replace("√", "sqrt").replace("∞", "oo")
                    .replace("^", "**").replace("−", "-").replace("·", "*"))
    try:
        a = sp.sympify(prep(student))
        b = sp.sympify(prep(expected))
        if sp.simplify(a - b) == 0:
            return "verified"
        return "refuted"
    except Exception:
        return "unknown"


def parse_json_output(text):
    if not text:
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        return json.loads(t[start:end + 1])
    except Exception:
        return None


def extract_solution(obj):
    if not isinstance(obj, dict):
        return None
    steps = obj.get("steps")
    if not isinstance(steps, list):
        return None
    final = obj.get("final_answer", obj.get("finalAnswer", None))
    clean_steps = []
    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            continue
        clean_steps.append({
            "id": str(step.get("id", f"s{idx + 1}")),
            "text": str(step.get("text", "")),
            "expressions": [str(x) for x in step.get("expressions", []) if x is not None],
        })
    return {"steps": clean_steps, "finalAnswer": None if final is None else str(final)}


def candidates(criterion, solution):
    target = criterion.get("evidenceTarget", "any")
    step_expr = [x for step in solution["steps"] for x in step["expressions"]]
    final = solution.get("finalAnswer")
    if target == "steps":
        return step_expr
    if target == "finalAnswer":
        return [] if final is None else [final]
    return step_expr + ([] if final is None else [final])


def all_text(solution):
    parts = [f'{s["text"]} {" ".join(s["expressions"])}' for s in solution["steps"]]
    if solution.get("finalAnswer"):
        parts.append(solution["finalAnswer"])
    return "\n".join(parts)


def evaluate(criterion, solution):
    if criterion.get("requiresManualReview"):
        return "needsHuman", 0, "主观项"
    expected = criterion.get("expectedExpression")
    if expected:
        cands = candidates(criterion, solution)
        if not cands:
            return "notShown", 0, "未找到相关步骤或答案"
        saw_unknown = False
        for cand in cands:
            outcome = sympy_equiv(cand, expected)
            if outcome == "verified":
                return "met", criterion["maxPoints"], f"验证通过：{cand}"
            if outcome == "unknown":
                saw_unknown = True
        if saw_unknown:
            return "needsHuman", 0, "无法自动验证"
        return "wrong", 0, "有相关表达但验证不一致"
    keywords = criterion.get("keywords") or []
    if keywords:
        text = all_text(solution)
        hits = [k for k in keywords if k in text]
        if len(hits) == len(keywords):
            return "met", criterion["maxPoints"], "证据齐全"
        if hits:
            return "partial", criterion["maxPoints"] / 2, "部分证据"
        return "notShown", 0, "未找到证据关键词"
    return "needsHuman", 0, "未配置自动验证规则"


def grade(rubric, solution, subjective):
    criteria = list(rubric["criteria"])
    if subjective:
        criteria.append({
            "id": "explanation", "kind": "justification", "title": "解释/建模说明",
            "maxPoints": 1, "requiresManualReview": True, "dependsOn": [],
        })
    statuses, awarded, max_points = {}, 0.0, 0.0
    for criterion in criteria:
        status, points, _ = evaluate(criterion, solution)
        statuses[criterion["id"]] = status
        awarded += points
        max_points += criterion["maxPoints"]
    if "needsHuman" in statuses.values():
        certificate = "needsReview"
    elif statuses.get("answer") in ("notShown", "wrong"):
        certificate = "insufficientEvidence"
    elif all(v == "met" for v in statuses.values()):
        certificate = "verified"
    else:
        certificate = "partial"
    return {"statuses": statuses, "awardedPoints": awarded, "maxPoints": max_points,
            "certificate": certificate}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default=str(DEFAULT_DIR))
    parser.add_argument("--results", default=str(DEFAULT_DIR / "results.jsonl"))
    args = parser.parse_args()
    base = Path(args.dir)
    labels = json.loads((base / "labels.json").read_text(encoding="utf-8"))
    rubrics = {r["id"]: r for r in json.loads(RUBRICS.read_text(encoding="utf-8"))}
    cases = {c["id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))}
    rows = [json.loads(line) for line in Path(args.results).read_text(encoding="utf-8").splitlines() if line.strip()]
    by_id = {r.get("task_id"): r for r in rows}

    schema_ok = final_ok = steps_ok = extract_ok = grading_ok = 0
    report = []
    schema_by_variant = Counter()
    for task_id, meta in labels.items():
        record = by_id.get(task_id, {})
        obj = parse_json_output(record.get("output", ""))
        extracted = extract_solution(obj)
        schema = extracted is not None
        expected = meta["expected_solution"]
        if schema:
            schema_ok += 1
            schema_by_variant[meta["variant"]] += 1
            final_match = norm(extracted.get("finalAnswer")) == norm(expected.get("finalAnswer"))
            exp_expr = [x for s in expected["steps"] for x in s.get("expressions", [])]
            got_expr = [x for s in extracted["steps"] for x in s.get("expressions", [])]
            step_match = [norm(x) for x in exp_expr] == [norm(x) for x in got_expr]
            final_ok += final_match
            steps_ok += step_match
            extract_ok += final_match and step_match
            actual_grade = grade(rubrics[meta["rubricID"]], extracted, meta["variant"] == "subjective")
        else:
            final_match = step_match = False
            actual_grade = None
        expected_grade = cases[meta["case_id"]]["expected"]
        grade_match = bool(actual_grade) and (
            actual_grade["certificate"] == expected_grade["certificate"] and
            abs(actual_grade["awardedPoints"] - expected_grade["awardedPoints"]) < 1e-9 and
            all(actual_grade["statuses"].get(k) == v for k, v in expected_grade["statuses"].items())
        )
        grading_ok += grade_match
        report.append({
            "task_id": task_id, "case_id": meta["case_id"], "variant": meta["variant"],
            "schema_ok": schema, "final_ok": final_match, "steps_ok": step_match,
            "extract_ok": final_match and step_match,
            "extracted": extracted, "expected_solution": expected,
            "actual_grade": actual_grade, "expected_grade": expected_grade,
            "grading_ok": grade_match, "output": record.get("output", ""),
        })

    total = len(labels)
    summary = {
        "items": total,
        "schema_ok": schema_ok,
        "schema_by_variant": dict(schema_by_variant),
        "final_ok": final_ok,
        "steps_ok": steps_ok,
        "extract_ok": extract_ok,
        "grading_ok": grading_ok,
        "accuracy": {
            "schema": schema_ok / total,
            "final": final_ok / total,
            "steps": steps_ok / total,
            "extract": extract_ok / total,
            "grading": grading_ok / total,
        },
    }
    (base / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (base / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()