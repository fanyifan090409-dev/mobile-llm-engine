#!/usr/bin/env python3
"""Texo 公式 OCR 批处理（Mac，CPU）。

页面级输入：先用水平墨迹投影切行，再逐行跑 Texo encoder/decoder 贪心解码，
输出每行的 LaTeX 与平均 token 置信度。供后续与 Apple Vision 的文本行合并。

依赖（本机已有现成 venv）：
    ~/.cache/ocr-compare/venv/bin/python scripts/texo_ocr_batch.py ...
    该 venv 含 onnxruntime / Pillow / numpy / tokenizers。

用法：
    texo_ocr_batch.py --pages <页面目录或 glob> --out <输出目录> [--save-crops]
"""
import argparse
import glob
import json
import os
import re
import sys
import time

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps
from tokenizers import Tokenizer

MEAN, STD, SIZE = 0.7931, 0.1738, 384
EOS_ID = 2
# 铅笔字偏浅，阈值取 165；空白页判据用最小墨迹量
INK_THRESHOLD = 165
MIN_BAND_HEIGHT = 8
MAX_USER_LINES = 60


def load_sessions(model_dir):
    enc = ort.InferenceSession(
        os.path.join(model_dir, "encoder_model.onnx"),
        providers=["CPUExecutionProvider"],
    )
    dec = ort.InferenceSession(
        os.path.join(model_dir, "decoder_model.onnx"),
        providers=["CPUExecutionProvider"],
    )
    tok = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json"))
    return enc, dec, tok


def crop_margin(im):
    g = np.array(im.convert("L"), dtype=np.float32)
    if g.max() == g.min():
        return im
    g = (g - g.min()) / (g.max() - g.min()) * 255
    ys, xs = np.where(g < 200)
    if len(xs) == 0:
        return im
    return im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))


def preprocess(im):
    im = crop_margin(im.convert("RGB"))
    scale = SIZE / min(im.width, im.height)
    im = im.resize(
        (max(1, round(im.width * scale)), max(1, round(im.height * scale))),
        Image.BICUBIC,
    )
    im.thumbnail((SIZE, SIZE), Image.BICUBIC)
    pad_w, pad_h = SIZE - im.width, SIZE - im.height
    im = ImageOps.expand(
        im, (pad_w // 2, pad_h // 2, pad_w - pad_w // 2, pad_h - pad_h // 2), fill=0
    )
    g = np.array(im.convert("L"), dtype=np.float32) / 255.0
    x = (g - MEAN) / STD
    x = np.repeat(x[None, :, :], 3, axis=0)
    return x[None, :, :, :].astype(np.float32)


def softmax(x):
    x = x - x.max()
    e = np.exp(x)
    return e / e.sum()


def infer_line(enc, dec, tok, im, max_len=256):
    px = preprocess(im)
    t0 = time.time()
    hidden = enc.run(None, {"pixel_values": px})[0]
    ids = [0]
    probs = []
    for _ in range(max_len):
        logits = dec.run(
            None,
            {
                "input_ids": np.array([ids], dtype=np.int64),
                "encoder_hidden_states": hidden,
            },
        )[0][0, -1]
        nxt = int(np.argmax(logits))
        if nxt == EOS_ID:
            break
        probs.append(float(softmax(logits)[nxt]))
        ids.append(nxt)
    text = tok.decode(ids[1:], skip_special_tokens=True)
    conf = float(np.mean(probs)) if probs else 0.0
    return text, conf, (time.time() - t0) * 1000


def content_crop(im):
    """裁掉页面四周的装订孔/页眉页脚，只保留作答框区域。"""
    w, h = im.size
    return im.crop((int(w * 0.13), int(h * 0.05), int(w * 0.895), int(h * 0.92)))


def split_line_bands(im):
    """水平投影切行：返回 [(y0, y1), ...]（坐标相对传入的作答区域）。"""
    g = np.array(im.convert("L"), dtype=np.uint8)
    ink = g < INK_THRESHOLD
    # 作答框的横线/竖线会贯穿整行整列，先从墨迹图里剔除，避免把全页粘成一行
    # 扫描页有轻微倾斜：竖框线会在几千行里各留 2-3 个墨点，
    # 按列剔除长竖线，再提高行判定阈值，避免整页粘成一行。
    row_frac = ink.mean(axis=1)
    col_frac = ink.mean(axis=0)
    ink[row_frac > 0.5, :] = False
    ink[:, col_frac > 0.25] = False
    row_ink = ink.sum(axis=1)
    thresh = max(3, int(im.width * 0.004))
    rows = row_ink > thresh
    bands = []
    start = None
    for y, active in enumerate(rows):
        if active and start is None:
            start = y
        elif not active and start is not None:
            bands.append([start, y])
            start = None
    if start is not None:
        bands.append([start, len(rows)])
    # 上标/下标造成的窄缝合并；过矮的噪点丢弃
    merged = []
    for b in bands:
        if merged and b[0] - merged[-1][1] < 4:
            merged[-1][1] = b[1]
        else:
            merged.append(b)
    bands = [(b[0], b[1]) for b in merged if b[1] - b[0] >= MIN_BAND_HEIGHT]
    return bands, ink


def band_box(ink, im_size, y0, y1):
    """按该行实际墨迹收紧左右边界，留 8px 余量。（坐标相对作答区域）"""
    width, height = im_size
    strip = ink[y0:y1]
    cols = strip.sum(axis=0)
    xs = np.where(cols > 0)[0]
    if len(xs) == 0:
        return None
    pad_x = 8
    pad_y = 6
    x0 = max(0, int(xs.min()) - pad_x)
    x1 = min(width, int(xs.max()) + 1 + pad_x)
    return (x0, max(0, y0 - pad_y), x1, min(height, y1 + pad_y))


def is_template_line(box):
    """页眉/页脚/装订点这类细长印刷行不是作答内容，跳过省推理时间。"""
    w = box[2] - box[0]
    h = box[3] - box[1]
    return h < 60 and w / max(1, h) > 10


def is_template_text(latex):
    """行框漏网的印刷页码/Q1 标尺，用文本形态兜底过滤。"""
    plain = re.sub(r"\\[a-zA-Z]+", " ", latex)
    plain = re.sub(r"[{}~]", " ", plain)
    plain = re.sub(r"\s+", " ", plain).strip()
    return bool(
        re.fullmatch(r"(?i)page \d+", plain)
        or re.fullmatch(r"(?i)(q1\s*)+", plain)
    )


def process_page(enc, dec, tok, path, crop_dir=None, max_len=192):
    im = Image.open(path).convert("RGB")
    w0, h0 = im.size
    area = content_crop(im)
    off_x, off_y = int(w0 * 0.13), int(h0 * 0.05)
    bands, ink = split_line_bands(area)
    lines = []
    page_t0 = time.time()
    stem = os.path.splitext(os.path.basename(path))[0]
    for idx, (y0, y1) in enumerate(bands[:MAX_USER_LINES]):
        local = band_box(ink, area.size, y0, y1)
        if local is None:
            continue
        box = (local[0] + off_x, local[1] + off_y, local[2] + off_x, local[3] + off_y)
        # 行索引保持连续，后续按 box.y 排序即可还原阅读顺序
        if is_template_line(box):
            continue
        crop = im.crop(box)
        try:
            latex, conf, ms = infer_line(enc, dec, tok, crop, max_len=max_len)
        except Exception as exc:  # noqa: BLE001 单行失败不拖垮整页
            latex, conf, ms = "", 0.0, 0.0
            print(f"  ! {stem} line {idx}: {exc}", file=sys.stderr)
        if is_template_text(latex):
            continue
        if crop_dir:
            crop.save(os.path.join(crop_dir, f"{stem}-l{idx:02d}.png"))
        lines.append(
            {
                "i": idx,
                "box": list(box),
                "h": box[3] - box[1],
                "latex": latex,
                "conf": round(conf, 4),
                "ms": round(ms, 1),
            }
        )
    return {
        "page": os.path.basename(path),
        "image": os.path.abspath(path),
        "lines": lines,
        "ms": round((time.time() - page_t0) * 1000, 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True, help="页面图片目录或 glob")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument(
        "--model-dir",
        default=os.path.expanduser("~/.cache/ocr-compare/texo_onnx"),
    )
    ap.add_argument("--save-crops", action="store_true", help="保存每行裁剪图")
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 页，0 为全部")
    ap.add_argument("--max-len", type=int, default=192, help="单行解码上限 token 数")
    args = ap.parse_args()

    if os.path.isdir(args.pages):
        paths = sorted(glob.glob(os.path.join(args.pages, "*.png")))
    else:
        paths = sorted(glob.glob(args.pages))
    if args.limit:
        paths = paths[: args.limit]
    if not paths:
        sys.exit("没有找到页面图片")

    os.makedirs(args.out, exist_ok=True)
    crop_dir = None
    if args.save_crops:
        crop_dir = os.path.join(args.out, "crops")
        os.makedirs(crop_dir, exist_ok=True)

    enc, dec, tok = load_sessions(args.model_dir)
    out_path = os.path.join(args.out, "texo_pages.jsonl")
    total_lines = 0
    t0 = time.time()
    with open(out_path, "w", encoding="utf-8") as fh:
        for path in paths:
            rec = process_page(enc, dec, tok, path, crop_dir, args.max_len)
            total_lines += len(rec["lines"])
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(
                f"{rec['page']}: {len(rec['lines'])} lines, {rec['ms']:.0f}ms",
                flush=True,
            )
    dt = time.time() - t0
    print(
        f"完成 {len(paths)} 页 / {total_lines} 行, {dt:.1f}s -> {out_path}",
        flush=True,
    )


if __name__ == "__main__":
    main()