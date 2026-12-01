#!/usr/bin/env python3
"""对无 final 的 page-part 做放宽版答案行定点 OCR，补候选 final。"""
import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from final_answer_consensus import (
    BAD_FORMULA, BOILER, UNIT, load_texo, numbers, texo_infer,
)

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "train/eval/private/ocr_student_answers"


def candidates(sec):
    items = []
    for item in sec.get("items", []):
        if item.get("type") != "vision" or "box" not in item:
            continue
        text = re.sub(r"\s+", " ", item.get("text", "")).strip()
        if not text or BOILER.match(text):
            continue
        if not numbers(text):
            continue
        if BAD_FORMULA.search(text) and not UNIT.search(text):
            continue
        has_eq = bool(re.search(r"[=≈]", text))
        has_dec = bool(re.search(r"\d\.\d", text))
        score = (has_eq, has_dec, item["y"])
        items.append((score, text, item["box"]))
    items.sort(key=lambda x: x[0], reverse=True)
    out, seen = [], set()
    for it in items:
        if it[1] in seen:
            continue
        seen.add(it[1])
        out.append(it)
        if len(out) >= 4:
            break
    return out


def after_eq(text):
    parts = re.split(r"[=≈]", text)
    return numbers(parts[-1]) if len(parts) > 1 else numbers(text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(BASE / "full_sft32_results_filled.jsonl"))
    ap.add_argument("--meta", default=str(BASE / "full_task_meta.json"))
    ap.add_argument("--root", default=str(BASE))
    ap.add_argument("--ocr-bin", default="/tmp/ocr_one")
    ap.add_argument("--model-dir", default=os.path.expanduser("~/.cache/ocr-compare/texo_onnx"))
    ap.add_argument("--out", default=str(BASE / "retry_no_final_20261117.jsonl"))
    args = ap.parse_args()

    rows = [json.loads(l) for l in Path(args.results).read_text(encoding="utf-8").splitlines() if l.strip()]
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    merged = {}
    for year in ("2023", "2024", "2025"):
        p = Path(args.root) / year / "ocr" / "merged_ocr_final.jsonl"
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    merged[(year, r["page"])] = r
    enc, dec, tok = load_texo(args.model_dir)
    out = []
    for row in rows:
        tid = row["task_id"]
        try:
            obj = json.loads(row["output"]) if row.get("output") else None
        except Exception:
            obj = None
        if isinstance(obj, dict) and obj.get("final_answer") is not None:
            continue
        m = meta.get(tid)
        if not m:
            continue
        rec = merged.get((m["year"], m["page"]))
        sec = (rec or {}).get("sections", {}).get(m["part"])
        if not sec:
            continue
        best = None
        for score, text, box in candidates(sec):
            img_path = Path(args.root) / m["year"] / "ocr" / "pages" / m["page"]
            im = Image.open(img_path).convert("RGB")
            x, y, w, h = box
            pad = 14
            crop = im.crop((max(0, int(x - pad)), max(0, int(y - pad)),
                            min(im.width, int(x + w + pad)), min(im.height, int(y + h + pad))))
            big = crop.resize((crop.width * 4, crop.height * 4), Image.LANCZOS)
            tmp = Path(tempfile.gettempdir()) / f"retry_{os.getpid()}_{abs(hash((tid, text)))}.png"
            big.save(tmp)
            proc = subprocess.run([args.ocr_bin, str(tmp)], capture_output=True, text=True)
            vision = " ".join(x.strip() for x in proc.stdout.splitlines() if x.strip())
            try:
                texo = texo_infer(enc, dec, tok, big)
            except Exception:
                texo = ""
            vn, tn = numbers(vision), numbers(texo)
            consensus = [n for n in vn if n in tn]
            key = (bool(consensus), len(consensus), bool(re.search(r"[=≈]", text)), score[2])
            if best is None or key > best["key"]:
                best = {"key": key, "line": text, "vision": vision, "texo": texo,
                        "consensus": consensus, "score": score}
        if not best:
            continue
        if best["consensus"]:
            conf = "medium"
            final = ", ".join(best["consensus"][:3])
        else:
            vn = after_eq(best["vision"])
            if not vn:
                continue
            conf = "low"
            final = vn[-1]
        out.append({"task_id": tid, "page": m["page"], "part": m["part"],
                    "final_answer": final, "final_confidence": conf,
                    "final_line": best["line"], "reocr_vision": best["vision"],
                    "reocr_texo": best["texo"], "final_numbers": best["consensus"] or [final]})
        print(tid, conf, final, flush=True)
    Path(args.out).write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out) + "\n", encoding="utf-8")
    print(f"retry finals {len(out)} -> {args.out}")


if __name__ == "__main__":
    main()