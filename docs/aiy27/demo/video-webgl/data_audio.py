import wave, subprocess, os
SR=44100; start=45.0; dur=20.0
src=os.path.join('audio','full.wav'); out=os.path.join('audio','data_sample.wav')
with wave.open(src,'rb') as w:
    assert w.getframerate()==SR and w.getnchannels()==2
    w.setpos(int(start*SR))
    data=w.readframes(int(dur*SR))
with wave.open(out,'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(data)
subprocess.run(['afconvert','-f','m4af','-d','aac','-b','160000',out,os.path.join('audio','data_sample.m4a')],check=True)
print('ok')
