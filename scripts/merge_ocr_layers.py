#!/usr/bin/env python3
"""把 Vision 文本层与 Texo 公式层按页面 y 坐标合并成逐 PART 的 OCR 记录。

Vision 认字/数字稳、但会丢公式结构；Texo 认分式/积分/上下标稳、但手写数字会错。
两层都保留原文，不做任何“纠正”，由下游 LLM 或规则层决定采信哪一层。

输入：
    ocr_pages.jsonl   （scripts/ocr_student_answers.swift 产出，含 lines/bbox）
    texo_pages.jsonl  （scripts/texo_ocr_batch.py 产出，含行框）
输出：
    merged_ocr.jsonl  每页 {page, sections:{A:{items,vision,formulas,numbers}}, ...}
"""
import argparse
import json
import os
import re

BOILERPLATE = re.compile(
    r"^(use a pencil|page \d+|answer question|sample \d|(q1\s*)+$|0\d*$|\d+\s*$|\d+ of \d+$|[A-Z]?\d{4,}\s*[/•].*)",
    re.IGNORECASE,
)
PART_RE = re.compile(r"PART([A-D])", re.IGNORECASE)
NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def is_boilerplate(text):
    return bool(BOILERPLATE.match(text.strip()))


def latex_plain(tex):
    # 只用于识别 PART 标签与做形态过滤，不用于展示
    tex = re.sub(r"\\[a-zA-Z]+", " ", tex)
    tex = tex.replace("{", " ").replace("}", " ")
    return re.sub(r"\s+", " ", tex).strip()


def section_of(text):
    # Texo 会把印刷体拆成 "P A R T A"，先去掉空白再匹配
    compact = re.sub(r"\s+", "", text)
    m = PART_RE.search(compact)
    if m:
        return m.group(1).upper()
    # 2024 版式用 "Response for question 1(c)" 标 part
    m = re.search(r"question\d+\(([a-d])\)", compact, re.IGNORECASE)
    return m.group(1).upper() if m else None


def looks_mathematical(latex):
    """Texo 对纯文字段会输出 letter-spaced 噪声，这里只保留像公式的行。"""
    plain = latex_plain(latex)
    compact = re.sub(r"\s+", "", plain).lower()
    # letter-spaced 的印刷体标签（"R e s p o n s e ..."）也要认出来
    if "responseforquestion" in compact:
        return False
    if "\\begin{array}" in latex and not re.search(r"\d", plain):
        return False
    # 解码跑飞的长数组/表格没有信息量，直接丢
    if len(latex) > 240 or latex.count("\\!") > 10:
        return False
    if not re.search(
        r"\\(frac|int|sum|lim|sqrt|approx|boxed|cdot|times|to|infty|partial|prime|overline|begin)"
        r"|[\^_=]",
        latex,
    ):
        return False
    words = re.findall(r"[A-Za-z]{2,}", plain)
    letters = sum(len(w) for w in re.findall(r"[A-Za-z]+", plain))
    strong = re.search(r"\\(frac|int|sum|lim|sqrt)", latex)
    # 没有等号的“像公式”其实多半是整句手写文字被 Texo 硬解出来的
    if "=" not in latex:
        if re.search(r"(?:[A-Za-z]\s+){4,}[A-Za-z]", plain) and not re.search(r"\d\.\d", plain.replace(" ", "")):
            return False
        if "\\begin{array}" in latex:
            return False
        if letters > 20:
            return False
        if len(words) > 6:
            return False
        if not strong and not re.search(r"\d", plain) and letters > 30:
            return False
    return bool(strong) or len(words) <= 6


def vision_items(rec):
    """Vision 行 -> 统一 item（像素坐标，左上原点）。"""
    lines = rec.get("lines")
    if lines:
        items = []
        for line in lines:
            text = line.get("text", "").strip()
            if not text:
                continue
            items.append(
                {
                    "type": "vision",
                    "text": text,
                    "y": float(line.get("y", 0)) + float(line.get("h", 0)) / 2,
                    "conf": line.get("confidence"),
                    "box": [
                        float(line.get("x", 0)),
                        float(line.get("y", 0)),
                        float(line.get("w", 0)),
                        float(line.get("h", 0)),
                    ],
                }
            )
        return items
    # 兼容没有 bbox 的旧输出：按文本行顺序排，y 用序号代替
    items = []
    for i, text in enumerate(rec.get("text", "").splitlines()):
        text = text.strip()
        if text:
            items.append({"type": "vision", "text": text, "y": float(i), "conf": None})
    return items


def texo_items(rec):
    items = []
    for line in rec.get("lines", []):
        box = line["box"]
        items.append(
            {
                "type": "formula",
                "latex": line["latex"],
                "y": (box[1] + box[3]) / 2,
                "conf": line.get("conf"),
                "box": box,
            }
        )
    return items


def assign_part(y, anchors):
    """归到 y 上方最近的 PART 标签；标签之前的内容归第一个 PART。"""
    if not anchors:
        return None
    parts = [p for ay, p in anchors if ay - 6 <= y]
    return parts[-1] if parts else anchors[0][1]


def render_section(sec):
    lines = []
    for item in sec["items"]:
        if item["type"] == "vision":
            lines.append(item["text"])
        else:
            lines.append(f"[formula] {item['latex']}")
    return "\n".join(lines)


def merge_page(vision_rec, texo_rec):
    v_items = vision_items(vision_rec)
    t_items = texo_items(texo_rec)
    anchors = []
    content = []
    for item in v_items:
        if is_boilerplate(item["text"]):
            continue
        part = section_of(item["text"])
        if part:
            anchors.append((item["y"], part))
        else:
            content.append(item)
    for item in t_items:
        part = section_of(latex_plain(item["latex"]))
        if part:
            anchors.append((item["y"], part))
        elif looks_mathematical(item["latex"]):
            content.append(item)
    anchors.sort(key=lambda x: x[0])

    sections = {}
    unassigned = []
    for item in content:
        part = assign_part(item["y"], anchors)
        if part is None:
            unassigned.append(item)
            continue
        sec = sections.setdefault(
            part, {"items": [], "vision": [], "formulas": []}
        )
        sec["items"].append(item)
        if item["type"] == "vision":
            sec["vision"].append(item["text"])
        else:
            sec["formulas"].append(
                {"latex": item["latex"], "conf": item["conf"], "box": item["box"]}
            )

    for sec in sections.values():
        sec["items"].sort(key=lambda x: x["y"])
        nums = []
        for item in sec["items"]:
            if item["type"] == "vision":
                nums.extend(NUM_RE.findall(item["text"]))
            else:
                compact = re.sub(r"(?<=\d)\s+(?=\d)", "", item["latex"])
                compact = re.sub(r"(?<=\d)\s*\.\s*(?=\d)", ".", compact)
                nums.extend(NUM_RE.findall(compact))
        seen = set()
        sec["numbers"] = [n for n in nums if not (n in seen or seen.add(n))]
        sec["text"] = render_section(sec)

    return {
        "page": vision_rec.get("image") or texo_rec.get("page"),
        "pdf": vision_rec.get("pdf"),
        "pdf_page": vision_rec.get("page"),
        "vision_confidence": vision_rec.get("avg_confidence"),
        "sections": sections,
        "unassigned": unassigned,
    }


def render_text(rec):
    lines = []
    for part in sorted(rec["sections"]):
        lines.append(f"PART {part}")
        lines.append(rec["sections"][part]["text"])
    if rec["unassigned"]:
        lines.append("[unassigned]")
        for item in rec["unassigned"]:
            if item["type"] == "vision":
                lines.append(item["text"])
            else:
                lines.append(f"[formula] {item['latex']}")
    return "\n".join(lines)


def load_jsonl(path, key):
    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            out[rec[key]] = rec
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vision", required=True, help="ocr_pages.jsonl")
    ap.add_argument("--texo", required=True, help="texo_pages.jsonl")
    ap.add_argument("--out", required=True, help="输出 merged_ocr.jsonl")
    ap.add_argument("--with-text", action="store_true", help="额外写出 merged_text/")
    ap.add_argument("--parts-out", help="额外写出逐 page-part 的 parts_merged.jsonl")
    args = ap.parse_args()

    vision = load_jsonl(args.vision, "image")
    texo = load_jsonl(args.texo, "page")
    if args.with_text:
        text_dir = os.path.join(os.path.dirname(args.out), "merged_text")
        os.makedirs(text_dir, exist_ok=True)

    parts_fh = None
    if args.parts_out:
        parts_fh = open(args.parts_out, "w", encoding="utf-8")

    count = 0
    with open(args.out, "w", encoding="utf-8") as fh:
        for name in sorted(vision):
            if name not in texo:
                print(f"! 缺 Texo 结果，跳过 {name}")
                continue
            rec = merge_page(vision[name], texo[name])
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if parts_fh:
                for part in sorted(rec["sections"]):
                    sec = rec["sections"][part]
                    parts_fh.write(
                        json.dumps(
                            {
                                "page": rec["page"],
                                "pdf": rec["pdf"],
                                "pdf_page": rec["pdf_page"],
                                "part": part,
                                "text": sec["text"],
                                "numbers": sec["numbers"],
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
            if args.with_text:
                stem = os.path.splitext(name)[0]
                with open(os.path.join(text_dir, stem + ".txt"), "w", encoding="utf-8") as tf:
                    tf.write(render_text(rec) + "\n")
            count += 1
    if parts_fh:
        parts_fh.close()
    print(f"合并 {count} 页 -> {args.out}")


if __name__ == "__main__":
    main()