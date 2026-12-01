#!/usr/bin/env python3
"""合并管线后置阶段：逐 page-part 选答案行，定点放大重跑 Vision+Texo，双引擎一致才采信。

输出（写回 ocr 目录）：
- final_answers.jsonl        每个 page-part 一条：final_answer/confidence/sources
- parts_merged_final.jsonl   parts_merged + final 字段
- merged_ocr_final.jsonl     merged_ocr + sections[*].final_* 字段
"""
import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps
from tokenizers import Tokenizer

NUM = re.compile(r"-?\d*\.\d+|\d{3,}")
YEAR = {"2022", "2023", "2024", "2025", "2026"}
BOILER = re.compile(r"^(q\d|sample|page|answer question|part\s|use a pencil)", re.I)
UNIT = re.compile(r"gallon|acre|°c|cm|second|week|area|maximum|minimum|converge|diverge", re.I)
ANSWER_HINT = re.compile(r"[=≈]|gallon|acre|°c|cm|second|week|max|min|converge|diverge", re.I)
BAD_FORMULA = re.compile(r"'|d/|e\^|€|\\frac|\\int", re.I)
COMMENTARY = re.compile(r"scoring commentary|the response earned|earned p\d|sample:\s*\w|score:\s*\d|points in part", re.I)


def commentary_pages(ocr_dir):
    out = set()
    p = Path(ocr_dir) / "ocr_pages.jsonl"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if COMMENTARY.search(r.get("text", "")):
                    out.add(r["image"])
    return out


def norm_num(s):
    s = str(s or "").replace("−", "-").replace("–", "-")
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    s = re.sub(r"(?<!\d)\.(?=\d)", "0.", s)
    s = re.sub(r"-\s+(?=\d)", "-", s)
    return s


def numbers(text):
    s = str(text or "")
    s = re.sub(r"(?<=\d)\s+(?=\d)", "", s)
    s = re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", s)
    out = []
    for m in NUM.findall(norm_num(s)):
        if m in YEAR or m in out:
            continue
        out.append(m)
    return out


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


def select_candidates(sec):
    items = []
    for item in sec.get("items", []):
        if item.get("type") != "vision" or "box" not in item:
            continue
        text = item["text"].strip()
        if not text or BOILER.match(text):
            continue
        # 公式/求导行不是最终答案；带单位的除外
        if BAD_FORMULA.search(text) and not UNIT.search(text):
            continue
        # 先看是不是答案行，再看位置；避免底部的说明行顶掉答案
        has_eq = bool(re.search(r"[=≈]", text))
        has_dec = bool(re.search(r"\d\.\d", text))
        score = (has_eq, has_dec, item["y"])
        items.append((score, text, item["box"], item["y"]))
    items.sort(key=lambda x: x[0], reverse=True)
    out, seen = [], set()
    for item in items:
        if item[1] in seen:
            continue
        seen.add(item[1])
        out.append(item)
        if len(out) >= 2:
            break
    return out


def process_page_part(enc, dec, tok, page_img, sec, ocr_bin):
    cands = select_candidates(sec)
    if not cands:
        return None
    best = None
    for score, text, box, y in cands:
        im = Image.open(page_img).convert("RGB")
        x, y0, w, h = box
        pad = 10
        crop = im.crop((max(0, int(x - pad)), max(0, int(y0 - pad)),
                        min(im.width, int(x + w + pad)), min(im.height, int(y0 + h + pad))))
        big = crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS)
        tmp = Path(tempfile.gettempdir()) / f"fac_{os.getpid()}_{abs(hash((str(page_img), text)))}.png"
        big.save(tmp)
        proc = subprocess.run([ocr_bin, str(tmp)], capture_output=True, text=True)
        vision = " ".join(x.strip() for x in proc.stdout.splitlines() if x.strip())
        try:
            texo = texo_infer(enc, dec, tok, big)
        except Exception:  # noqa: BLE001
            texo = ""
        v_nums, t_nums = numbers(vision), numbers(texo)
        consensus = [n for n in v_nums if n in t_nums]
        answer_like = bool(ANSWER_HINT.search(vision)) or bool(ANSWER_HINT.search(text))
        entry = {
            "line": text,
            "vision": vision,
            "texo": texo,
            "consensus": consensus,
            "answer_like": answer_like,
            "score": score,
        }
        # 优先“有等号/≈ + 双引擎一致”的行；其次任何一致行
        strong = bool(re.search(r"[=≈]", text)) and bool(re.search(r"\d\.\d", text))
        key = (bool(consensus) and strong, bool(consensus), len(consensus), score)
        if best is None or key > best["key"]:
            entry["key"] = key
            best = entry
    if best is None:
        return None
    # 只覆盖“强答案行 + 双引擎一致 + 至少两位小数”的数字；其余交给旧 OCR
    strong_nums = [
        n for n in best["consensus"]
        if ("." in n and len(n.split(".")[-1]) >= 2)
    ]
    # 只保留最后一个 =/≈ 之后的数字，避免把表格/中间值带进 final
    ref = best["vision"] if re.search(r"[=≈]", best["vision"]) else best["line"]
    if re.search(r"[=≈]", ref):
        tail = re.split(r"[=≈]", ref)[-1]
        after = set(numbers(tail))
        filtered = [n for n in strong_nums if n in after]
        if filtered:
            strong_nums = filtered
    # 取最后一个 =/≈ 后的数字；没有等号就全行
    def after_eq(text):
        parts = re.split(r"[=≈]", text)
        return numbers(parts[-1]) if len(parts) > 1 else numbers(text)

    if best["answer_like"] and strong_nums:
        conf = "high"
        final = ", ".join(strong_nums)
        sources = "vision+texo"
    elif best["consensus"]:
        conf = "medium"
        nums = after_eq(best["vision"]) if best["vision"] else best["consensus"]
        keep = [n for n in best["consensus"] if n in nums] or best["consensus"]
        final = ", ".join(keep[:3])
        sources = "vision+texo"
    elif best["vision"] and best["answer_like"]:
        conf = "low"
        nums = after_eq(best["vision"])
        final = nums[-1] if nums else None
        sources = "vision"
    else:
        conf = "low"
        final = None
        sources = "vision" if best["vision"] else "none"
    return {
        "final_answer": final,
        "final_numbers": [x.strip() for x in (final or "").split(",") if x.strip()],
        "final_confidence": conf,
        "final_sources": sources,
        "final_line": best["line"],
        "reocr_vision": best["vision"],
        "reocr_texo": best["texo"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ocr-dir", required=True, help="包含 merged_ocr.jsonl 与 pages/ 的目录")
    ap.add_argument("--ocr-bin", default="/tmp/ocr_one")
    ap.add_argument("--model-dir", default=os.path.expanduser("~/.cache/ocr-compare/texo_onnx"))
    ap.add_argument("--limit-pages", type=int, default=0)
    args = ap.parse_args()

    ocr_dir = Path(args.ocr_dir)
    merged_path = ocr_dir / "merged_ocr.jsonl"
    if not merged_path.exists():
        raise SystemExit(f"缺少 {merged_path}")
    enc, dec, tok = load_texo(args.model_dir)
    records = [json.loads(l) for l in merged_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    skip_pages = commentary_pages(ocr_dir)
    records = [r for r in records if r["page"] not in skip_pages]
    if args.limit_pages:
        records = records[: args.limit_pages]

    final_rows, part_rows, summary = [], [], {"pages": 0, "parts": 0, "high": 0, "medium": 0, "low": 0, "none": 0}
    for rec in records:
        page_img = ocr_dir / "pages" / rec["page"]
        if not page_img.exists():
            continue
        summary["pages"] += 1
        for part, sec in rec.get("sections", {}).items():
            summary["parts"] += 1
            result = process_page_part(enc, dec, tok, page_img, sec, args.ocr_bin)
            if result is None:
                summary["none"] += 1
                continue
            summary[result["final_confidence"]] += 1
            sec.update(result)
            final_rows.append({"page": rec["page"], "pdf": rec.get("pdf"), "part": part, **result})
            part_rows.append(
                {
                    "page": rec["page"],
                    "pdf": rec.get("pdf"),
                    "pdf_page": rec.get("pdf_page"),
                    "part": part,
                    "text": sec.get("text", ""),
                    "numbers": sec.get("numbers", []),
                    **result,
                }
            )
            print(f"{rec['page']} {part} {result['final_confidence']} {result['final_answer']}", flush=True)

    (ocr_dir / "final_answers.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in final_rows) + "\n", encoding="utf-8"
    )
    (ocr_dir / "parts_merged_final.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in part_rows) + "\n", encoding="utf-8"
    )
    (ocr_dir / "merged_ocr_final.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()