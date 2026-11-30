#!/usr/bin/env python3
"""从题目 JSON 的 points 描述编译 rubric v2（规则版，M3）。

策略：
- 能可靠抽出的数值答案点 -> numeric（evidenceTarget=finalAnswer）；
- 能抽出的具体原函数表达式 -> symbolic（evidenceTarget=steps）；
- 其余（论证/理由/区间/分类/单位/多值等）-> manual，保证官方评分点全覆盖；
- 不猜结构，编译报告逐条给出 auto/manual 理由。

输出：
  train/eval/private/rubrics_v2_2025.json
  train/eval/private/rubric_as_code_20261129/compile_2025_report.json
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rubric_verifiers as rv
from rubric_v2 import load_rubrics

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "train/eval/private/ap_calc_bc_frq_2025_2026.json"
OUT = ROOT / "train/eval/private/rubrics_v2_2025.json"
OUT_DIR = ROOT / "train/eval/private/rubric_as_code_20261129"
REPORT = OUT_DIR / "compile_2025_report.json"

NUMERIC_TOKEN = re.compile(r"(?:答案|近似值|数值|值)\s*[:：]?\s*([-−]?\d+(?:\.\d+)?(?:/\d+)?)")
REJECT_WORDS = ("论证", "理由", "说明", "解释", "分类", "判别", "单位正确", "区间", "恰为", "多写", "少写")
SYMBOLIC_EXPR = re.compile(
    r"原函数\s*([A-Za-z0-9+\-−*/^().\s³²⁴₀₁₂₃₄₅₆₇₈₉′√∫]*?)\s*(?:[（\u4e00-\u9fff]|$)")
VAL = r"[-−]?\d+(?:\.\d+)?(?:/\d+)?|[-−]?(?:\d+(?:\.\d+)?)?π(?:/\d+)?"

SYMBOLIC_POINT_PATTERNS = [
    r"两项[：:]\s*(.+?)(?:\s*（|$)",
    r"剩余项\s*(.+?)(?:\s*（|$)",
    r"前两项\s*(.+?)(?:\s*（|$)",
    r"其余两项\s*(.+?)(?:\s*（|$)",
    r"前三项\s*(.+?)(?:\s*（|$)",
    r"通项\s*(.+?)(?:\s*（|$)",
    r"验证[（(]给出\s*(.+?)\s*即可",
    r"比值的极限\s*(.+?)(?:\s*（|$)",
]


def _extract_symbolic_point(text: str):
    for pattern in SYMBOLIC_POINT_PATTERNS:
        match = re.search(pattern, text)
        if not match:
            continue
        token = match.group(1).strip().rstrip("）")
        expr, _ = rv.parse_expr(token)
        if expr is not None:
            return token
    return None


def _equation_unit(base, lhs, value, evidence, note):
    expr, error = rv.parse_expr(value)
    if expr is None:
        return None
    compare = "symbolic" if expr.free_symbols else "numeric"
    if compare == "numeric":
        try:
            rv._to_float(expr)
        except ValueError:
            compare = "symbolic"
    return {**base, "kind": "equation_value", "evidenceTarget": evidence,
            "lhs": lhs, "expected": {"ref": "literal", "value": value},
            "tolerance": {"abs": 0.0005}, "compare": compare,
            "allowBareValue": True, "origin": "auto", "compileNote": note}


def compile_point(point_id: str, text: str) -> dict:
    base = {"id": point_id, "title": text, "points": 1, "dependsOn": []}

    # 1) 多值集合：答案恰为 x=−3, x=3, x=6
    match = re.search(r"答案恰为\s*(.+?)(?:（|$)", text)
    if match:
        pairs = re.findall(rf"([A-Za-zθ])\s*=\s*({VAL})", match.group(1))
        variables = {pair[0] for pair in pairs}
        if len(pairs) >= 2 and len(variables) == 1:
            return {**base, "kind": "value_set", "evidenceTarget": "finalAnswer",
                    "variable": pairs[0][0], "values": [pair[1] for pair in pairs],
                    "mode": "exact", "tolerance": {"abs": 0.0005},
                    "origin": "auto", "compileNote": "多值精确集合"}

    # 2) 允许额外值：答案 x=1（...可额外声明 x=−3 和/或 x=3）
    if "可额外声明" in text:
        match = re.search(rf"答案\s*([A-Za-zθ])\s*=\s*({VAL})", text)
        if match:
            required = [match.group(2)]
            tail = text.split("可额外声明", 1)[1]
            extras = re.findall(rf"{re.escape(match.group(1))}\s*=\s*({VAL})", tail)
            return {**base, "kind": "value_set", "evidenceTarget": "finalAnswer",
                    "variable": match.group(1), "values": required, "mode": "allowedExtra",
                    "allowed": required + extras, "tolerance": {"abs": 0.0005},
                    "origin": "auto", "compileNote": "主值必答 + 允许额外根"}

    # 3) 二选一：θ = 0.554（或 0.553）
    match = re.search(rf"([A-Za-zθ])\s*=\s*({VAL})\s*（或\s*([^）]+)）", text)
    if match:
        alternatives = re.findall(VAL, match.group(3))
        if alternatives:
            return {**base, "kind": "value_set", "evidenceTarget": "finalAnswer",
                    "variable": match.group(1),
                    "values": [match.group(2)] + alternatives, "mode": "anyOf",
                    "tolerance": {"abs": 0.0005}, "origin": "auto",
                    "compileNote": "任一值可接受"}

    # 4) 区间：区间内部 (1,7)
    if "区间" in text:
        match = re.search(r"([\[(])\s*([-−]?\d+(?:\.\d+)?)\s*,\s*([-−]?\d+(?:\.\d+)?)\s*([\])])", text)
        if match:
            unit = {**base, "kind": "interval", "evidenceTarget": "finalAnswer",
                    "interval": {"lo": match.group(2).replace("−", "-"),
                                 "hi": match.group(3).replace("−", "-"),
                                 "loClosed": match.group(1) == "[",
                                 "hiClosed": match.group(4) == "]"},
                    "origin": "auto", "compileNote": "区间端点"}
            return unit

    # 5) 区间：答案 1<x<3（含端点亦可）
    match = re.search(r"(?:答案|区间)\s*([-−]?\d+(?:\.\d+)?)\s*<\s*[A-Za-z]\s*(<=|<|≤)\s*([-−]?\d+(?:\.\d+)?)", text)
    if match:
        return {**base, "kind": "interval", "evidenceTarget": "finalAnswer",
                "interval": {"lo": match.group(1).replace("−", "-"),
                             "hi": match.group(3).replace("−", "-"),
                             "loClosed": False,
                             "hiClosed": match.group(2) in ("<=", "≤"),
                             "closedOptional": "含端点亦可" in text},
                "origin": "auto", "compileNote": "不等式区间"}

    # 6) 单方程答案：答案 t=11.442 / 答案 g′(8)=1 / 答案 x=0
    match = re.search(r"答案\s*(?:恰为|为)?\s*([A-Za-zθ][A-Za-zθ/′']*?(?:\([^)]*\))?)\s*=\s*([^（(，,；;]+)", text)
    if match:
        unit = _equation_unit(base, match.group(1), match.group(2).strip(),
                              "finalAnswer", f"方程答案 {match.group(1)}={match.group(2).strip()}")
        if unit:
            return unit

    # 7) 函数值 / 解出：g(12) = 9（必须标注）/ 解出 H(t) = ...
    if any(word in text for word in ("必须标注", "解出")):
        match = re.search(r"([A-Za-z]+\([^)]*\))\s*=\s*([^（，,；;]+)", text)
        if match:
            unit = _equation_unit(base, match.group(1), match.group(2).strip(),
                                  "finalAnswer", f"函数值方程 {match.group(1)}={match.group(2).strip()}")
            if unit:
                return unit

    # 8) 过程里的方程：使用 dy/dx = −3/7（陈述或代入）
    match = re.search(r"使用\s*([A-Za-z/′']+)\s*=\s*([^（，,；;]+)", text)
    if match:
        unit = _equation_unit(base, match.group(1), match.group(2).strip(),
                              "steps", f"过程方程 {match.group(1)}={match.group(2).strip()}")
        if unit:
            return unit

    # 9) 显式函数值方程：f″(1) = −9（代入...）
    if "代入" in text:
        match = re.search(r"([A-Za-z]+″?\([^)]*\))\s*=\s*([-−]?\d+(?:\.\d+)?(?:/\d+)?)", text)
        if match:
            unit = _equation_unit(base, match.group(1), match.group(2),
                                  "finalAnswer", f"函数值方程 {match.group(1)}={match.group(2)}")
            if unit:
                return unit

    # 10) 显式公式点：两项/剩余项/通项/验证表达式
    token = _extract_symbolic_point(text)
    if token:
        unit = {**base, "kind": "symbolic", "evidenceTarget": "steps",
                "expected": {"ref": "literal", "value": token}, "origin": "auto",
                "compileNote": f"抽取显式公式 {token}"}
        # 前两项/剩余项是“子项”评分点：完整多项式里包含正确子项也应得分
        if any(word in text for word in ("两项", "剩余项", "前两项", "其余两项", "前三项")):
            basis = "x-1" if re.search(r"\(\s*x\s*[-−]\s*1\s*\)", token) else "x"
            unit.update({"mode": "subset", "basis": basis})
        return unit

    if any(word in text for word in REJECT_WORDS):
        return {**base, "kind": "manual", "evidenceTarget": "any",
                "origin": "manual", "compileNote": "含论证/理由/区间/单位等语义，需人工复核"}

    match = NUMERIC_TOKEN.search(text)
    if match:
        token = match.group(1).replace("−", "-")
        expr, error = rv.parse_expr(token)
        if expr is not None and not getattr(expr, "free_symbols", set()):
            try:
                value = float(rv._to_float(expr))
            except ValueError:
                value = None
            if value is not None:
                return {**base, "kind": "numeric", "evidenceTarget": "finalAnswer",
                        "expected": {"ref": "literal", "value": token},
                        "tolerance": {"abs": 0.0005}, "origin": "auto",
                        "compileNote": f"抽取数值答案 {token}"}

    match = SYMBOLIC_EXPR.search(text)
    if match:
        token = match.group(1).strip().rstrip("）")
        if token and not any(word in token for word in ("如", "或", "一致", "常数")):
            expr, error = rv.parse_expr(token)
            if expr is not None:
                return {**base, "kind": "symbolic", "evidenceTarget": "steps",
                        "expected": {"ref": "literal", "value": token}, "origin": "auto",
                        "compileNote": f"抽取原函数表达式 {token}"}

    return {**base, "kind": "manual", "evidenceTarget": "any",
            "origin": "manual", "compileNote": "未抽到可自动验证的数值答案或表达式"}


def main() -> int:
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    tasks = []
    detail = []
    kind_counter = Counter()
    year_counter = Counter()
    for question in data["questions"]:
        year = int(question["year"])
        for part in question.get("parts", []):
            points = part.get("points") or []
            if not points:
                continue
            part_id = str(part.get("id", "")).upper()
            task_id = f"{year}-Q{question['num']}-{part_id}"
            units = []
            for index, text in enumerate(points, start=1):
                pid = re.match(r"\s*(P\d+)", text)
                unit_id = pid.group(1) if pid else f"U{index}"
                unit = compile_point(unit_id, text)
                units.append(unit)
                kind_counter[unit["kind"]] += 1
                detail.append({"taskId": task_id, "unit": unit_id, "kind": unit["kind"],
                               "origin": unit["origin"], "note": unit["compileNote"],
                               "title": text})
            year_counter[year] += 1
            tasks.append({"taskId": task_id,
                          "title": f"{task_id} {part.get('prompt', '')[:40]}".strip(),
                          "units": units})

    payload = {"schemaVersion": 2, "tasks": tasks}
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    _, errors = load_rubrics(OUT)

    auto = sum(kind_counter[kind] for kind in
               ("numeric", "symbolic", "shape", "interval", "equation_value", "value_set"))
    total = sum(kind_counter.values())
    summary = {
        "tasks": len(tasks),
        "units": total,
        "kinds": dict(kind_counter),
        "auto_units": auto,
        "auto_rate": auto / total if total else 0.0,
        "tasks_by_year": dict(year_counter),
        "validation_errors": errors,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({"summary": summary, "units": detail}, ensure_ascii=False, indent=2),
                      encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if errors:
        for error in errors:
            print("ERROR:", error)
        return 1
    print(f"\nrubrics: {OUT}\nreport: {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
