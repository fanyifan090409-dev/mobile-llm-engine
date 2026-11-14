from PIL import Image, ImageChops
import random, math
W,H=2048,1152
img=Image.new('RGB',(W,H))
px=img.load()
for y in range(H):
    ny=y/H
    for x in range(W):
        nx=x/W
        d=math.hypot((nx-0.5)*1.1,(ny-0.42)*0.85)
        vig=max(0.0,1-d/0.95)
        f=0.45+0.55*vig
        r=math.hypot((nx-0.52)*1.15,(ny-0.58)*0.8)/0.62
        g=max(0.0,1-r)**2.4
        px[x,y]=(int((7+7*vig)*f+66*g), int((12+10*vig)*f+30*g), int((16+12*vig)*f+15*g))
random.seed(3)
noise=Image.effect_noise((W,H),5).convert('RGB')
img=ImageChops.add(img,noise,scale=1.0,offset=-128)
img.save('assets/backdrop2.png')
print('saved')
