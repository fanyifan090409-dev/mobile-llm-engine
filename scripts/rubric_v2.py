#!/usr/bin/env python3
"""rubric v2 数据加载与静态校验（编译门）。

只做规则检查与表达式预编译，不判分：
- schema 字段、枚举、分值；
- numeric/symbolic 的 expected 可被 SymPy 解析；
- shape 的 pattern 通过白名单 DSL 编译；
- interval 端点可解析；
- dependsOn 存在且无环。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import sympy as sp

from rubric_verifiers import PatternError, build_pattern, parse_bound, parse_expr

KINDS = {"numeric", "symbolic", "shape", "interval", "justification", "manual",
         "equation_value", "value_set"}
EVIDENCE_TARGETS = {"steps", "finalAnswer", "any"}
VALUE_SET_MODES = {"exact", "contains", "anyOf", "allowedExtra"}


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _unit_errors(unit: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    unit_id = unit.get("id")
    if not isinstance(unit_id, str) or not unit_id.strip():
        errors.append("unit 缺 id")
        unit_id = "<unknown>"
    kind = unit.get("kind")
    if kind not in KINDS:
        errors.append(f"{unit_id}: kind 非法 {kind!r}")
        return errors
    if not isinstance(unit.get("title"), str) or not unit.get("title").strip():
        errors.append(f"{unit_id}: 缺 title")
    points = unit.get("points")
    if not _is_number(points) or float(points) <= 0:
        errors.append(f"{unit_id}: points 必须是正数")
    if unit.get("evidenceTarget") not in EVIDENCE_TARGETS:
        errors.append(f"{unit_id}: evidenceTarget 非法 {unit.get('evidenceTarget')!r}")

    if kind in ("numeric", "symbolic"):
        expected = unit.get("expected") or {}
        if expected.get("ref", "literal") != "literal":
            errors.append(f"{unit_id}: 首期只支持 expected.ref=literal")
        value = expected.get("value")
        expr, err = parse_expr(value) if value is not None else (None, "缺 value")
        if expr is None:
            errors.append(f"{unit_id}: expected 不可解析（{err}）")
        if kind == "numeric":
            tolerance = unit.get("tolerance")
            if not isinstance(tolerance, dict):
                errors.append(f"{unit_id}: numeric 必须显式给 tolerance")
            else:
                if not _is_number(tolerance.get("abs")) or float(tolerance["abs"]) < 0:
                    errors.append(f"{unit_id}: tolerance.abs 必须是非负数")
                if "rel" in tolerance and (not _is_number(tolerance["rel"]) or float(tolerance["rel"]) < 0):
                    errors.append(f"{unit_id}: tolerance.rel 必须是非负数")
        if kind == "symbolic":
            mode = unit.get("mode", "exact")
            if mode not in ("exact", "subset"):
                errors.append(f"{unit_id}: symbolic.mode 非法 {mode!r}")
            if mode == "subset":
                basis = unit.get("basis", "x")
                basis_expr, basis_err = parse_expr(basis)
                if basis_expr is None:
                    errors.append(f"{unit_id}: subset.basis 不可解析（{basis_err}）")
                elif len(basis_expr.free_symbols) != 1:
                    errors.append(f"{unit_id}: subset.basis 必须是单变量一次式")
                else:
                    try:
                        if sp.Poly(basis_expr, next(iter(basis_expr.free_symbols))).degree() != 1:
                            errors.append(f"{unit_id}: subset.basis 必须是一次式")
                    except sp.PolynomialError:
                        errors.append(f"{unit_id}: subset.basis 不是多项式")
    elif kind == "shape":
        pattern = unit.get("pattern")
        if not isinstance(pattern, str) or not pattern.strip():
            errors.append(f"{unit_id}: shape 缺 pattern")
        else:
            try:
                build_pattern(pattern)
            except PatternError as exc:
                errors.append(f"{unit_id}: pattern 编译失败（{exc}）")
    elif kind == "interval":
        spec = unit.get("interval")
        if not isinstance(spec, dict):
            errors.append(f"{unit_id}: interval 缺 interval 对象")
        else:
            for key in ("lo", "hi"):
                try:
                    parse_bound(spec.get(key))
                except Exception as exc:
                    errors.append(f"{unit_id}: interval.{key} 不可解析（{exc}）")
            for key in ("loClosed", "hiClosed"):
                if not isinstance(spec.get(key), bool):
                    errors.append(f"{unit_id}: interval.{key} 必须是布尔值")
            if "closedOptional" in spec and not isinstance(spec["closedOptional"], bool):
                errors.append(f"{unit_id}: interval.closedOptional 必须是布尔值")
    elif kind == "equation_value":
        expected = unit.get("expected") or {}
        value = expected.get("value")
        expr, err = parse_expr(value) if value is not None else (None, "缺 value")
        if expr is None:
            errors.append(f"{unit_id}: equation_value expected 不可解析（{err}）")
        if unit.get("compare", "numeric") not in ("numeric", "symbolic"):
            errors.append(f"{unit_id}: equation_value.compare 非法")
        if "lhs" in unit and not isinstance(unit["lhs"], str):
            errors.append(f"{unit_id}: equation_value.lhs 必须是字符串")
        if "allowBareValue" in unit and not isinstance(unit["allowBareValue"], bool):
            errors.append(f"{unit_id}: equation_value.allowBareValue 必须是布尔值")
        tolerance = unit.get("tolerance")
        if unit.get("compare", "numeric") == "numeric":
            if not isinstance(tolerance, dict) or not _is_number(tolerance.get("abs")):
                errors.append(f"{unit_id}: numeric 比较必须给 tolerance.abs")
    elif kind == "value_set":
        values = unit.get("values")
        if not isinstance(values, list) or not values:
            errors.append(f"{unit_id}: value_set 需要非空 values")
        else:
            for value in values:
                expr, err = parse_expr(value)
                if expr is None:
                    errors.append(f"{unit_id}: value_set 值不可解析（{value!r}：{err}）")
                    continue
                try:
                    from rubric_verifiers import _to_float
                    _to_float(expr)
                except ValueError as exc:
                    errors.append(f"{unit_id}: value_set 值无法数值化（{value!r}：{exc}）")
        if unit.get("mode", "exact") not in VALUE_SET_MODES:
            errors.append(f"{unit_id}: value_set.mode 非法 {unit.get('mode')!r}")
        if unit.get("mode") == "allowedExtra":
            allowed = unit.get("allowed")
            if not isinstance(allowed, list) or not allowed:
                errors.append(f"{unit_id}: allowedExtra 需要非空 allowed")
        tolerance = unit.get("tolerance")
        if not isinstance(tolerance, dict) or not _is_number(tolerance.get("abs")):
            errors.append(f"{unit_id}: value_set 必须给 tolerance.abs")
        if "variable" in unit and not isinstance(unit["variable"], str):
            errors.append(f"{unit_id}: value_set.variable 必须是字符串")
    elif kind == "justification":
        keywords = unit.get("keywords")
        if not isinstance(keywords, list) or not keywords or not all(isinstance(k, str) and k for k in keywords):
            errors.append(f"{unit_id}: justification 需要非空 keywords")

    depends_on = unit.get("dependsOn", [])
    if not isinstance(depends_on, list) or not all(isinstance(d, str) for d in depends_on):
        errors.append(f"{unit_id}: dependsOn 必须是字符串列表")
    must_have = unit.get("mustHaveEarned", [])
    if not isinstance(must_have, list) or not all(isinstance(d, str) for d in must_have):
        errors.append(f"{unit_id}: mustHaveEarned 必须是字符串列表")
    return errors


def _cycle_errors(units: list[dict[str, Any]]) -> list[str]:
    graph = {u.get("id"): list(u.get("dependsOn") or []) + list(u.get("mustHaveEarned") or [])
             for u in units}
    visiting: set[str] = set()
    visited: set[str] = set()

    def dfs(node: str) -> bool:
        if node in visiting:
            return True
        if node in visited or node not in graph:
            return False
        visiting.add(node)
        for dep in graph.get(node, []):
            if dfs(dep):
                return True
        visiting.remove(node)
        visited.add(node)
        return False

    for node in graph:
        if dfs(node):
            return [f"dependsOn 成环（涉及 {node}）"]
    return []


def validate_task(task: dict[str, Any], seen_ids: set[str]) -> list[str]:
    errors: list[str] = []
    task_id = task.get("taskId")
    if not isinstance(task_id, str) or not task_id.strip():
        return ["task 缺 taskId"]
    if task_id in seen_ids:
        errors.append(f"{task_id}: taskId 重复")
    if not isinstance(task.get("title"), str) or not task.get("title").strip():
        errors.append(f"{task_id}: 缺 title")
    units = task.get("units")
    if not isinstance(units, list) or not units:
        return errors + [f"{task_id}: units 为空"]
    ids = [u.get("id") for u in units if isinstance(u, dict)]
    if len(ids) != len(set(ids)):
        errors.append(f"{task_id}: unit id 重复")
    for unit in units:
        if not isinstance(unit, dict):
            errors.append(f"{task_id}: unit 不是对象")
            continue
        errors.extend(f"{task_id}: {e}" for e in _unit_errors(unit))
    known = set(ids)
    for unit in units:
        if not isinstance(unit, dict):
            continue
        for dep in unit.get("dependsOn") or []:
            if dep not in known:
                errors.append(f"{task_id}/{unit.get('id')}: dependsOn 指向不存在的 {dep}")
            if dep == unit.get("id"):
                errors.append(f"{task_id}/{unit.get('id')}: dependsOn 指向自己")
        for dep in unit.get("mustHaveEarned") or []:
            if dep not in known:
                errors.append(f"{task_id}/{unit.get('id')}: mustHaveEarned 指向不存在的 {dep}")
            if dep == unit.get("id"):
                errors.append(f"{task_id}/{unit.get('id')}: mustHaveEarned 指向自己")
    errors.extend(f"{task_id}: {e}" for e in _cycle_errors([u for u in units if isinstance(u, dict)]))
    return errors


def load_rubrics(path: str | Path) -> tuple[dict[str, Any], list[str]]:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    errors: list[str] = []
    if data.get("schemaVersion") != 2:
        errors.append(f"schemaVersion 必须是 2，当前 {data.get('schemaVersion')!r}")
    tasks = data.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return data, errors + ["tasks 为空"]
    seen: set[str] = set()
    for task in tasks:
        if not isinstance(task, dict):
            errors.append("task 不是对象")
            continue
        errors.extend(validate_task(task, seen))
        if isinstance(task.get("taskId"), str):
            seen.add(task["taskId"])
    return data, errors
