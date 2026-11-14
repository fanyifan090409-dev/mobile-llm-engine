import os, math, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/docs/aiy27/demo/video-webgl'
W,H=1920,1080
SRC=os.path.join(ROOT,'frames')            # WebGL 样片 600 帧 @30fps
OUT=os.path.join(ROOT,'open_v1poster')
os.makedirs(OUT,exist_ok=True)
N_IN=600; N_OUT=750                        # 20s → 25s
LATIN=os.path.join(ROOT,'assets/fonts/SpaceGrotesk-Bold.ttf')
SANS='/System/Library/Fonts/Hiragino Sans GB.ttc'
f_hud=ImageFont.truetype(LATIN,19)
f_hud2=ImageFont.truetype(SANS,15,0)
red=(200,69,47); ink=(236,243,239); dim=(150,160,158)

def clamp01(x): return max(0.0,min(1.0,x))
def ease(t): t=clamp01(t); return t*t*(3-2*t)
def tracked(draw,xy,text,font,fill,track=0):
    x,y=xy
    for ch in text:
        draw.text((x,y),ch,font=font,fill=fill)
        x+=draw.textlength(ch,font=font)+track

MASK=[(58,38,510,102),(1592,38,1875,82)]
rng=np.random.default_rng(7)
noise_tl=np.clip(rng.normal(3.0,5.0,(MASK[0][3]-MASK[0][1],MASK[0][2]-MASK[0][0],3)),0,255).astype(np.uint8)
noise_tr=np.clip(rng.normal(3.0,5.0,(MASK[1][3]-MASK[1][1],MASK[1][2]-MASK[1][0],3)),0,255).astype(np.uint8)

def hud(t):
    lay=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(lay)
    a=clamp01((t-0.45)/0.6)
    if a<=0: return lay
    al=int(255*a)
    tracked(d,(78,50),'AIY 27 / ENGINEKIT',f_hud,(*red,al),3)
    tw=d.textlength('PROLOGUE',font=f_hud)+4*len('PROLOGUE')
    tracked(d,(W-78-tw,50),'PROLOGUE',f_hud,(*ink,int(235*a)),4)
    d.line([78,88,206,88],fill=(*red,int(200*a)),width=2)
    tracked(d,(78,H-58),'LOCAL INFERENCE ENGINE · DATA STAYS ON DEVICE',f_hud2,(*dim,int(170*a)),3)
    return lay

cache={}
def src(i):
    i=max(0,min(N_IN-1,i))
    if i not in cache:
        if len(cache)>8: cache.clear()
        cache[i]=Image.open(os.path.join(SRC,f'帧_{i:06d}.jpg')).convert('RGB')
    return cache[i]

def frame(out_idx):
    t=out_idx/30.0
    f=out_idx*(N_IN-1)/(N_OUT-1)   # 首尾对齐
    k=int(f); fr=f-k
    a=np.asarray(src(k),dtype=np.float32)
    if fr>0.02:
        b=np.asarray(src(k+1),dtype=np.float32)
        a=a*(1-fr)+b*fr
    img=Image.fromarray(np.clip(a,0,255).astype(np.uint8))
    # 抹掉样片角标
    img.paste(Image.fromarray(noise_tl),(MASK[0][0],MASK[0][1]))
    img.paste(Image.fromarray(noise_tr),(MASK[1][0],MASK[1][1]))
    img=img.convert('RGBA')
    img.alpha_composite(hud(t))
    img=img.convert('RGB')
    if t>24.4:
        img=Image.blend(img,Image.new('RGB',(W,H),(0,0,0)),ease((t-24.4)/0.6))
    return img

if __name__=='__main__':
    args=sys.argv[1:]
    if args and args[0]=='stills':
        for sec in [float(x) for x in args[1:]]:
            p=f'/tmp/poster_{sec:.1f}.png'; frame(int(sec*30)).save(p); print(p)
    else:
        a,b=0,N_OUT
        if args and args[0]=='range': a,b=int(args[1]),int(args[2])
        for i in range(a,b):
            frame(i).save(os.path.join(OUT,f'帧_{i:06d}.jpg'),quality=93)
            if i%150==0: print('frame',i,flush=True)
        print('done',a,b)
