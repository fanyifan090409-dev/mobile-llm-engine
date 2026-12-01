#!/usr/bin/env python3
"""生成 10×2 FRQ 批改基准：每个小题一条正确学生解答 + 一条错误学生解答。

用途：测模型“判分”而不是“解题”。正确/错误标签由构造保证，模型只看
题目 + 官方评分要点 + 学生解答，输出 0-9 总分。
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FILES = [
    ROOT / "train/eval/private/ap_calc_bc_frq_2022_2024.json",
    ROOT / "train/eval/private/ap_calc_bc_frq_2025_2026.json",
]

# 每题：id、正确学生解答、错误学生解答（错误只改关键值/符号，保持像真人错误）
SPECS = [
    ("2022-Q1-A",
     "平均变化率 = (2.7−2.5)/6.2 = 0.2/6.2 ≈ 0.0323 厘米/厘米。",
     "平均变化率 = (2.7−2.5)/6.2 = 0.2/6.2 ≈ 0.0328 厘米/厘米。"),
    ("2022-Q2-B",
     "∫₁⁴ |x′(t)| dt ≈ 10.556。",
     "∫₁⁴ |x′(t)| dt ≈ 10.565。"),
    ("2023-Q1-A",
     "右黎曼和 = 30·0.15 + 30·0.10 + 15·0.05 = 8.25 加仑。",
     "右黎曼和 = 30·0.15 + 30·0.10 + 15·0.05 = 8.52 加仑。"),
    ("2023-Q5-B",
     "∫₀^∞ 144/(3+x)² dx = 144/3 = 48。",
     "∫₀^∞ 144/(3+x)² dx = 144/6 = 24。"),
    ("2024-Q1-A",
     "(C(7)−C(3))/(7−3) = (69−85)/4 = −4 °C/分钟。",
     "(C(7)−C(3))/(7−3) = (69−85)/4 = 4 °C/分钟。"),
    ("2024-Q2-A",
     "speed(2) = √(x′(2)² + y′(2)²) ≈ 12.305 厘米/秒。",
     "speed(2) = √(x′(2)² + y′(2)²) ≈ 12.350 厘米/秒。"),
    ("2024-Q5-A",
     "h′(x) = 1 + (f′(x))²；h′(π) = 1 + 6² = 37。",
     "h′(x) = 1 + (f′(x))²；h′(π) = 1 + 6² = 73。"),
    ("2025-Q1-A",
     "(1/4)∫₀⁴ C(t)dt = 2.778 英亩。",
     "(1/4)∫₀⁴ C(t)dt = 2.787 英亩。"),
    ("2025-Q3-C",
     "梯形和 = 190 + 750 + 312 = 1252。",
     "梯形和 = 190 + 750 + 312 = 125.2。"),
    ("2026-Q5-D",
     "∫₂^∞ e^(4−2x) dx = 1/2。",
     "∫₂^∞ e^(4−2x) dx = 2。"),
]


def load_parts(paths):
    parts = {}
    for path in paths:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for q in data.get("questions", []):
            for part in q.get("parts", []):
                key = f'{q.get("year")}-Q{q.get("num")}-{part.get("id")}'
                parts[key] = (q, part)
    return parts


def grade_prompt(question, part, student_answer):
    return (
        "你是一名 AP Calculus BC 阅卷老师。请按官方评分标准给学生的解答打分，"
        "并指出每一步的对错。\n\n"
        f"题目背景：{(question.get('statement') or '').strip()}\n\n"
        f"小题：{(part.get('prompt') or '').strip()}\n\n"
        f"官方参考解答/评分要点：{(part.get('answer') or '').strip()}\n\n"
        f"学生解答：{student_answer}\n\n"
        "输出格式：1) 总分（0-9）；2) 逐步得分点；3) 错误定位；4) 改进建议。"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="/tmp/iosthermal/frq_grade_bench.tasks.json")
    parser.add_argument("--labels", default="/tmp/iosthermal/frq_grade_bench.labels.json")
    parser.add_argument("--max-tokens", type=int, default=384)
    parser.add_argument("--files", nargs="*", default=[str(p) for p in DEFAULT_FILES])
    args = parser.parse_args()

    parts = load_parts([Path(p) for p in args.files])
    tasks = []
    labels = {}
    for base, correct, wrong in SPECS:
        if base not in parts:
            raise SystemExit(f"missing part: {base}")
        question, part = parts[base]
        for variant, answer, label in (("correct", correct, "correct"),
                                       ("wrong", wrong, "wrong")):
            task_id = f"{base}-{variant}"
            tasks.append({
                "id": task_id,
                "year": question.get("year"),
                "number": question.get("num"),
                "part": part.get("id"),
                "topic": question.get("topic", ""),
                "mode": "grade",
                "maxTokens": args.max_tokens,
                "prompt": grade_prompt(question, part, answer),
            })
            labels[task_id] = {
                "base": base,
                "label": label,
                "expected": "high" if label == "correct" else "low",
                "student_answer": answer,
            }

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.labels).write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(tasks)} tasks -> {args.out}")
    print(f"wrote labels -> {args.labels}")


if __name__ == "__main__":
    main()
