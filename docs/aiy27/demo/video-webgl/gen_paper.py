from PIL import Image, ImageDraw, ImageFont, ImageFilter
import random, math

FONT='/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf'

def paper(w=1240,h=1754,base=(238,232,216)):
    im=Image.new('RGB',(w,h),base)
    d=ImageDraw.Draw(im)
    # fiber + warm blotches
    random.seed(11)
    for i in range(900):
        x=random.randint(0,w); y=random.randint(0,h)
        r=random.randint(2,26)
        c=random.choice([(232,224,204),(242,237,223),(228,219,198)])
        d.ellipse([x-r,y-r,x+r,y+r],fill=c)
    im=im.filter(ImageFilter.GaussianBlur(9))
    return im

def ink(d,xy,txt,font,size,col=(34,42,74),rot=0,alpha=255):
    layer=Image.new('RGBA',(1400,220),(0,0,0,0))
    ld=ImageDraw.Draw(layer)
    ld.text((10,10),txt,font=ImageFont.truetype(FONT,size),fill=col+(alpha,))
    layer=layer.rotate(rot,expand=1,resample=Image.BICUBIC)
    return layer

def sheet_math(path):
    w,h=1240,1754
    im=paper(w,h)
    d=ImageDraw.Draw(im)
    f=lambda s: ImageFont.truetype(FONT,s)
    lines=[
        ("AP Calc BC - practice",46,(30,30,32)),
        ("f'(x) = lim (f(x+h)-f(x)) / h",54,(28,38,70)),
        ("h->0",44,(28,38,70)),
        ("INT e^(-x^2) dx = sqrt(pi)",54,(28,38,70)),
        ("x = (-b +/- sqrt(b^2-4ac)) / 2a",50,(28,38,70)),
        ("P(A|B) = P(B|A) P(A) / P(B)",48,(58,42,34)),
        ("chain rule: (f o g)' = f'(g) g'",46,(28,38,70)),
    ]
    y=150
    for txt,sz,col in lines:
        layer=ink(d,(0,0),txt,f(sz),sz,col,rot=random.randint(-2,2))
        im.paste(layer,(110+random.randint(-12,12),y),layer)
        y+=int(sz*1.9)
    # crossed out line
    d.line([(140,1010),(720,1000)],fill=(30,40,72),width=4)
    layer=ink(d,(0,0),"u-sub? try t = tan(x/2)",50,50,(30,40,72),rot=-3)
    im.paste(layer,(150,960),layer)
    d.line([(150,1022),(760,1010)],fill=(30,40,72),width=5)
    layer=ink(d,(0,0),"check units!!",54,54,(96,40,34),rot=2)
    im.paste(layer,(140,1330),layer)
    # boxed answer
    d.rounded_rectangle([640,1420,1020,1520],radius=14,outline=(30,40,72),width=5)
    layer=ink(d,(0,0),"= 2 sqrt(pi)",56,56,(30,40,72),rot=-1)
    im.paste(layer,(670,1430),layer)
    d.rectangle([90,80,1160,1660],outline=(30,40,72),width=0)
    im.save(path); print('saved',path)

def sheet_graph(path):
    w,h=1240,1754
    im=paper(w,h)
    d=ImageDraw.Draw(im)
    f=lambda s: ImageFont.truetype(FONT,s)
    layer=ink(d,(0,0),"area under curve?",52,52,(30,40,72),rot=-2)
    im.paste(layer,(120,120),layer)
    # axes
    ox,oy=240,760
    d.line([(ox,oy),(ox+700,oy)],fill=(35,45,80),width=5)
    d.line([(ox,oy),(ox,oy-420)],fill=(35,45,80),width=5)
    d.polygon([(ox+700,oy),(ox+686,oy-11),(ox+686,oy+11)],fill=(35,45,80))
    d.polygon([(ox,oy-420),(ox-11,oy-405),(ox+11,oy-405)],fill=(35,45,80))
    pts=[]
    for i in range(0,700,4):
        x=i/700.0
        y=math.exp(-((x*3.2-1.4)**2))*330
        pts.append((ox+i,oy-y))
    d.line(pts,fill=(96,42,34),width=6)
    for i in range(0,len(pts)-1,26):
        d.line([pts[i],(pts[i][0],oy)],fill=(150,152,160),width=2)
    layer=ink(d,(0,0),"f(x) = e^(-x^2)",46,46,(96,42,34),rot=-1)
    im.paste(layer,(700,300),layer)
    layer=ink(d,(0,0),"48 / 50",56,56,(30,40,72),rot=1)
    im.paste(layer,(180,1250),layer)
    im.save(path); print('saved',path)

import os
os.makedirs('assets/tex',exist_ok=True)
sheet_math('assets/tex/paper_math.png')
sheet_graph('assets/tex/paper_graph.png')
