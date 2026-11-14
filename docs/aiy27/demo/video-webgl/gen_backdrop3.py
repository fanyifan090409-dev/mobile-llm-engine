from PIL import Image, ImageChops
import random, math
W,H=2048,1152
img=Image.new('RGB',(W,H))
px=img.load()
for y in range(H):
    ny=y/H
    for x in range(W):
        nx=x/W
        d=math.hypot((nx-0.5)*1.05,(ny-0.45)*0.9)
        vig=max(0.0,1-d/0.98)
        f=0.35+0.65*vig
        r=math.hypot((nx-0.5)*1.6,(ny-0.62)*1.1)/0.75
        g=max(0.0,1-r)**3.0
        px[x,y]=(int((5+6*vig)*f+42*g), int((9+8*vig)*f+22*g), int((13+10*vig)*f+11*g))
random.seed(5)
noise=Image.effect_noise((W,H),4).convert('RGB')
img=ImageChops.add(img,noise,scale=1.0,offset=-128)
img.save('assets/backdrop3.png')
print('saved')
