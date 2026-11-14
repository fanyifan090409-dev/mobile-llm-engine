import numpy as np, wave, subprocess, os
SR=44100; DUR=12.0; N=int(SR*DUR); t=np.arange(N)/SR
rng=np.random.default_rng(21)
def env(a,d,s,r):
    e=np.zeros(N); 
    for i,x in enumerate(t):
        if x<a: e[i]=x/a
        elif x<a+d: e[i]=1-(1-s)*(x-a)/d
        else: e[i]=s*np.exp(-(x-a-d)*r)
    return e
mix=np.zeros((N,2))
# dark drone
drone=(.06*np.sin(2*np.pi*55*t)+.03*np.sin(2*np.pi*110*t+.4))*(.7+.3*np.sin(2*np.pi*.07*t))
mix[:,0]+=drone; mix[:,1]+=drone*.94
# data ticks
for tt in [0.8,1.5,2.2,3.0,3.8,4.6]:
    i0=int(tt*SR); n=min(int(.12*SR),N-i0)
    if n<=0: continue
    k=np.arange(n)/SR; click=rng.normal(0,1,n)*np.exp(-k*70)*.10
    tone=np.sin(2*np.pi*1400*k)*np.exp(-k*50)*.05
    mix[i0:i0+n,0]+=click+tone; mix[i0:i0+n,1]+=click*.9+tone
# heartbeat
for tt in [1.1,2.7,4.3]:
    i0=int(tt*SR); n=min(int(.5*SR),N-i0); k=np.arange(n)/SR
    b=np.sin(2*np.pi*48*k)*np.exp(-k*9)*.18
    mix[i0:i0+n,0]+=b; mix[i0:i0+n,1]+=b
# riser 5.0-7.2
i0=int(5.0*SR); n=min(int(2.2*SR),N-i0); k=np.arange(n)/SR
noise=rng.normal(0,1,n); sweep=np.sin(2*np.pi*(180+620*(k/2.2)**2)*k)
riser=(np.convolve(noise,np.ones(24)/24,mode='same')*.5+sweep*.16)*(k/2.2)**2
mix[i0:i0+n,0]+=riser; mix[i0:i0+n,1]+=riser*.9
# warm chord at 7.2
for f,g in [(130.81,.16),(164.81,.12),(196.00,.12),(261.63,.10)]:
    i0=int(7.2*SR); n=N-i0; k=np.arange(n)/SR
    e=np.minimum(k/.8,1)*np.exp(-k*.18)
    s=np.sin(2*np.pi*f*k)*e*g
    mix[i0:i0+n,0]+=s; mix[i0:i0+n,1]+=s*.96
# piano plucks
for tt,f in [(8.0,523.25),(9.1,659.25),(10.1,783.99)]:
    i0=int(tt*SR); n=min(int(1.4*SR),N-i0); k=np.arange(n)/SR
    s=(np.sin(2*np.pi*f*k)+.35*np.sin(2*np.pi*f*2*k))*np.exp(-k*3.0)*.07
    mix[i0:i0+n,0]+=s; mix[i0:i0+n,1]+=s*.92
# fade
fade=np.ones(N); fade[-int(1.2*SR):]=np.linspace(1,0,int(1.2*SR)); fade[:int(.2*SR)]*=np.linspace(0,1,int(.2*SR))
mix*=fade[:,None]
mix=mix/max(np.max(np.abs(mix)),1e-9)*.9
pcm=(mix*32767).astype('<i2')
w=wave.open('audio/dawn.wav','wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes()); w.close()
subprocess.run(['afconvert','-f','m4af','-d','aac','-b','160000','audio/dawn.wav','audio/dawn.m4a'],check=True)
print('dawn audio ok')
