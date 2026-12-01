#!/usr/bin/env python3
"""最终答案区域定点二次 OCR：从 part 内筛出最像答案的 2-3 行，放大后重跑 Vision + Texo。

目的：整页 OCR 丢数字时，给答案行一次更高分辨率的二次机会；不训练、不改模型。
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "train/eval/private/ocr_student_answers"
NUM = re.compile(r"\d+(?:\.\d+)?")
UNIT = re.compile(r"gallon|acre|°c|cm|second|week|area|maximum|minimum|converge|diverge", re.I)
BOILER = re.compile(r"^(q\d|sample|page|answer question|part\s|use a pencil)", re.I)


def load_merged(root):
    idx = {}
    for year in ("2023", "2024", "2025"):
        path = root / year / "ocr" / "merged_ocr.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                idx[(year, rec["page"])] = rec
    return idx


def candidates(idx, row):
    stem = Path(row["pdf"]).stem
    items = []
    for page in row["pages"].split(","):
        if not page.strip():
            continue
        rec = idx.get((row["year"], f"{stem}-p{int(page):02d}.png"))
        if not rec:
            continue
        sec = rec["sections"].get(row["part"].upper())
        if not sec:
            continue
        for item in sec["items"]:
            if item["type"] != "vision" or "box" not in item:
                continue
            text = item["text"].strip()
            if not text or BOILER.match(text):
                continue
            score = 0
            if re.search(r"[=≈]", text):
                score += 3
            if re.search(r"\d\.\d", text):
                score += 2
            if re.search(r"\d", text):
                score += 1
            if UNIT.search(text):
                score += 1
            score += item["y"] / 10000.0
            items.append((score, text, item["box"], page, rec))
    items.sort(key=lambda x: x[0], reverse=True)
    out, seen = [], set()
    for item in items:
        if item[1] in seen:
            continue
        seen.add(item[1])
        out.append(item)
        if len(out) >= 3:
            break
    return out


# ---- Texo ----
def load_texo(model_dir):
    enc = ort.InferenceSession(os.path.join(model_dir, "encoder_model.onnx"), providers=["CPUExecutionProvider"])
    dec = ort.InferenceSession(os.path.join(model_dir, "decoder_model.onnx"), providers=["CPUExecutionProvider"])
    tok = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json"))
    return enc, dec, tok


def texo_preprocess(im):
    MEAN, STD, SIZE = 0.7931, 0.1738, 384
    g = np.array(im.convert("L"), dtype=np.float32)
    if g.max() != g.min():
        g = (g - g.min()) / (g.max() - g.min()) * 255
        ys, xs = np.where(g < 200)
        if len(xs):
            im = im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    im = im.convert("RGB")
    scale = SIZE / min(im.width, im.height)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.BICUBIC)
    im.thumbnail((SIZE, SIZE), Image.BICUBIC)
    pw, ph = SIZE - im.width, SIZE - im.height
    im = ImageOps.expand(im, (pw // 2, ph // 2, pw - pw // 2, ph - ph // 2), fill=0)
    g = np.array(im.convert("L"), dtype=np.float32) / 255.0
    x = (g - MEAN) / STD
    return np.repeat(x[None, :, :], 3, axis=0)[None].astype(np.float32)


def texo_infer(enc, dec, tok, im, max_len=128):
    hidden = enc.run(None, {"pixel_values": texo_preprocess(im)})[0]
    ids = [0]
    for _ in range(max_len):
        logits = dec.run(None, {"input_ids": np.array([ids], dtype=np.int64), "encoder_hidden_states": hidden})[0][0, -1]
        nxt = int(np.argmax(logits))
        if nxt == 2:
            break
        ids.append(nxt)
    return tok.decode(ids[1:], skip_special_tokens=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=str(BASE / "gold_review_10_filled.csv"))
    ap.add_argument("--root", default=str(BASE))
    ap.add_argument("--out", default=str(BASE / "final_reocr_20261117.jsonl"))
    ap.add_argument("--ocr-bin", default="/tmp/ocr_one")
    ap.add_argument("--model-dir", default=os.path.expanduser("~/.cache/ocr-compare/texo_onnx"))
    args = ap.parse_args()

    if not os.path.exists(args.ocr_bin):
        sys.exit(f"缺少 {args.ocr_bin}，先 swiftc -O scripts/ocr.swift -o {args.ocr_bin}")
    root = Path(args.root)
    idx = load_merged(root)
    enc, dec, tok = load_texo(args.model_dir)
    rows = list(csv.DictReader(open(args.gold, encoding="utf-8-sig")))
    out = []
    for row in rows:
        gold_nums = [n for n in NUM.findall(row["final_answer_TO_FILL"].replace(",", ".")) if "." in n or len(n) >= 3]
        if not gold_nums:
            continue
        task_id = f"{row['sample_id']}-{row['part'].upper()}"
        base_text = "\n".join(
            (idx.get((row["year"], f"{Path(row['pdf']).stem}-p{int(p):02d}.png")) or {})
            .get("sections", {}).get(row["part"].upper(), {}).get("text", "")
            for p in row["pages"].split(",") if p.strip()
        )
        for rank, (score, text, box, page, rec) in enumerate(candidates(idx, row)):
            stem = Path(row["pdf"]).stem
            img_path = root / row["year"] / "ocr" / "pages" / f"{stem}-p{int(page):02d}.png"
            im = Image.open(img_path).convert("RGB")
            x, y, w, h = box
            pad = 10
            crop_box = (max(0, int(x - pad)), max(0, int(y - pad)),
                        min(im.width, int(x + w + pad)), min(im.height, int(y + h + pad)))
            crop = im.crop(crop_box)
            big = crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)
            tmp = Path(tempfile.gettempdir()) / f"reocr_{task_id}_{rank}.png"
            big.save(tmp)
            proc = subprocess.run([args.ocr_bin, str(tmp)], capture_output=True, text=True)
            vision = " ".join(x.strip() for x in proc.stdout.splitlines() if x.strip())
            try:
                texo = texo_infer(enc, dec, tok, big)
            except Exception as exc:  # noqa: BLE001
                texo = f"ERROR {exc}"
            out.append({
                "task_id": task_id,
                "rank": rank,
                "score": round(score, 2),
                "crop": str(tmp),
                "original": text,
                "gold_numbers": gold_nums,
                "part_text": base_text,
                "vision": vision,
                "texo": texo,
                "gold_in_original": all(n in base_text for n in gold_nums),
                "gold_in_vision": all(n in vision.replace(",", ".") for n in gold_nums),
                "gold_in_texo": all(re.sub(r"\s+", "", n) in re.sub(r"\s+", "", texo) for n in gold_nums),
            })
            print(task_id, rank, "orig=", text[:50], "| V=", vision[:60], "| T=", texo[:60], flush=True)
    Path(args.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out) + "\n", encoding="utf-8")
    print(f"{len(out)} crops -> {args.out}")


if __name__ == "__main__":
    main()