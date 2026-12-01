#!/usr/bin/env python3
"""确定性 LaTeX/文本解析 + CAS 判分原型（不走 LLM）。

流程：
学生文本 → 抽取步骤表达式/最终答案 → SymPy 解析/等价验证 → rubric 五态 → 证书。
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

import sympy as sp
from sympy.parsing.latex import parse_latex

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "train/eval/private/frq_grade_10x4_20261116/cases.json"
RUBRICS = ROOT / "train/eval/private/frq_rubrics_v1.json"
OUT_DIR = ROOT / "train/eval/private/frq_latex_cas_10x4_20261116"

MATH_TOKEN = re.compile(r"[0-9A-Za-z+\-*/^().,|√∫∞π′·²³⁴₀₁₂₃₄₅₆₇₈₉\s]+")
MATH_BLOCK = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$", re.S)
MATCH_SOURCE = Counter()
SUBSCRIPT = {"₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
             "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9"}
SUPERSCRIPT = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
               "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9"}


def clean_text(text):
    text = text.replace("$$", "").replace("$", "")
    text = re.sub(r"\\left|\\right|\\,|\\;|\\!|\\quad", "", text)
    text = re.sub(r"\\text\{[^}]*\}|\\mathrm\{[^}]*\}", "", text)
    text = text.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    return text.replace("−", "-").replace("·", "*").replace("×", "*").strip()


def to_latex(token):
    """Unicode 数学符号转 LaTeX；SymPy 的 parse_latex 只吃 LaTeX 形式。"""
    token = token.replace("−", "-").replace("·", r"\cdot ").replace("×", r"\times ")
    token = token.replace("∫", r"\int").replace("√", r"\sqrt")
    token = token.replace("∞", r"\infty").replace("π", r"\pi").replace("′", "'")
    token = re.sub(r"[₀₁₂₃₄₅₆₇₈₉]+",
                   lambda m: "_{" + "".join(SUBSCRIPT[c] for c in m.group(0)) + "}", token)
    token = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+",
                   lambda m: "^{" + "".join(SUPERSCRIPT[c] for c in m.group(0)) + "}", token)
    token = re.sub(r"\^(?!\{)(\\[A-Za-z]+|[A-Za-z0-9.]+)", r"^{\1}", token)
    return token


def sqrt_braces(s):
    """把 `\\sqrt(...)` 改成 `\\sqrt{...}`；SymPy 只认花括号形式。"""
    while "\\sqrt(" in s:
        i = s.index("\\sqrt(")
        start = i + len("\\sqrt(")
        depth, j = 1, start
        while j < len(s) and depth:
            if s[j] == "(":
                depth += 1
            elif s[j] == ")":
                depth -= 1
            j += 1
        if depth:
            break
        s = s[:i] + "\\sqrt{" + s[start:j - 1] + "}" + s[j:]
    return s


def latex_expr(expr):
    """把测试数据里的 Unicode/纯文本表达式转成真正的 LaTeX。"""
    s = expr.replace("−", "-")
    # parse_latex 会把 ^(1/2) 当成普通括号，静默丢掉指数；先统一成 ^{...}
    s = re.sub(r"\^\(([^()]*)\)", r"^{\1}", s)
    s = re.sub(r"e\^\(([^)]*)\)", r"e^{\1}", s)
    # √ 后无括号时 to_latex 会生成 \sqrt37，parse_latex 无法识别
    s = re.sub(r"√\s*\(([^()]*)\)", r"\\sqrt{\1}", s)
    s = re.sub(r"√\s*([0-9]+(?:\.[0-9]+)?)", r"\\sqrt{\1}", s)
    s = re.sub(r"√\s*([A-Za-z])", r"\\sqrt{\1}", s)
    # ASCII sqrt(x) 直接交给 parse_latex 会被拆成 s*q*r*t(x)
    s = re.sub(r"\bsqrt\s*\(", r"\\sqrt(", s)
    s = re.sub(r"\(([-+0-9.]+)\)/([-+0-9.]+)", r"\\frac{\1}{\2}", s)
    s = re.sub(r"([0-9.]+)/([0-9.]+)", r"\\frac{\1}{\2}", s)
    s = to_latex(s)
    return sqrt_braces(s)


def normalize_token(token):
    token = clean_text(token)
    for k, v in SUPERSCRIPT.items():
        token = token.replace(k, "**" + v)
    token = token.replace("√", "sqrt").replace("∞", "oo").replace("π", "pi")
    token = token.replace("′", "'")
    return token.replace(" ", "")


def to_sympy(token):
    if token is None:
        return None
    latex = latex_expr(token)
    if "**" not in latex:
        try:
            return parse_latex(latex)
        except Exception:
            pass
    py = re.sub(r"\^\{([^{}]*)\}", r"**(\1)", latex)
    py = py.replace("^", "**")
    try:
        return sp.sympify(py)
    except Exception:
        pass
    try:
        return parse_latex(latex)
    except Exception:
        return None


def equiv(student, expected):
    s, e = token_text(student), token_text(expected)
    if s == e:
        MATCH_SOURCE["exact"] += 1
        return "verified"
    a, b = to_sympy(student), to_sympy(expected)
    if a is None or b is None:
        MATCH_SOURCE["unknown"] += 1
        return "unknown"
    try:
        if a == b or sp.simplify(a - b) == 0:
            MATCH_SOURCE["cas"] += 1
            return "verified"
        av, bv = sp.N(a), sp.N(b)
        if av.is_real and bv.is_real and abs(float(av) - float(bv)) <= 1e-4 * max(1.0, abs(float(bv))):
            MATCH_SOURCE["cas"] += 1
            return "verified"
        MATCH_SOURCE["refuted"] += 1
        return "refuted"
    except Exception:
        MATCH_SOURCE["unknown"] += 1
        return "unknown"


def token_text(value):
    return None if value is None else normalize_token(str(value))


def math_tokens(text):
    """按行提取完整表达式；空格保留，否则积分号会被切成 `∫₁⁴` 和 `|x′(t)|`。"""
    out = []
    for m in MATH_TOKEN.finditer(clean_text(text)):
        token = m.group(0).strip()
        if not token:
            continue
        if any(ch.isdigit() for ch in token) or any(ch in token for ch in "√∫"):
            out.append(token)
    return out


def math_units(text):
    """优先取 `$...$` 整块；没有定界符才退回按数学字符切。"""
    blocks = [m.group(1) or m.group(2) for m in MATH_BLOCK.finditer(text)]
    blocks = [b.strip() for b in blocks if b and b.strip()]
    return blocks if blocks else math_tokens(text)


def extract_final(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines:
        m = re.search(r"最终答案\s*[：:]\s*(.+)$", line)
        if m:
            units = math_units(m.group(1))
            return units[-1] if units else None
        m = re.search(r"答案\s*[：:]\s*(.+)$", line)
        if m:
            units = math_units(m.group(1))
            return units[-1] if units else None
    for line in reversed(lines):
        if "=" in line:
            units = math_units(line.split("=")[-1])
            if units:
                return units[-1]
    units = math_units(text)
    return units[-1] if units else None


def extract_steps(text):
    steps = []
    for line in text.splitlines():
        if re.search(r"最终答案\s*[：:]|答案\s*[：:]", line):
            continue
        steps.extend(math_units(line))
    return steps


def evaluate(criterion, solution):
    if criterion.get("requiresManualReview"):
        return "needsHuman", 0, "主观项"
    expected = criterion.get("expectedExpression")
    if expected:
        target = criterion.get("evidenceTarget", "any")
        cands = []
        if target in ("steps", "any"):
            cands.extend(solution["steps"])
        if target == "finalAnswer":
            cands.extend([] if solution["finalAnswer"] is None else [solution["finalAnswer"]])
        elif target == "any" and solution["finalAnswer"] is not None:
            cands.append(solution["finalAnswer"])
        if not cands:
            return "notShown", 0, "未找到相关步骤或答案"
        saw_unknown = False
        for cand in cands:
            outcome = equiv(cand, expected)
            if outcome == "verified":
                return "met", criterion["maxPoints"], f"验证通过：{cand}"
            if outcome == "unknown":
                saw_unknown = True
        if saw_unknown:
            return "needsHuman", 0, "无法自动验证"
        return "wrong", 0, "有相关表达但验证不一致"
    keywords = criterion.get("keywords") or []
    if keywords:
        text = "\n".join(solution["steps"] + ([] if solution["finalAnswer"] is None else [solution["finalAnswer"]]))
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
        criteria.append({"id": "explanation", "title": "解释/建模说明", "maxPoints": 1,
                         "requiresManualReview": True, "dependsOn": []})
    statuses, awarded, max_points = {}, 0.0, 0.0
    for c in criteria:
        status, points, _ = evaluate(c, solution)
        statuses[c["id"]] = status
        awarded += points
        max_points += c["maxPoints"]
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


def student_text(solution, latex=False):
    lines = []
    for step in solution.get("steps", []):
        text = step.get("text", "")
        exprs = step.get("expressions", [])
        if latex:
            lines.append(f"{text} " + "；".join(f"${latex_expr(e)}$" for e in exprs))
        else:
            lines.append(f"{text} " + "；".join(exprs))
    final = solution.get("finalAnswer")
    if final:
        lines.append(f"最终答案：{'$' + latex_expr(final) + '$' if latex else final}")
    return "\n".join(lines)


def cas_selftest():
    """"字符串不同、CAS 判同"的最小证据集。"""
    MATCH_SOURCE.clear()
    pairs = [
        ("(69-85)/4", "-4"),
        ("1+6**2", "37"),
        ("144/3", "48"),
        (r"\frac{1}{2}", "0.5"),
        (r"\frac{2}{4}", r"\frac{1}{2}"),
        (r"2\sqrt{2}", r"\sqrt{8}"),
        (r"\sqrt{2}", "1.41421356237"),
        (r"30\cdot 0.15+30\cdot 0.10+15\cdot 0.05", "8.25"),
        (r"\int_{1}^{4} |x'(t)| dt", "∫₁⁴ |x′(t)| dt"),
        (r"\frac{1}{4}\int_{0}^{4} C(t) dt", "(1/4)∫₀⁴ C(t)dt"),
        (r"\int_{2}^{\infty} e^{4-2x} dx", "∫₂^∞ e^(4−2x)dx"),
    ]
    rows = [{"student": a, "expected": b, "outcome": equiv(a, b)} for a, b in pairs]
    return rows, dict(MATCH_SOURCE)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    args = parser.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    rubrics = {r["id"]: r for r in json.loads(RUBRICS.read_text(encoding="utf-8"))}
    inputs = []
    report = []
    for case in cases:
        inputs.append({"id": case["id"], "plain": student_text(case["solution"]),
                       "latex": student_text(case["solution"], latex=True)})
    (out / "inputs.json").write_text(json.dumps(inputs, ensure_ascii=False, indent=2), encoding="utf-8")

    selftest_rows, selftest_sources = cas_selftest()
    (out / "cas_selftest.json").write_text(
        json.dumps({"rows": selftest_rows, "sources": selftest_sources}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    by_mode = {}
    for mode in ("plain", "latex"):
        MATCH_SOURCE.clear()
        stats = Counter()
        for case in cases:
            text = student_text(case["solution"], latex=(mode == "latex"))
            final = extract_final(text)
            steps = extract_steps(text)
            solution = {"steps": steps, "finalAnswer": final}
            actual = grade(rubrics[case["rubricID"]], solution, case["variant"] == "subjective")
            expected = case["expected"]
            final_expected = case["solution"].get("finalAnswer")
            final_match = equiv(final, final_expected) == "verified"
            grade_match = (
                actual["certificate"] == expected["certificate"] and
                abs(actual["awardedPoints"] - expected["awardedPoints"]) < 1e-9 and
                all(actual["statuses"].get(k) == v for k, v in expected["statuses"].items())
            )
            stats["total"] += 1
            stats["final_parsed"] += final is not None
            stats["final_match"] += final_match
            stats["grade_match"] += grade_match
            stats[case["variant"] + "_total"] += 1
            stats[case["variant"] + "_grade_match"] += grade_match
            report.append({"id": case["id"], "mode": mode, "variant": case["variant"],
                           "text": text, "steps": steps, "final": final,
                           "final_match": final_match, "actual": actual,
                           "expected": expected, "grade_match": grade_match})
        stats["match_sources"] = dict(MATCH_SOURCE)
        by_mode[mode] = dict(stats)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(by_mode, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(by_mode, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()