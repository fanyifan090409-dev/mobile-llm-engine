import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { RGBShiftShader } from 'three/addons/shaders/RGBShiftShader.js';

const W = 1920, H = 1080, DUR = 12;
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
renderer.setSize(W, H); renderer.setPixelRatio(1);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.72;
renderer.setClearColor(0x030304, 1);
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x050507, 0.018);
const camera = new THREE.PerspectiveCamera(50, W / H, 0.1, 100);
camera.position.set(0, 1.2, 4.2);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), 0.38, 0.55, 0.84));
const rgb = new ShaderPass(RGBShiftShader); rgb.uniforms.amount.value = 0.001; composer.addPass(rgb);
const Grain = {
  uniforms: { tDiffuse:{value:null}, time:{value:0}, amount:{value:0.06}, vignette:{value:0.95} },
  vertexShader:`varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}`,
  fragmentShader:`uniform sampler2D tDiffuse;uniform float time,amount,vignette;varying vec2 vUv;
  float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
  void main(){vec4 c=texture2D(tDiffuse,vUv);float n=hash(vUv*vec2(1920.,1080.)+time*60.)-0.5;c.rgb+=n*amount;
  float d=distance(vUv,vec2(.5));c.rgb*=1.0-smoothstep(.28,.86,d)*vignette;gl_FragColor=c;}`
};
const grain = new ShaderPass(Grain); composer.addPass(grain);

const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
const smooth=x=>{x=clamp(x,0,1);return x*x*(3-2*x);};
const rand=(()=>{let s=20261113;return()=>{s=(s*1103515245+12345)&0x7fffffff;return s/0x7fffffff;};})();

function canvasTexture(w,h,draw){
  const c=document.createElement('canvas'); c.width=w; c.height=h; draw(c.getContext('2d'),w,h);
  const t=new THREE.CanvasTexture(c); t.colorSpace=THREE.SRGBColorSpace; return t;
}

const skyTex = canvasTexture(1024,1024,(ctx,w,h)=>{
  const g=ctx.createLinearGradient(0,0,0,h);
  g.addColorStop(0,'#14121f'); g.addColorStop(.36,'#2d2638');
  g.addColorStop(.55,'#6b4651'); g.addColorStop(.68,'#c97a56');
  g.addColorStop(.76,'#f2b97c'); g.addColorStop(.82,'#f8e8d2');
  g.addColorStop(.84,'#6a5a48'); g.addColorStop(1,'#231f1a');
  ctx.fillStyle=g; ctx.fillRect(0,0,w,h);
  const sun=ctx.createRadialGradient(w*.54,h*.76,0,w*.54,h*.76,w*.34);
  sun.addColorStop(0,'rgba(255,248,230,.95)'); sun.addColorStop(.22,'rgba(255,221,170,.55)');
  sun.addColorStop(.6,'rgba(255,180,120,.12)'); sun.addColorStop(1,'rgba(0,0,0,0)');
  ctx.fillStyle=sun; ctx.fillRect(0,0,w,h);
  // 抽象地平线，不做草地照片
  ctx.fillStyle='rgba(38,30,25,.55)';
  ctx.fillRect(0,h*.83,w,h*.17);
  ctx.fillStyle='rgba(255,205,155,.35)';
  ctx.fillRect(0,h*.825,w,3);
});

const curtainTex = canvasTexture(512,1024,(ctx,w,h)=>{
  for(let x=0;x<w;x++){
    const s=.48+.26*Math.sin(x*.065)+.12*Math.sin(x*.145+1.7);
    ctx.fillStyle=`rgb(${Math.round(120*s)},${Math.round(108*s)},${Math.round(96*s)})`;
    ctx.fillRect(x,0,1,h);
  }
  const g=ctx.createLinearGradient(0,0,0,h);
  g.addColorStop(0,'rgba(0,0,0,.55)'); g.addColorStop(.35,'rgba(0,0,0,.05)');
  g.addColorStop(.8,'rgba(0,0,0,.18)'); g.addColorStop(1,'rgba(0,0,0,.45)');
  ctx.fillStyle=g; ctx.fillRect(0,0,w,h);
  for(let i=0;i<2200;i++){
    ctx.fillStyle=`rgba(255,255,255,${rand()*.03})`; ctx.fillRect(rand()*w,rand()*h,1,1);
  }
});

const cloudScreen = canvasTexture(512,1024,(ctx,w,h)=>{
  ctx.fillStyle='#050508'; ctx.fillRect(0,0,w,h);
  ctx.textAlign='center'; ctx.font='700 46px "Space Grotesk"'; ctx.fillStyle='#ff4a56';
  ctx.fillText('CLOUD',w/2,150);
  ctx.font='500 24px "PingFang SC",sans-serif'; ctx.fillStyle='#8b8d96';
  ctx.fillText('UPLOADING',w/2,196);
  ctx.fillStyle='rgba(255,74,86,.18)'; ctx.fillRect(70,270,w-140,10);
  ctx.fillStyle='#ff4a56'; ctx.fillRect(70,270,w*.62,10);
  for(let i=0;i<9;i++){
    ctx.fillStyle='rgba(255,255,255,.08)'; ctx.fillRect(70,360+i*52,w-140,26);
    ctx.fillStyle='rgba(255,255,255,.22)'; ctx.fillRect(86,368+i*52,(w-172)*(0.25+rand()*.65),12);
  }
  ctx.fillStyle='#ff4a56'; ctx.beginPath(); ctx.arc(w/2,900,10,0,Math.PI*2); ctx.fill();
});

const localScreen = canvasTexture(512,1024,(ctx,w,h)=>{
  ctx.fillStyle='#050508'; ctx.fillRect(0,0,w,h);
  ctx.textAlign='center'; ctx.font='700 46px "Space Grotesk"'; ctx.fillStyle='#46dca0';
  ctx.fillText('LOCAL',w/2,150);
  ctx.font='500 24px "PingFang SC",sans-serif'; ctx.fillStyle='#8b8d96';
  ctx.fillText('0 UPLOAD',w/2,196);
  ctx.strokeStyle='rgba(70,220,160,.5)'; ctx.lineWidth=2;
  ctx.beginPath(); ctx.arc(w/2,440,150,0,Math.PI*2); ctx.stroke();
  ctx.font='700 90px "Space Grotesk"'; ctx.fillStyle='#f3f2ef';
  ctx.fillText('89',w/2,470);
  ctx.font='500 24px "PingFang SC",sans-serif'; ctx.fillStyle='#8b8d96';
  ctx.fillText('设备分',w/2,530);
  ctx.fillStyle='#46dca0'; ctx.fillRect(70,640,w-140,8);
  ctx.font='500 22px "PingFang SC",sans-serif'; ctx.fillStyle='#9db9ff';
  ctx.fillText('飞行模式可用',w/2,720);
});

// ---------- sky / room ----------
const skyMat = new THREE.MeshBasicMaterial({map:skyTex, color:0x232330, toneMapped:false});
const sky = new THREE.Mesh(new THREE.PlaneGeometry(6.4,4.6), skyMat);
sky.position.set(0,1.5,-6.3); scene.add(sky);

const wallMat = new THREE.MeshStandardMaterial({color:0x1a1a1e, roughness:0.92, metalness:0.02});
function wall(w,h,x,y,z,ry=0){
  const m=new THREE.Mesh(new THREE.PlaneGeometry(w,h), wallMat);
  m.position.set(x,y,z); m.rotation.y=ry; scene.add(m); return m;
}
wall(5,9,-5.7,1.5,-5.7); wall(5,9,5.7,1.5,-5.7);
wall(6,2.2,0,4.3,-5.7); wall(6,2.8,0,-1.5,-5.7);
const floor = new THREE.Mesh(new THREE.PlaneGeometry(24,18), new THREE.MeshStandardMaterial({color:0x1a1a1c, roughness:0.55, metalness:0.12}));
floor.rotation.x=-Math.PI/2; floor.position.set(0,-1.2,0); scene.add(floor);
const ceiling = new THREE.Mesh(new THREE.PlaneGeometry(20,16), wallMat); ceiling.rotation.x=Math.PI/2; ceiling.position.set(0,5,-1); scene.add(ceiling);

const frameMat = new THREE.MeshStandardMaterial({color:0x17171a, roughness:0.4, metalness:0.6});
function box(w,h,d,x,y,z){const m=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),frameMat);m.position.set(x,y,z);scene.add(m);return m;}
box(.14,4.5,.18,-3.07,1.5,-5.72); box(.14,4.5,.18,3.07,1.5,-5.72);
box(6.3,.14,.18,0,3.72,-5.72); box(6.3,.14,.18,0,-.72,-5.72);
const rim = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(6.14,4.44)), new THREE.LineBasicMaterial({color:0x8fa4c8, transparent:true, opacity:.35}));
rim.position.set(0,1.5,-5.69); scene.add(rim);
const rod = new THREE.Mesh(new THREE.CylinderGeometry(.045,.045,12,16), frameMat);
rod.rotation.z=Math.PI/2; rod.position.set(0,3.95,-5.35); scene.add(rod);

// ---------- curtains ----------
const curtainMat = new THREE.MeshStandardMaterial({map:curtainTex, roughness:0.95, metalness:0, side:THREE.DoubleSide, emissive:0x10141c, emissiveIntensity:.5});
const curtainL = new THREE.Mesh(new THREE.PlaneGeometry(5.5,5.7), curtainMat);
const curtainR = new THREE.Mesh(new THREE.PlaneGeometry(5.5,5.7), curtainMat);
curtainL.position.set(-2.72,1.5,-5.25); curtainR.position.set(2.72,1.5,-5.25);
scene.add(curtainL, curtainR);

// ---------- table + phone ----------
const tableMat = new THREE.MeshStandardMaterial({color:0x1a1410, roughness:0.5, metalness:0.05});
const table = new THREE.Mesh(new THREE.BoxGeometry(4.2,.12,1.9), tableMat);
table.position.set(0,-.82,1.2); scene.add(table);
for(const [x,z] of [[-1.8,-.3],[1.8,-.3],[-1.8,2.4],[1.8,2.4]]){
  const leg=new THREE.Mesh(new THREE.BoxGeometry(.08,1.1,.08), tableMat); leg.position.set(x,-1.35,z); scene.add(leg);
}
const phoneG = new THREE.Group(); phoneG.position.set(.1,-.1,1.1); scene.add(phoneG);
const phoneBody = new THREE.Mesh(new THREE.BoxGeometry(.62,1.28,.05), new THREE.MeshStandardMaterial({color:0x08080b,metalness:.7,roughness:.3}));
phoneG.add(phoneBody);
const screenMat = new THREE.MeshBasicMaterial({map:cloudScreen, toneMapped:false});
const screen = new THREE.Mesh(new THREE.PlaneGeometry(.56,1.16), screenMat); screen.position.z=.031; phoneG.add(screen);
const phoneLight = new THREE.PointLight(0xffc98a, 7, 5.5, 2); phoneLight.position.set(.1,.95,1.9); scene.add(phoneLight);
const blueLight = new THREE.PointLight(0x2e5bff, 5, 4.5, 2); blueLight.position.set(.1,.2,1.55); scene.add(blueLight);

// ---------- layered data particles ----------
// 逐点贝塞尔轨迹：每颗粒子独立起点/控制点/终点/寿命/亮度，GPU 侧完成整条生命周期
const sparkVert = `
uniform float uTime, uScale, uEnv;
attribute float aSize, aPhase, aSpeed, aBright, aKind;
attribute vec3 aMid, aEnd;
varying float vTw, vKind, vFade, vBright;
void main(){
  float u = fract(uTime * aSpeed + aPhase);
  vec3 p0 = position;
  vec3 p1 = position + aMid;
  vec3 p2 = position + aEnd;
  vec3 p = p0*(1.0-u)*(1.0-u) + p1*2.0*(1.0-u)*u + p2*u*u;
  p.x += sin(uTime * 0.7 + aPhase * 31.0) * 0.012 * u;
  p.z += cos(uTime * 0.5 + aPhase * 17.0) * 0.008 * u;
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  float tw = 0.30 + 0.70 * pow(0.5 + 0.5 * sin(uTime * (1.1 + aPhase * 3.0) + aPhase * 24.0), 2.0);
  float size = aSize * (0.8 + 0.3 * sin(uTime * 2.2 + aPhase * 9.0));
  gl_PointSize = max(1.0, size * uScale / max(0.001, -mv.z));
  gl_Position = projectionMatrix * mv;
  vTw = tw; vKind = aKind; vBright = aBright;
  vFade = mix(1.0, sin(3.14159265 * u), uEnv);
}`;
const sparkFrag = `
uniform float uOpacity;
varying float vTw, vKind, vFade, vBright;
void main(){
  vec2 q = gl_PointCoord - 0.5;
  float d = length(q);
  if (d > 0.5) discard;
  float core = smoothstep(0.5, 0.0, d);
  float halo = smoothstep(0.5, 0.08, d) * 0.4;
  vec3 cold = vec3(0.38, 0.56, 1.0);
  vec3 warm = vec3(1.0, 0.84, 0.64);
  vec3 col = mix(cold, warm, vKind);
  float a = (core * core * 1.25 + halo) * vTw * vFade * uOpacity * vBright;
  gl_FragColor = vec4(col * a, a);
}`;

function makeSparkLayer(count, opt){
  const pos=new Float32Array(count*3);
  const aMid=new Float32Array(count*3), aEnd=new Float32Array(count*3);
  const aSize=new Float32Array(count), aPhase=new Float32Array(count), aSpeed=new Float32Array(count);
  const aBright=new Float32Array(count), aKind=new Float32Array(count);
  for(let i=0;i<count;i++){
    const b=opt.base();
    pos[i*3]=b.x; pos[i*3+1]=b.y; pos[i*3+2]=b.z;
    const isArc = rand() < (opt.arcShare||0);
    let mid, end, sp;
    if(isArc){
      // 少部分粒子沿长弧飞向窗户，代表数据被上传离开
      const side = rand()<.78 ? 1 : -1;
      end = {x: side*(.9+rand()*2.0), y:.8+rand()*2.1, z:-2.4-rand()*2.4};
      mid = {x:end.x*.34+side*.3, y:end.y*.55, z:end.z*.32+.5};
      sp = .055+rand()*.05;
    } else {
      end = {x:(rand()-.5)*opt.fan, y:opt.rise[0]+rand()*(opt.rise[1]-opt.rise[0]), z:-(.35+rand()*1.5)};
      mid = {x:end.x*.4, y:end.y*.5, z:end.z*.3};
      sp = opt.speed[0]+rand()*(opt.speed[1]-opt.speed[0]);
    }
    aMid[i*3]=mid.x; aMid[i*3+1]=mid.y; aMid[i*3+2]=mid.z;
    aEnd[i*3]=end.x; aEnd[i*3+1]=end.y; aEnd[i*3+2]=end.z;
    aPhase[i]=rand();
    aSpeed[i]=sp;
    aSize[i]=opt.size[0]+(opt.size[1]-opt.size[0])*Math.pow(rand(),2.2);
    aBright[i]=.35+.65*Math.pow(rand(),1.8);
    aKind[i]=opt.kind?opt.kind():rand();
  }
  const g=new THREE.BufferGeometry();
  g.setAttribute('position',new THREE.BufferAttribute(pos,3));
  g.setAttribute('aMid',new THREE.BufferAttribute(aMid,3));
  g.setAttribute('aEnd',new THREE.BufferAttribute(aEnd,3));
  g.setAttribute('aSize',new THREE.BufferAttribute(aSize,1));
  g.setAttribute('aPhase',new THREE.BufferAttribute(aPhase,1));
  g.setAttribute('aSpeed',new THREE.BufferAttribute(aSpeed,1));
  g.setAttribute('aBright',new THREE.BufferAttribute(aBright,1));
  g.setAttribute('aKind',new THREE.BufferAttribute(aKind,1));
  const mat=new THREE.ShaderMaterial({
    uniforms:{ uTime:{value:0}, uOpacity:{value:opt.opacity}, uScale:{value:1200}, uEnv:{value:opt.env?1:0} },
    vertexShader:sparkVert, fragmentShader:sparkFrag,
    transparent:true, depthWrite:false, blending:THREE.AdditiveBlending
  });
  const points=new THREE.Points(g,mat);
  points.frustumCulled=false;
  points.userData.baseOpacity=opt.opacity;
  if(opt.origin) points.position.set(...opt.origin);
  scene.add(points);
  return points;
}

const leakLayers=[], ambientLayers=[];
// 中景：从屏幕表面涌出的数据点，一部分上升散开，一部分长弧飞向窗户
leakLayers.push(makeSparkLayer(360,{
  origin:[.1,-.1,1.1], size:[.005,.030], fan:.75, rise:[1.0,2.5], speed:[.14,.28], arcShare:.30,
  opacity:.92, env:true,
  base:()=>({x:(rand()-.5)*.38,y:(rand()-.5)*.92,z:(rand()-.5)*.05}),
  kind:()=>rand()*.5
}));
// 远景：更小更密的数据雾，扩散更远，负责空间纵深
leakLayers.push(makeSparkLayer(620,{
  origin:[.1,-.1,1.1], size:[.003,.013], fan:1.6, rise:[1.6,3.6], speed:[.08,.18], arcShare:.42,
  opacity:.48, env:true,
  base:()=>({x:(rand()-.5)*.4,y:(rand()-.5)*.94,z:(rand()-.5)*.07}),
  kind:()=>rand()*.42
}));
// 近景：相机与手机之间的大颗虚焦光斑，制造景深，不是数据
leakLayers.push(makeSparkLayer(26,{
  origin:[0,0,0], size:[.018,.052], fan:.05, rise:[0,0], speed:[.002,.006],
  opacity:.13, env:false,
  base:()=>({x:(rand()-.5)*2.6,y:rand()*2.4-.2,z:2.2+rand()*1.0}),
  kind:()=>.5+rand()*.5
}));
// 空气尘埃：被屏幕光照亮的微尘，极慢闪烁
const dustLayer=makeSparkLayer(240,{
  origin:[0,0,0], size:[.003,.009], fan:.1, rise:[0,0], speed:[.003,.008],
  opacity:.22, env:false,
  base:()=>({x:(rand()-.5)*9,y:rand()*4.6-1.1,z:-5+rand()*8}),
  kind:()=>.65+rand()*.35
});
ambientLayers.push(dustLayer);

// ---------- data filaments ----------
const streamRoot=new THREE.Group(); streamRoot.position.set(.1,-.1,1.1); scene.add(streamRoot);
const streamLines=[];
for(let i=0;i<28;i++){
  const pts=[];
  let x=(rand()-.5)*.36, y=(rand()-.5)*.86, z=(rand()-.5)*.06;
  const dir=rand()<.75?1:-1;
  const bend=.12+rand()*.3;
  for(let s=0;s<5;s++){
    pts.push(new THREE.Vector3(x,y,z));
    y+=.18+rand()*.3;
    x+=dir*(bend*(s/4))+(rand()-.5)*.1;
    z-=.35+rand()*.5;
  }
  const g=new THREE.BufferGeometry().setFromPoints(pts);
  const m=new THREE.LineBasicMaterial({color:0x6f9bff,transparent:true,opacity:.05,blending:THREE.AdditiveBlending,depthWrite:false});
  const line=new THREE.Line(g,m);
  line.userData={ph:rand()*6.28,sp:.4+rand()*1.4,base:.025+rand()*.045};
  streamRoot.add(line); streamLines.push(line);
}

// ---------- data shards ----------
const shardN=34, shardBase=[];
const shards=new THREE.InstancedMesh(new THREE.PlaneGeometry(.012,.024),
  new THREE.MeshBasicMaterial({transparent:true,opacity:.7,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide}), shardN);
shards.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
shards.frustumCulled=false;
{ const c=new THREE.Color();
  for(let i=0;i<shardN;i++){
    const isArc=rand()<.42;
    const side=rand()<.8?1:-1;
    const ex=isArc?side*(1.0+rand()*2.2):(rand()-.5)*.9;
    const ey=isArc?.8+rand()*2.0:.8+rand()*1.8;
    const ez=isArc?-2.2-rand()*2.4:-(.3+rand()*1.3);
    shardBase.push({
      x:(rand()-.5)*.4, y:(rand()-.5)*.9, z:(rand()-.5)*.06,
      mx:ex*.35, my:ey*.5, mz:ez*.3+.4,
      ex, ey, ez,
      sp:isArc?.06+rand()*.05:.13+rand()*.18, ph:rand(), spin:(rand()-.5)*2.4
    });
    c.setRGB(.45+rand()*.45,.58+rand()*.28,.7+rand()*.3);
    shards.setColorAt(i,c);
  }
  scene.add(shards);
}
const shardDummy=new THREE.Object3D();

// ---------- room light details ----------
const flareTex=canvasTexture(256,256,(ctx,w,h)=>{
  ctx.clearRect(0,0,w,h);
  const g=ctx.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2);
  g.addColorStop(0,'rgba(255,255,255,1)'); g.addColorStop(.08,'rgba(255,246,232,.9)');
  g.addColorStop(.3,'rgba(255,214,160,.18)'); g.addColorStop(1,'rgba(255,190,130,0)');
  ctx.fillStyle=g; ctx.fillRect(0,0,w,h);
  ctx.globalCompositeOperation='lighter';
  const bar=(x0,y0,x1,y1,lw)=>{
    const lg=ctx.createLinearGradient(x0,y0,x1,y1);
    lg.addColorStop(0,'rgba(255,255,255,0)'); lg.addColorStop(.5,'rgba(255,250,242,.85)'); lg.addColorStop(1,'rgba(255,255,255,0)');
    ctx.strokeStyle=lg; ctx.lineWidth=lw; ctx.beginPath(); ctx.moveTo(x0,y0); ctx.lineTo(x1,y1); ctx.stroke();
  };
  bar(0,h/2,w,h/2,2.5); bar(w/2,0,w/2,h,2.5);
  bar(w*.2,h*.2,w*.8,h*.8,1.1); bar(w*.8,h*.2,w*.2,h*.8,1.1);
});
const flares=[];
for(const [x,y,z,s,sp,ph,op] of [
  [ 1.05,1.95,2.75,.070,.55,1.2,.08],
  [-1.35,1.45,1.85,.060,.60,2.4,.10],
  [ 1.55,.90,2.20,.045,.95,4.0,.14],
  [-.80,1.00,1.70,.035,.75,5.4,.12]
]){
  const f=new THREE.Sprite(new THREE.SpriteMaterial({map:flareTex,color:0xffe3c0,transparent:true,opacity:op,blending:THREE.AdditiveBlending,depthWrite:false}));
  f.position.set(x,y,z); f.scale.setScalar(s);
  f.userData={base:op,sp,ph}; scene.add(f); flares.push(f);
}
const glowTex=canvasTexture(512,512,(ctx,w,h)=>{
  const g=ctx.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2);
  g.addColorStop(0,'rgba(255,255,255,.9)'); g.addColorStop(.25,'rgba(255,255,255,.35)');
  g.addColorStop(.6,'rgba(255,255,255,.06)'); g.addColorStop(1,'rgba(255,255,255,0)');
  ctx.fillStyle=g; ctx.fillRect(0,0,w,h);
});
// 屏幕光溢出到手机四周
const screenSpill=new THREE.Sprite(new THREE.SpriteMaterial({map:glowTex,color:0x3566ff,transparent:true,opacity:.09,blending:THREE.AdditiveBlending,depthWrite:false}));
screenSpill.position.set(.1,-.1,1.06); screenSpill.scale.set(1.25,1.65,1); scene.add(screenSpill);
// 屏幕冷光打在关着的窗帘上
const curtainGlow=new THREE.Sprite(new THREE.SpriteMaterial({map:glowTex,color:0x3d6cff,transparent:true,opacity:.028,blending:THREE.AdditiveBlending,depthWrite:false}));
curtainGlow.position.set(-1.6,.9,-5.15); curtainGlow.scale.set(2.4,3.4,1); scene.add(curtainGlow);
// 桌面反射
const deskGlow=new THREE.Mesh(new THREE.PlaneGeometry(1.7,2.8),
  new THREE.MeshBasicMaterial({map:glowTex,color:0x3f6cff,transparent:true,opacity:.1,blending:THREE.AdditiveBlending,depthWrite:false}));
deskGlow.rotation.x=-Math.PI/2; deskGlow.position.set(.1,-.752,1.95); scene.add(deskGlow);
// 桌边设备指示灯
const led=new THREE.Sprite(new THREE.SpriteMaterial({map:glowTex,color:0x46dca0,transparent:true,opacity:.4,blending:THREE.AdditiveBlending,depthWrite:false}));
led.position.set(1.35,-.72,1.3); led.scale.set(.05,.05,1); scene.add(led);

const shaftTex=canvasTexture(512,1024,(ctx,w,h)=>{
  const g=ctx.createLinearGradient(0,0,0,h);
  g.addColorStop(0,'rgba(255,232,190,.9)'); g.addColorStop(.45,'rgba(255,215,160,.35)');
  g.addColorStop(1,'rgba(255,200,140,0)');
  ctx.fillStyle=g; ctx.fillRect(0,0,w,h);
  const side=ctx.createLinearGradient(0,0,w,0);
  side.addColorStop(0,'rgba(0,0,0,0)'); side.addColorStop(.5,'rgba(255,255,255,1)'); side.addColorStop(1,'rgba(0,0,0,0)');
  ctx.globalCompositeOperation='destination-in'; ctx.fillStyle=side; ctx.fillRect(0,0,w,h);
});
const shafts=[];
for(const [x,rz] of [[-2.2,.10],[.2,-.04]]){
  const m=new THREE.Mesh(new THREE.PlaneGeometry(2.0,7), new THREE.MeshBasicMaterial({map:shaftTex,transparent:true,opacity:0,blending:THREE.AdditiveBlending,depthWrite:false,side:THREE.DoubleSide}));
  m.position.set(x,2.1,-4.9); m.rotation.z=rz; scene.add(m); shafts.push(m);
}
const sun = new THREE.Sprite(new THREE.SpriteMaterial({map:canvasTexture(512,512,(ctx,w,h)=>{
  const g=ctx.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2);
  g.addColorStop(0,'rgba(255,250,240,1)'); g.addColorStop(.2,'rgba(255,225,180,.8)');
  g.addColorStop(.6,'rgba(255,180,120,.2)'); g.addColorStop(1,'rgba(0,0,0,0)');
  ctx.fillStyle=g; ctx.fillRect(0,0,w,h);
}), color:0xffd7a8, transparent:true, opacity:0, blending:THREE.AdditiveBlending, depthWrite:false}));
sun.position.set(0,1.8,-5.9); sun.scale.set(9,9,1); scene.add(sun);

// ---------- lights ----------
scene.add(new THREE.AmbientLight(0x2a2e3a, .5));
const moon = new THREE.PointLight(0x8fa4c8, 28, 14, 2); moon.position.set(0,2,-4.6); scene.add(moon);
const frontFill = new THREE.PointLight(0x6a7a9a, 12, 10, 2); frontFill.position.set(0,1.4,2.6); scene.add(frontFill);
const dawnPoint = new THREE.PointLight(0xffd7a8, 0, 18, 2); dawnPoint.position.set(0,1.8,-4.4); scene.add(dawnPoint);
const dawnDir = new THREE.DirectionalLight(0xffd7a8, 0); dawnDir.position.set(0,3,-4); dawnDir.target.position.set(0,-1,3); scene.add(dawnDir, dawnDir.target);
const fill = new THREE.PointLight(0x2e5bff, .25, 8, 2); fill.position.set(0,1,5); scene.add(fill);
// 画外暖色实用光：给窗帘褶皱和房间边缘一点可读的层次
const practical = new THREE.PointLight(0xffb37a, 42, 13, 2); practical.position.set(4.6,1.7,-2.2); scene.add(practical);
const coldEdge = new THREE.PointLight(0x3f5fae, 13, 10, 2); coldEdge.position.set(-4.4,1.2,-2.8); scene.add(coldEdge);

// ---------- data card ----------
let dataCard = null, dataShadow = null;
const loader = new THREE.TextureLoader();
loader.load('./assets/data-light/b1-tools-light.png', t=>{
  t.colorSpace = THREE.SRGBColorSpace;
  const mat = new THREE.MeshBasicMaterial({map:t, color:0xd8d2c6, transparent:true, opacity:0, toneMapped:true, depthWrite:false});
  dataCard = new THREE.Mesh(new THREE.PlaneGeometry(2.5,3.34), mat);
  dataCard.position.set(1.95,1.15,-2.35); dataCard.rotation.y=-.26; scene.add(dataCard);
  const shadowTex = canvasTexture(512,512,(ctx,w,h)=>{const g=ctx.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2);g.addColorStop(0,'rgba(0,0,0,.7)');g.addColorStop(.55,'rgba(0,0,0,.35)');g.addColorStop(1,'rgba(0,0,0,0)');ctx.fillStyle=g;ctx.fillRect(0,0,w,h);});
  dataShadow = new THREE.Mesh(new THREE.PlaneGeometry(2.9,3.6), new THREE.MeshBasicMaterial({map:shadowTex, transparent:true, opacity:0, depthWrite:false}));
  dataShadow.position.set(2.05,1.1,-2.37); dataShadow.rotation.y=-.26; scene.add(dataShadow);
});

const darkSky = new THREE.Color(0x232330), lightSky = new THREE.Color(0xffffff);

function setText(id, opacity, shift=0){
  const el=document.getElementById(id);
  if(!el) return;
  el.style.opacity=String(opacity);
  if(shift) el.style.transform=`translateY(${shift}px)`;
}

function seek(t){
  t=clamp(t,0,DUR);
  const k=smooth((t-5.2)/2.2);
  const push=smooth((t-5.2)/4.5);
  camera.position.set(Math.sin(t*.23)*.03,1.2+Math.sin(t*.31)*.014,4.2-smooth(t/5.2)*.22-push*1.6);
  camera.lookAt(0,1.55,-5);

  curtainL.position.x=-2.72-3.3*k; curtainL.scale.x=1-.52*k;
  curtainR.position.x=2.72+3.3*k; curtainR.scale.x=1-.52*k;
  skyMat.color.copy(darkSky).lerp(lightSky,k);
  sun.material.opacity=.62*k;
  dawnPoint.intensity=90*k;
  dawnDir.intensity=4.0*k;
  renderer.toneMappingExposure=.72+.42*k;
  for(const m of shafts) m.material.opacity=.3*k;
  dustLayer.material.uniforms.uOpacity.value=.16+.26*k;
  phoneLight.intensity=8+3*k+Math.sin(t*2.3)*.8;
  moon.intensity=28*(1-k);
  frontFill.intensity=12*(1-k)+2;
  rim.material.opacity=.35*(1-k)+.08;

  // data particles
  const leakFade=1-smooth((t-5.4)/1.1);
  for(const L of leakLayers){
    L.material.uniforms.uTime.value=t;
    L.material.uniforms.uOpacity.value=L.userData.baseOpacity*leakFade;
  }
  for(const L of ambientLayers) L.material.uniforms.uTime.value=t;
  for(const l of streamLines){
    const u=l.userData;
    l.material.opacity=u.base*(0.35+0.65*(0.5+0.5*Math.sin(t*u.sp+u.ph)))*leakFade;
  }
  for(let i=0;i<shardN;i++){
    const b=shardBase[i];
    const age=(t*b.sp+b.ph)%1, e=Math.sin(Math.PI*age);
    const p0x=.1+b.x, p0y=-.1+b.y, p0z=1.1+b.z;
    const p1x=p0x+b.mx, p1y=p0y+b.my, p1z=p0z+b.mz;
    const p2x=p0x+b.ex, p2y=p0y+b.ey, p2z=p0z+b.ez;
    const w0=(1-age)*(1-age), w1=2*(1-age)*age, w2=age*age;
    shardDummy.position.set(p0x*w0+p1x*w1+p2x*w2, p0y*w0+p1y*w1+p2y*w2, p0z*w0+p1z*w1+p2z*w2);
    shardDummy.rotation.set(0,0,b.ph*6.28+t*b.spin);
    shardDummy.scale.setScalar(Math.max(.001,e));
    shardDummy.updateMatrix();
    shards.setMatrixAt(i,shardDummy.matrix);
  }
  shards.instanceMatrix.needsUpdate=true;
  shards.material.opacity=.65*leakFade;
  screenSpill.material.opacity=(.09+.035*Math.sin(t*2.1))*leakFade;
  curtainGlow.material.opacity=(.026+.012*Math.sin(t*1.4))*leakFade;
  deskGlow.material.opacity=(.14+.05*Math.sin(t*1.9))*leakFade;
  practical.intensity=42*(1-k*.55); coldEdge.intensity=13*(1-k*.45);
  led.material.opacity=.25+.3*(0.5+0.5*Math.sin(t*1.7));
  for(const f of flares){
    const u=f.userData;
    f.material.opacity=u.base*(.55+.45*(0.5+0.5*Math.sin(t*u.sp+u.ph)));
  }

  // screen switch
  if(t>6.8){ screenMat.map=localScreen; screenMat.needsUpdate=true; }
  else { screenMat.map=cloudScreen; screenMat.needsUpdate=true; }

  // DOM text
  setText('l1', smooth((t-.35)/.6)*(1-smooth((t-2.9)/.5)));
  setText('l2', smooth((t-3.1)/.6)*(1-smooth((t-5.0)/.5)));
  setText('l3', smooth((t-5.5)/.6)*(1-smooth((t-7.2)/.5)));
  const tp=smooth((t-7.7)/.9);
  const panel=document.getElementById('panel');
  if(panel){ panel.style.opacity=String(tp); panel.style.transform=`translateY(${(1-tp)*40}px)`; }
  if(dataCard){
    const cardOp=smooth((t-8.0)/.7);
    dataCard.material.opacity=cardOp;
    dataCard.position.y=1.15+Math.sin(t*.6)*.03;
    dataCard.rotation.z=Math.sin(t*.35)*.02;
    if(dataShadow) dataShadow.material.opacity=cardOp*.7;
  }
  const fade=document.getElementById('fade');
  fade.style.opacity=String(clamp((t-11.2)/.8,0,1));
  grain.uniforms.time.value=t;
  composer.render();
}

window.__seek=seek; window.__duration=DUR; window.__fps=60;
window.__dbg={scene,camera,renderer,curtainMat,curtainL,curtainR,moon,practical,coldEdge,leakLayers,ambientLayers,streamLines,shards,flares,screenSpill,curtainGlow,deskGlow,leakFadeTest:()=>0};
window.__ready=true;
seek(0);
let start=performance.now();
function loop(now){
  if(window.__capture) return;
  seek(((now-start)/1000)%DUR);
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
