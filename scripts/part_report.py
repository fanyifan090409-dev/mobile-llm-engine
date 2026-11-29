#!/usr/bin/env python3
"""题级评分聚合：把 unit 结果收成逐页分数区间与题组概览。

原则：不硬给单一总分。
- score_low  = 已验证得分（met）
- score_high = 非判错点的上限（met + manual + needsHuman + notShown）
- 判错点单独列出，不进入上限
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUBRICS_OFFICIAL = ROOT / "train/eval/private/rubrics_v2_2025.json"
RUBRICS_V1 = ROOT / "train/eval/private/rubrics_v2.json"
QUESTIONS = [ROOT / "train/eval/private/ap_calc_bc_frq_2022_2024.json",
             ROOT / "train/eval/private/ap_calc_bc_frq_2025_2026.json"]
REPORT = ROOT / "train/eval/private/rubric_as_code_20261129/real_ocr_report.json"
OUT = ROOT / "train/eval/private/rubric_as_code_20261129/part_report.json"


def load_topic_map() -> dict[str, str]:
    topics: dict[str, str] = {}
    for path in QUESTIONS:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for question in data.get("questions", []):
            for part in question.get("parts", []):
                task_id = f"{question['year']}-Q{question['num']}-{part.get('id', '').upper()}"
                topics[task_id] = question.get("topic", "")
    return topics


def summarize_part(actual: dict, task: dict, task_id: str, page: str,
                   topic: str, source: str) -> dict:
    units = actual.get("units", [])
    total = sum(float(unit.get("maxPoints", 1)) for unit in units)
    verified = sum(float(unit.get("awardedPoints", 0)) for unit in units if unit["status"] == "met")
    wrong = sum(float(unit.get("maxPoints", 1)) for unit in units if unit["status"] == "wrong")
    manual = sum(float(unit.get("maxPoints", 1)) for unit in units if unit.get("kind") == "manual")
    critical = sum(float(unit.get("maxPoints", 1)) for unit in units
                   if unit.get("kind") != "manual" and unit["status"] == "needsHuman")
    missing = sum(float(unit.get("maxPoints", 1)) for unit in units if unit["status"] == "notShown")
    review_points = manual + critical
    score_low = verified
    score_high = max(0.0, total - wrong)
    flags: list[str] = []
    if wrong > 0:
        flags.append("has_wrong")
    if review_points > 0:
        flags.append("needs_review")
    if missing > 0:
        flags.append("missing_evidence")
    if not flags:
        flags.append("fully_verified")
    rubric_id = task["taskId"]
    question_key = "-".join(rubric_id.split("-")[:2])
    return {
        "task_id": task_id, "rubric_id": rubric_id, "page": page,
        "topic": topic, "source": source, "question": question_key,
        "points_total": total, "verified_points": verified, "wrong_points": wrong,
        "manual_points": manual, "missing_points": missing,
        "needs_human_points": critical, "review_points": review_points,
        "score_low": score_low, "score_high": score_high,
        "auto_units": sum(1 for unit in units if unit.get("kind") not in ("manual", "justification")),
        "auto_decided": sum(1 for unit in units
                            if unit.get("kind") not in ("manual", "justification")
                            and unit["status"] in ("met", "wrong")),
        "flags": flags,
    }


def aggregate(parts: list[dict]) -> dict:
    flags = Counter()
    for part in parts:
        for flag in part["flags"]:
            flags[flag] += 1
    questions: dict[str, dict] = defaultdict(lambda: {
        "pages": 0, "points_total": 0.0, "verified_points": 0.0,
        "wrong_points": 0.0, "manual_points": 0.0, "missing_points": 0.0,
        "needs_human_points": 0.0, "review_points": 0.0,
    })
    for part in parts:
        bucket = questions[part["question"]]
        bucket["pages"] += 1
        for key in ("points_total", "verified_points", "wrong_points",
                    "manual_points", "missing_points", "needs_human_points", "review_points"):
            bucket[key] += part[key]
    for bucket in questions.values():
        total = bucket["points_total"] or 1.0
        bucket["verified_rate"] = bucket["verified_points"] / total
        bucket["review_rate"] = bucket["review_points"] / total
    return {
        "pages": len(parts),
        "fully_verified_pages": flags.get("fully_verified", 0),
        "pages_with_wrong": flags.get("has_wrong", 0),
        "pages_needing_review": flags.get("needs_review", 0),
        "pages_missing_evidence": flags.get("missing_evidence", 0),
        "questions": {key: questions[key] for key in sorted(questions)},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default=str(REPORT))
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()
    data = json.loads(Path(args.report).read_text(encoding="utf-8"))
    official = {task["taskId"]: task for task in
                json.loads(RUBRICS_OFFICIAL.read_text(encoding="utf-8"))["tasks"]}
    v1 = {task["taskId"]: task for task in
          json.loads(RUBRICS_V1.read_text(encoding="utf-8"))["tasks"]}
    topics = load_topic_map()
    parts = []
    for row in data:
        rubric_id = row["rubric_id"]
        task = official.get(rubric_id) or v1.get(rubric_id)
        if task is None:
            continue
        source = "official" if rubric_id in official else "v1"
        parts.append(summarize_part(row["actual"], task, row["task_id"],
                                    row.get("page", ""), topics.get(rubric_id, ""), source))
    summary = aggregate(parts)
    out = Path(args.out)
    out.write_text(json.dumps({"summary": summary, "parts": parts},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\npart report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
