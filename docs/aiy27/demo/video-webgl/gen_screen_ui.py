from PIL import Image, ImageDraw, ImageFont
import os
W,H=1179,2556
BG=(5,6,9); PAPER=(242,238,230); GREEN=(70,220,160); RED=(255,74,86); GREY=(139,141,150); INK=(18,18,18)
EN='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/scripts/fonts/SpaceGrotesk-Bold.ttf'
ENM='/Users/fanyifan/Documents/Qoder/2026-10-23/90ee63b2/scripts/fonts/SpaceGrotesk-Medium.ttf'
CN='/System/Library/Fonts/Hiragino Sans GB.ttc'
def en(s): return ImageFont.truetype(EN,s)
def enm(s): return ImageFont.truetype(ENM,s)
def cn(s): return ImageFont.truetype(CN,s)
im=Image.new('RGB',(W,H),BG); d=ImageDraw.Draw(im)
# status bar
d.text((80,60),'9:41',font=enm(40),fill=(230,230,235))
d.text((W-150,60),'5G',font=enm(34),fill=(150,150,160))
d.rounded_rectangle([W-110,64,W-60,90],radius=6,outline=(150,150,160),width=3)
d.rectangle([W-104,70,W-72,84],fill=(150,150,160))
# header
d.text((80,180),'ENGINEKIT',font=enm(34),fill=GREY)
d.text((80,240),'本地模式',font=cn(78),fill=PAPER)
d.ellipse([W-150,245,W-110,285],fill=GREEN)
d.text((80,360),'模型在手机里 · 0 上传',font=cn(36),fill=(120,190,160))
# big score ring
cx,cy,r=590,760,210
d.ellipse([cx-r,cy-r,cx+r,cy+r],outline=(40,90,70),width=18)
d.arc([cx-r,cy-r,cx+r,cy+r],-90,180,fill=GREEN,width=18)
d.text((cx,cy-30),'89',font=en(180),fill=PAPER,anchor='mm')
d.text((cx,cy+100),'设备分',font=cn(40),fill=GREY,anchor='mm')
# chat bubble
d.rounded_rectangle([80,1120,W-80,1290],radius=32,fill=(18,20,26))
d.text((120,1160),'明天下午三点，提醒我交作业。',font=cn(38),fill=(210,210,215))
# tool card
d.rounded_rectangle([80,1340,W-80,1660],radius=32,fill=(24,26,32))
d.text((120,1390),'提醒事项',font=cn(42),fill=PAPER)
d.text((120,1460),'明天 15:00',font=en(58),fill=PAPER)
d.text((120,1540),'交作业',font=cn(38),fill=(170,170,178))
d.rounded_rectangle([W-360,1540,W-140,1600],radius=30,fill=GREEN)
d.text((W-320,1552),'已确认',font=cn(32),fill=(6,30,20))
# waveform
for i in range(28):
    h=20+abs((i%9)-4)*18
    d.rounded_rectangle([100+i*34,1830-h//2,118+i*34,1830+h//2],radius=8,fill=(90,140,240) if i<18 else (50,60,80))
d.text((100,1900),'语音输入 · 端侧识别',font=cn(30),fill=GREY)
# bottom bar
d.rounded_rectangle([80,2320,W-80,2460],radius=70,outline=(50,52,60),width=3,fill=(14,16,21))
d.text((130,2360),'问点什么…',font=cn(36),fill=(120,122,130))
d.ellipse([W-220,2340,W-120,2440],fill=GREEN)
# footer
d.text((80,2500),'EngineKit / local inference',font=enm(28),fill=(70,72,80))
im.save('assets/screen-ui.png')
print('screen ui saved', im.size)
