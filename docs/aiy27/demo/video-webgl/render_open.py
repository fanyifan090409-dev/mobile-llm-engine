import os, math, random, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

ROOT='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/docs/aiy27/demo/video-webgl'
W,H=1920,1080; FPS=30; DUR=25.0; N=int(DUR*FPS)
HERO=os.path.join(ROOT,'assets/hero_v1.png')
SANS='/System/Library/Fonts/Hiragino Sans GB.ttc'
SERIF='/System/Library/Fonts/Supplemental/Songti.ttc'
LATIN=os.path.join(ROOT,'assets/fonts/SpaceGrotesk-Bold.ttf')
OUTDIR=os.path.join(ROOT,'open_v2')
os.makedirs(OUTDIR,exist_ok=True)

bg=(5,7,10); ink=(236,243,239); dim=(150,160,158); green=(76,230,194); red=(200,69,47)

def F(path,size,index=0): return ImageFont.truetype(path,size,index=index)
f_hud=F(LATIN,19); f_hud2=F(SANS,15,0)
f_line=F(SERIF,54,0)
f_body=F(SANS,44,0); f_small=F(SANS,24,0); f_tile=F(SANS,20,0)
f_title=F(LATIN,170); f_sub=F(SERIF,60,0); f_sub2=F(SANS,26,0)

def ease(t): t=max(0.0,min(1.0,t)); return t*t*(3-2*t)
def clamp01(x): return max(0.0,min(1.0,x))
def lerp(a,b,t): return a+(b-a)*t

def tracked(draw,xy,text,font,fill,track=0):
    x,y=xy
    for ch in text:
        draw.text((x,y),ch,font=font,fill=fill)
        x+=draw.textlength(ch,font=font)+track

# ---------- source & camera ----------
hero=Image.open(HERO).convert('RGB')
SW,SH=int(W*1.30),int(W*1.30*hero.size[1]/hero.size[0])
work=hero.resize((SW,SH),Image.LANCZOS)
SC=SW/hero.size[0]
SCREEN=(900*SC,540*SC)   # screen centre in work pixels
CEN=(SW/2,SH/2)

def camera(zoom,cx,cy,roll):
    hw=W/2/zoom; hh=H/2/zoom
    a=math.radians(roll)
    ca,sa=math.cos(a),math.sin(a)
    pts=[]
    for dx,dy in ((-hw,-hh),(hw,-hh),(hw,hh),(-hw,hh)):
        pts.append((cx+dx*ca-dy*sa, cy+dx*sa+dy*ca))
    tl,tr,br,bl=pts
    quad=(tl[0],tl[1],bl[0],bl[1],br[0],br[1],tr[0],tr[1])
    return work.transform((W,H),Image.QUAD,quad,Image.BICUBIC)

# vignette + grain
yy,xx=np.mgrid[0:H,0:W]
r=np.sqrt(((xx-W/2)/(W/2))**2+((yy-H/2)/(H/2))**2)
vig=np.clip(1.06-0.30*np.clip(r-0.35,0,2)**1.5,0.55,1.0)[:,:,None].astype(np.float32)

def dust_layer(n=70):
    random.seed(5)
    return [(random.uniform(0,W),random.uniform(0,H),random.uniform(0.7,2.4),
             random.uniform(0.05,0.35),random.uniform(6,26),random.uniform(0,6.28)) for _ in range(n)]

DUST=dust_layer()

def soft_dot(r,alpha):
    s=max(4,int(r*4))
    m=Image.new('L',(s,s),0); d=ImageDraw.Draw(m)
    d.ellipse([s/2-r,s/2-r,s/2+r,s/2+r],fill=int(255*alpha))
    m=m.filter(ImageFilter.GaussianBlur(max(0.5,r*0.9)))
    im=Image.new('RGBA',(s,s),(255,246,232,0)); im.putalpha(m)
    return im

DOT_CACHE={}
def dot(r,a):
    k=(round(r,1),round(a,2))
    if k not in DOT_CACHE: DOT_CACHE[k]=soft_dot(r,a)
    return DOT_CACHE[k]

# ---------- 3D 面板：单应性把平面贴图投到任意四边形 ----------
def persp_coeffs(sw,sh,quad):
    src=np.array([[0,0],[sw,0],[sw,sh],[0,sh]],float)
    dst=np.array(quad,float)
    A=[]
    for (x,y),(u,v) in zip(src,dst):
        A.append([x,y,1,0,0,0,-u*x,-u*y])
        A.append([0,0,0,x,y,1,-v*x,-v*y])
    h=np.linalg.solve(np.array(A),dst.reshape(-1))
    Hm=np.array([[h[0],h[1],h[2]],[h[3],h[4],h[5]],[h[6],h[7],1.0]])
    Hi=np.linalg.inv(Hm); Hi/=Hi[2,2]
    return Hi.flatten()[:8].tolist()

f_tile_big=F(SANS,30,0)
def tile_img(alive,a):
    TW,TH=240,300
    im=Image.new('RGBA',(TW,TH),(0,0,0,0)); d=ImageDraw.Draw(im)
    im.alpha_composite(rounded_panel((TW,TW),40,(12,16,20),int(160*a)),(0,0))
    d.rounded_rectangle([1,1,TW-1,TW-1],40,outline=(255,255,255,int(20*a)),width=2)
    col=(int(lerp(165,72,alive)),int(lerp(174,74,alive)),int(lerp(172,76,alive)),int(255*a))
    cloud_icon(d,[52,58,TW-52,TW-52],col,6)
    if alive>0.05:
        d.line([68,74,TW-68,TW-74],fill=(*red,int(225*alive*a)),width=7)
        d.line([TW-68,74,68,TW-74],fill=(*red,int(225*alive*a)),width=7)
        lab='无法连接'
        lb=d.textlength(lab,font=f_tile_big)
        d.text(((TW-lb)/2,238),lab,font=f_tile_big,fill=(*red,int(240*alive*a)))
    return im

def tile_geom(k,t):
    n=5; hs=52; gap=26
    total=n*(2*hs)+(n-1)*gap
    x0=W-108-total
    cx=x0+hs+k*(2*hs+gap)
    cy=204+(0,10,-6,12,2)[k]
    ent=clamp01((t-(8.8+k*0.12))/0.5)
    sc=lerp(0.55,1.0,ease(ent))
    yaw=math.radians((1-ease(ent))*26+10*math.sin(t*0.9+k*1.7))
    return cx,cy,hs*sc,65*sc,yaw,ent

def draw_tiles(img,t):
    lay=Image.new('RGBA',(W,H),(0,0,0,0))
    fade=clamp01((17.0-t)/1.0)
    for k in range(5):
        cx,cy,hw,hh,yaw,ent=tile_geom(k,t)
        if ent<=0: continue
        alive=clamp01((t-(11.0+k*0.55))/0.4)
        a=fade
        sl=900/(900-hw*math.tan(yaw)); sr=900/(900+hw*math.tan(yaw))
        kt,kb=0.90,1.00
        hl=hh*sl; hr=hh*sr
        quad=[(cx-hw*kt,cy-hl),(cx+hw*kt,cy-hr),(cx+hw*kb,cy+hl),(cx-hw*kb,cy+hr)]
        x0=int(min(p[0] for p in quad))-6; y0=int(min(p[1] for p in quad))-6
        x1=int(max(p[0] for p in quad))+6; y1=int(max(p[1] for p in quad))+6
        q=[(p[0]-x0,p[1]-y0) for p in quad]
        src=tile_img(alive,a)
        co=persp_coeffs(240,300,q)
        warped=src.transform((x1-x0,y1-y0),Image.PERSPECTIVE,co,Image.BICUBIC)
        # 投影阴影
        d=ImageDraw.Draw(lay)
        sh=Image.new('RGBA',(x1-x0,y1-y0),(0,0,0,0)); sd=ImageDraw.Draw(sh)
        sd.ellipse([10,(y1-y0)-26,(x1-x0)-10,(y1-y0)-4],fill=(0,0,0,int(110*a)))
        sh=sh.filter(ImageFilter.GaussianBlur(9))
        lay.alpha_composite(sh,(x0,y0))
        lay.alpha_composite(warped,(x0,y0))
    img.alpha_composite(lay)
random.seed(11)
FLOW=[]
for k in range(44):
    p0=(random.uniform(0.455,0.545)*W, random.uniform(0.46,0.80)*H)
    ki=random.randrange(5)
    tc=tile_geom(ki,15.0)
    tg=(tc[0]+random.uniform(-26,26), tc[1]+random.uniform(-22,22))
    FLOW.append((p0,tg,random.uniform(9.0,14.6),random.uniform(2.0,3.0),random.uniform(-1,1)))
random.seed(23)
CONV=[]
for k in range(52):
    CONV.append((random.uniform(0,6.283),random.uniform(400,840),
                 random.uniform(17.0,19.8),random.uniform(1.8,2.6)))

def particle_layer(t):
    lay=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(lay)
    if 8.8<t<17.2:      # 数据离开手机，飘向云端
        fade=clamp01((17.2-t)/0.8)
        for (p0,tg,st,dur,sw) in FLOW:
            if t<st or t>st+dur: continue
            u=clamp01((t-st)/dur); e=ease(u)
            x=lerp(p0[0],tg[0],e)+math.sin(u*6.28+sw)*14*(1-u)
            y=lerp(p0[1],tg[1],e)-math.sin(u*3.14)*60
            a=math.sin(math.pi*u)**0.85*fade
            alpha=int(235*a)
            if alpha<4: continue
            d.ellipse([x-7,y-7,x+7,y+7],fill=(255,206,186,int(alpha*0.16)))
            d.line([x-16,y-7,x,y],fill=(255,214,198,alpha),width=2)
            d.ellipse([x-2.6,y-2.6,x+2.6,y+2.6],fill=(255,240,228,alpha))
    if 16.9<t<21.6:     # 反向：数据收回屏幕
        cx,cy=W/2,H/2
        for (ang,rad,st,dur) in CONV:
            if t<st or t>st+dur: continue
            u=clamp01((t-st)/dur); e=ease(u)
            sx=cx+math.cos(ang)*rad; sy=cy+math.sin(ang)*rad*0.62
            x=lerp(sx,cx,e); y=lerp(sy,cy,e)
            a=math.sin(math.pi*u)**0.8
            alpha=int(225*a)
            if alpha<4: continue
            d.ellipse([x-8,y-8,x+8,y+8],fill=(110,230,200,int(alpha*0.14)))
            d.line([x,y,x+math.cos(ang)*34,y+math.sin(ang)*20],fill=(120,238,208,alpha),width=3)
            d.ellipse([x-2.4,y-2.4,x+2.4,y+2.4],fill=(200,255,238,alpha))
    return lay

# ---------- overlays ----------
def rounded_panel(size,rad,color,alpha):
    im=Image.new('RGBA',size,(0,0,0,0)); d=ImageDraw.Draw(im)
    d.rounded_rectangle([0,0,size[0]-1,size[1]-1],radius=rad,fill=(*color,alpha))
    return im

def cloud_icon(d,box,col,w=3):
    x0,y0,x1,y1=box; cx=(x0+x1)/2; cy=(y0+y1)/2
    r=(x1-x0)*0.16
    d.ellipse([cx-r*1.9,cy-r*0.1,cx-r*0.1,cy+r*1.7],outline=col,width=w)
    d.ellipse([cx-r*1.2,cy-r*1.2,cx+r*0.6,cy+r*0.6],outline=col,width=w)
    d.ellipse([cx+r*0.1,cy-r*0.7,cx+r*1.7,cy+r*0.9],outline=col,width=w)
    d.line([cx-r*1.9,cy+r*1.7,cx+r*1.7,cy+r*1.7],fill=col,width=w)

def hud(alpha):
    lay=Image.new('RGBA',(W,H),(0,0,0,0)); d=ImageDraw.Draw(lay)
    a=int(255*alpha)
    tracked(d,(78,50),'AIY 27 / ENGINEKIT',f_hud,(*red,a),3)
    ptw=d.textlength('PROLOGUE',font=f_hud)+4*len('PROLOGUE')
    tracked(d,(W-78-ptw,50),'PROLOGUE',f_hud,(*ink,int(235*alpha)),4)
    d.line([78,88,206,88],fill=(*red,int(200*alpha)),width=2)
    tracked(d,(78,H-58),'LOCAL INFERENCE ENGINE · DATA STAYS ON DEVICE',f_hud2,(*dim,int(170*alpha)),3)
    return lay

def text_block(txt,font,fill,alpha,rise=0.0,track=0):
    bbox=font.getbbox(txt); tw=int(bbox[2]-bbox[0])+len(txt)*track+40; th=int(bbox[3]-bbox[1])+40
    lay=Image.new('RGBA',(tw,th),(0,0,0,0)); d=ImageDraw.Draw(lay)
    tracked(d,(10,10),txt,font,(*fill,int(255*alpha)),track)
    return lay

def title_card(t):
    # t: 0..1 progress of title sequence
    lay=Image.new('RGB',(W,H),bg)
    a=ease(clamp01((t-0.05)/0.45))
    txt='ENGINEKIT'
    trk=10
    d=ImageDraw.Draw(lay)
    fw=int(sum(d.textlength(c,font=f_title) for c in txt)+trk*(len(txt)-1))
    x0=(W-fw)//2; y0=int(H*0.40)
    # 背后的冷光
    glow=Image.new('RGB',(W,H),(0,0,0)); gd=ImageDraw.Draw(glow)
    gd.ellipse([W/2-560,y0-140,W/2+560,y0+320],fill=(10,32,28))
    glow=glow.filter(ImageFilter.GaussianBlur(150))
    lay=ImageChops.add(lay,glow)
    d=ImageDraw.Draw(lay)
    g=ease(clamp01((t-0.02)/0.55))
    for i in range(26,0,-1):
        f=i/26.0
        col=(int(lerp(18,4,f)),int(lerp(66,16,f)),int(lerp(56,14,f)))
        tracked(d,(x0+i*2.5*g,y0+i*1.7*g),txt,f_title,tuple(int(c*a) for c in col),trk)
    # 边缘受光
    tracked(d,(x0+4*g,y0+4*g),txt,f_title,tuple(int(34*a) for _ in range(3)),trk)
    tracked(d,(x0,y0),txt,f_title,tuple(int(c*a) for c in ink),trk)
    # underline
    lw=int(fw*ease(clamp01((t-0.15)/0.6)))
    if lw>2:
        d.rectangle([x0,y0+205,x0+lw,y0+209],fill=(*green,int(230*a)))
    if t>0.25:
        aa=ease(clamp01((t-0.25)/0.35))
        sub='离线，也能把事情做完。'
        sw=d.textlength(sub,font=f_sub)
        d.text(((W-sw)//2,y0+250),sub,font=f_sub,fill=(*ink,int(240*aa)))
    if t>0.4:
        aa=ease(clamp01((t-0.4)/0.35))
        s2='本地推理引擎 · 数据不出设备'
        sw=d.textlength(s2,font=f_sub2)
        d.text(((W-sw)//2,y0+340),s2,font=f_sub2,fill=(*dim,int(210*aa)))
    # 四角取景框
    m=64; L=54; ca=int(95*a)
    for (cx0,cy0,sx,sy) in ((m,m,1,1),(W-m,m,-1,1),(m,H-m,1,-1),(W-m,H-m,-1,-1)):
        d.line([cx0,cy0,cx0+sx*L,cy0],fill=(*dim,ca),width=2)
        d.line([cx0,cy0,cx0,cy0+sy*L],fill=(*dim,ca),width=2)
    if t>0.5:
        aa=ease(clamp01((t-0.5)/0.4))
        s3='AIY 27 · ENGINEKIT · 2026'
        sw=d.textlength(s3,font=f_hud2)
        tracked(d,((W-sw)//2,H-92),s3,f_hud2,(*dim,int(140*aa)),3)
    return lay

def frame(i):
    t=i/FPS
    black=Image.new('RGB',(W,H),bg)

    # ---- camera path ----
    if t<15.5:
        z=lerp(1.0,1.05,ease(t/9.0)) if t<9.0 else lerp(1.05,1.10,ease((t-9.0)/6.5))
        cx,cy=lerp(CEN[0],SCREEN[0],ease(t/20.0)),lerp(CEN[1],SCREEN[1],ease(t/20.0))
    elif t<21.5:
        k=ease((t-15.5)/6.0)
        z=lerp(1.10,1.62,k)
        cx,cy=lerp(CEN[0],SCREEN[0],lerp(0.55,1.0,k)),lerp(CEN[1],SCREEN[1],lerp(0.55,1.0,k))
    else:
        z,cx,cy=1.0,CEN[0],CEN[1]
    roll=0.45*math.sin(t*0.55)
    img=camera(z,cx,cy,roll)
    if 16.0<t<21.5:     # 大幅推近后补一点锐度
        img=img.filter(ImageFilter.UnsharpMask(radius=1.6,percent=55,threshold=3))

    # ---- fade in from black ----
    fin=ease(clamp01((t-0.8)/2.0))
    if fin<1.0:
        img=Image.blend(black,img,fin)

    # ---- cloud tiles：右上角一排 3D 浮动面板 ----
    if 8.6<t<17.0:
        img=img.convert('RGBA')
        draw_tiles(img,t)
        img=img.convert('RGB')

    # ---- screen glow during push-in ----
    if 15.0<t<21.6:
        g=ease(clamp01((t-15.0)/2.5))*0.55
        glow=Image.new('RGB',(W,H),(0,0,0))
        gd=ImageDraw.Draw(glow)
        sx,sy=int(W*0.53),int(H*0.52)
        gd.ellipse([sx-230,sy-420,sx+230,sy+420],fill=(int(40*g),int(120*g),int(105*g)))
        glow=glow.filter(ImageFilter.GaussianBlur(120))
        img=ImageChops.add(img,glow)

    # ---- data particles ----
    if 8.8<t<21.6:
        img=Image.alpha_composite(img.convert('RGBA'),particle_layer(t)).convert('RGB')

    # ---- text beats：与成片原有节拍一致 ----
    def two_lines(l1,l2,alpha,rise,col2):
        b1=text_block(l1,f_line,ink,alpha)
        b2=text_block(l2,f_line,col2,alpha)
        y=int(H*0.665+rise)
        img.paste(b1,(112,y),b1)
        img.paste(b2,(112,y+82),b2)
    if t<21.4:
        if 1.0<t<8.8:
            a=ease(clamp01((t-1.0)/0.7))*ease(clamp01((8.8-t)/0.5))
            rise=(1-ease(clamp01((t-1.0)/0.9)))*24
            two_lines('每一次云端对话，','数据都在离开你的手机。',a,rise,ink)
        if 9.2<t<16.8:
            a=ease(clamp01((t-9.2)/0.6))*ease(clamp01((16.8-t)/0.5))
            rise=(1-ease(clamp01((t-9.2)/0.8)))*22
            two_lines('上传、存储、再训练——','你确定它去了哪里？',a,rise,red)
        if 17.2<t<21.2:
            a=ease(clamp01((t-17.2)/0.55))*ease(clamp01((21.2-t)/0.45))
            rise=(1-ease(clamp01((t-17.2)/0.8)))*20
            two_lines('如果 AI 不用离开','这台手机呢？',a,rise,green)

    # ---- HUD ----
    ha=ease(clamp01((t-0.2)/1.0)) if t<21.4 else max(0.0,1-ease((t-21.4)/0.4))
    if ha>0:
        img=Image.alpha_composite(img.convert('RGBA'),hud(ha)).convert('RGB')

    # ---- dust ----
    if 1.0<t<21.4:
        lay=Image.new('RGBA',(W,H),(0,0,0,0))
        for (x,y,r0,a0,vy,ph) in DUST:
            yy2=(y-t*vy)%H
            tw=0.55+0.45*math.sin(ph+t*2.1)
            spr=dot(r0,min(1,a0*tw))
            lay.alpha_composite(spr,(int(x-spr.size[0]/2),int(yy2-spr.size[1]/2)))
        img=Image.alpha_composite(img.convert('RGBA'),lay).convert('RGB')

    # ---- title card ----
    if t>=21.5:
        k=clamp01((t-21.5)/3.5)
        tc=title_card(k)
        if t<22.0:
            img=Image.blend(img,tc,ease((t-21.5)/0.5))
        else:
            img=tc
        # green scanline sweep
        if 22.0<t<23.2:
            sy=int(lerp(0,H,ease((t-22.0)/1.2)))
            d=ImageDraw.Draw(img)
            d.rectangle([0,sy-2,W,sy+2],fill=(12,40,34))

    # ---- grain + vignette + fade out ----
    arr=np.asarray(img).astype(np.float32)
    arr*=vig
    n=6.0
    noise=np.random.normal(0,n,(H,W,1)).astype(np.float32)
    arr=np.clip(arr+noise,0,255)
    out=Image.fromarray(arr.astype(np.uint8))
    if t>24.4:
        out=Image.blend(out,black,ease((t-24.4)/0.6))
    return out

if __name__=='__main__':
    args=sys.argv[1:]
    if args and args[0]=='stills':
        for sec in [float(x) for x in args[1:]]:
            f=frame(int(sec*FPS))
            p=f'/tmp/open_{sec:.1f}.png'; f.save(p); print(p)
    elif args and args[0]=='range':
        a,b=int(args[1]),int(args[2])
        for i in range(a,b):
            frame(i).save(os.path.join(OUTDIR,f'帧_{i:06d}.jpg'),quality=93)
            if (i-a)%100==0: print('frame',i,flush=True)
        print('done',a,b)
    else:
        for i in range(N):
            frame(i).save(os.path.join(OUTDIR,f'帧_{i:06d}.jpg'),quality=93)
            if i%100==0: print('frame',i,flush=True)
        print('done all')
