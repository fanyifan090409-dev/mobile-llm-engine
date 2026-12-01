#!/usr/bin/env python3
"""导出无 final 的 page-part 人工复核清单（CSV + Markdown + JSONL）。"""
import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUM = re.compile(r"-?\d+(?:\.\d+)?")


def load_questions():
    out = {}
    for name in ("ap_calc_bc_frq_2022_2024.json", "ap_calc_bc_frq_2025_2026.json"):
        p = ROOT / "train/eval/private" / name
        if not p.exists():
            continue
        for q in json.loads(p.read_text(encoding="utf-8")).get("questions", []):
            for part in q.get("parts", []):
                out[(int(q["year"]), int(q["num"]), part.get("id", "").upper())] = part.get("answer", "")
    return out


def nums(t):
    t = str(t or "").replace("−", "-")
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    return list(dict.fromkeys(NUM.findall(t)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(ROOT / "train/eval/private/ocr_student_answers/full_sft32_results_filled_retry.jsonl"))
    ap.add_argument("--meta", default=str(ROOT / "train/eval/private/ocr_student_answers/full_task_meta.json"))
    ap.add_argument("--root", default=str(ROOT / "train/eval/private/ocr_student_answers"))
    ap.add_argument("--out-dir", default=str(ROOT / "train/eval/private/ocr_student_answers/no_final_review_20261117"))
    args = ap.parse_args()

    root = Path(args.root)
    outdir = Path(args.out_dir)
    outdir.mkdir(parents=True, exist_ok=True)
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    questions = load_questions()
    rows = []
    for line in Path(args.results).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        m = meta.get(r["task_id"])
        if not m:
            continue
        try:
            obj = json.loads(r["output"]) if r.get("output") else None
        except Exception:
            obj = None
        if isinstance(obj, dict) and obj.get("final_answer") is not None:
            continue
        steps = obj.get("steps", []) if isinstance(obj, dict) else []
        step_text = " | ".join(
            (s.get("text", "") + " " + " ".join(s.get("expressions", []))).strip()
            for s in steps if isinstance(s, dict)
        )
        page_img = root / m["year"] / "ocr" / "pages" / m["page"]
        rows.append({
            "task_id": r["task_id"],
            "year": m["year"],
            "question": m["number"],
            "part": m["part"],
            "page": m["page"],
            "page_image": str(page_img.resolve()),
            "official_answer": questions.get((int(m["year"]), int(m["number"]), m["part"]), ""),
            "ocr_text": re.sub(r"\s+", " ", m.get("text", "")).strip(),
            "ocr_numbers": ", ".join(nums(m.get("text", ""))[:12]),
            "model_steps": step_text,
            "review_final": "",
            "review_status": "",
            "review_notes": "",
        })
    rows.sort(key=lambda x: (x["year"], x["question"], x["part"], x["page"]))

    csv_path = outdir / "no_final_review.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    (outdir / "no_final_review.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8"
    )

    from collections import Counter
    by_year = Counter(r["year"] for r in rows)
    by_q = Counter(f"{r['year']}-Q{r['question']}" for r in rows)
    md = ["# 无 final 人工复核清单", "", f"共 {len(rows)} 个 page-part。填写 `review_final`/`review_status`/`review_notes`。", ""]
    md.append("按年份：" + "，".join(f"{k} {v}" for k, v in sorted(by_year.items())))
    md.append("")
    md.append("按题：" + "，".join(f"{k} {v}" for k, v in sorted(by_q.items())))
    md.append("")
    for r in rows:
        md.append(f"## {r['task_id']}")
        md.append(f"- 页面：[{r['page']}](file://{r['page_image']})")
        md.append(f"- 官方答案：{r['official_answer']}")
        md.append(f"- OCR 数字：{r['ocr_numbers']}")
        md.append(f"- 模型 steps：{r['model_steps'] or '（空）'}")
        md.append(f"- 待填：final = ____；status = verified/partial/insufficientEvidence/needsReview；notes = ____")
        md.append("")
    (outdir / "no_final_review.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (outdir / "no_final_review_summary.json").write_text(
        json.dumps({"rows": len(rows), "by_year": dict(by_year), "by_question": dict(by_q)},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(json.dumps({"rows": len(rows), "out": str(outdir), "csv": str(csv_path)}, ensure_ascii=False))


if __name__ == "__main__":
    main()