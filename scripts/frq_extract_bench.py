#!/usr/bin/env python3
"""为 10×4 case 生成 LLM 结构抽取任务（不是判分任务）。

模型只抽取学生已经写出的步骤/表达式/最终答案；不补步骤、不改答案、不判分。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRQ_FILES = [
    ROOT / "train/eval/private/ap_calc_bc_frq_2022_2024.json",
    ROOT / "train/eval/private/ap_calc_bc_frq_2025_2026.json",
]
CASES = ROOT / "train/eval/private/frq_grade_10x4_20261116/cases.json"
OUT_DIR = ROOT / "train/eval/private/frq_extract_10x4_20261116"
TASKS = OUT_DIR / "tasks.json"
LABELS = OUT_DIR / "labels.json"
GRAMMAR = ROOT / "engine/Tests/EngineKitTests/Resources/frq_extract.gbnf"


def load_parts():
    parts = {}
    for path in FRQ_FILES:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for q in data.get("questions", []):
            for part in q.get("parts", []):
                key = f'{q.get("year")}-Q{q.get("num")}-{part.get("id")}'
                parts[key] = (q, part)
    return parts


def student_text(solution):
    lines = []
    for step in solution.get("steps", []):
        text = (step.get("text") or "").strip()
        expressions = "；".join(step.get("expressions", []))
        line = f"{text} {expressions}".strip()
        if line:
            lines.append(line)
    final = solution.get("finalAnswer")
    if final:
        lines.append(f"最终答案：{final}")
    return "\n".join(lines)


def extraction_prompt(question, part, solution):
    return (
        "你是结构抽取器，不是解题者。只抽取学生解答中已经写出的步骤，"
        "不要补步骤、不要改答案、不要判分。\n\n"
        f"题目背景：{(question.get('statement') or '').strip()}\n\n"
        f"小题：{(part.get('prompt') or '').strip()}\n\n"
        f"学生解答：\n{student_text(solution)}\n\n"
        "输出一个严格 JSON 对象，字段顺序固定为 steps、final_answer。\n"
        "steps 是数组；每个元素包含 id、text、expressions。\n"
        "- text：从学生解答里逐字复制的一段原文，不能为空，也不能写 “...” 或省略号。\n"
        "- expressions：只放这段原文里实际出现的数学表达式/数值；没有就写 []。\n"
        "- final_answer：只放学生最后给出的答案；没有就写 null。\n\n"
        "规则：\n"
        "- 不要输出 markdown、解释或 JSON 之外的任何字符。\n"
        "- 如果学生只给最终答案（跳步），steps 必须是 []，不要补过程。\n"
        "- 禁止把示例、占位符或题目内容当成学生步骤；必须来自上面的学生解答。"
    )


def main():
    parts = load_parts()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    grammar = GRAMMAR.read_text(encoding="utf-8")
    tasks = []
    labels = {}
    for case in cases:
        base = case["rubricID"]
        if base not in parts:
            raise SystemExit(f"missing part: {base}")
        question, part = parts[base]
        task_id = case["id"] + "-extract"
        tasks.append({
            "id": task_id,
            "year": question.get("year"),
            "number": question.get("num"),
            "part": part.get("id"),
            "topic": question.get("topic", ""),
            "mode": "extract",
            "maxTokens": 640,
            "grammar": grammar,
            "prompt": extraction_prompt(question, part, case["solution"]),
        })
        labels[task_id] = {
            "case_id": case["id"],
            "rubricID": base,
            "variant": case["variant"],
            "expected_solution": case["solution"],
        }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TASKS.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    LABELS.write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(tasks)} extraction tasks -> {TASKS}")
    print(f"wrote labels -> {LABELS}")


if __name__ == "__main__":
    main()