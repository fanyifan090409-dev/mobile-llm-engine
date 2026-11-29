#!/usr/bin/env python3
"""真实 OCR × rubric v2 端到端判分（M3）。

数据：
- rubric：48 个官方 points 编译版 + 8 个 v1 教学题（同 id 时官方优先）；
- 学生解答：full_sft32_results_filled_retry.jsonl（214 page-part，130 个 final）；
- 任务元数据：full_task_meta.json（year/number/part/page）。

输出：
- 逐 page-part 的 unit 状态与证书；
- unit 分布、自动可验证 unit 的分布、自动层证书、人工介入率；
- summary.json + report.json。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade_rubric import grade_task
from rubric_v2 import load_rubrics

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "train/eval/private"
DEFAULT_OFFICIAL = PRIVATE / "rubrics_v2_2025.json"
DEFAULT_V1 = PRIVATE / "rubrics_v2.json"
DEFAULT_META = PRIVATE / "ocr_student_answers/full_task_meta.json"
DEFAULT_RESULTS = PRIVATE / "ocr_student_answers/full_sft32_results_filled_retry.jsonl"
DEFAULT_SUPPLEMENT = PRIVATE / "ocr_student_answers/full_sft32_results_plus_omniedu_candidates.jsonl"
DEFAULT_OUT = PRIVATE / "rubric_as_code_20261129"

AUTO_KINDS = {"numeric", "symbolic", "shape", "interval", "equation_value", "value_set"}


def load_merged_rubrics(paths: list[Path]) -> tuple[dict, dict]:
    tasks: dict[str, dict] = {}
    source: dict[str, str] = {}
    for path in paths:
        data, errors = load_rubrics(path)
        if errors:
            raise SystemExit(f"rubric 校验失败 {path}: {errors[:5]}")
        label = path.stem
        for task in data["tasks"]:
            if task["taskId"] in tasks:
                continue
            tasks[task["taskId"]] = task
            source[task["taskId"]] = label
    return tasks, source


def auto_certificate(results: list[dict]) -> str:
    auto = [row for row in results if row["kind"] in AUTO_KINDS]
    if not auto:
        return "noAutoUnits"
    statuses = [row["status"] for row in auto]
    if any(status == "needsHuman" for status in statuses):
        return "needsReview"
    if any(status == "wrong" for status in statuses):
        return "wrong"
    if any(status == "notShown" for status in statuses):
        return "missingEvidence"
    if all(status == "met" for status in statuses):
        return "verified"
    return "partial"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--official", default=str(DEFAULT_OFFICIAL))
    parser.add_argument("--v1", default=str(DEFAULT_V1))
    parser.add_argument("--meta", default=str(DEFAULT_META))
    parser.add_argument("--results", default=str(DEFAULT_RESULTS))
    parser.add_argument("--supplement", default=str(DEFAULT_SUPPLEMENT))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    args = parser.parse_args()

    tasks, task_source = load_merged_rubrics([Path(args.official), Path(args.v1)])
    unit_specs = {task_id: {unit["id"]: unit for unit in task["units"]}
                  for task_id, task in tasks.items()}
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    results = [json.loads(line) for line in Path(args.results).read_text(encoding="utf-8").splitlines()
               if line.strip()]
    supplement = {}
    supplement_path = Path(args.supplement)
    if supplement_path.exists():
        supplement = {row["task_id"]: row for row in
                      (json.loads(line) for line in supplement_path.read_text(encoding="utf-8").splitlines()
                       if line.strip())}

    report = []
    missing_queue = []
    review_queue = []
    missing_rubrics = Counter()
    supplemented = 0
    overall = Counter()
    auto_stats = Counter()
    manual_stats = Counter()
    cert_stats = Counter()
    auto_cert_stats = Counter()
    source_stats = defaultdict(Counter)
    per_task = defaultdict(lambda: {"pages": 0, "auto_units": Counter(), "certificates": Counter()})

    graded = 0
    for row in results:
        task_id = row["task_id"]
        info = meta.get(task_id)
        if info is None:
            missing_rubrics["meta"] += 1
            continue
        rubric_id = f"{info['year']}-Q{int(info['number'])}-{str(info['part']).upper()}"
        task = tasks.get(rubric_id)
        if task is None:
            missing_rubrics[rubric_id] += 1
            continue
        output = json.loads(row["output"]) if isinstance(row["output"], str) else row["output"]
        if not (output.get("final_answer") or output.get("finalAnswer")) and task_id in supplement:
            extra = supplement[task_id]
            extra_output = json.loads(extra["output"]) if isinstance(extra["output"], str) else extra["output"]
            if (extra_output.get("final_answer")
                    and extra_output.get("_final_source") == "omniedu_consensus"):
                output = dict(output)
                output["final_answer"] = extra_output["final_answer"]
                output["_final_source"] = "omniedu_consensus"
                supplemented += 1
        solution = {"steps": output.get("steps") or [],
                    "finalAnswer": output.get("final_answer") or output.get("finalAnswer"),
                    "finalSource": output.get("_final_source", "")}
        graded += 1
        actual = grade_task(task, solution)
        cert = actual["certificate"]
        cert_stats[cert] += 1
        auto_cert = auto_certificate(actual["units"])
        auto_cert_stats[auto_cert] += 1
        source = task_source[rubric_id]
        source_stats[source][cert] += 1
        per_task[rubric_id]["pages"] += 1
        per_task[rubric_id]["certificates"][cert] += 1
        for unit in actual["units"]:
            overall[unit["status"]] += 1
            if unit["kind"] in AUTO_KINDS:
                auto_stats[unit["status"]] += 1
                per_task[rubric_id]["auto_units"][unit["status"]] += 1
            else:
                manual_stats[unit["status"]] += 1
            if unit["status"] in ("notShown", "needsHuman") and unit.get("missingEvidence"):
                spec = unit_specs.get(rubric_id, {}).get(unit["unit"], {})
                missing_queue.append({
                    "task_id": task_id, "rubric_id": rubric_id, "page": info.get("page", ""),
                    "unit": unit["unit"], "kind": unit["kind"], "title": unit.get("title", ""),
                    "status": unit["status"], "prompt": unit["missingEvidence"],
                    "expected": {key: spec.get(key) for key in
                                 ("expected", "values", "mode", "allowed", "variable",
                                  "lhs", "interval", "pattern") if key in spec},
                    "evidence": unit.get("evidence", ""),
                })
            if unit["status"] in ("needsHuman", "wrong", "notShown"):
                if unit["status"] == "needsHuman":
                    priority = "needsReview"
                    prompt = unit.get("missingEvidence") or "人工评分点，需老师复核"
                elif unit["status"] == "wrong":
                    priority = "wrong"
                    prompt = unit.get("detail") or "判定不一致，需复核"
                else:
                    priority = "missingEvidence"
                    prompt = unit.get("missingEvidence") or "缺证据，需补充作答"
                review_queue.append({
                    "task_id": task_id, "rubric_id": rubric_id, "page": info.get("page", ""),
                    "unit": unit["unit"], "kind": unit["kind"], "title": unit.get("title", ""),
                    "status": unit["status"], "priority": priority, "prompt": prompt,
                    "evidence": unit.get("evidence", ""),
                })
        report.append({"task_id": task_id, "rubric_id": rubric_id, "source": source,
                       "page": info.get("page", ""),
                       "final": solution["finalAnswer"], "final_source": output.get("_final_source", ""),
                       "actual": actual, "auto_certificate": auto_cert})

    total_units = sum(overall.values())
    auto_total = sum(auto_stats.values())
    manual_total = sum(manual_stats.values())
    summary = {
        "ocr_rows": len(results),
        "graded_rows": graded,
        "supplemented_finals": supplemented,
        "rubric_tasks_available": len(tasks),
        "rubric_tasks_matched": len(per_task),
        "missing_rubrics": dict(missing_rubrics),
        "units": {"total": total_units, "auto": auto_total, "manual": manual_total},
        "unit_status": dict(overall),
        "auto_unit_status": dict(auto_stats),
        "manual_unit_status": dict(manual_stats),
        "certificates": dict(cert_stats),
        "auto_certificates": dict(auto_cert_stats),
        "intervention_rate": (overall["needsHuman"] + overall["notShown"]) / total_units if total_units else 0.0,
        "auto_intervention_rate": ((auto_stats["needsHuman"] + auto_stats["notShown"]) / auto_total
                                   if auto_total else 0.0),
        "resolved_rate": (overall["met"] + overall["wrong"]) / total_units if total_units else 0.0,
        "auto_resolved_rate": ((auto_stats["met"] + auto_stats["wrong"]) / auto_total
                               if auto_total else 0.0),
        "missing_evidence_units": len(missing_queue),
        "missing_evidence_by_kind": dict(Counter(item["kind"] for item in missing_queue)),
        "review_queue_units": len(review_queue),
        "review_queue_by_priority": dict(Counter(item["priority"] for item in review_queue)),
        "by_source": {key: dict(value) for key, value in source_stats.items()},
        "per_task": {key: {"pages": value["pages"],
                           "auto_units": dict(value["auto_units"]),
                           "certificates": dict(value["certificates"])}
                     for key, value in sorted(per_task.items())},
    }
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "real_ocr_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
    (out / "real_ocr_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                               encoding="utf-8")
    (out / "missing_evidence_queue.json").write_text(
        json.dumps(missing_queue, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "review_queue.json").write_text(
        json.dumps(review_queue, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nreport: {out / 'real_ocr_report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
