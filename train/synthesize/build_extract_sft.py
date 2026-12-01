#!/usr/bin/env python3
"""从已有 FRQ 解题数据生成“结构抽取”SFT 数据。

输入：data/train_sft26_frq/frq_{train,val}.jsonl（messages: user=题目, assistant=完整解答）
输出：data/train_sft28_extract/{train,val}.jsonl（user=题目+学生解答, assistant=严格 JSON）

目标不是训练解题，而是训练“只复制学生已写步骤 + 最终答案”：
- full：完整解答
- jump：只给最终答案（steps=[]）
- wrong：完整步骤 + 错误最终答案
- prefix / first / last：只给部分步骤
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

from transformers import AutoTokenizer

FINAL_BLOCK = re.compile(r"【答案】\s*(.+)$", re.S)
ANSWER_LINE = re.compile(r"(?:最终答案|答案)\s*[：:]\s*([^\n]+)")
MATH_BLOCK = re.compile(r"\$([^$]+)\$|\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)
MATH_HINT = re.compile(r"\\frac|\\int|\\sqrt|∫|√|≈|=|≤|≥")
HEADING = re.compile(r"【(?:思路|解答|答案)】")


def norm_space(value):
    return re.sub(r"\s+", " ", value or "").strip()


def norm_match(value):
    return re.sub(r"\s+", "", value or "")


def extract_final(text):
    m = FINAL_BLOCK.search(text)
    if m:
        block = m.group(1)
        lines = [norm_space(x) for x in block.splitlines() if x.strip()]
        # 多小问答案只取最后一问，避免 final_answer 变成整段答案块
        return lines[-1] if len(lines) > 1 else norm_space(block)
    for line in reversed([x.strip() for x in text.splitlines() if x.strip()]):
        m = ANSWER_LINE.search(line)
        if m:
            return norm_space(m.group(1))
    for line in reversed([x.strip() for x in text.splitlines() if x.strip()]):
        if "=" in line:
            return norm_space(line.split("=")[-1])
    return None


def split_steps(text):
    # 最终答案单独放 final_answer，不混进 steps
    text = re.split(r"【答案】", text, maxsplit=1)[0]
    text = HEADING.sub(" ", text)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    steps = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) > 1:
            steps.extend(lines)
        elif len(block) > 500:
            steps.extend(p.strip() for p in re.split(r"(?<=[。；;])", block) if p.strip())
        else:
            steps.append(block)
    out = []
    for step in steps:
        step = norm_space(step)
        if len(step) >= 8:
            out.append(step)
    return out[:12]


def extract_expressions(text):
    values = []
    for m in MATH_BLOCK.finditer(text):
        value = m.group(1) or m.group(2) or m.group(3)
        if value:
            values.append(norm_space(value))
    # 没有 $...$ 时，只收短数学段或数字，避免把整句中文当表达式
    for segment in re.split(r"[，。；;、\n]", text):
        segment = norm_space(segment)
        if "：" in segment:
            segment = segment.split("：")[-1].strip()
        if 2 <= len(segment) <= 80 and (re.search(r"[=≈<>]", segment) or re.fullmatch(r"[-+]?\d+(?:\.\d+)?(?:\s*/\s*\d+)?", segment)):
            values.append(segment)
    values.extend(re.findall(r"[-+]?\d+(?:\.\d+)?(?:\s*/\s*\d+)?", text))
    uniq = []
    for value in values:
        value = norm_space(value)
        if value and not re.fullmatch(r"[\u4e00-\u9fff]+", value) and value not in uniq:
            uniq.append(value)
    return uniq[:4]


def wrong_final(final):
    if not final:
        return "0"
    m = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)", final)
    if m:
        return f"{float(m.group(1)) + 1:.4g}"
    m = re.fullmatch(r"([-+]?\d+)\s*/\s*(\d+)", final)
    if m:
        return f"{int(m.group(1)) + 1}/{m.group(2)}"
    return final + " + 1"


def split_fields(step):
    """把一步拆成 prose text + 数学 expressions；简单数字也要从 text 里拿出去。"""
    exprs = extract_expressions(step)
    text = step
    for expr in exprs:
        text = text.replace(expr, " ")
    text = re.sub(r"\$", "", text)
    text = re.sub(r"\s+", " ", text).strip(" ，。；;：:")
    if len(text) < 2:
        text = step
    return text, exprs


def target_json(steps, final):
    fields = [split_fields(step) for step in steps]
    obj = {
        "steps": [
            {"id": f"s{i + 1}", "text": text, "expressions": exprs}
            for i, (text, exprs) in enumerate(fields)
        ],
        "final_answer": final,
    }
    return json.dumps(obj, ensure_ascii=False)


def extraction_prompt(problem, student_solution):
    return (
        "你是结构抽取器，不是解题者。只抽取学生解答中已经写出的步骤，"
        "不要补步骤、不要改答案、不要判分。\n\n"
        f"题目背景：{norm_space(problem)}\n\n"
        f"学生解答：\n{student_solution}\n\n"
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


def variants(solution, problem):
    steps = split_steps(solution)
    final = extract_final(solution)
    if not steps and not final:
        return []
    raw = solution
    full_student = raw
    full_final = final
    wrong = wrong_final(final)
    if final and final in raw:
        wrong_student = raw.replace(final, wrong, 1)
    else:
        wrong_student = raw + f"\n最终答案：{wrong}"
    students = [
        ("full", full_student, steps, full_final),
        ("jump", f"最终答案：{final}" if final else "最终答案：", [], full_final),
        ("wrong", wrong_student, steps, wrong),
    ]
    if steps:
        k = max(1, len(steps) // 2)
        for name, subset in (("prefix", steps[:k]), ("first", steps[:1]), ("last", steps[-1:])):
            students.append((name, "\n".join(subset) + (f"\n最终答案：{final}" if final else ""), subset, full_final))
    return [(name, student, target_json(subset, answer))
            for name, student, subset, answer in students
            if norm_match(student)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default="data/train_sft26_frq/frq_train.jsonl")
    ap.add_argument("--val", default="data/train_sft26_frq/frq_val.jsonl")
    ap.add_argument("--holdout", default="data/train_sft28_extract/holdout.json")
    ap.add_argument("--tokenizer", default="models/Qwen3-1.7B")
    ap.add_argument("--outdir", default="data/train_sft28_extract")
    ap.add_argument("--max-len", type=int, default=2048)
    args = ap.parse_args()

    holdout_sources = []
    holdout_snippets = []
    hp = Path(args.holdout)
    if hp.exists():
        holdout = json.loads(hp.read_text(encoding="utf-8"))
        holdout_sources = holdout.get("sources", [])
        holdout_snippets = [norm_match(x) for x in holdout.get("snippets", [])]

    tok = AutoTokenizer.from_pretrained(args.tokenizer)
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)

    def build(path, out_name):
        rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
        samples, counts = [], Counter()
        jump_seen = 0
        for row in rows:
            messages = row.get("messages", [])
            if len(messages) < 2:
                continue
            source = str(row.get("source", ""))
            problem = messages[0].get("content", "")
            solution = messages[-1].get("content", "")
            if any(source == s or source.startswith(s + "-") for s in holdout_sources):
                continue
            if any(snippet in norm_match(problem) for snippet in holdout_snippets):
                continue
            for name, student, target in variants(solution, problem):
                prompt = extraction_prompt(problem, student)
                msgs = [{"role": "user", "content": prompt}, {"role": "assistant", "content": target}]
                rendered = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False,
                                                   enable_thinking=False)
                if len(tok(rendered, add_special_tokens=False)["input_ids"]) > args.max_len:
                    continue
                repeat = 1
                if name == "jump":
                    repeat = 2 if jump_seen % 2 == 0 else 1
                    jump_seen += 1
                for _ in range(repeat):
                    samples.append({"messages": msgs, "variant": name})
                counts[name] += repeat
        (out / out_name).write_text(
            "\n".join(json.dumps(x, ensure_ascii=False) for x in samples) + ("\n" if samples else ""),
            encoding="utf-8")
        return samples, counts

    train, train_counts = build(args.train, "train.jsonl")
    val, val_counts = build(args.val, "val.jsonl")
    report = {
        "train": len(train), "val": len(val),
        "train_by_variant": dict(train_counts), "val_by_variant": dict(val_counts),
        "max_len": args.max_len, "holdout_sources": holdout_sources,
        "holdout_snippets": len(holdout_snippets),
    }
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if train:
        print("--- sample ---")
        print(json.dumps(train[0], ensure_ascii=False)[:1600])


if __name__ == "__main__":
    main()