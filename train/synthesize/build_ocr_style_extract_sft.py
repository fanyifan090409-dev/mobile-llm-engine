#!/usr/bin/env python3
"""把 SFT28 干净解答改造成“OCR 行 + 公式结构行”训练集（SFT31）。

目标：让模型学会
- 只把 [n] 正文行写成 steps；
- [F] 公式行只提供结构，里面的数字已打码，不能作为答案；
- final_answer 从正文行复制，不因公式行里的数字而跑偏。
"""
import argparse
import json
import random
import re
from pathlib import Path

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


def split_background(user):
    m = re.search(r"题目背景：(.*?)\n\n学生解答[：:]", user, re.S)
    return m.group(1).strip() if m else None


def split_student(user):
    m = re.search(r"学生解答[：:]\n(.*?)\n\n输出一个严格 JSON", user, re.S)
    return m.group(1).strip() if m else None


def chunk_text(text, max_len=90):
    parts = [p.strip() for p in re.split(r"(?<=[。；;！？!?])", text) if p.strip()]
    out = []
    for part in parts:
        while len(part) > max_len:
            cut = max(part.rfind("，", 0, max_len), part.rfind(", ", 0, max_len), part.rfind(" ", 0, max_len))
            if cut < max_len // 2:
                cut = max_len
            out.append(part[:cut].strip())
            part = part[cut:].strip()
        if part:
            out.append(part)
    return out


def extract_expressions(text):
    values = re.findall(r"[^。；;]{0,16}[=≈<>][^。；;]{0,28}", text)
    values += re.findall(r"-?\d+(?:\.\d+)?", text)
    out = []
    for v in values:
        v = v.strip()
        if v and v not in out:
            out.append(v)
    return out[:4]


def mask_numbers(text):
    return re.sub(r"\d", "?", text)


def corrupt(text, rng, heavy=False):
    pairs = [("0", "O"), ("1", "l"), ("2", "Z"), ("5", "S"), ("8", "B"), ("9", "g")]
    chars = list(text)
    for i, ch in enumerate(chars):
        if ch.isdigit() and rng.random() < (0.10 if heavy else 0.03):
            chars[i] = rng.choice([p[1] for p in pairs])
    text = "".join(chars)
    if rng.random() < (0.5 if heavy else 0.15):
        text = re.sub(r"(?<=\d)\s+(?=\d)", "", text)
    if rng.random() < (0.3 if heavy else 0.08):
        text = text.replace("=", "-", 1)
    if heavy and rng.random() < 0.2:
        text = text.replace(".", ",", 1)
    return text


def number_set(text):
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def final_supported(final, text):
    if not final:
        return False
    norm_final = re.sub(r"\s+", "", final)
    norm_text = re.sub(r"\s+", "", text)
    if norm_final in norm_text:
        return True
    nums = number_set(final)
    return bool(nums) and nums.issubset(number_set(text))


def build_variant(bg, target, rng, heavy=False, faithful=False, faithful_steps_only=False):
    steps = target.get("steps") or []
    if not steps:
        return None
    chunks = []
    for step in steps:
        for c in chunk_text(step.get("text", "")):
            if c:
                chunks.append(c)
    chunks = chunks[:14]
    if not chunks:
        return None

    lines, out_steps, formula_count = [], [], 0
    line_no = 0
    for chunk in chunks:
        line_no += 1
        shown = corrupt(chunk, rng, heavy) if heavy or rng.random() < 0.6 else chunk
        lines.append(f"[{line_no}] {shown}")
        target_text = shown if (faithful or faithful_steps_only) else chunk
        out_steps.append(
            {
                "id": f"s{line_no}",
                "text": target_text,
                "expressions": extract_expressions(target_text),
            }
        )
        if formula_count < 8 and re.search(r"[=≈]|\d", chunk) and rng.random() < 0.7:
            formula_count += 1
            lines.append(f"[F{formula_count}] {mask_numbers(chunk)}")
    final = target.get("final_answer")
    if faithful:
        shown_text = "\n".join(line.split("] ", 1)[1] for line in lines if line.startswith("["))
        final = final if final_supported(final, shown_text) else None
    return {
        "messages": [
            {"role": "user", "content": PROMPT_HEAD.format(background=bg, lines="\n".join(lines))},
            {"role": "assistant", "content": json.dumps({"steps": out_steps, "final_answer": final}, ensure_ascii=False)},
        ],
        "variant": "ocr_heavy" if heavy else "ocr_clean",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default="train/eval/private/sft31_data/train.jsonl")
    ap.add_argument("--val", default="train/eval/private/sft31_data/val.jsonl")
    ap.add_argument("--outdir", default="train/eval/private/sft31_data/out")
    ap.add_argument("--seed", type=int, default=31)
    ap.add_argument("--faithful", action="store_true")
    ap.add_argument("--faithful-steps-only", action="store_true")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    stats = {}
    for split, path in (("train", args.train), ("val", args.val)):
        rows = []
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            user = rec["messages"][0]["content"]
            bg = split_background(user)
            if not bg:
                continue
            try:
                target = json.loads(rec["messages"][1]["content"])
            except Exception:
                continue
            for heavy in (False, True):
                built = build_variant(
                    bg, target, rng, heavy, args.faithful, args.faithful_steps_only
                )
                if built:
                    rows.append(built)
        out = outdir / f"{split}.jsonl"
        out.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
            encoding="utf-8",
        )
        stats[split] = len(rows)
    print(json.dumps(stats, ensure_ascii=False))


if __name__ == "__main__":
    main()