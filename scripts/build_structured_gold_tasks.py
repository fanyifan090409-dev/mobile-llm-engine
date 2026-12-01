#!/usr/bin/env python3
"""金标 part 的新格式任务：[n] 正文行 + [F] 打码公式行。

与 SFT31 训练数据同一契约：数字只从 [n] 行取，[F] 行只提供结构。
"""
import argparse
import csv
import json
import re
from pathlib import Path

from build_merged_gold_tasks import latex_to_plain, load_parts
from build_reconciled_gold_tasks import norm_num, reconcile_line, NUM

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "train/eval/private/ocr_student_answers"

PROMPT_HEAD = """你是 OCR 结构抽取器，不是解题者。只抽取学生解答中已经写出的步骤，不要补步骤、不要改答案、不要判分。

题目背景：{background}

学生解答（OCR 行；[n] 是正文行，[F] 是公式结构行，只帮助理解结构，不要写成步骤）：
{lines}

输出一个严格 JSON 对象，字段顺序固定为 steps、final_answer。
steps 是数组；每个元素包含 id、text、expressions。
- 只处理 [n] 正文行；[F] 行不是学生步骤，不要写进 steps。
- text：从对应 [n] 行逐字复制（去掉 [n] 标记），不能是页眉、题号、PART 标题。
- expressions：只放这一行里实际出现的数学表达式/数值；没有就写 []。
- final_answer：只能从 [n] 行复制；找不到完整答案就写 null。公式结构行的数字不可信，不能拿来当 final_answer。

规则：
- 不要输出 markdown、解释或 JSON 之外的任何字符。
- 数字以 [n] 正文行为准；[F] 行里的 ? 只是结构占位符。
- 禁止补全、改错、把题目内容当成学生步骤。"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old-tasks", default=str(BASE / "gold_review_10_tasks.json"))
    ap.add_argument("--gold", default=str(BASE / "gold_review_10_filled.csv"))
    ap.add_argument("--root", default=str(BASE))
    ap.add_argument("--out", default=str(BASE / "gold_structured_tasks.json"))
    args = ap.parse_args()

    rows = {
        f"{r['sample_id']}-{r['part'].upper()}": r
        for r in csv.DictReader(open(args.gold, encoding="utf-8-sig"))
    }
    idx = load_parts(Path(args.root))
    tasks = json.loads(Path(args.old_tasks).read_text(encoding="utf-8"))
    out = []
    for task in tasks:
        row = rows.get(task["id"])
        if not row:
            continue
        old_prompt = task["prompt"]
        m = re.search(r"题目背景：(.*?)\n\n当前小问：\(([A-D])\)\s*(.*?)\n\n学生解答", old_prompt, re.S)
        if not m:
            continue
        bg = m.group(1).strip()
        part_prompt = m.group(3).strip()
        # 金标 CSV 用 " | " 压平了多行 OCR，这里还原成逐行
        lines = [
            x.strip()
            for x in re.split(r"\s*\|\s*|\n", row.get("ocr_text", ""))
            if x.strip()
        ]
        numbered = [f"[{i + 1}] {line}" for i, line in enumerate(lines)]
        canon = {norm_num(t) for t in NUM.findall(row.get("ocr_text", ""))}
        formulas = []
        stem = Path(row["pdf"]).stem
        for page in row["pages"].split(","):
            if not page.strip():
                continue
            rec = idx.get((row["year"], f"{stem}-p{int(page):02d}.png", row["part"].upper()))
            if not rec:
                continue
            for line in rec["text"].splitlines():
                if not line.startswith("[formula]"):
                    continue
                plain = latex_to_plain(line[len("[formula]"):].strip())
                if plain:
                    formulas.append(reconcile_line(plain, canon))
        formulas = list(dict.fromkeys(formulas))[:8]
        numbered += [f"[F{i + 1}] {f}" for i, f in enumerate(formulas)]
        task["prompt"] = PROMPT_HEAD.format(
            background=f"{bg}\n当前小问：({row['part'].upper()}) {part_prompt}",
            lines="\n".join(numbered),
        )
        out.append(task)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"tasks": len(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()