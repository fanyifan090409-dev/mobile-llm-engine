#!/usr/bin/env python3
"""对比旧 OCR / 合并 OCR 两组 SFT28-A 抽取结果（GBNF 输出）。

指标：schema、final 非空、final 数字命中金标、final 是否真的出现在 OCR 里。
"""
import argparse
import csv
import json
import re
from pathlib import Path

NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def norm(text):
    return re.sub(r"\s+", "", str(text or "")).lower()


def numbers(text):
    text = re.sub(r"(?<=\d),(?=\d)", ".", str(text or ""))
    out = []
    for tok in NUM_RE.findall(text):
        if "." in tok or len(tok) >= 3:
            if tok not in out:
                out.append(tok)
    return out


def hit_tokens(tokens, text):
    return [
        t for t in tokens
        if re.search(r"(?<![\d.])" + re.escape(t) + r"(?![\d.])", str(text or ""))
    ]


def load_rows(path):
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        try:
            rec["parsed"] = json.loads(rec["output"]) if rec.get("output") else None
        except Exception:
            rec["parsed"] = None
        out[rec["task_id"]] = rec
    return out


def supported(final, ocr):
    if not final:
        return False
    if norm(final) in norm(ocr):
        return True
    nums = numbers(final)
    return bool(nums) and len(hit_tokens(nums, ocr)) == len(nums)


def prompt_parts(prompt):
    m = re.search(r"题目背景：(.*?)\n\n当前小问：\([A-D]\)\s*(.*?)\n\n学生解答", prompt, re.S)
    if not m:
        return "", ""
    return m.group(1).strip(), m.group(2).strip()


def load_tasks(path):
    tasks = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for t in tasks:
        bg, part = prompt_parts(t.get("prompt", ""))
        out[t["id"]] = (bg, part)
    return out


def summarize(name, rows, gold, ocr_by_task, task_prompts):
    total = len(gold)
    schema = nonnull = any_hit = all_hit = in_ocr = hallu = 0
    steps_total = 0
    detail = []
    for task_id, g in gold.items():
        rec = rows.get(task_id, {})
        obj = rec.get("parsed")
        ok = isinstance(obj, dict) and isinstance(obj.get("steps"), list) and "final_answer" in obj
        final = obj.get("final_answer") if ok else None
        if isinstance(final, str) and final.strip().lower() in ("null", "none"):
            final = None
        bg, part_prompt = task_prompts.get(task_id, ("", ""))
        copied = bool(final) and (
            norm(final) in norm(part_prompt) or norm(final) in norm(bg)
        )
        schema += ok
        nonnull += ok and final is not None and not copied
        steps_total += len(obj.get("steps", [])) if ok else 0
        gold_nums = numbers(g["gold_final"])
        got = hit_tokens(gold_nums, final) if final is not None and not copied else []
        any_hit += bool(got)
        all_hit += bool(gold_nums) and len(got) == len(gold_nums)
        ocr = ocr_by_task.get(task_id, "")
        present = supported(final, ocr) and not copied
        in_ocr += present
        if final is not None and not present:
            hallu += 1
        detail.append(
            {
                "task_id": task_id,
                "schema": ok,
                "gold_final": g["gold_final"],
                "final": final,
                "gold_numbers": gold_nums,
                "final_numbers_hit": got,
                "final_supported_by_ocr": present,
                "final_copied_question": copied,
                "steps": len(obj.get("steps", [])) if ok else 0,
            }
        )
    return {
        "name": name,
        "total": total,
        "schema": schema,
        "final_nonnull": nonnull,
        "final_numeric_any": any_hit,
        "final_numeric_all": all_hit,
        "final_supported_by_ocr": in_ocr,
        "final_not_supported": hallu,
        "final_copied_question": sum(1 for d in detail if d["final_copied_question"]),
        "steps_total": steps_total,
        "detail": detail,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old-results", required=True)
    ap.add_argument("--merged-results", required=True)
    ap.add_argument("--gold", required=True, help="gold_review_10_filled.csv")
    ap.add_argument("--merged-labels", required=True, help="gold_merged_labels.json")
    ap.add_argument("--old-tasks", required=True)
    ap.add_argument("--merged-tasks", required=True)
    ap.add_argument("--hybrid-results", default="")
    ap.add_argument("--hybrid-tasks", default="")
    ap.add_argument("--reconciled-results", default="")
    ap.add_argument("--reconciled-tasks", default="")
    ap.add_argument("--sft31-results", default="")
    ap.add_argument("--sft31-tasks", default="")
    ap.add_argument("--sft32-results", default="")
    ap.add_argument("--sft32-tasks", default="")
    ap.add_argument("--sft33-results", default="")
    ap.add_argument("--sft33-tasks", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    gold_rows = list(csv.DictReader(open(args.gold, encoding="utf-8-sig")))
    gold = {}
    old_ocr_by_task = {}
    for row in gold_rows:
        task_id = f"{row['sample_id']}-{row['part'].upper()}"
        gold[task_id] = {"gold_final": row["final_answer_TO_FILL"], "part_ok": row["part_ok_TO_FILL"]}
        old_ocr_by_task[task_id] = row.get("ocr_text", "")
    merged_labels = json.loads(Path(args.merged_labels).read_text(encoding="utf-8"))
    ocr_by_task = {k: v.get("ocr_text", "") for k, v in merged_labels.items()}

    old = load_rows(args.old_results)
    merged = load_rows(args.merged_results)
    report = {
        "old": summarize("old", old, gold, old_ocr_by_task, load_tasks(args.old_tasks)),
        "merged": summarize("merged", merged, gold, ocr_by_task, load_tasks(args.merged_tasks)),
    }
    if args.hybrid_results and args.hybrid_tasks:
        hybrid = load_rows(args.hybrid_results)
        report["hybrid"] = summarize(
            "hybrid", hybrid, gold, ocr_by_task, load_tasks(args.hybrid_tasks)
        )
    if args.reconciled_results and args.reconciled_tasks:
        rec = load_rows(args.reconciled_results)
        report["reconciled"] = summarize(
            "reconciled", rec, gold, ocr_by_task, load_tasks(args.reconciled_tasks)
        )
    if args.sft31_results and args.sft31_tasks:
        sft31 = load_rows(args.sft31_results)
        report["sft31"] = summarize(
            "sft31", sft31, gold, ocr_by_task, load_tasks(args.sft31_tasks)
        )
    if args.sft32_results and args.sft32_tasks:
        sft32 = load_rows(args.sft32_results)
        report["sft32"] = summarize(
            "sft32", sft32, gold, ocr_by_task, load_tasks(args.sft32_tasks)
        )
    if args.sft33_results and args.sft33_tasks:
        sft33 = load_rows(args.sft33_results)
        report["sft33"] = summarize(
            "sft33", sft33, gold, ocr_by_task, load_tasks(args.sft33_tasks)
        )
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items()}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()