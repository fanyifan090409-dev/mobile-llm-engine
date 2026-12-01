#!/usr/bin/env python3
"""2026-12-01 审计 P0 修正：可重复应用到生成后的 rubric 文件。

build_rubrics_from_points.py 会重写 rubrics_v2_2025.json，所以修正逻辑放在这里，
由门禁在生成之后调用；直接改生成物会在下次门禁被冲掉。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "train/eval/private/rubrics_v2.json"
V2 = ROOT / "train/eval/private/rubrics_v2_2025.json"


def _manual(unit: dict, title: str, *, note: str, ecf: dict | None = None) -> dict:
    unit.update({
        "kind": "manual",
        "title": title,
        "evidenceTarget": "any",
        "origin": "manual",
        "compileNote": note,
    })
    unit.pop("expected", None)
    unit.pop("tolerance", None)
    unit.pop("pattern", None)
    unit.pop("lhs", None)
    unit.pop("compare", None)
    unit.pop("allowBareValue", None)
    unit.pop("mode", None)
    unit.pop("basis", None)
    if ecf:
        unit["ecf"] = ecf
    return unit


OVERRIDES = {
    "2024-Q1-A": {
        "setup": lambda u: _manual(
            u,
            "差商式子：至少写出 (69−85)/(7−3) 或 (69−85)/4；仅写 −4 不给分",
            note="P1 要求差+商结构，numeric 会把 −4 误判为满分",
        ),
        "answer": lambda u: _manual(
            u,
            "最终答案含单位：−4 °C/min（或等价单位写法）",
            note="P2 要求数值带单位，numeric 会剥掉单位误判",
        ),
    },
    "2024-Q2-A": {
        "answer": lambda u: u.update({"tolerance": {"abs": 0.0015}}),
    },
    "2024-Q5-A": {
        "setup": lambda u: _manual(
            u,
            "FTC：h′(x)=√(1+(f′(x))²)，或代值 √(1+6²)；仅写 √37 不给 P1",
            note="P1 是 FTC 表达式；numeric 1+6² 无法区分仅写 37 的作答",
        ),
        "answer": lambda u: u.update({
            "title": "最终答案 √37（等价 37^(1/2)）",
            "expected": {"ref": "literal", "value": "sqrt(37)"},
        }),
    },
    "2025-Q1-D": {
        "P9": lambda u: u.update({
            "tolerance": {"abs": 0.0015},
            "mustHaveEarned": ["P7", "P8"],
            "title": "P9 带过程的答案 t=11.442（或 11.441；须先拿 P7+P8）",
        }),
    },
    "2025-Q2-B": {
        "P4": lambda u: u.update({"tolerance": {"abs": 0.0015}}),
    },
    "2025-Q3-C": {
        "P6": lambda u: _manual(
            u,
            "P6 答案 1252 及支撑过程（须先拿 P5；例外 95·2+125·6+156·2 可拿 P6）",
            note="官方 must-have-earned P5，且 P5 有例外；numeric 无法验证支撑过程",
        ),
    },
    "2025-Q3-D": {
        "P9": lambda u: u.update({"mustHaveEarned": ["P8"]}),
    },
    "2025-Q5-C": {
        "P7": lambda u: u.update({"mustHaveEarned": ["P6"]}),
    },
    "2025-Q2-D": {
        "P9": lambda u: _manual(
            u,
            "P9 答案 15.465（可用 A 部分答案×15 的一致值；须核对上游）",
            note="官方 p.10 ECF：1.031·15 或 [A 答案]·15 都可拿 P8+P9",
            ecf={"official": "2025 SG p.10", "upstream": ["A"], "rule": "answerA*15"},
        ),
    },
    "2025-Q4-D": {
        "P9": lambda u: _manual(
            u,
            "P9 答案 x=0（可沿用 C 部分导入的 g(0)/g(12)，须核对一致）",
            note="官方 p.19 ECF：可沿用 C 部分导入值",
            ecf={"official": "2025 SG p.19", "upstream": ["C"], "rule": "imported g-values"},
        ),
    },
    "2025-Q5-A": {
        "P3": lambda u: _manual(
            u,
            "P3 f″(1)=−9；若 P2 走 d²y/dx²=−2y·dy/dx 路径，一致的 4 或 −8 也可",
            note="官方 p.21 ECF：P2-only 路径下 4/−8 可拿 P3；equation_value 只认 −9",
            ecf={"official": "2025 SG p.21", "upstream": ["P2"], "rule": "consistent f''=4/-8"},
        ),
    },
    "2025-Q5-B": {
        "P4": lambda u: _manual(
            u,
            "P4 两项 −1+2(x−1)（可用 A 部分错误 f′(1) 的一致系数；展开式可拿 P4）",
            note="官方 p.22 ECF；symbolic subset 只认正确系数，需人工看一致值",
            ecf={"official": "2025 SG p.22", "upstream": ["A"], "rule": "consistent coefficients"},
        ),
        "P5": lambda u: _manual(
            u,
            "P5 剩余项 −(9/2)(x−1)²（必须未展开且无 >2 次项；展开式只给 P4）",
            note="官方 p.22：展开式与含 >2 次项不给 P5；symbolic subset 会放行，先停用自动",
            ecf={"official": "2025 SG p.22", "upstream": ["A"], "rule": "consistent coefficients; no expansion"},
        ),
    },
    "2025-Q5-D": {
        "P9": lambda u: _manual(
            u,
            "P9 带支撑过程的答案 −0.47（可沿用 A/B 部分错误 f′(1) 的一致值）",
            note="官方 p.23 ECF：导入错误 f′(1) 的一致答案可拿 P9",
            ecf={"official": "2025 SG p.23", "upstream": ["A", "B"], "rule": "consistent f'(1)"},
        ),
    },
    "2025-Q6-A": {
        "P4": lambda u: u.update({
            "title": "P4 同时考虑两个端点（正确区间或已获 P3 的错误区间两端均可）",
        }),
    },
    "2025-Q6-D": {
        "P9": lambda u: u.update({
            "title": "P9 答案+理由（「否，x=8 在收敛区间外」；可与 A 部分错误区间保持一致）",
            "ecf": {"official": "2025 SG p.27", "upstream": ["A"], "rule": "consistent interval"},
        }),
    },
}


def apply(path: Path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    for task in data.get("tasks", []):
        task_overrides = OVERRIDES.get(task.get("taskId"))
        if not task_overrides:
            continue
        for unit in task.get("units", []):
            override = task_overrides.get(unit.get("id"))
            if override is None:
                continue
            before = json.dumps(unit, ensure_ascii=False, sort_keys=True)
            override(unit)
            after = json.dumps(unit, ensure_ascii=False, sort_keys=True)
            if before != after:
                changed += 1
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return changed


def main() -> int:
    total = 0
    for path in (V1, V2):
        count = apply(path)
        total += count
        print(f"{path.relative_to(ROOT)}: {count} units patched")
    print(f"total: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
