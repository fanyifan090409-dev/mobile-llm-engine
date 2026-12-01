#!/usr/bin/env python3
"""把官方 AP Sample Student Responses 的 OCR 页整理成抽取任务。

输入：
- train/eval/private/ocr_student_answers/2025/ocr/ocr_pages.jsonl
- train/eval/private/ap_calc_bc_frq_2025_2026.json
输出：
- ocr_samples.json（按 Sample 1A/1B/... 合并后的 OCR 文本）
- tasks.json（iOS grade 可读，带 grammar）
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OCR_DIR = ROOT / "train/eval/private/ocr_student_answers/2025"
OCR_PAGES = OCR_DIR / "ocr" / "ocr_pages.jsonl"
FRQ = ROOT / "train/eval/private/ap_calc_bc_frq_2025_2026.json"
GRAMMAR = ROOT / "engine/Tests/EngineKitTests/Resources/frq_extract.gbnf"
OUT = OCR_DIR / "tasks.json"
SAMPLES = OCR_DIR / "ocr_samples.json"

NOISE = [
    r"^Q\s*\d+$", r"^0\d+$", r"^Sample\s+", r"^Answer QUESTION",
    r"^Page\s+\d+$", r"^Use a pencil", r"^Visit College Board",
    r"^©", r"^Q5\d+", r"^0\d{5,}", r"^0\d+[A-Z]?$", r"^[A-Z]{2,}\s*\d+$",
]
NOISE_RE = [re.compile(p, re.I) for p in NOISE]


YEAR = 2025


def clean_ocr(text):
    lines = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if not line:
            continue
        if any(r.search(line) for r in NOISE_RE):
            continue
        if len(re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", line)) < 2:
            continue
        lines.append(line)
    return "\n".join(lines)


def question_map(frq_path, year):
    data = json.loads(frq_path.read_text(encoding="utf-8"))
    out = {}
    for q in data.get("questions", []):
        if q.get("year") != year:
            continue
        parts = q.get("parts", [])
        out[int(q["num"])] = {
            "statement": q.get("statement", ""),
            "parts": "\n".join(f"({p.get('id')}) {p.get('prompt','')}" for p in parts),
        }
    return out


def extraction_prompt(question, ocr):
    return (
        "你是结构抽取器，不是解题者。只抽取学生解答中已经写出的步骤，"
        "不要补步骤、不要改答案、不要判分。\n\n"
        f"题目背景：{question['statement']}\n\n"
        f"小题：{question['parts']}\n\n"
        f"学生解答（OCR 识别可能有错，只按可见文字抽取，不要订正）：\n{ocr}\n\n"
        "输出一个严格 JSON 对象，字段顺序固定为 steps、final_answer。\n"
        "steps 是数组；每个元素包含 id、text、expressions。\n"
        "- text：从 OCR 学生解答里逐字复制的一段原文，不能为空。\n"
        "- expressions：只放这段原文里实际出现的数学表达式/数值；没有就写 []。\n"
        "- final_answer：只放学生最后给出的答案；没有就写 null。\n\n"
        "规则：\n"
        "- 不要输出 markdown、解释或 JSON 之外的任何字符。\n"
        "- 如果 OCR 文本没有可辨认步骤，steps 写 []。\n"
        "- 禁止补全、改错、把题目内容当成学生步骤。"
    )


def main():
    global OCR_DIR, OCR_PAGES, FRQ, OUT, SAMPLES, YEAR
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--ocr-dir", default="")
    ap.add_argument("--frq", default="")
    args = ap.parse_args()
    YEAR = args.year
    OCR_DIR = Path(args.ocr_dir) if args.ocr_dir else Path("train/eval/private/ocr_student_answers") / str(YEAR)
    OCR_PAGES = OCR_DIR / "ocr" / "ocr_pages.jsonl"
    FRQ = Path(args.frq) if args.frq else ROOT / ("train/eval/private/ap_calc_bc_frq_2022_2024.json" if YEAR <= 2024 else "train/eval/private/ap_calc_bc_frq_2025_2026.json")
    OUT = OCR_DIR / "tasks.json"
    SAMPLES = OCR_DIR / "ocr_samples.json"
    pages = [json.loads(line) for line in OCR_PAGES.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_pdf = {}
    for page in pages:
        by_pdf.setdefault(page["pdf"], []).append(page)
    qmap = question_map(FRQ, YEAR)
    grammar = GRAMMAR.read_text(encoding="utf-8")
    samples = []
    for pdf, items in sorted(by_pdf.items()):
        items.sort(key=lambda x: x["page"])
        m = re.match(r"ap\d{2}-q(\d+)\.pdf", pdf)
        if not m:
            continue
        qnum = int(m.group(1))
        # 官方 PDF 每题固定 3 个 sample、每个 2 页；OCR 标签偶尔缺失，按页序成对分组
        for idx in range(0, len(items) - 1, 2):
            pair = items[idx:idx + 2]
            label = re.search(r"Sample\s+([0-9]+\s*[A-Z])", pair[0]["text"])
            sample_id = label.group(1).replace(" ", "") if label else f"{qnum}{chr(65 + idx // 2)}"
            raw = "\n".join(p["text"] for p in pair)
            ocr = clean_ocr(raw)
            samples.append({
                "id": f"{YEAR}-Q{qnum}-{sample_id}",
                "year": YEAR,
                "number": qnum,
                "sample": sample_id,
                "pdf": pdf,
                "pages": [p["page"] for p in pair],
                "ocr_raw": raw,
                "ocr": ocr,
                "avg_confidence": sum(p["avg_confidence"] for p in pair) / len(pair),
            })
    SAMPLES.write_text(json.dumps(samples, ensure_ascii=False, indent=2), encoding="utf-8")
    tasks = []
    for sample in samples:
        q = qmap.get(sample["number"])
        if not q or not sample["ocr"].strip():
            continue
        tasks.append({
            "id": sample["id"],
            "year": sample["year"],
            "number": sample["number"],
            "part": sample["sample"],
            "topic": f"AP Calculus BC 2025 sample {sample['sample']}",
            "mode": "extract",
            "maxTokens": 1024,
            "grammar": grammar,
            "prompt": extraction_prompt(q, sample["ocr"]),
        })
    OUT.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    report = {
        "samples": len(samples),
        "tasks": len(tasks),
        "avg_confidence": sum(s["avg_confidence"] for s in samples) / max(1, len(samples)),
        "empty_ocr": [s["id"] for s in samples if not s["ocr"].strip()],
    }
    (OCR_DIR / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if samples:
        print("--- sample ---")
        print(json.dumps(samples[0], ensure_ascii=False)[:1400])


if __name__ == "__main__":
    main()