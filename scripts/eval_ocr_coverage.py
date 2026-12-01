#!/usr/bin/env python3
"""用人工金标检查三层 OCR 的数值与结构覆盖率。

对比对象：
    vision   仅 Apple Vision 文本行
    texo     仅 Texo 公式行（LaTeX）
    merged   两者按 PART 合并后的逐 part 文本
    old      旧管线的 part 文本（金标 CSV 的 ocr_text）
金标：gold_review_10_filled.csv（final_answer_TO_FILL 为人工填写）。
"""
import argparse
import csv
import json
import os
import re

NUM_RE = re.compile(r"\d+(?:\.\d+)?")
STRONG_MATH = re.compile(r"\\(frac|int|sum|lim|sqrt|iint|iiint)")


def interest_numbers(text):
    """只统计有辨识度的数：带小数点或 >=3 位；年份类整数排除。"""
    out = []
    for tok in NUM_RE.findall(text):
        if "." in tok or len(tok) >= 3:
            if tok not in out:
                out.append(tok)
    return out


def texo_digits(latex):
    # "1 . 9 9 9" -> "1.999"
    compact = re.sub(r"(?<=\d)\s+(?=\d)", "", latex)
    return re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", compact)


def load_merged(root):
    idx = {}
    for year in ("2023", "2024", "2025"):
        path = os.path.join(root, year, "ocr", "merged_ocr.jsonl")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                rec = json.loads(line)
                idx[(year, rec["page"])] = rec
    return idx


def page_names(pdf, pages):
    stem = os.path.splitext(pdf)[0]
    return [f"{stem}-p{int(p):02d}.png" for p in pages.split(",") if p.strip()]


def collect_part(idx, year, pdf, pages, part):
    vision, texo, merged, missing = [], [], [], []
    for name in page_names(pdf, pages):
        rec = idx.get((year, name))
        if not rec:
            missing.append(name)
            continue
        sec = rec["sections"].get(part)
        if not sec:
            continue
        vision.append("\n".join(sec["vision"]))
        texo.append("\n".join(f["latex"] for f in sec["formulas"]))
        merged.append(sec["text"])
    return "\n".join(vision), "\n".join(texo), "\n".join(merged), missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", required=True)
    ap.add_argument("--root", required=True, help="ocr_student_answers 根目录")
    ap.add_argument("--out", required=True, help="输出 JSON 报告")
    args = ap.parse_args()

    idx = load_merged(args.root)
    rows = list(csv.DictReader(open(args.gold, encoding="utf-8-sig")))
    detail = []
    for row in rows:
        year = row["year"]
        part = row["part"]
        gold = row["final_answer_TO_FILL"]
        nums = interest_numbers(gold)
        vision, texo, merged, missing = collect_part(
            idx, year, row["pdf"], row["pages"], part
        )
        old = row.get("ocr_text", "")
        texo_norm = texo_digits(texo)
        merged_norm = texo_digits(merged)

        def hits(text):
            # 数字按完整 token 比对：8.259 不能算命中金标 8.25
            return [
                n
                for n in nums
                if re.search(
                    r"(?<![\d.])" + re.escape(n) + r"(?![\d.])", text
                )
            ]

        merged_math = STRONG_MATH.search(merged) is not None
        vision_math = STRONG_MATH.search(vision) is not None
        detail.append(
            {
                "sample_id": row["sample_id"],
                "year": year,
                "part": part,
                "gold_final": gold,
                "gold_numbers": nums,
                "vision_numbers": hits(vision),
                "texo_numbers": hits(texo_norm),
                "merged_numbers": hits(merged_norm),
                "old_numbers": hits(old),
                "vision_has_strong_math": vision_math,
                "merged_has_strong_math": merged_math,
                "has_formula_line": bool(texo.strip()),
                "formula_lines": texo.count("\n") + 1 if texo.strip() else 0,
                "missing_pages": missing,
            }
        )

    numeric = [d for d in detail if d["gold_numbers"]]

    def rate(key, mode):
        if not numeric:
            return 0.0
        if mode == "any":
            ok = sum(1 for d in numeric if d[key])
        else:
            ok = sum(1 for d in numeric if len(d[key]) == len(d["gold_numbers"]))
        return round(ok / len(numeric), 4)

    summary = {
        "parts": len(detail),
        "numeric_parts": len(numeric),
        "parts_with_formula_line": sum(1 for d in detail if d["has_formula_line"]),
        "strong_math_parts": sum(1 for d in detail if d["merged_has_strong_math"]),
        "vision_strong_math_parts": sum(1 for d in detail if d["vision_has_strong_math"]),
        "texo_adds_structure": sum(
            1
            for d in detail
            if d["merged_has_strong_math"] and not d["vision_has_strong_math"]
        ),
        "numbers_any_hit": {
            "vision": rate("vision_numbers", "any"),
            "texo": rate("texo_numbers", "any"),
            "merged": rate("merged_numbers", "any"),
            "old": rate("old_numbers", "any"),
        },
        "numbers_all_hit": {
            "vision": rate("vision_numbers", "all"),
            "texo": rate("texo_numbers", "all"),
            "merged": rate("merged_numbers", "all"),
            "old": rate("old_numbers", "all"),
        },
        "texo_only_numeric_parts": [
            d["sample_id"] + "-" + d["part"]
            for d in numeric
            if d["texo_numbers"] and not d["vision_numbers"]
        ],
        "merged_only_numeric_parts": [
            d["sample_id"] + "-" + d["part"]
            for d in numeric
            if d["merged_numbers"] and not d["vision_numbers"]
        ],
        "vision_missed_numeric_parts": [
            d["sample_id"] + "-" + d["part"]
            for d in numeric
            if not d["vision_numbers"]
        ],
    }

    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump({"summary": summary, "detail": detail}, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()