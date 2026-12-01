#!/usr/bin/env python3
"""抽取后处理：模型只对 text/final_answer 负责，expressions 由确定性解析器从 text 提取。

输入：模型 results.jsonl（JSON 输出）
输出：同结构 results.jsonl；steps[].expressions 被替换，jump 输入强制 steps=[]
"""
import argparse
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_frq_extract import parse_json_output  # noqa: E402
from latex_cas_grader import extract_steps  # noqa: E402


def norm_space(text):
    return re.sub(r"\s+", " ", text or "").strip()


def student_text(prompt):
    m = re.search(r"学生解答(?:（[^）]*）)?\s*[：:]\s*(.*?)(?:\n\s*输出一个严格 JSON|\Z)", prompt, re.S)
    return m.group(1).strip() if m else ""


def student_lines(student):
    lines = []
    for line in student.splitlines():
        line = norm_space(line)
        if not line or re.match(r"^(最终答案|答案)\s*[：:]", line):
            continue
        lines.append(line)
    return lines


def student_expressions(student):
    lines = student_lines(student)
    per_line = [extract_steps(line) for line in lines]
    flat = [expr for group in per_line for expr in group]
    return lines, per_line, flat


def align_student_lines(steps, lines):
    """把模型 steps 对齐到学生原文；展示优先用原文，避免量化丢数学符号。"""
    if not lines:
        return [None] * len(steps)
    if len(lines) == 1:
        return [lines[0]] * len(steps)
    if len(steps) == len(lines):
        return lines
    out = []
    used = set()
    for step in steps:
        text = norm_space(step.get("text", "")) if isinstance(step, dict) else ""
        best, best_score = None, 0.0
        for j, line in enumerate(lines):
            if j in used:
                continue
            if text and (text in line or line in text):
                score = 1.0
            else:
                score = SequenceMatcher(None, text, line).ratio()
            if score > best_score:
                best, best_score = j, score
        if best is not None and best_score >= 0.35:
            used.add(best)
            out.append(lines[best])
        else:
            out.append(None)
    return out


def only_final(student):
    """只有最终答案、没有任何步骤原文 -> jump。"""
    lines = []
    for line in student.splitlines():
        line = norm_space(line)
        if not line:
            continue
        if re.match(r"^(最终答案|答案)\s*[：:]", line):
            continue
        lines.append(line)
    return len(norm_space(" ".join(lines))) < 4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--expr-source", choices=["output", "student"], default="output",
                    help="output=从模型 text 提取；student=从输入学生解答提取（推荐端侧）")
    ap.add_argument("--text-source", choices=["output", "student"], default="output",
                    help="student=展示 text 优先用输入原文（推荐端侧）")
    args = ap.parse_args()

    tasks = {t["id"]: t for t in json.loads(Path(args.tasks).read_text(encoding="utf-8"))}
    rows = [json.loads(line) for line in Path(args.results).read_text(encoding="utf-8").splitlines() if line.strip()]
    out = []
    jump_count = expr_count = 0
    for row in rows:
        task = tasks.get(row["task_id"], {})
        obj = parse_json_output(row.get("output", ""))
        if not isinstance(obj, dict):
            out.append(row)
            continue
        steps = obj.get("steps")
        if not isinstance(steps, list):
            steps = []
        if only_final(student_text(task.get("prompt", ""))):
            steps = []
            jump_count += 1
        student = student_text(task.get("prompt", ""))
        lines, per_line, flat = student_expressions(student)
        aligned = align_student_lines(steps, lines)
        clean_steps = []
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                continue
            text = norm_space(step.get("text", ""))
            if args.text_source == "student" and aligned[i] is not None:
                text = aligned[i]
            if args.expr_source == "student":
                if aligned[i] is not None:
                    exprs = extract_steps(aligned[i])
                elif len(steps) == len(per_line):
                    exprs = per_line[i]
                elif len(steps) == 1:
                    exprs = flat
                else:
                    exprs = flat if i == 0 else []
            else:
                exprs = extract_steps(text)
            clean_steps.append({"id": str(step.get("id", f"s{i + 1}")),
                                "text": text, "expressions": exprs})
            expr_count += bool(exprs)
        obj["steps"] = clean_steps
        out.append({"task_id": row["task_id"], "output": json.dumps(obj, ensure_ascii=False)})
    Path(args.out).write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(out), "jump_forced": jump_count, "steps_with_expr": expr_count, "expr_source": args.expr_source, "text_source": args.text_source},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()