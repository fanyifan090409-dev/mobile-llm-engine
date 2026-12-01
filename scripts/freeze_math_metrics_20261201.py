#!/usr/bin/env python3
"""冻结 2026-12-01 数学判分指标：自动层 + 人审回填后的最终口径。"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "train/eval/private/rubric_as_code_20261129"
REPORT = OUT / "real_ocr_report_final_v12.json"
PART = OUT / "part_report_final_v12.json"
OLD = OUT / "real_ocr_report_final_v11.json"
FREEZE_JSON = OUT / "math_metrics_frozen_20261201.json"
FREEZE_MD = ROOT / "docs/plans/math-metrics-frozen-20261201.md"
AUTO_KINDS = {"numeric", "symbolic", "shape", "interval", "equation_value", "value_set"}
HASH_FILES = [
    ROOT / "train/eval/private/rubrics_v2.json",
    ROOT / "train/eval/private/rubrics_v2_2025.json",
    ROOT / "scripts/latex_cas_grader.py",
    ROOT / "scripts/rubric_verifiers.py",
    ROOT / "scripts/grade_rubric.py",
    ROOT / "scripts/patch_rubrics_20261201.py",
    REPORT,
    PART,
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def status_counts(report: list[dict], *, auto: bool | None = None) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for row in report:
        for unit in row["actual"]["units"]:
            is_auto = unit["kind"] in AUTO_KINDS
            if auto is None or is_auto == auto:
                counts[unit["status"]] += 1
    return dict(counts)


def main() -> int:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    part = json.loads(PART.read_text(encoding="utf-8"))
    old = json.loads(OLD.read_text(encoding="utf-8"))
    total = sum(len(row["actual"]["units"]) for row in report)
    auto_total = sum(1 for row in report for unit in row["actual"]["units"]
                     if unit["kind"] in AUTO_KINDS)
    manual_total = total - auto_total
    final_counts = status_counts(report)
    auto_counts = status_counts(report, auto=True)
    manual_counts = status_counts(report, auto=False)
    old_counts = status_counts(old)

    met = final_counts.get("met", 0)
    wrong = final_counts.get("wrong", 0)
    needs = final_counts.get("needsHuman", 0)
    resolved = met + wrong
    summary = {
        "frozen_at": "2026-12-01 18:42:42 +0800",
        "dataset": {
            "pages": len(report),
            "units": total,
            "auto_units": auto_total,
            "manual_units": manual_total,
        },
        "final_after_human_review": {
            "status": final_counts,
            "resolved": resolved,
            "resolved_rate": round(resolved / total, 4) if total else 0.0,
            "needs_review_rate": round(needs / total, 4) if total else 0.0,
        },
        "auto_layer": {
            "status": auto_counts,
            "resolved": auto_counts.get("met", 0) + auto_counts.get("wrong", 0),
            "resolved_rate": round((auto_counts.get("met", 0) + auto_counts.get("wrong", 0))
                                   / auto_total, 4) if auto_total else 0.0,
        },
        "manual_layer": {
            "status": manual_counts,
            "resolved": manual_counts.get("met", 0) + manual_counts.get("wrong", 0),
            "resolved_rate": round((manual_counts.get("met", 0) + manual_counts.get("wrong", 0))
                                   / manual_total, 4) if manual_total else 0.0,
        },
        "part_report": part.get("summary", {}),
        "previous_v11": {
            "status": old_counts,
            "note": "旧口径；ECF 10 个 unit 仍按自动判分计分",
        },
        "delta_vs_v11": {
            key: final_counts.get(key, 0) - old_counts.get(key, 0)
            for key in ("met", "wrong", "needsHuman", "notShown")
        },
        "freeze_hashes_sha256": {str(path.relative_to(ROOT)): sha256(path) for path in HASH_FILES},
        "caveats": [
            "87 个真实 OCR page-part，不是完整 214 行全量；无最终答案的页面未进入 unit 判分。",
            "manual/ECF 项的人审结论来自 2026-11-29 至 2026-12-01 的逐页复核；未复核项保留 needsHuman。",
            "2025 官方 ECF 7 条对应 unit 已改为 manual；本冻结不把 ECF 一致值自动判成 met。",
            "不是生产级准确率；真实 OCR 多小问、手写质量与单位写法仍是主要误差源。",
        ],
    }
    FREEZE_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    changed = []
    old_map = {(row["task_id"], unit["unit"]): unit["status"]
               for row in old for unit in row["actual"]["units"]}
    new_map = {(row["task_id"], unit["unit"]): unit["status"]
               for row in report for unit in row["actual"]["units"]}
    for key in sorted(old_map):
        if old_map[key] != new_map.get(key):
            changed.append({"task_id": key[0], "unit": key[1],
                            "v11": old_map[key], "v12": new_map.get(key)})

    lines = [
        "# 数学判分指标冻结（2026-12-01）",
        "",
        f"- 冻结时间：{summary['frozen_at']}",
        f"- 数据集：{len(report)} 个真实 OCR page-part，{total} 个 unit 实例",
        f"- 自动层：{auto_total} unit；人工层：{manual_total} unit",
        "",
        "## 最终口径（人工复核回填后）",
        "",
        "| 状态 | 数量 | 占比 |",
        "| --- | ---: | ---: |",
        f"| met | {met} | {met / total:.1%} |",
        f"| wrong | {wrong} | {wrong / total:.1%} |",
        f"| needsHuman | {needs} | {needs / total:.1%} |",
        f"| **已判定** | **{resolved}** | **{resolved / total:.1%}** |",
        "",
        "## 分层",
        "",
        "| 层 | met | wrong | needsHuman | 已判定率 |",
        "| --- | ---: | ---: | ---: | ---: |",
        f"| 自动层 ({auto_total}) | {auto_counts.get('met', 0)} | {auto_counts.get('wrong', 0)} | "
        f"{auto_counts.get('needsHuman', 0)} | "
        f"{(auto_counts.get('met', 0) + auto_counts.get('wrong', 0)) / auto_total:.1%} |",
        f"| 人工层 ({manual_total}) | {manual_counts.get('met', 0)} | {manual_counts.get('wrong', 0)} | "
        f"{manual_counts.get('needsHuman', 0)} | "
        f"{(manual_counts.get('met', 0) + manual_counts.get('wrong', 0)) / manual_total:.1%} |",
        "",
        "## 与旧口径 v11 的差异",
        "",
        "| 状态 | v11 | v12 | 变化 |",
        "| --- | ---: | ---: | ---: |",
    ]
    for key in ("met", "wrong", "needsHuman", "notShown"):
        lines.append(f"| {key} | {old_counts.get(key, 0)} | {final_counts.get(key, 0)} | "
                     f"{summary['delta_vs_v11'].get(key, 0):+d} |")
    lines += [
        "",
        f"变化来自 {len(changed)} 个 unit：ECF 官方 7 条对应的自动 unit 改为 manual，"
        "其中旧口径 7 个 met、3 个 wrong 转 needsHuman。"
        "2024-Q5 的 `37^(1/2)`/`√37` 解析与 2024-Q1/Q2 容差修正已落地，"
        "但这批页面原人审结论保持不变。",
        "",
        "## 冻结输入哈希（SHA256）",
        "",
        "| 文件 | SHA256 |",
        "| --- | --- |",
    ]
    for path, digest in summary["freeze_hashes_sha256"].items():
        lines.append(f"| `{path}` | `{digest}` |")
    lines += ["", "## 口径限制", ""]
    lines += [f"- {item}" for item in summary["caveats"]]
    lines += ["", "## 变更 unit 明细", ""]
    for item in changed:
        lines.append(f"- `{item['task_id']}/{item['unit']}`：{item['v11']} → {item['v12']}")
    FREEZE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"freeze": str(FREEZE_JSON), "md": str(FREEZE_MD),
                      "final": final_counts, "auto": auto_counts,
                      "manual": manual_counts, "changed": len(changed)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
