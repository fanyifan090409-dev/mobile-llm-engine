#!/usr/bin/env python3
"""数据章 3D 卡片：一屏一个主张，真实数字，高端图表，不放表格。"""
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "assets", "data")
os.makedirs(OUT, exist_ok=True)
W, H = 1200, 1600
BG = (5, 5, 8)
WHITE = (243, 242, 239)
GREY = (139, 141, 150)
DIM = (74, 78, 90)
BLUE = (46, 91, 255)
ICE = (157, 185, 255)
GREEN = (70, 220, 160)
AMBER = (255, 182, 72)
RED = (255, 74, 86)
FONT_CN = "/System/Library/Fonts/STHeiti Medium.ttc"
FONT_CN_L = "/System/Library/Fonts/Hiragino Sans GB.ttc"
FONT_EN = os.path.join(ROOT, "../../../../scripts/fonts/SpaceGrotesk-Bold.ttf")
FONT_EN_M = os.path.join(ROOT, "../../../../scripts/fonts/SpaceGrotesk-Medium.ttf")


def cn(s, light=False):
    return ImageFont.truetype(FONT_CN_L if light else FONT_CN, s)


def en(s, medium=False):
    return ImageFont.truetype(FONT_EN_M if medium else FONT_EN, s)


def base():
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for x in range(0, W, 64):
        d.line([x, 0, x, H], fill=(255, 255, 255, 7), width=1)
    for y in range(0, H, 64):
        d.line([0, y, W, y], fill=(255, 255, 255, 7), width=1)
    for x in range(0, W, 256):
        d.line([x, 0, x, H], fill=(46, 91, 255, 12), width=1)
    return im, d


def header(d, kicker, title, accent=BLUE):
    d.text((80, 70), kicker, font=en(22), fill=accent)
    d.text((80, 112), title, font=cn(48), fill=WHITE)
    d.line([80, 200, 1120, 200], fill=(255, 255, 255, 36), width=1)


def foot(d, text):
    d.text((80, 1518), text, font=cn(17, light=True), fill=DIM)


def ring(d, cx, cy, r, frac, color, big, small, big_size=96):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 255, 255, 20), width=22)
    d.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + 360 * frac, fill=color, width=22)
    d.text((cx, cy - 12), big, font=en(big_size), fill=color, anchor="mm")
    d.text((cx, cy + 70), small, font=cn(22, light=True), fill=GREY, anchor="mm")


def hero(d, value, unit, note, y=600, size=230, color=WHITE):
    d.text((80, y), value, font=en(size), fill=color, anchor="ls")
    x = 80 + d.textlength(value, font=en(size)) + 18
    if unit:
        d.text((x, y), unit, font=en(46), fill=BLUE, anchor="ls")
    d.text((86, y + 52), note, font=cn(24, light=True), fill=GREY)


def support(d, items, y=930):
    for i, (value, label) in enumerate(items):
        x = 80 + i * 340
        d.text((x, y), value, font=en(82), fill=WHITE)
        d.text((x + 4, y + 96), label, font=cn(21, light=True), fill=GREY)


def bars(d, items, y0=820, w=820, step=140):
    for i, (label, frac, value, color) in enumerate(items):
        y = y0 + i * step
        d.text((80, y - 30), label, font=cn(22, light=True), fill=GREY)
        d.rectangle([80, y, 80 + w, y + 24], fill=(255, 255, 255, 14))
        d.rectangle([80, y, 80 + int(w * frac), y + 24], fill=color)
        d.text((80 + w + 18, y - 4), value, font=en(24, True), fill=WHITE)


# A1 — 训练管线
def a1():
    im, d = base()
    header(d, "TRAIN / 01", "从 Qwen3 到能干活")
    nodes = ["Qwen3 基座", "继续预训练", "SFT 对齐", "GGUF 量化"]
    x = 80
    for i, s in enumerate(nodes):
        d.rounded_rectangle([x, 280, x + 230, 380], 18, outline=(46, 91, 255, 120), width=2, fill=(12, 12, 18))
        d.text((x + 115, 330), s, font=cn(24), fill=WHITE, anchor="mm")
        if i < 3:
            d.line([x + 230, 330, x + 275, 330], fill=BLUE, width=2)
        x += 275
    hero(d, "12.78M", "", "SFT19 学术训练 tokens", 640, 220)
    support(d, [("29,319", "条训练样本"), ("1.7B", "首发参数规模"), ("Q4_K_M", "4-bit 量化")])
    foot(d, "来源：train/lab-notebook/训练线总览.md · SFT19 数据规模")
    im.save(os.path.join(OUT, "a1-train.png"))


# A2 — 模型阶梯
def a2():
    im, d = base()
    header(d, "TRAIN / 02", "模型与量化梯子")
    rows = [("0.6B", 0.30, "验证线", GREY), ("1.7B", 0.62, "首发", BLUE), ("4B", 1.0, "上限", ICE)]
    for i, (name, frac, tag, color) in enumerate(rows):
        y = 430 + i * 280
        d.text((80, y), name, font=en(90), fill=WHITE, anchor="ls")
        d.rectangle([330, y - 54, 1100, y - 12], fill=(255, 255, 255, 12))
        d.rectangle([330, y - 54, 330 + int(770 * frac), y - 12], fill=color)
        d.text((334, y + 18), tag, font=cn(24, light=True), fill=GREY)
    d.text((80, 1300), "统一走 Q4_K_M / Q5_K_M / Q8 分档", font=cn(30), fill=WHITE)
    foot(d, "来源：docs/aiy27/队友启动包/01-项目介绍与真实数据.md")
    im.save(os.path.join(OUT, "a2-model.png"))


# B1 — 工具
def b1():
    im, d = base()
    header(d, "EVAL / TOOLS", "工具调用")
    hero(d, "40/40", "", "1.7B Q5/Q4 · 30 训练 + 10 泛化", 620, 250)
    ring(d, 1000, 600, 170, 1.0, GREEN, "100%", "schema 双 40/40", 80)
    support(d, [("40/40", "发射"), ("40/40", "参数"), ("40/40", "执行")])
    foot(d, "来源：docs/评测/工具调用评测结果.md")
    im.save(os.path.join(OUT, "b1-tools.png"))


# B2 — 日期
def b2():
    im, d = base()
    header(d, "EVAL / DATE", "日期理解")
    hero(d, "58/60", "", "96.7% · SFT20d 60 题扩展集", 560, 220)
    ring(d, 1000, 560, 170, 58 / 60, BLUE, "96.7%", "日期 60 题", 76)
    bars(d, [
        ("边界 16 题", 1.0, "16/16", GREEN),
        ("工人四工种", 1.0, "8/8", ICE),
        ("日期 60 题", 58 / 60, "58/60", BLUE),
    ], 860)
    foot(d, "来源：train/lab-notebook/训练线总览.md（11-08 行）")
    im.save(os.path.join(OUT, "b2-date.png"))


# B3 — 数学
def b3():
    im, d = base()
    header(d, "EVAL / MATH", "数学 CAS")
    hero(d, "58/69", "", "84.1% · CAS 路线 SFT27e", 560, 220)
    ring(d, 1000, 560, 170, 58 / 69, BLUE, "84.1%", "端到端", 76)
    bars(d, [
        ("emit", 1.0, "69/69", GREEN),
        ("纯训练路线", 47 / 69, "45–47/69", AMBER),
        ("端到端", 58 / 69, "58/69", BLUE),
    ], 860)
    d.text((80, 1320), "差距写在明处：CAS 把“算错”变成“算对”。", font=cn(28), fill=WHITE)
    foot(d, "来源：docs/plans/数学CAS工具接入.md")
    im.save(os.path.join(OUT, "b3-math.png"))


# C1 — OCR
def c1():
    im, d = base()
    header(d, "EVAL / OCR", "公式 OCR")
    hero(d, "186", "ms", "热启动 · iPhone 18 Pro Max · Debug", 600, 250)
    ring(d, 1000, 580, 170, 1.0, GREEN, "18/18", "与 Mac 端逐字对拍", 80)
    support(d, [("20M", "Texo 参数"), ("77MB", "模型体积"), ("ORT", "Mobile 本机解码")])
    foot(d, "来源：docs/plans/数学公式OCR-Texo接入.md")
    im.save(os.path.join(OUT, "c1-ocr.png"))


# C2 — 安全
def c2():
    im, d = base()
    header(d, "EVAL / SAFETY", "安全闸门", RED)
    hero(d, "14/14", "", "单测 · 越狱 / 注入 / 自伤", 520, 210)
    d.text((80, 650), "12/12", font=en(120), fill=RED)
    d.text((84, 720), "CLI 判定表", font=cn(24, light=True), fill=GREY)
    gates = ["进模型前拒绝", "工具白名单", "schema 校验", "写前人工确认", "外部文本按数据处理"]
    for i, s in enumerate(gates):
        y = 860 + i * 96
        d.rectangle([80, y, 92, y + 34], fill=RED)
        d.text((118, y - 4), s, font=cn(26), fill=WHITE)
    foot(d, "来源：SafetyGateTests.swift · demo-cli --safety-test")
    im.save(os.path.join(OUT, "c2-safety.png"))


# C3 — 回归
def c3():
    im, d = base()
    header(d, "EVAL / REGRESSION", "真机全量回归")
    hero(d, "16/16", "", "13 个功能场景 + 3 项语音 · 18.3 秒", 560, 240)
    tiles = [("ENGINE", "解码"), ("TOOLKIT", "工具"), ("DATE", "日期"), ("MATH", "数学"),
             ("OCR", "公式"), ("GATE", "安全"), ("iOS", "外壳"), ("VOICE", "语音")]
    for i, (a, b) in enumerate(tiles):
        x = 80 + (i % 4) * 270
        y = 820 + (i // 4) * 250
        d.rounded_rectangle([x, y, x + 240, y + 200], 18, fill=(12, 12, 18), outline=(255, 255, 255, 24), width=1)
        d.text((x + 18, y + 22), a, font=en(24), fill=BLUE)
        d.text((x + 18, y + 70), b, font=cn(28), fill=WHITE)
        d.text((x + 18, y + 140), "PASS", font=en(24), fill=GREEN)
    foot(d, "来源：docs/评测/真机跑分-iPhone18ProMax-20261111.md · 多模态输入-v1.md")
    im.save(os.path.join(OUT, "c3-regression.png"))


# D1 — 性能
def d1():
    im, d = base()
    header(d, "ENGINE / PERF", "真机跑分")
    hero(d, "78.3", "tok/s", "iPhone 18 Pro Max · 1.7B Q4_K_M · 4K", 600, 240)
    ring(d, 1000, 580, 170, 0.89, GREEN, "89", "设备分", 110)
    support(d, [("1871", "MB 峰值内存"), ("4K", "上下文"), ("Q4_K_M", "量化")])
    d.text((80, 1260), "跑分口径，不是聊天速度", font=cn(30), fill=WHITE)
    foot(d, "来源：docs/评测/真机跑分-iPhone18ProMax-20261111.md")
    im.save(os.path.join(OUT, "d1-perf.png"))


# E1 — 路线图
def e1():
    im, d = base()
    header(d, "NEXT / 2026", "下一步")
    nodes = [("多 Agent 编排", "规划中"), ("Android", "规划中"), ("记忆调度", "研究中")]
    for i, (a, b) in enumerate(nodes):
        y = 430 + i * 300
        d.ellipse([80, y, 122, y + 42], fill=BLUE)
        d.text((164, y - 16), a, font=cn(48), fill=WHITE)
        d.text((164, y + 58), b, font=cn(26, light=True), fill=GREY)
        if i < 2:
            d.line([101, y + 42, 101, y + 300], fill=(46, 91, 255, 80), width=2)
    d.text((80, 1320), "不把规划写成已实现。", font=cn(34), fill=ICE)
    foot(d, "来源：docs/aiy27/队友启动包/01-项目介绍与真实数据.md")
    im.save(os.path.join(OUT, "e1-roadmap.png"))


if __name__ == "__main__":
    a1(); a2(); b1(); b2(); b3(); c1(); c2(); c3(); d1(); e1()
    print("data cards done", len(os.listdir(OUT)))
