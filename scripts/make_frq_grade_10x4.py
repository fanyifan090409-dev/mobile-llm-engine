#!/usr/bin/env python3
"""生成 10×4 FRQ 判分回归集：10 题 × full/jump/wrong/subjective。

这是判分核心的确定性回归，不走 LLM：
- full：过程 + 答案都对；
- jump：只给正确答案，过程缺；
- wrong：过程对、答案错；
- subjective：数值都对，但解释项需要老师复核。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUBRICS = ROOT / "train/eval/private/frq_rubrics_v1.json"
OUT = ROOT / "train/eval/private/frq_grade_10x4_cases.json"

WRONG_ANSWERS = {
    "2022-Q1-A": "0.0328",
    "2022-Q2-B": "10.565",
    "2023-Q1-A": "8.52",
    "2023-Q5-B": "24",
    "2024-Q1-A": "4",
    "2024-Q2-A": "12.350",
    "2024-Q5-A": "73",
    "2025-Q1-A": "2.787",
    "2025-Q3-C": "125.2",
    "2026-Q5-D": "2",
}


def main():
    rubrics = json.loads(RUBRICS.read_text(encoding="utf-8"))
    cases = []
    for rubric in rubrics:
        setup = next(c for c in rubric["criteria"] if c["id"] == "setup")
        answer = next(c for c in rubric["criteria"] if c["id"] == "answer")
        setup_expr = setup["expectedExpression"]
        answer_expr = answer["expectedExpression"]
        wrong = WRONG_ANSWERS[rubric["id"]]

        def solution(steps, final):
            return {"steps": steps, "finalAnswer": final}

        cases.append({
            "id": f'{rubric["id"]}-full',
            "rubricID": rubric["id"],
            "variant": "full",
            "solution": solution(
                [{"id": "s1", "text": "按标准步骤计算", "expressions": [setup_expr]}],
                answer_expr,
            ),
            "expected": {
                "statuses": {"setup": "met", "answer": "met"},
                "certificate": "verified",
                "awardedPoints": 2,
                "maxPoints": 2,
                "missingPrerequisites": [],
            },
        })
        cases.append({
            "id": f'{rubric["id"]}-jump',
            "rubricID": rubric["id"],
            "variant": "jump",
            "solution": solution([], answer_expr),
            "expected": {
                "statuses": {"setup": "notShown", "answer": "met"},
                "certificate": "partial",
                "awardedPoints": 1,
                "maxPoints": 2,
                "missingPrerequisites": ["setup"],
            },
        })
        cases.append({
            "id": f'{rubric["id"]}-wrong',
            "rubricID": rubric["id"],
            "variant": "wrong",
            "solution": solution(
                [{"id": "s1", "text": "写出过程", "expressions": [setup_expr]}],
                wrong,
            ),
            "expected": {
                "statuses": {"setup": "met", "answer": "wrong"},
                "certificate": "insufficientEvidence",
                "awardedPoints": 1,
                "maxPoints": 2,
                "missingPrerequisites": [],
            },
        })
        cases.append({
            "id": f'{rubric["id"]}-subjective',
            "rubricID": rubric["id"],
            "variant": "subjective",
            "solution": solution(
                [{"id": "s1", "text": "按标准步骤计算", "expressions": [setup_expr]}],
                answer_expr,
            ),
            "expected": {
                "statuses": {"setup": "met", "answer": "met", "explanation": "needsHuman"},
                "certificate": "needsReview",
                "awardedPoints": 2,
                "maxPoints": 3,
                "missingPrerequisites": [],
            },
        })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(cases)} cases -> {OUT}")
    from collections import Counter
    print(Counter(c["variant"] for c in cases))


if __name__ == "__main__":
    main()