#!/usr/bin/env python3
"""确定性 LaTeX/CAS 直接吃 LLM 原始输出：绕过 JSON 契约，扫数学块 + 抽最终答案。

目的：量化“模型不吐合法 JSON 时，确定性解析还能救回多少”。
"""
import json
import re
from collections import Counter
from pathlib import Path

from latex_cas_grader import MATH_BLOCK, equiv, evaluate, extract_final, math_units, token_text

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "train/eval/private/frq_extract_10x4_20261116/results.jsonl"
LABELS = ROOT / "train/eval/private/frq_extract_10x4_20261116/labels.json"
RUBRICS = ROOT / "train/eval/private/frq_rubrics_v1.json"
CASES = ROOT / "train/eval/private/frq_grade_10x4_20261116/cases.json"
OUT_DIR = ROOT / "train/eval/private/frq_latex_cas_raw_20261116"


def raw_final(text):
    m = re.search(r'final_answer\s*["\']?\s*[:=]\s*["\']?([^"\'},}\n]+)', text)
    if m:
        units = math_units(m.group(1))
        if units:
            return units[-1]
    m = re.search(r"\\boxed\{([^}]*)\}", text)
    if m:
        units = math_units(m.group(1))
        if units:
            return units[-1]
    for line in text.splitlines():
        m = re.search(r"最终答案\s*[：:]\s*(.+)$|答案\s*[：:]\s*(.+)$", line)
        if m:
            units = math_units(m.group(1) or m.group(2))
            if units:
                return units[-1]
    # 没有显式“最终答案”时，取最后一个 ≈ 右侧；比最后一行 = 更接近学生结论
    approx = list(re.finditer(r"(?:\\approx|≈)\s*([^\n$]+)", text))
    if approx:
        units = math_units(approx[-1].group(1))
        if units:
            return units[-1]
    final = extract_final(text)
    if final and re.search(r"[+\-*/^]\s*$", final):
        return None
    return final


def scan_expressions(text):
    """把 aligned/块/行拆成可验证表达式；用于找 setup，不要求模型给 JSON。"""
    out = []
    for m in MATH_BLOCK.finditer(text):
        block = (m.group(1) or m.group(2)).strip()
        block = re.sub(r"\\begin\{[^}]*\}|\\end\{[^}]*\}", "", block)
        for row in re.split(r"\\\\", block):
            row = row.replace("&", "").strip()
            if "=" in row:
                out.extend(part.strip() for part in row.split("="))
            elif row:
                out.append(row)
    for line in text.splitlines():
        if "$" in line:
            continue
        out.extend(math_units(line))
    return [x for x in out if x]


def main():
    out = OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    rubrics = {r["id"]: r for r in json.loads(RUBRICS.read_text(encoding="utf-8"))}
    cases = {c["id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))}
    rows = [json.loads(line) for line in RAW.read_text(encoding="utf-8").splitlines() if line.strip()]
    stats = Counter()
    by_variant = {}
    report = []
    for row in rows:
        task_id = row["task_id"]
        label = labels[task_id]
        case = cases[label["case_id"]]
        rubric = rubrics[label["rubricID"]]
        text = row["output"]
        final = raw_final(text)
        steps = scan_expressions(text)
        answer_criterion = next(c for c in rubric["criteria"] if c["id"] == "answer")
        setup_criterion = next(c for c in rubric["criteria"] if c["id"] == "setup")
        answer_status, _, answer_note = evaluate(answer_criterion, {"steps": [], "finalAnswer": final})
        setup_status, _, setup_note = evaluate(setup_criterion, {"steps": steps, "finalAnswer": None})
        official = answer_criterion["expectedExpression"]
        final_correct = equiv(final, official) == "verified"
        variant = label["variant"]
        expected = case["expected"]
        answer_match = answer_status == expected["statuses"]["answer"]
        setup_match = setup_status == expected["statuses"]["setup"]
        stats["total"] += 1
        stats["final_parsed"] += final is not None
        stats["final_correct"] += final_correct
        stats["answer_status_match"] += answer_match
        stats["setup_status_match"] += setup_match
        stats[variant + "_total"] += 1
        stats[variant + "_final_parsed"] += final is not None
        stats[variant + "_final_correct"] += final_correct
        stats[variant + "_answer_status_match"] += answer_match
        stats[variant + "_setup_status_match"] += setup_match
        report.append({
            "task_id": task_id, "case_id": label["case_id"], "variant": variant,
            "final": final, "final_correct": final_correct,
            "answer_status": answer_status, "answer_expected": expected["statuses"]["answer"],
            "answer_note": answer_note, "answer_match": answer_match,
            "setup_status": setup_status, "setup_expected": expected["statuses"]["setup"],
            "setup_note": setup_note, "setup_match": setup_match,
            "expr_count": len(steps), "output_head": text[:240],
        })
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(dict(stats), ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(dict(stats), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()