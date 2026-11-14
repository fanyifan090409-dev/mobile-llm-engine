#!/usr/bin/env python3
"""7:40 全片用亮色数据卡：十张，统一纸感排版，禁止数字与说明重叠。"""
from PIL import Image, ImageDraw, ImageFont
import numpy as np, os

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'assets', 'data-light')
os.makedirs(OUT, exist_ok=True)
W, H = 1200, 1600
PAPER = (242, 238, 230); INK = (18, 18, 18); GREY = (105, 102, 96)
HAIR = (210, 203, 190); ACC = (196, 58, 28); GREEN = (36, 150, 100)

CN = "/System/Library/Fonts/STHeiti Medium.ttc"
CNL = "/System/Library/Fonts/Hiragino Sans GB.ttc"
EN = os.path.join(ROOT, '../../../../scripts/fonts/SpaceGrotesk-Bold.ttf')
ENM = os.path.join(ROOT, '../../../../scripts/fonts/SpaceGrotesk-Medium.ttf')

def cn(s): return ImageFont.truetype(CN, s)
def cnl(s): return ImageFont.truetype(CNL, s)
def en(s): return ImageFont.truetype(EN, s)
def enm(s): return ImageFont.truetype(ENM, s)

def base():
    im = Image.new('RGB', (W, H), PAPER)
    rng = np.random.default_rng(3)
    noise = rng.normal(0, 2.4, (H, W, 1)).repeat(3, axis=2)
    arr = np.clip(np.array(im).astype(np.int16) + noise.astype(np.int16), 0, 255).astype(np.uint8)
    return Image.fromarray(arr)

def head(d, kicker, title, accent=ACC):
    d.text((80, 70), kicker, font=enm(22), fill=accent)
    d.text((80, 112), title, font=cn(50), fill=INK)
    d.line([80, 205, 1120, 205], fill=HAIR, width=2)

def foot(d, t):
    d.text((80, 1518), t, font=cnl(18), fill=GREY)

def ring(d, cx, cy, r, frac, col, big, small):
    d.ellipse([cx-r, cy-r, cx+r, cy+r], outline=HAIR, width=18)
    if frac > 0:
        d.arc([cx-r, cy-r, cx+r, cy+r], -90, -90 + 360*frac, fill=col, width=18)
    d.text((cx, cy-10), big, font=en(84 if len(big)<=5 else 62), fill=col, anchor='mm')
    d.text((cx, cy+72), small, font=cnl(22), fill=GREY, anchor='mm')

def stats(d, items, y=980):
    """三列数字：数字基线 y，说明在 y+64，绝不与数字重叠。"""
    for i, (v, l, col) in enumerate(items):
        x = 80 + i*380
        d.text((x, y), v, font=en(70), fill=col, anchor='ls')
        d.text((x+4, y+48), l, font=cnl(20), fill=GREY)

def big(d, text, y=620, size=210, color=INK, font=None):
    d.text((80, y), text, font=font or en(size), fill=color, anchor='ls')

def save(im, name):
    im.save(os.path.join(OUT, name))
    print('card', name)

def a1():
    im = base(); d = ImageDraw.Draw(im); head(d, 'TRAIN / 01', '从 Qwen3 到能干活')
    big(d, '12.78M', 640)
    d.text((84, 700), 'SFT19 学术训练 tokens', font=cnl(25), fill=GREY)
    ring(d, 1000, 620, 160, 1.0, GREEN, '29,319', '条训练样本')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('1.7B', '首发参数规模', INK), ('Q4_K_M', '4-bit 量化', INK), ('2 epochs', '训练轮次', INK)])
    foot(d, '来源：train/lab-notebook/训练线总览.md · SFT19 数据规模')
    save(im, 'a1-train-light.png')

def a2():
    im = base(); d = ImageDraw.Draw(im); head(d, 'MODEL / 02', '装得下，才算本地')
    big(d, 'Qwen3', 640, 190)
    d.text((84, 700), '底座 · Apache 2.0 · GGUF', font=cnl(25), fill=GREY)
    ring(d, 1000, 620, 160, 1.0, GREEN, '3', '个参数尺寸')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('0.6B', '轻量档', INK), ('1.7B', '首发主力', ACC), ('4B', '能力上限', INK)])
    foot(d, '来源：AIY 27 模型池记录 · Qwen3 继续训练')
    save(im, 'a2-model-light.png')

def b1():
    im = base(); d = ImageDraw.Draw(im); head(d, 'EVAL / TOOLS', '工具调用')
    big(d, '40/40', 640, 230)
    d.text((84, 700), '1.7B Q5/Q4 · 30 训练 + 10 泛化', font=cnl(25), fill=GREY)
    ring(d, 1000, 620, 160, 1.0, GREEN, '100%', 'schema 双 40/40')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('40/40', '发射', INK), ('40/40', '参数', INK), ('40/40', '执行', GREEN)])
    foot(d, '来源：docs/评测/工具调用评测结果.md')
    save(im, 'b1-tools-light.png')

def b2():
    im = base(); d = ImageDraw.Draw(im); head(d, 'EVAL / DATE', '日期不再靠猜')
    big(d, '58/60', 640, 230)
    d.text((84, 700), '日期查表 · SFT20c', font=cnl(25), fill=GREY)
    ring(d, 1000, 620, 160, 58/60, GREEN, '93.3%', '查表命中')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('22/22', '下周X 泛化', GREEN), ('60', '评测题量', INK), ('0', '联网请求', INK)])
    foot(d, '来源：SFT20c 日期查表评测 · 2026-11')
    save(im, 'b2-date-light.png')

def b3():
    im = base(); d = ImageDraw.Draw(im); head(d, 'EVAL / MATH', '数学用算的')
    big(d, '58/69', 640, 230)
    d.text((84, 700), 'CAS 二期 · 工具调用', font=cnl(25), fill=GREY)
    ring(d, 1000, 620, 160, 58/69, GREEN, '84.1%', '综合正确率')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('58/69', 'CAS 二期', INK), ('31/33', 'FRQ 真题', ACC), ('0', '云端调用', INK)])
    foot(d, '来源：CAS 二期评测 · SFT27e 58/69')
    save(im, 'b3-math-light.png')

def c1():
    im = base(); d = ImageDraw.Draw(im); head(d, 'VISION / OCR', '公式拍下来')
    big(d, '186', 640, 230)
    d.text((84+300, 640), 'ms', font=en(56), fill=ACC, anchor='ls')
    d.text((84, 700), '公式 OCR 热启动 · Texo', font=cnl(25), fill=GREY)
    ring(d, 1000, 620, 160, 1.0, GREEN, '18/18', '与 Mac 逐字对拍')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('Texo', '识别模型', INK), ('ORT', '移动端运行时', INK), ('LaTeX', '结构化输出', GREEN)])
    foot(d, '来源：AIY 27 评测记录 · 公式 OCR 对拍')
    save(im, 'c1-ocr-light.png')

def c2():
    im = base(); d = ImageDraw.Draw(im); head(d, 'SAFETY / GATE', '先拦，再答')
    big(d, '14/14', 640, 230)
    d.text((84, 700), '提示注入拦截 · 模型未启动', font=cnl(25), fill=GREY)
    ring(d, 1000, 620, 160, 1.0, ACC, '12/12', 'Mac 判定表')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('14/14', '注入拦截', ACC), ('12/12', '边界判定', INK), ('0', '泄漏 token', INK)])
    foot(d, '来源：安全闸门判定表 · 2026-11')
    save(im, 'c2-safety-light.png')

def c3():
    im = base(); d = ImageDraw.Draw(im); head(d, 'EVAL / REGRESSION', '每次改动都回归')
    big(d, '16/16', 640, 230)
    d.text((84, 700), '全量回归 · iPhone 18 Pro Max', font=cnl(25), fill=GREY)
    ring(d, 1000, 620, 160, 1.0, GREEN, '18.3s', '全量用时')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('16/16', '场景通过', GREEN), ('18.3s', '端到端', INK), ('1', '台真机', INK)])
    foot(d, '来源：全量回归记录 · 2026-11')
    save(im, 'c3-regression-light.png')

def d1():
    im = base(); d = ImageDraw.Draw(im); head(d, 'ENGINE / PERF', '真机跑分')
    big(d, '78.3', 640, 240)
    d.text((84+d.textlength('78.3', font=en(240))+18, 640), 'tok/s', font=en(46), fill=ACC, anchor='ls')
    d.text((84, 700), 'iPhone 18 Pro Max · 1.7B Q4_K_M · 4K', font=cnl(24), fill=GREY)
    ring(d, 1000, 620, 160, 0.89, GREEN, '89', '设备分')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('1871', 'MB 峰值内存', INK), ('4K', '上下文', INK), ('Q4_K_M', '量化', GREEN)])
    foot(d, '来源：docs/评测/真机跑分-iPhone18ProMax-20261111.md')
    save(im, 'd1-perf-light.png')

def e1():
    im = base(); d = ImageDraw.Draw(im); head(d, 'ROADMAP / NEXT', '下一步')
    d.text((80, 640), '下一步', font=cn(170), fill=INK, anchor='ls')
    d.text((84, 700), '比赛之后，继续往前', font=cnl(25), fill=GREY)
    ring(d, 1000, 620, 160, 1.0, ACC, '3', '个方向')
    d.line([80, 860, 1120, 860], fill=HAIR, width=2)
    stats(d, [('200', '条 ASR/FRR', ACC), ('Q4/Q8', '双档量化', INK), ('Open', 'GitHub 开源', GREEN)])
    foot(d, '来源：项目路线图 · 2026-11')
    save(im, 'e1-roadmap-light.png')

for f in (a1, a2, b1, b2, b3, c1, c2, c3, d1, e1):
    f()
print('all light cards done')
