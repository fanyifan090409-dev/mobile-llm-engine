#!/usr/bin/env python3
"""rubric-as-code 验证器层：把学生表达式与 v2 claim 做确定性对拍。

验证器（不走 LLM）：
- numeric    数值容差；
- symbolic   符号等价（simplify + 定义域内确定性抽样兜底）；
- shape      表达式结构签名（积分/绝对值/导数/exp 归一化）；
- interval   区间端点与开闭；
- justification 只做关键词结构检查，语义永不进 verified；
- manual     直接 needsHuman。

统一返回 Verdict(outcome, verifier, detail, cert)，cert 可直接序列化进判分证书。
"""
from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
import sys
from typing import Any

import sympy as sp
from sympy.parsing.latex import parse_latex
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr as parse_plain_expr,
    standard_transformations,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from latex_cas_grader import latex_expr


@dataclass
class Verdict:
    outcome: str  # verified / refuted / unknown / partial / notShown
    verifier: str
    detail: str
    cert: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"outcome": self.outcome, "verifier": self.verifier,
                "detail": self.detail, "cert": self.cert}


class PatternError(ValueError):
    pass


# ---------- 表达式解析 ----------

def _plausible(raw: str, expr) -> bool:
    """防 parse_latex 静默丢结构：输入有积分/绝对值/根号/多值，解析结果必须保留对应信息。"""
    try:
        if re.search(r",\s*[-+]?\d", raw):
            return False  # 4.5, 1.5 这类多值不能被截成第一个数
        if ("\\int" in raw or "∫" in raw) and not expr.has(sp.Integral):
            return False
        if "|" in raw and not expr.has(sp.Abs):
            return False
        if ("√" in raw or "\\sqrt" in raw or re.search(r"\bsqrt\s*[\(\d]", raw)):
            has_sqrt = any(isinstance(node, sp.Pow) and node.exp == sp.Rational(1, 2)
                           for node in sp.preorder_traversal(expr))
            if not has_sqrt:
                return False
    except Exception:
        return True
    return True


_PLAIN_TRANSFORMS = standard_transformations + (
    convert_xor, implicit_multiplication_application)
_PLAIN_CHARS = re.compile(r"^[0-9A-Za-z_+\-*/^().!,\s√π]+$")


def _plain_expr(text: str):
    """parse_latex 依赖 antlr4；缺库时对纯文本表达式退回 sympy 解析器。"""
    if not _PLAIN_CHARS.match(text) or re.search(r"\d\s+\d", text):
        return None
    try:
        expr = parse_plain_expr(text, transformations=_PLAIN_TRANSFORMS)
    except Exception:
        return None
    return expr if isinstance(expr, sp.Expr) else None


def parse_expr(text: Any):
    """学生/标准表达式 -> SymPy；返回 (expr, error)。不抛异常。"""
    if text is None:
        return None, "空表达式"
    raw = str(text).strip().replace("$", "")
    if not raw:
        return None, "空表达式"
    variants: list[str] = []

    def add_variant(value: str):
        value = value.strip()
        if value and value not in variants:
            variants.append(value)

    add_variant(raw)
    add_variant(raw.replace("\\left", "").replace("\\right", ""))
    add_variant(raw.replace("．", "."))
    add_variant(raw.replace("″", "''").replace("‴", "'''"))
    add_variant(re.sub(r"([A-Za-z0-9)])\s*([ⁿᵏ])",
                       lambda m: f"{m.group(1)}^{{{'n' if m.group(2) == 'ⁿ' else 'k'}}}",
                       raw))
    leading_dot = re.sub(r"^([-−]?)\.(\d)", r"\g<1>0.\2", raw.replace("．", "."))
    add_variant(leading_dot)
    zh_removed = re.sub(r"[\u4e00-\u9fff]+", " ", raw).strip()
    add_variant(zh_removed)
    add_variant(zh_removed.replace("\\left", "").replace("\\right", ""))
    for candidate in variants:
        try:
            expr = parse_latex(latex_expr(candidate))
        except Exception:
            continue
        if expr is not None and isinstance(expr, sp.Expr) and _plausible(candidate, expr):
            # parse_latex 可能把 \pi 解析成同名 Symbol，归一化回常数 π
            expr = expr.subs(sp.Symbol("pi"), sp.pi)
            return expr, None
    for candidate in variants:
        expr = _plain_expr(candidate)
        if expr is not None and _plausible(candidate, expr):
            expr = expr.subs(sp.Symbol("pi"), sp.pi)
            return expr, None
    # 单位尾巴：12.305 厘米/秒 -> 12.305；只在数字开头紧跟中文/单位时启用
    match = re.match(r"^\s*([-+]?\d+(?:\.\d+)?)\s*(?:[\u4e00-\u9fff°%]|$)", raw)
    if match:
        expr = _plain_expr(match.group(1))
        if expr is not None:
            return expr, None
    return None, f"无法解析：{raw[:60]}"


def _to_float(expr) -> float:
    if not isinstance(expr, sp.Expr):
        raise ValueError("非数学表达式")
    if getattr(expr, "free_symbols", set()):
        raise ValueError("含自由符号")
    value = sp.N(expr)
    if getattr(value, "is_real", None) is False:
        raise ValueError("非实数")
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("非实数或无法数值化") from exc
    if not math.isfinite(out):
        raise ValueError("非有限值")
    return out


# ---------- numeric ----------

def _decimal_comma_variant(student_text, expected_text) -> str | None:
    """OCR 常见 8,25；只有整数部分与标准值一致时才当小数点处理，避免 1,252→1.25。"""
    raw = str(student_text or "").strip()
    match = re.fullmatch(r"([-−]?\d{1,3}),(\d{1,3})(\s*(?:[\u4e00-\u9fff°%].*)?)", raw)
    if not match:
        return None
    expected, _ = parse_expr(expected_text)
    if expected is None:
        return None
    try:
        expected_value = float(sp.N(expected))
    except Exception:
        return None
    integer_part = match.group(1).replace("−", "-")
    expected_integer = str(int(abs(expected_value)))
    if integer_part.lstrip("-") != expected_integer:
        return None
    return f"{integer_part}.{match.group(2)}{match.group(3) or ''}"


def _stated_value(text: str):
    """从 `... at t = 2.154` / `when x = 3` 这类作答行里取出被明确指出的值。"""
    match = re.search(r"(?:at|when)\s+[A-Za-z]\s*=\s*([-+]?\d+(?:\.\d+)?)", str(text))
    return match.group(1) if match else None


def verify_numeric(student_text, expected_text, tol_abs=5e-4, tol_rel=0.0) -> Verdict:
    original_text = str(student_text)
    stated = _stated_value(original_text)
    if stated and stated != original_text.strip():
        retry = verify_numeric(stated, expected_text, tol_abs=tol_abs, tol_rel=tol_rel)
        if retry.outcome == "verified":
            retry.cert["method"] = "stated_at"
            retry.cert["original"] = original_text[:80]
            retry.detail = "从作答行中提取明确指出的值后数值一致"
            return retry
    student, err = parse_expr(student_text)
    if student is None:
        variant = _decimal_comma_variant(original_text, expected_text)
        if variant:
            student, err = parse_expr(variant)
            if student is not None:
                student_text = variant
    if student is None:
        return Verdict("unknown", "numeric", f"学生表达式解析失败：{err}",
                       {"raw": str(student_text)[:80]})
    expected, err = parse_expr(expected_text)
    if expected is None:
        return Verdict("unknown", "numeric", f"标准值解析失败：{err}", {})
    try:
        sv, ev = _to_float(student), _to_float(expected)
    except ValueError as exc:
        return Verdict("unknown", "numeric", f"无法数值化：{exc}",
                       {"student": str(student)[:80]})
    diff = abs(sv - ev)
    limit = max(float(tol_abs), float(tol_rel) * abs(ev))
    cert = {"student": sv, "expected": ev, "abs_diff": diff, "limit": limit}
    if diff < limit:
        return Verdict("verified", "numeric",
                       f"数值一致（差 {diff:.3g} < {limit:.3g}）", cert)
    variant = _decimal_comma_variant(student_text, expected_text)
    if variant:
        retry = verify_numeric(variant, expected_text, tol_abs=tol_abs, tol_rel=tol_rel)
        if retry.outcome == "verified":
            retry.cert["method"] = "decimal_comma"
            retry.cert["original"] = str(student_text)[:40]
            retry.detail = "按小数逗号归一后数值一致"
            return retry
    return Verdict("refuted", "numeric",
                   f"数值不一致（差 {diff:.3g} ≥ {limit:.3g}）", cert)


# ---------- symbolic ----------

_SAMPLE_VALUES = (0.7, 1.3, 2.1, -0.9, 3.7, -2.3, 5.1, -4.7)


def _sample_points(symbols, count=8):
    n = len(symbols)
    points = []
    for i in range(count):
        points.append(tuple(_SAMPLE_VALUES[(i * 3 + j * 5) % len(_SAMPLE_VALUES)]
                            for j in range(n)))
    return points


def _verify_symbolic_subset(student_text, expected_text, basis_text) -> Verdict:
    """检查 expected 的每一项是否都出现在 candidate 中；允许 candidate 有多余项。

    用于 Taylor「前两项 / 剩余项」这类评分点：学生写完整多项式时，
    对应子项仍然可以得分；basis 指定多项式展开的基，如 x 或 x-1。
    """
    rhs = str(student_text)
    if "=" in rhs:
        rhs = rhs.rsplit("=", 1)[1].strip()
    student, err = parse_expr(rhs)
    if student is None:
        student, err = parse_expr(student_text)
    if student is None:
        return Verdict("unknown", "symbolic", f"学生表达式解析失败：{err}",
                       {"raw": str(student_text)[:80]})
    expected, err = parse_expr(expected_text)
    if expected is None:
        return Verdict("unknown", "symbolic", f"标准值解析失败：{err}", {})
    symbols = expected.free_symbols | student.free_symbols
    if len(symbols) != 1:
        return Verdict("unknown", "symbolic", "子项验证只支持单变量多项式", {})
    x = next(iter(symbols))
    basis, err = parse_expr(basis_text)
    if basis is None or basis.free_symbols != {x}:
        return Verdict("unknown", "symbolic", f"基不可解析：{err or basis_text}", {})
    try:
        linear = sp.Poly(basis, x)
    except sp.PolynomialError:
        return Verdict("unknown", "symbolic", "基不是多项式", {})
    if linear.degree() != 1:
        return Verdict("unknown", "symbolic", "基必须是一次式", {})
    a = linear.coeff_monomial(x)
    b = linear.coeff_monomial(1)
    u = sp.Dummy("u")
    sub = {x: (u - b) / a}
    try:
        expected_poly = sp.Poly(sp.expand(expected.subs(sub)), u)
        student_poly = sp.Poly(sp.expand(student.subs(sub)), u)
    except sp.PolynomialError:
        return Verdict("unknown", "symbolic", "表达式不是指定基下的多项式", {})
    matched = 0
    for monom, coeff in expected_poly.terms():
        power = monom[0]
        candidate_coeff = student_poly.coeff_monomial(u ** power)
        if sp.simplify(coeff - candidate_coeff) != 0:
            cert = {"method": "subset_terms", "basis": basis_text, "power": power,
                    "expected": str(coeff), "student": str(candidate_coeff)}
            return Verdict("refuted", "symbolic",
                           f"子项不一致：{basis_text} 的 {power} 次项", cert)
        matched += 1
    return Verdict("verified", "symbolic",
                   f"包含全部 {matched} 个目标子项（基 {basis_text}）",
                   {"method": "subset_terms", "basis": basis_text, "matched": matched})


def verify_symbolic(student_text, expected_text, tol_abs=1e-9, tol_rel=1e-6,
                    mode="exact", basis="x") -> Verdict:
    if mode == "subset":
        return _verify_symbolic_subset(student_text, expected_text, basis)
    student, err = parse_expr(student_text)
    if student is None:
        return Verdict("unknown", "symbolic", f"学生表达式解析失败：{err}",
                       {"raw": str(student_text)[:80]})
    expected, err = parse_expr(expected_text)
    if expected is None:
        return Verdict("unknown", "symbolic", f"标准值解析失败：{err}", {})

    try:
        if sp.simplify(student - expected) == 0:
            return Verdict("verified", "symbolic", "符号化简后等价",
                           {"method": "simplify"})
    except Exception:
        pass

    symbols = sorted(student.free_symbols | expected.free_symbols, key=str)
    if not symbols:
        try:
            sv, ev = _to_float(student), _to_float(expected)
        except ValueError as exc:
            return Verdict("unknown", "symbolic", f"无法数值化：{exc}", {})
        diff = abs(sv - ev)
        limit = max(tol_abs, tol_rel * max(1.0, abs(ev)))
        cert = {"method": "numeric", "student": sv, "expected": ev, "abs_diff": diff}
        if diff < limit:
            return Verdict("verified", "symbolic", "化简失败但数值一致", cert)
        return Verdict("refuted", "symbolic", "化简失败且数值不一致", cert)

    valid = 0
    for point in _sample_points(symbols):
        subs = dict(zip(symbols, point))
        try:
            sv = sp.N(student.subs(subs))
            ev = sp.N(expected.subs(subs))
            if not (sv.is_real and ev.is_real):
                continue
            sv, ev = float(sv), float(ev)
        except Exception:
            continue
        if not (math.isfinite(sv) and math.isfinite(ev)):
            continue
        valid += 1
        diff = abs(sv - ev)
        limit = max(tol_abs, tol_rel * max(1.0, abs(ev)))
        if diff >= limit:
            cert = {"method": "sampling", "counterexample": {str(k): float(v) for k, v in subs.items()},
                    "student": sv, "expected": ev, "abs_diff": diff}
            return Verdict("refuted", "symbolic",
                           f"抽样反例：{cert['counterexample']} 差 {diff:.3g}", cert)
    if valid >= 3:
        return Verdict("verified", "symbolic",
                       f"simplify 未归零，但 {valid} 个抽样点一致", {"method": "sampling", "points": valid})
    return Verdict("unknown", "symbolic", "无法完成符号或数值验证",
                   {"student": str(student)[:80]})


# ---------- shape（结构签名） ----------

_ALLOWED_CALLS = {"integral", "abs", "sqrt", "exp", "ln", "log", "sin", "cos", "tan",
                  "diff", "prime"}


def _eval_pattern(node):
    if isinstance(node, ast.Expression):
        return _eval_pattern(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise PatternError("pattern 只允许数字常量")
        return sp.Float(node.value) if isinstance(node.value, float) else sp.Integer(node.value)
    if isinstance(node, ast.Name):
        if node.id == "oo":
            return sp.oo
        if node.id == "pi":
            return sp.pi
        return sp.Symbol(node.id)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval_pattern(node.operand)
    if isinstance(node, ast.BinOp):
        left = _eval_pattern(node.left)
        right = _eval_pattern(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left ** right
        raise PatternError("pattern 不支持的运算符")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        name = node.func.id
        if name in ("diff", "prime"):
            if len(node.args) != 2 or not isinstance(node.args[0], ast.Name):
                raise PatternError(f"{name} 需要 (函数名, 变量或取值)")
            fname = node.args[0].id
            arg = _eval_pattern(node.args[1])
            if name == "prime":
                return sp.Function(f"{fname}'")(arg)
            if not isinstance(arg, sp.Symbol):
                raise PatternError("diff 第二参数必须是变量")
            return sp.Derivative(sp.Function(fname)(arg), arg)
        if name == "integral":
            if len(node.args) != 4:
                raise PatternError("integral 需要 (被积函数, 变量, 下限, 上限)")
            var = _eval_pattern(node.args[1])
            if not isinstance(var, sp.Symbol):
                raise PatternError("integral 第二参数必须是变量")
            return sp.Integral(_eval_pattern(node.args[0]),
                               (var, _eval_pattern(node.args[2]), _eval_pattern(node.args[3])))
        args = [_eval_pattern(a) for a in node.args]
        funcs = {"abs": sp.Abs, "sqrt": sp.sqrt, "exp": sp.exp, "ln": sp.log,
                 "log": sp.log, "sin": sp.sin, "cos": sp.cos, "tan": sp.tan}
        if name in funcs:
            return funcs[name](*args)
        # 未知函数名按未定义函数处理，如 C(t)
        return sp.Function(name)(*args)
    raise PatternError(f"pattern 不支持的语法节点 {type(node).__name__}")


def build_pattern(pattern: str):
    try:
        tree = ast.parse(pattern, mode="eval")
    except SyntaxError as exc:
        raise PatternError(f"pattern 语法错误：{exc}") from exc
    return _eval_pattern(tree)


def _num_sig_text(value) -> str:
    if isinstance(value, (sp.Integer, sp.Rational)):
        return str(value)
    try:
        return repr(float(sp.N(value)))
    except Exception:
        return str(value)


def _flatten_args(cls, args):
    out = []
    for arg in args:
        if isinstance(arg, cls):
            out.extend(_flatten_args(cls, arg.args))
        else:
            out.append(arg)
    return out


def _foldable_number(arg):
    """只折叠真正的数值原子；未求值的数值幂也归一化，但不吞积分/导数/绝对值结构。"""
    if isinstance(arg, sp.Number):
        return arg
    if isinstance(arg, sp.Pow) and arg.is_number:
        try:
            return sp.Pow(arg.base, arg.exp, evaluate=True)
        except Exception:
            return None
    return None


def _fold_numeric(args, op):
    numeric, others = [], []
    for arg in args:
        folded = _foldable_number(arg)
        if folded is not None:
            numeric.append(folded)
        else:
            others.append(shape_signature(arg))
    if numeric:
        total = sp.Add(*numeric) if op == "add" else sp.Mul(*numeric)
        others.append(("num", _num_sig_text(total)))
    return tuple(sorted(others, key=repr))


def shape_signature(expr):
    if isinstance(expr, sp.Symbol):
        return ("sym", str(expr))
    if expr is sp.oo:
        return ("const", "oo")
    if expr is -sp.oo:
        return ("const", "-oo")
    if isinstance(expr, sp.Number):
        return ("num", _num_sig_text(expr))
    if isinstance(expr, sp.Abs):
        return ("abs", shape_signature(expr.args[0]))
    if isinstance(expr, sp.Integral):
        integrand, limits = expr.args[0], expr.args[1]
        if isinstance(limits, sp.Tuple) and len(limits) == 3:
            var, low, high = limits
            return ("integral", str(var), shape_signature(low),
                    shape_signature(high), shape_signature(integrand))
        return ("other", "integral-without-limits")
    if isinstance(expr, sp.Pow):
        base, exponent = expr.args
        if expr.is_number and exponent.is_Integer:
            folded = _foldable_number(expr)
            if folded is not None:
                return ("num", _num_sig_text(folded))
        if base == sp.Symbol("e"):
            return ("call", "exp", shape_signature(exponent))
        if exponent == sp.Rational(1, 2):
            return ("sqrt", shape_signature(base))
        return ("pow", shape_signature(base), shape_signature(exponent))
    if isinstance(expr, sp.Derivative):
        func, spec = expr.args[0], expr.args[1]
        if isinstance(spec, sp.Tuple) and len(spec) >= 2:
            var, order = spec[0], spec[1]
            fname = func.func.__name__ if isinstance(func, sp.Function) else str(func)
            return ("deriv", fname, shape_signature(var), int(order))
        return ("other", "derivative")
    if isinstance(expr, sp.Function):
        name = expr.func.__name__
        if name.endswith("'"):
            base = name.rstrip("'")
            order = len(name) - len(base)
            if len(expr.args) == 1:
                return ("deriv", base, shape_signature(expr.args[0]), order)
        return ("call", name, *[shape_signature(a) for a in expr.args])
    if isinstance(expr, sp.Add):
        return ("add", _fold_numeric(_flatten_args(sp.Add, expr.args), "add"))
    if isinstance(expr, sp.Mul):
        return ("mul", _fold_numeric(_flatten_args(sp.Mul, expr.args), "mul"))
    return ("other", str(expr))


def sig_equal(left, right, tol=1e-9) -> bool:
    if not isinstance(left, tuple) or not isinstance(right, tuple):
        return left == right
    if left and right and left[0] == "num" and right[0] == "num":
        try:
            return abs(float(left[1]) - float(right[1])) <= tol
        except Exception:
            return left[1] == right[1]
    if not left or not right or left[0] != right[0] or len(left) != len(right):
        return False
    if left[0] in ("add", "mul"):
        rest = list(right[1:])
        for elem in left[1:]:
            for index, candidate in enumerate(rest):
                if sig_equal(elem, candidate, tol):
                    rest.pop(index)
                    break
            else:
                return False
        return True
    return all(sig_equal(a, b, tol) for a, b in zip(left[1:], right[1:]))


def verify_shape(student_text, pattern, tol=1e-9) -> Verdict:
    try:
        expected = build_pattern(pattern)
    except PatternError as exc:
        return Verdict("unknown", "shape", f"pattern 编译失败：{exc}", {"pattern": pattern})
    student, err = parse_expr(student_text)
    if student is None:
        return Verdict("unknown", "shape", f"学生表达式解析失败：{err}",
                       {"raw": str(student_text)[:80]})
    expected_sig = shape_signature(expected)
    student_sig = shape_signature(student)
    cert = {"pattern": str(expected)[:120], "student": str(student)[:120],
            "expected_sig": repr(expected_sig)[:400], "student_sig": repr(student_sig)[:400]}
    if sig_equal(expected_sig, student_sig, tol):
        return Verdict("verified", "shape", "结构签名一致", cert)
    return Verdict("refuted", "shape", "结构签名不一致", cert)


# ---------- equation_value / value_set ----------

_NUM_PATTERN = r"[-−]?\d+(?:\.\d+)?(?:/\d+)?|[-−]?(?:\d+(?:\.\d+)?)?π(?:/\d+)?"


def _normalize_lhs(text: Any) -> str:
    s = str(text or "").replace("′", "'").replace("″", "''").replace("‴", "'''")
    s = s.replace("−", "-").replace(" ", "")
    return s.replace("（", "(").replace("）", ")")


def _is_simple_symbol(text: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-zθ]", text))


def _split_equation(text: Any):
    raw = str(text or "").strip()
    if raw.count("=") != 1:
        return None
    lhs, rhs = raw.split("=", 1)
    lhs, rhs = lhs.strip(), rhs.strip()
    if not lhs or not rhs:
        return None
    return lhs, rhs


def verify_equation_value(student_text, expected_value, lhs=None, compare="numeric",
                          allow_bare=True, tol_abs=5e-4, tol_rel=0.0) -> Verdict:
    """学生写 `lhs = rhs`；只验证 rhs 与标准值，lhs 不匹配一律 unknown（不判错）。"""
    expected, err = parse_expr(expected_value)
    if expected is None:
        return Verdict("unknown", "equation_value", f"标准值解析失败：{err}", {})
    parts = _split_equation(student_text)
    cert = {"expected": str(expected_value), "compare": compare}
    if parts is None:
        raw = str(student_text or "").strip()
        if not allow_bare or (lhs is not None and not _is_simple_symbol(_normalize_lhs(lhs))):
            return Verdict("unknown", "equation_value", "未找到单个等式的作答", {"raw": raw[:60]})
        value_text = raw
    else:
        student_lhs, value_text = parts
        cert["student_lhs"] = student_lhs
        if lhs is not None:
            expected_lhs = _normalize_lhs(lhs)
            got_lhs = _normalize_lhs(student_lhs)
            if got_lhs != expected_lhs:
                expected_expr, _ = parse_expr(expected_lhs)
                got_expr, _ = parse_expr(got_lhs)
                if expected_expr is None or got_expr is None:
                    return Verdict("unknown", "equation_value", "左侧写法无法确认", cert)
                if not sig_equal(shape_signature(expected_expr), shape_signature(got_expr)):
                    return Verdict("unknown", "equation_value",
                                   f"左侧不一致（学生 {student_lhs}，标准 {lhs}）", cert)
    if compare == "symbolic":
        verdict = verify_symbolic(value_text, expected_value, tol_abs=tol_abs, tol_rel=max(tol_rel, 1e-6))
    else:
        if re.search(r",\s*[-−]?\d", value_text):
            return Verdict("unknown", "equation_value",
                           "右侧为多值作答，需人工确认", {**cert, "value_text": value_text[:60]})
        verdict = verify_numeric(value_text, expected_value, tol_abs=tol_abs, tol_rel=tol_rel)
    merged = {**cert, **verdict.cert}
    return Verdict(verdict.outcome, "equation_value", verdict.detail, merged)


def _extract_student_values(text: Any, variable: str | None, include_bare: bool) -> list[float]:
    body = str(text or "").replace("−", "-")
    values: list[float] = []
    patterns = []
    if variable:
        patterns.append(rf"{re.escape(variable)}\s*[′']?\s*=\s*({_NUM_PATTERN})")
    patterns.append(rf"[A-Za-zθ]\s*[′']?\s*=\s*({_NUM_PATTERN})")
    for pattern in patterns:
        for match in re.finditer(pattern, body):
            expr, _ = parse_expr(match.group(1))
            if expr is None:
                continue
            try:
                values.append(_to_float(expr))
            except ValueError:
                continue
        if values:
            break
    if include_bare or not values:
        for match in re.finditer(_NUM_PATTERN, body):
            expr, _ = parse_expr(match.group(0))
            if expr is None:
                continue
            try:
                values.append(_to_float(expr))
            except ValueError:
                continue
    unique: list[float] = []
    for value in values:
        if not any(abs(value - seen) <= 1e-9 for seen in unique):
            unique.append(value)
    return unique


def _value_close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= max(tol, 1e-9 * max(1.0, abs(a), abs(b)))


def verify_value_set(student_text, values, mode="exact", variable=None,
                     allowed=None, tol_abs=5e-4) -> Verdict:
    required: list[float] = []
    for item in values or []:
        expr, err = parse_expr(item)
        if expr is None:
            return Verdict("unknown", "value_set", f"标准值解析失败：{err}", {})
        try:
            required.append(_to_float(expr))
        except ValueError as exc:
            return Verdict("unknown", "value_set", f"标准值无法数值化：{exc}", {})
    allowed_values: list[float] = []
    for item in allowed or []:
        expr, _ = parse_expr(item)
        if expr is not None:
            try:
                allowed_values.append(_to_float(expr))
            except ValueError:
                pass
    student = _extract_student_values(student_text, variable, include_bare=(mode == "anyOf"))
    cert = {"student": student, "required": required,
            "allowed": allowed_values, "mode": mode}
    if not student:
        return Verdict("unknown", "value_set", "未提取到学生答案值", cert)

    def present(value):
        return any(_value_close(value, got, tol_abs) for got in student)

    if mode == "exact":
        ok = len(student) == len(required) and all(present(value) for value in required)
    elif mode == "contains":
        ok = all(present(value) for value in required)
    elif mode == "anyOf":
        ok = any(present(value) for value in required)
    elif mode == "allowedExtra":
        allowed_pool = allowed_values or required
        ok = (all(present(value) for value in required)
              and all(any(_value_close(got, value, tol_abs) for value in allowed_pool)
                      for got in student))
    else:
        return Verdict("unknown", "value_set", f"未知集合模式：{mode}", cert)
    if ok:
        return Verdict("verified", "value_set", "答案集合符合要求", cert)
    return Verdict("refuted", "value_set", "答案集合不符合要求", cert)


# ---------- interval ----------

_BRACKET = re.compile(r"^\s*([\[(])\s*([^,]+?)\s*,\s*([^\])]+?)\s*([\])])\s*$")
_CHAIN = re.compile(r"^\s*(.+?)\s*(<=|<)\s*[A-Za-z]\s*(<=|<|>=|>)\s*(.+?)\s*$")


def parse_bound(text: Any) -> float:
    value = str(text).strip().replace("∞", "oo").replace("−", "-").replace("＋", "+")
    if value in ("oo", "+oo", "inf", "+inf"):
        return math.inf
    if value in ("-oo", "-inf"):
        return -math.inf
    expr, err = parse_expr(value)
    if expr is None:
        raise ValueError(err)
    return _to_float(expr)


def parse_interval(text: Any) -> dict[str, Any]:
    raw = str(text or "").strip()
    raw = (raw.replace("≤", "<=").replace("≥", ">=")
              .replace("＜", "<").replace("＞", ">"))
    match = _BRACKET.match(raw)
    if match:
        return {"lo": parse_bound(match.group(2)), "hi": parse_bound(match.group(3)),
                "loClosed": match.group(1) == "[", "hiClosed": match.group(4) == "]"}
    match = _CHAIN.match(raw)
    if match:
        left_op, right_op = match.group(2), match.group(3)
        if right_op in (">", ">="):
            raise ValueError("区间方向不符")
        return {"lo": parse_bound(match.group(1)), "hi": parse_bound(match.group(4)),
                "loClosed": left_op == "<=", "hiClosed": right_op == "<="}
    raise ValueError(f"无法解析区间：{raw[:40]}")


def _bound_close(a: float, b: float, tol: float) -> bool:
    if math.isinf(a) or math.isinf(b):
        return a == b
    return abs(a - b) <= tol


def verify_interval(student_text, spec: dict, tol=1e-6) -> Verdict:
    try:
        got = parse_interval(student_text)
    except ValueError as exc:
        return Verdict("unknown", "interval", f"学生区间解析失败：{exc}",
                       {"raw": str(student_text)[:60]})
    try:
        expected = {"lo": parse_bound(spec["lo"]), "hi": parse_bound(spec["hi"]),
                    "loClosed": bool(spec["loClosed"]), "hiClosed": bool(spec["hiClosed"])}
    except Exception as exc:
        return Verdict("unknown", "interval", f"标准区间非法：{exc}", {"spec": spec})
    closed_optional = bool(spec.get("closedOptional", False))
    cert = {"student": got, "expected": expected, "closedOptional": closed_optional}
    if not _bound_close(got["lo"], expected["lo"], tol):
        cert["diff"] = {"endpoint": "lo", "student": got["lo"], "expected": expected["lo"]}
        return Verdict("refuted", "interval", "左端点不一致", cert)
    if not _bound_close(got["hi"], expected["hi"], tol):
        cert["diff"] = {"endpoint": "hi", "student": got["hi"], "expected": expected["hi"]}
        return Verdict("refuted", "interval", "右端点不一致", cert)
    if not closed_optional and got["loClosed"] != expected["loClosed"]:
        cert["diff"] = {"inclusive": "lo", "student": got["loClosed"], "expected": expected["loClosed"]}
        return Verdict("refuted", "interval", "左端点开闭不一致", cert)
    if not closed_optional and got["hiClosed"] != expected["hiClosed"]:
        cert["diff"] = {"inclusive": "hi", "student": got["hiClosed"], "expected": expected["hiClosed"]}
        return Verdict("refuted", "interval", "右端点开闭不一致", cert)
    return Verdict("verified", "interval", "端点与开闭一致", cert)


# ---------- justification ----------

def verify_justification(text: Any, keywords: list[str]) -> Verdict:
    body = str(text or "")
    hits = [k for k in keywords if k.lower() in body.lower()]
    cert = {"hits": hits, "required": list(keywords)}
    if len(hits) == len(keywords):
        return Verdict("unknown", "justification",
                       "关键词齐全；语义正确性仍需复核（不自动进 verified）", cert)
    if hits:
        return Verdict("partial", "justification", "部分关键词命中", cert)
    return Verdict("notShown", "justification", "未找到关键词", cert)
