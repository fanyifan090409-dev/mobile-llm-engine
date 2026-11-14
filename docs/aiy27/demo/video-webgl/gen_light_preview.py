from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np, os
ROOT=os.path.dirname(os.path.abspath(__file__)); OUT=os.path.join(ROOT,'assets','data-light'); os.makedirs(OUT,exist_ok=True)
W,H=1200,1600
PAPER=(242,238,230); INK=(18,18,18); GREY=(105,102,96); HAIR=(210,203,190); ACC=(196,58,28); ICE=(46,91,255)
CN="/System/Library/Fonts/STHeiti Medium.ttc"; CNL="/System/Library/Fonts/Hiragino Sans GB.ttc"
EN=os.path.join(ROOT,'../../../../scripts/fonts/SpaceGrotesk-Bold.ttf'); ENM=os.path.join(ROOT,'../../../../scripts/fonts/SpaceGrotesk-Medium.ttf')
def cn(s): return ImageFont.truetype(CN,s)
def cnl(s): return ImageFont.truetype(CNL,s)
def en(s): return ImageFont.truetype(EN,s)
def enm(s): return ImageFont.truetype(ENM,s)
def base():
    im=Image.new('RGB',(W,H),PAPER); d=ImageDraw.Draw(im)
    # subtle paper grain
    rng=np.random.default_rng(3); noise=rng.normal(0,3,(H,W,1)).repeat(3,axis=2)
    arr=np.clip(np.array(im).astype(np.int16)+noise.astype(np.int16),0,255).astype(np.uint8)
    im=Image.fromarray(arr); d=ImageDraw.Draw(im)
    return im,d
def head(d,kicker,title,accent=ACC):
    d.text((80,70),kicker,font=enm(22),fill=accent)
    d.text((80,112),title,font=cn(50),fill=INK)
    d.line([80,205,1120,205],fill=HAIR,width=2)
def foot(d,t): d.text((80,1518),t,font=cnl(18),fill=GREY)
def ring(d,cx,cy,r,frac,col,big,small):
    d.ellipse([cx-r,cy-r,cx+r,cy+r],outline=(210,203,190),width=18)
    d.arc([cx-r,cy-r,cx+r,cy+r],-90,-90+360*frac,fill=col,width=18)
    d.text((cx,cy-14),big,font=en(96),fill=col,anchor='mm')
    d.text((cx,cy+72),small,font=cnl(22),fill=GREY,anchor='mm')
def support(d,items,y=980):
    for i,(v,l) in enumerate(items):
        x=80+i*340
        d.text((x,y),v,font=en(80),fill=INK)
        d.text((x+4,y+96),l,font=cnl(21),fill=GREY)
def card_tools():
    im,d=base(); head(d,'EVAL / TOOLS','工具调用')
    d.text((80,600),'40/40',font=en(250),fill=INK,anchor='ls')
    d.text((84,660),'1.7B Q5/Q4 · 30 训练 + 10 泛化',font=cnl(24),fill=GREY)
    ring(d,1000,610,170,1.0,(36,150,100),'100%','schema 双 40/40')
    d.line([80,860,1120,860],fill=HAIR,width=2)
    support(d,[('40/40','发射'),('40/40','参数'),('40/40','执行')])
    foot(d,'来源：docs/评测/工具调用评测结果.md')
    im.save(os.path.join(OUT,'b1-tools-light.png'))
def card_train():
    im,d=base(); head(d,'TRAIN / 01','从 Qwen3 到能干活')
    d.text((80,600),'12.78M',font=en(210),fill=INK,anchor='ls')
    d.text((84,660),'SFT19 学术训练 tokens',font=cnl(24),fill=GREY)
    d.text((80,960),'29,319',font=en(100),fill=ACC)
    d.text((84,1020),'条训练样本',font=cnl(21),fill=GREY)
    d.text((440,960),'1.7B',font=en(100),fill=INK)
    d.text((444,1020),'首发参数规模',font=cnl(21),fill=GREY)
    d.text((820,960),'Q4_K_M',font=en(66),fill=INK)
    d.text((824,1020),'4-bit 量化',font=cnl(21),fill=GREY)
    d.line([80,860,1120,860],fill=HAIR,width=2)
    foot(d,'来源：train/lab-notebook/训练线总览.md · SFT19 数据规模')
    im.save(os.path.join(OUT,'a1-train-light.png'))
def card_perf():
    im,d=base(); head(d,'ENGINE / PERF','真机跑分')
    d.text((80,600),'78.3',font=en(240),fill=INK,anchor='ls')
    d.text((80+d.textlength('78.3',font=en(240))+18,600),'tok/s',font=en(46),fill=ACC,anchor='ls')
    d.text((84,660),'iPhone 18 Pro Max · 1.7B Q4_K_M · 4K',font=cnl(24),fill=GREY)
    ring(d,1000,610,170,0.89,(36,150,100),'89','设备分')
    d.line([80,860,1120,860],fill=HAIR,width=2)
    support(d,[('1871','MB 峰值内存'),('4K','上下文'),('Q4_K_M','量化')])
    foot(d,'来源：docs/评测/真机跑分-iPhone18ProMax-20261111.md')
    im.save(os.path.join(OUT,'d1-perf-light.png'))
for f in (card_tools,card_train,card_perf): f()
print('light cards done')
