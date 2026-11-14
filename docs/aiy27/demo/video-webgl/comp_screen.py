from PIL import Image, ImageDraw, ImageFilter, ImageChops
import numpy as np

BASE='vibe_images/photoreal_desk_test_1794537866204_cc0b6e5f.png'
UI='docs/aiy27/demo/video-webgl/assets/screen-ui.png'
OUT='docs/aiy27/demo/video-webgl/assets/hero_v1.png'

base=Image.open(BASE).convert('RGB')
ui=Image.open(UI).convert('RGB')
W,H=base.size

# screen quad in the photo (measured on the generated phone)
quad=[(786,240),(1017,248),(1018,834),(783,830)]
# inset a few px so we don't touch the bezel
cx=sum(p[0] for p in quad)/4; cy=sum(p[1] for p in quad)/4
inset=0.982
quad=[(cx+(x-cx)*inset, cy+(y-cy)*inset) for x,y in quad]

UW,UH=ui.size
src=[(0,0),(UW,0),(UW,UH),(0,UH)]
dst=quad

def coeffs(dst,src):
    # solve perspective mapping dst -> src
    A=[]; b=[]
    for (x,y),(u,v) in zip(dst,src):
        A.append([x,y,1,0,0,0,-u*x,-u*y]); b.append(u)
        A.append([0,0,0,x,y,1,-v*x,-v*y]); b.append(v)
    A=np.array(A,dtype=float); b=np.array(b,dtype=float)
    return np.linalg.solve(A,b)

c=coeffs(dst,src)
coeff=tuple(c.tolist())

warped=ui.transform((W,H),Image.PERSPECTIVE,coeff,Image.BICUBIC)
_bx=(int(min(p[0] for p in quad))-70,int(min(p[1] for p in quad))-90,int(max(p[0] for p in quad))+70,int(max(p[1] for p in quad))+70)
_w=Image.new('RGB',(W,H),(0,0,0)); _w.paste(warped.crop(_bx),_bx[:2]); warped=_w

# rounded mask in UI space, then warp
mask=Image.new('L',(UW,UH),0)
d=ImageDraw.Draw(mask)
d.rounded_rectangle([0,0,UW-1,UH-1],radius=105,fill=255)
mask=mask.transform((W,H),Image.PERSPECTIVE,coeff,Image.BICUBIC)
bx0=int(min(p[0] for p in quad))-70; bx1=int(max(p[0] for p in quad))+70
by0=int(min(p[1] for p in quad))-90; by1=int(max(p[1] for p in quad))+70
clamp=Image.new('L',(W,H),0); ImageDraw.Draw(clamp).rectangle([bx0,by0,bx1,by1],fill=255)
mask=ImageChops.multiply(mask,clamp)

# paste screen
out=base.copy()
out.paste(warped,(0,0),mask)

# soft light spill from the screen
warpm=Image.composite(warped,Image.new('RGB',(W,H),(0,0,0)),mask)
spill=mask.filter(ImageFilter.GaussianBlur(38))
g=warpm.filter(ImageFilter.GaussianBlur(22))
glow=ImageChops.multiply(g,Image.new('RGB',(W,H),(120,255,225)))
glow=glow.point(lambda v:int(v*0.45))
glow=ImageChops.multiply(glow,Image.merge('RGB',(spill,spill,spill)))
out=ImageChops.add(out,glow)

# glass reflection: diagonal highlight across the screen
refl=Image.new('L',(W,H),0)
rd=ImageDraw.Draw(refl)
rd.polygon([(quad[0][0]-20,quad[0][1]+40),(quad[0][0]+150,quad[0][1]-10),
            (quad[2][0]+40,quad[2][1]-180),(quad[2][0]-60,quad[2][1]-60)],fill=26)
refl=refl.filter(ImageFilter.GaussianBlur(48))
refl=ImageChops.multiply(refl,mask)
out=ImageChops.add(out,Image.merge('RGB',(refl,refl,refl)))

# gentle contrast + warm/cool balance
arr=np.asarray(out).astype(np.float32)/255.0
arr=np.clip((arr-0.5)*1.04+0.5,0,1)
arr[:,:,2]*=1.015
arr[:,:,0]*=1.005
arr=np.clip(arr,0,1)
out=Image.fromarray((arr*255).astype(np.uint8))

out.save(OUT)
out.crop((0,8,W,H-8)).save(OUT.replace('.png','_16x9.png'))
print('saved',OUT,out.size)
