#!/usr/bin/env python3
"""从 AP Calc BC FRQ 私有数据生成 iOS grade.tasks.json。

默认 solve 模式：让模型按学生身份写完整步骤，用于 W1 采集热/速度基线。
grade 模式：需要 --answers 提供 task_id -> 学生解答，按官方评分要点批改。

示例：
  python3 scripts/frq_grade_tasks.py --out /tmp/iosthermal/grade.tasks.json --limit 20
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FILES = [
    ROOT / "train/eval/private/ap_calc_bc_frq_2022_2024.json",
    ROOT / "train/eval/private/ap_calc_bc_frq_2025_2026.json",
]


def load_questions(paths):
    questions = []
    for path in paths:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        questions.extend(data.get("questions", []))
    return questions


def build_prompt(question, part, mode, student_answer=None):
    statement = (question.get("statement") or "").strip()
    prompt = (part.get("prompt") or "").strip()
    if mode == "grade":
        reference = (part.get("answer") or "").strip()
        return (
            "你是一名 AP Calculus BC 阅卷老师。请按官方评分标准给学生的解答打分，"
            "并指出每一步的对错。\n\n"
            f"题目背景：{statement}\n\n"
            f"小题：{prompt}\n\n"
            f"官方参考解答/评分要点：{reference}\n\n"
            f"学生解答：{student_answer or '（未提供）'}\n\n"
            "输出格式：1) 总分（0-9）；2) 逐步得分点；3) 错误定位；4) 改进建议。"
        )
    return (
        "你是一名 AP Calculus BC 学生。请解答下面的 FRQ 小题，写出完整步骤和最终答案。\n\n"
        f"题目背景：{statement}\n\n"
        f"小题：{prompt}\n\n"
        "要求：分步写清计算过程；最终答案单独一行。"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="/tmp/iosthermal/grade.tasks.json")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--mode", choices=["solve", "grade"], default="solve")
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--answers", help="grade 模式的 JSON：task_id -> 学生解答")
    parser.add_argument("--files", nargs="*", default=[str(p) for p in DEFAULT_FILES])
    args = parser.parse_args()

    answers = {}
    if args.answers:
        answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))

    questions = load_questions([Path(p) for p in args.files])
    tasks = []
    for question in questions:
        year = question.get("year")
        number = question.get("num")
        for part in question.get("parts", []):
            part_id = part.get("id", "?")
            task_id = f"{year}-Q{number}-{part_id}"
            tasks.append({
                "id": task_id,
                "year": year,
                "number": number,
                "part": part_id,
                "topic": question.get("topic", ""),
                "mode": args.mode,
                "maxTokens": args.max_tokens,
                "prompt": build_prompt(question, part, args.mode, answers.get(task_id)),
            })
            if len(tasks) >= args.limit:
                break
        if len(tasks) >= args.limit:
            break

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(tasks)} tasks -> {out}")
    for task in tasks[:3]:
        print(f"  {task['id']} {task['topic']} ({len(task['prompt'])} chars)")


if __name__ == "__main__":
    main()
