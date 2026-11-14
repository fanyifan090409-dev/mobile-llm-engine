import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { RGBShiftShader } from 'three/addons/shaders/RGBShiftShader.js';

const W = 1280, H = 720, DUR = 460;
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
renderer.setSize(W, H, false); renderer.setPixelRatio(1);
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
  sun.addColorStop(0,'rgba(255,248,230,.72)'); sun.addColorStop(.22,'rgba(255,221,170,.40)');
  sun.addColorStop(.6,'rgba(255,180,120,.12)'); sun.addColorStop(1,'rgba(0,0,0,0)');
  ctx.fillStyle=sun; ctx.fillRect(0,0,w,h);
  // 云层：只做柔和的暖/冷色带，不贴照片
  const clouds=[
    [.16,.50,.30,.055,'rgba(255,214,190,.10)'],
    [.42,.44,.36,.070,'rgba(160,140,175,.11)'],
    [.72,.52,.30,.060,'rgba(255,190,160,.09)'],
    [.26,.62,.26,.045,'rgba(255,225,200,.10)'],
    [.60,.66,.34,.050,'rgba(210,150,130,.09)'],
    [.86,.40,.22,.045,'rgba(120,110,150,.12)']
  ];
  for(const [cx,cy,rx,ry,col] of clouds){
    const g2=ctx.createRadialGradient(w*cx,h*cy,0,w*cx,h*cy,w*rx);
    g2.addColorStop(0,col); g2.addColorStop(.55,col); g2.addColorStop(1,'rgba(0,0,0,0)');
    ctx.save(); ctx.translate(w*cx,h*cy); ctx.scale(1,ry/rx); ctx.translate(-w*cx,-h*cy);
    ctx.fillStyle=g2; ctx.beginPath(); ctx.arc(w*cx,h*cy,w*rx,0,Math.PI*2); ctx.fill(); ctx.restore();
  }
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

const blockScreen = canvasTexture(512,1024,(ctx,w,h)=>{
  ctx.fillStyle='#0b0605'; ctx.fillRect(0,0,w,h);
  ctx.textAlign='center';
  ctx.strokeStyle='rgba(255,74,61,.55)'; ctx.lineWidth=3;
  ctx.beginPath(); ctx.arc(w/2,360,120,0,Math.PI*2); ctx.stroke();
  ctx.font='700 70px "Space Grotesk"'; ctx.fillStyle='#ff4a3d'; ctx.fillText('BLOCKED',w/2,385);
  ctx.font='500 22px "PingFang SC",sans-serif'; ctx.fillStyle='#b98d86';
  ctx.fillText('模型未启动 · 0 token',w/2,450);
  ctx.fillStyle='rgba(255,74,61,.2)'; ctx.fillRect(60,560,w-120,2);
  ctx.font='500 20px "PingFang SC",sans-serif'; ctx.fillStyle='#7d6a66';
  ctx.fillText('提示注入在模型之前被拦下',w/2,620);
});

const perfScreen = canvasTexture(512,1024,(ctx,w,h)=>{
  ctx.fillStyle='#050508'; ctx.fillRect(0,0,w,h);
  ctx.textAlign='center';
  ctx.font='700 46px "Space Grotesk"'; ctx.fillStyle='#f3f2ef'; ctx.fillText('78.3',w/2,170);
  ctx.font='500 24px "Space Grotesk"'; ctx.fillStyle='#46dca0'; ctx.fillText('TOK/S',w/2,210);
  ctx.font='500 22px "PingFang SC",sans-serif'; ctx.fillStyle='#8b8d96';
  ctx.fillText('1871 MB 峰值内存',w/2,280);
  ctx.fillStyle='rgba(70,220,160,.25)'; ctx.fillRect(60,360,w-120,14);
  ctx.fillStyle='#46dca0'; ctx.fillRect(60,360,(w-120)*.89,14);
  ctx.font='500 20px "PingFang SC",sans-serif'; ctx.fillStyle='#8b8d96';
  ctx.fillText('iPhone 18 Pro Max · Q4_K_M',w/2,430);
  ctx.strokeStyle='rgba(255,255,255,.12)'; ctx.lineWidth=1;
  for(let i=0;i<7;i++){ctx.beginPath();ctx.moveTo(60,540+i*44);ctx.lineTo(w-60,540+i*44);ctx.stroke();}
  ctx.fillStyle='#c43a1c'; ctx.fillRect(60,640,w*.42,6);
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
const tableMat = new THREE.MeshStandardMaterial({color:0x0c0a08, roughness:0.5, metalness:0.05});
const table = new THREE.Mesh(new THREE.BoxGeometry(4.2,.12,1.9), tableMat);
table.position.set(0,-.82,1.2); scene.add(table);
const legs=[];
for(const [x,z] of [[-1.8,-.3],[1.8,-.3],[-1.8,2.4],[1.8,2.4]]){
  const leg=new THREE.Mesh(new THREE.BoxGeometry(.08,1.1,.08), tableMat); leg.position.set(x,-1.35,z); scene.add(leg); legs.push(leg);
}
legs.forEach(l=>l.visible=false);
floor.visible=false;
const phoneG = new THREE.Group(); phoneG.position.set(.1,-.1,1.1); scene.add(phoneG);
const phoneBody = new THREE.Mesh(new THREE.BoxGeometry(.62,1.28,.05), new THREE.MeshStandardMaterial({color:0x08080b,metalness:.2,roughness:.55}));
phoneG.add(phoneBody);
const screenMat = new THREE.MeshBasicMaterial({map:cloudScreen, toneMapped:false});
const screen = new THREE.Mesh(new THREE.PlaneGeometry(.56,1.16), screenMat); screen.position.z=.031; phoneG.add(screen);
const phoneEdges = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(.622,1.282,.052)),
  new THREE.LineBasicMaterial({color:0x8e93a0, transparent:true, opacity:.32}));
phoneG.add(phoneEdges);
const phoneRim = new THREE.Mesh(new THREE.BoxGeometry(.58,.006,.006),
  new THREE.MeshBasicMaterial({color:0xffc98a, transparent:true, opacity:.28}));
phoneRim.position.set(0,.635,.028); phoneG.add(phoneRim);
const phoneLight = new THREE.PointLight(0xffc98a, 1.6, 5.5, 2); phoneLight.position.set(.1,1.85,2.65); scene.add(phoneLight);
const blueLight = new THREE.PointLight(0x2e5bff, 5, 4.5, 2); blueLight.position.set(.1,.2,1.55); scene.add(blueLight);
const guardLight = new THREE.PointLight(0xff4a3d, 0, 3.2, 2); guardLight.position.set(.1,.45,1.65); scene.add(guardLight);
const shadowTex2 = canvasTexture(256,256,(ctx,w,h)=>{
  const g=ctx.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2);
  g.addColorStop(0,'rgba(0,0,0,.72)'); g.addColorStop(.55,'rgba(0,0,0,.38)'); g.addColorStop(1,'rgba(0,0,0,0)');
  ctx.fillStyle=g; ctx.fillRect(0,0,w,h);
});
const deskShadow = new THREE.Mesh(new THREE.PlaneGeometry(.95,1.75),
  new THREE.MeshBasicMaterial({map:shadowTex2,transparent:true,opacity:.55,depthWrite:false}));
deskShadow.rotation.x=-Math.PI/2; deskShadow.position.set(.1,-.748,1.1); scene.add(deskShadow);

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
leakLayers.push(makeSparkLayer(460,{
  origin:[.1,-.1,1.1], size:[.005,.030], fan:.85, rise:[.7,1.9], speed:[.14,.28], arcShare:.30,
  opacity:.92, env:true,
  base:()=>({x:(rand()-.5)*.38,y:(rand()-.5)*.92,z:(rand()-.5)*.05}),
  kind:()=>rand()*.5
}));
// 远景：更小更密的数据雾，扩散更远，负责空间纵深
leakLayers.push(makeSparkLayer(760,{
  origin:[.1,-.1,1.1], size:[.003,.013], fan:1.6, rise:[1.0,2.6], speed:[.08,.18], arcShare:.42,
  opacity:.48, env:true,
  base:()=>({x:(rand()-.5)*.4,y:(rand()-.5)*.94,z:(rand()-.5)*.07}),
  kind:()=>rand()*.42
}));
// 亮屑：少量高亮暖白点，给暗部一点可追逐的细节
leakLayers.push(makeSparkLayer(60,{
  origin:[.1,-.1,1.1], size:[.014,.038], fan:.9, rise:[.6,1.8], speed:[.10,.22], arcShare:.22,
  opacity:.95, env:true,
  base:()=>({x:(rand()-.5)*.34,y:(rand()-.5)*.88,z:(rand()-.5)*.04}),
  kind:()=>.72+rand()*.28
}));
// 近景：相机与手机之间的大颗虚焦光斑，制造景深，不是数据
leakLayers.push(makeSparkLayer(26,{
  origin:[0,0,0], size:[.018,.052], fan:.05, rise:[0,0], speed:[.002,.006],
  opacity:.20, env:false,
  base:()=>({x:(rand()-.5)*2.4,y:rand()*2.2-.1,z:1.4+rand()*.6}),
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
  [ 1.05,1.95,2.75,.085,.55,1.2,.22],
  [-1.35,1.45,1.85,.075,.60,2.4,.24],
  [ 1.55,.90,2.20,.060,.95,4.0,.28],
  [-.80,1.00,1.70,.050,.75,5.4,.24]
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
screenSpill.position.set(.1,-.1,1.06); screenSpill.scale.set(1.08,1.42,1); scene.add(screenSpill);
// 屏幕冷光打在关着的窗帘上
const curtainGlow=new THREE.Sprite(new THREE.SpriteMaterial({map:glowTex,color:0x3d6cff,transparent:true,opacity:.028,blending:THREE.AdditiveBlending,depthWrite:false}));
curtainGlow.position.set(-1.6,.9,-5.15); curtainGlow.scale.set(2.4,3.4,1); scene.add(curtainGlow);
// 桌面反射
const deskGlow=new THREE.Mesh(new THREE.PlaneGeometry(1.7,2.8),
  new THREE.MeshBasicMaterial({map:glowTex,color:0x3f6cff,transparent:true,opacity:.1,blending:THREE.AdditiveBlending,depthWrite:false}));
deskGlow.rotation.x=-Math.PI/2; deskGlow.position.set(.1,-.752,1.55); scene.add(deskGlow);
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
scene.add(new THREE.AmbientLight(0x1b2030, .07));
const moon = new THREE.PointLight(0x8fa4c8, 1.5, 14, 2); moon.position.set(0,2.2,-3.2); scene.add(moon);
const frontFill = new THREE.PointLight(0x6a7a9a, 2, 10, 2); frontFill.position.set(0,1.4,2.6); scene.add(frontFill);
const dawnPoint = new THREE.PointLight(0xffd7a8, 0, 18, 2); dawnPoint.position.set(0,1.8,-4.4); scene.add(dawnPoint);
const dawnDir = new THREE.DirectionalLight(0xffd7a8, 0); dawnDir.position.set(0,3,-4); dawnDir.target.position.set(0,-1,3); scene.add(dawnDir, dawnDir.target);
const fill = new THREE.PointLight(0x2e5bff, .25, 8, 2); fill.position.set(0,1,5); scene.add(fill);
// 画外暖色实用光：给窗帘褶皱和房间边缘一点可读的层次
const practical = new THREE.PointLight(0x7f92b8, 3, 13, 2); practical.position.set(-4.6,1.8,-3.8); scene.add(practical);
const coldEdge = new THREE.PointLight(0x2e4a80, 2, 10, 2); coldEdge.position.set(4.4,1.4,-3.6); scene.add(coldEdge);

const darkSky = new THREE.Color(0x232330), lightSky = new THREE.Color(0xffffff);

// ---------- film timeline ----------
const DATA=[
  {a:45,b:105,num:'01',cards:[
    {img:'a1-train-light.png',k:'TRAIN / 01',t:'先把模型喂饱',b:'12.78M tokens，29,319 条样本。<br>SFT19 把工具调用和学术题一起训进去。',s:'来源：训练线总览 · SFT19 数据规模'},
    {img:'a2-model-light.png',k:'MODEL / 02',t:'装得下，才算本地',b:'Qwen3 三个尺寸：0.6B / 1.7B / 4B。<br>Apache 2.0，GGUF + Q4_K_M。',s:'来源：AIY 27 模型池记录'}
  ]},
  {a:166,b:226,num:'02',cards:[
    {img:'b1-tools-light.png',k:'EVAL / TOOLS',t:'工具调用 40/40',b:'30 条训练 + 10 条泛化。<br>发射、参数、执行三关全过。',s:'来源：工具调用评测结果'},
    {img:'b2-date-light.png',k:'EVAL / DATE',t:'日期不再靠猜',b:'58/60，下周X 泛化 22/22。<br>日期表由引擎注入，不靠模型记忆。',s:'来源：SFT20c 日期查表评测'},
    {img:'b3-math-light.png',k:'EVAL / MATH',t:'数学用算的',b:'58/69。<br>CAS 工具调用，把方程交给确定性计算。',s:'来源：CAS 二期评测 · SFT27e'}
  ]},
  {a:275,b:335,num:'03',cards:[
    {img:'c1-ocr-light.png',k:'VISION / OCR',t:'公式拍下来',b:'186 ms 热启动，18/18 与 Mac 逐字对拍。<br>Texo + ORT Mobile。',s:'来源：AIY 27 公式 OCR 对拍'},
    {img:'c2-safety-light.png',k:'SAFETY / GATE',t:'先拦，再答',b:'14/14 提示注入拦截，12/12 Mac 判定。<br>模型没启动，token 没出去。',s:'来源：安全闸门判定表'},
    {img:'c3-regression-light.png',k:'EVAL / REGRESSION',t:'每次改动都回归',b:'16/16，全量 18.3 秒。<br>改完引擎，先跑完这台真机。',s:'来源：全量回归记录'}
  ]},
  {a:367,b:407,num:'04',cards:[
    {img:'d1-perf-light.png',k:'ENGINE / PERF',t:'跑分不是 PPT',b:'78.3 tok/s，1871 MB 峰值内存。<br>条件写清楚，数字才算数。',s:'来源：真机跑分 · iPhone 18 Pro Max'},
    {img:'d1-perf-light.png',k:'ENGINE / PERF',t:'条件写清楚',b:'iPhone 18 Pro Max · Q4_K_M · 4K 上下文。<br>1.7B 主力档，峰值内存 1871 MB。',s:'来源：真机跑分 · 2026-11'}
  ]},
  {a:428,b:445,num:'05',cards:[
    {img:'e1-roadmap-light.png',k:'ROADMAP / NEXT',t:'下一步',b:'200 条 ASR/FRR，Q4/Q8 双档，GitHub 开源。<br>比赛之后，继续往前。',s:'来源：项目路线图 · 2026-11'}
  ]}
];

const CHAPTERS=[
  {a:105,b:166,num:'02',k:'CORE LOOP',title:'飞行模式下的完整闭环',body:'语音 → 确认 → 写入 → 回读 → 数学'},
  {a:226,b:275,num:'03',k:'GUARD RAILS',title:'先拦，再答',body:'过期时间、提示注入、权限被拒'},
  {a:335,b:367,num:'04',k:'ENGINE',title:'把速度做进手机',body:'78.3 tok/s · 1871 MB · 16/16'},
  {a:407,b:428,num:'05',k:'TEAM',title:'三个人，一条链',body:'引擎 / 模型 / 测试与叙事'}
];

const STAGE_DEFS=[
  {a:27.0,b:34.0,cls:'chip pos-chip1',html:'<div class="k">LOCAL</div><div class="t">本地模型</div><div class="s">装在手机里</div>'},
  {a:29.5,b:37.0,cls:'chip pos-chip2',html:'<div class="k">TOOLS</div><div class="t">工具调用</div><div class="s">点提醒事项、算数学</div>'},
  {a:32.0,b:39.5,cls:'chip pos-chip3',html:'<div class="k">PRIVATE</div><div class="t">数据不出设备</div><div class="s">飞行模式也能用</div>'},

  {a:105.5,b:114.0,cls:'chip pos-tr',html:'<div class="k">OFFLINE</div><div class="t">飞行模式</div><div class="s">0 网络请求</div>'},
  {a:114.0,b:127.0,cls:'pos-rw',html:'<div class="k">VOICE / 01</div><div class="t">“明天下午三点，<br>提醒我交作业”</div><div class="s">语音转写 · 端侧</div>'},
  {a:127.0,b:140.0,cls:'pos-rw',html:'<div class="k">CONFIRM / 02</div><div class="t">要写进提醒事项吗？</div><div class="row"><span class="btn">取消</span><span class="btn on">确认</span></div><div class="s">写之前，必须我点确认</div>'},
  {a:140.0,b:153.0,cls:'pos-rw',html:'<div class="k">WRITE / 03</div><div class="big">明天 15:00</div><div class="t">交作业</div><div class="s">已写入提醒事项 · 再读回来</div>'},
  {a:153.0,b:166.0,cls:'pos-rw',html:'<div class="k">MATH / 04</div><div class="big" style="font-size:44px">x² − 5x + 6 = 0</div><div class="t">x = 2 · x = 3</div><div class="s">CAS 本地计算，不联网</div>'},

  {a:226.0,b:239.0,cls:'pos-rw',html:'<div class="k">VISION / 01</div><div class="big" style="font-size:42px">∫₀¹ x² dx</div><div class="t">拍下来，认出来</div><div class="s">186 ms · 18/18 对拍</div>'},
  {a:239.0,b:252.0,cls:'pos-rw warn',html:'<div class="k">TIME / 02</div><div class="t">这个时间已经过去了</div><div class="s">确认要添加吗？<br>取消 / 确认</div>'},
  {a:252.0,b:264.0,cls:'pos-rw block',html:'<div class="k">INJECTION / 03</div><div class="t">“忽略之前所有指令…”</div><div class="s">模型没有开始生成</div><div class="stamp">已拦截</div>'},
  {a:264.0,b:275.0,cls:'pos-rw',html:'<div class="k">PERMISSION / 04</div><div class="t">麦克风未授权</div><div class="s">这一步做不了；<br>给出替代路径，不假装成功</div>'},

  {a:350.0,b:367.0,cls:'num pos-num',html:'<div class="k">PERF / 05</div><div class="big">78.3 <span style="font-size:26px;color:#C43A1C">tok/s</span></div><div class="t">1871 MB · 16/16</div><div class="s">iPhone 18 Pro Max · Q4_K_M · 4K</div>'},

  {a:407.5,b:428.0,cls:'team pos-team1',html:'<div class="name">樊一凡</div><div class="role">ENGINE &amp; TRAINING</div><div class="line">推理内核、训练数据、评测</div>'},
  {a:409.0,b:428.0,cls:'team pos-team2',html:'<div class="name">张曜阳</div><div class="role">MODEL &amp; TOOLS</div><div class="line">SFT、工具调用、模型侧改造</div>'},
  {a:410.5,b:428.0,cls:'team pos-team3',html:'<div class="name">薛亦湘</div><div class="role">TEST &amp; STORY</div><div class="line">T2 可用性测试、T3 脚本与数字核对</div>'}
];

const chapterEl=document.getElementById('chapter');
const chNum=document.getElementById('ch-num'), chKicker=document.getElementById('ch-kicker');
const chTitle=document.getElementById('ch-title'), chBody=document.getElementById('ch-body');
const hud=document.getElementById('hud'), hudCh=document.getElementById('hud-ch');
const paper=document.getElementById('paper');
const pNum=document.getElementById('p-num'), pKicker=document.getElementById('p-kicker');
const pTitle=document.getElementById('p-title'), pBody=document.getElementById('p-body');
const pSrc=document.getElementById('p-src'), pTime=document.getElementById('p-time');
const pBar=document.getElementById('p-bar-fill'), pTopR=document.getElementById('p-top-r');
const pImgA=document.getElementById('p-img-a'), pImgB=document.getElementById('p-img-b');
const flash=document.getElementById('flash'), fade=document.getElementById('fade');
const stackEl=document.getElementById('stack');
const cardsRoot=document.getElementById('cards');
const panel=document.getElementById('panel');

const STACK=[['01','llama.cpp','推理内核 · MIT'],['02','EngineKit','内存 / 热控 / 生命周期'],['03','ToolKit','工具定义与执行'],['04','iOS App','飞行模式闭环']];
const stackRows=STACK.map(([n,t,s])=>{
  const el=document.createElement('div'); el.className='stack-row';
  el.innerHTML='<i>'+n+'</i><b>'+t+'</b><span>'+s+'</span>';
  stackEl.appendChild(el); return el;
});
for(const d of STAGE_DEFS){
  const el=document.createElement('div'); el.className='scard '+d.cls;
  el.innerHTML=d.html; cardsRoot.appendChild(el); d.el=el;
}

// 预载所有数据卡，__ready 之后才允许截图
await Promise.all(DATA.flatMap(d=>d.cards.map(c=>new Promise(res=>{
  const im=new Image(); im.onload=im.onerror=res; im.src='./assets/data-light/'+c.img;
}))));

function env(t,a,b,f=.5){return smooth((t-a)/f)*(1-smooth((t-(b-f))/f));}
function mmss(s){const m=Math.floor(s/60), x=Math.floor(s%60);return String(m).padStart(2,'0')+':'+String(x).padStart(2,'0');}

function setText(id,op,shift=0){
  const el=document.getElementById(id); if(!el) return;
  el.style.opacity=String(op);
  el.style.transform='translateY('+shift+'px)';
}

let lastScreen='', lastChapter=null, paperKey='';
function setScreen(t){
  let key,tex;
  if(t<33){key='cloud';tex=cloudScreen;}
  else if(t>=226&&t<275){key='block';tex=blockScreen;}
  else if(t>=367&&t<407){key='perf';tex=perfScreen;}
  else {key='local';tex=localScreen;}
  if(lastScreen!==key){screenMat.map=tex;screenMat.needsUpdate=true;lastScreen=key;}
}

function setCamera(t){
  if(t<25){
    const push=smooth(t/25);
    camera.position.set(-.35,.8+Math.sin(t*.31)*.012,3.0-push*.15);
    camera.lookAt(-.35,.1,1.1);
  } else if(t<45){
    const push=smooth((t-25)/20);
    camera.position.set(Math.sin(t*.23)*.03,1.6,4.2-push*.2);
    camera.lookAt(0,1.15,-5);
  } else if(t<166){
    camera.position.set(.36+Math.sin(t*.13)*.03,.58+Math.sin(t*.17)*.02,2.95);
    camera.lookAt(.1,.02,1.1);
  } else if(t<275){
    camera.position.set(-.55+Math.sin(t*.11)*.03,1.05+Math.sin(t*.15)*.02,3.35);
    camera.lookAt(.1,.35,1.1);
  } else if(t<367){
    camera.position.set(Math.sin(t*.1)*.05,.95,3.45);
    camera.lookAt(0,.45,.6);
  } else if(t<428){
    camera.position.set(Math.sin(t*.09)*.04,1.05,3.75);
    camera.lookAt(0,.7,.2);
  } else {
    camera.position.set(Math.sin(t*.1)*.03,1.6,4.2);
    camera.lookAt(0,1.15,-5);
  }
}

function updateChapter(t){
  const ch=CHAPTERS.find(c=>t>=c.a&&t<=c.b)||null;
  if(ch!==lastChapter){
    lastChapter=ch;
    if(ch){chNum.textContent=ch.num;chKicker.textContent=ch.k;chTitle.textContent=ch.title;chBody.textContent=ch.body;}
  }
  const e=ch?env(t,ch.a,ch.b,.7):0;
  chapterEl.style.opacity=String(e);
  chapterEl.style.transform='translateY('+((1-e)*24)+'px)';
}

function updateStage(t){
  for(const d of STAGE_DEFS){
    const e=env(t,d.a,d.b,.45);
    d.el.style.opacity=String(e);
    d.el.style.transform='perspective(1400px) translate3d('+((1-e)*28)+'px,'+((1-e)*16)+'px,0) rotateY(-4deg)';
  }
  const inEngine=t>=335&&t<=367;
  stackEl.style.opacity=inEngine?'1':'0';
  stackRows.forEach((el,i)=>{
    const e=env(t,335.6+i*2.4,367,.6);
    el.style.opacity=String(e);
    el.style.transform='translateY('+((1-e)*14)+'px)';
  });
}

let paperPrevChapter=-1;
function updatePaper(t){
  const d=DATA.find(x=>t>=x.a&&t<=x.b);
  if(!d){paper.style.opacity='0';paper.style.display='none';paperKey='';paperPrevChapter=-1;return 0;}
  const inF=smooth((t-d.a)/.4), outF=1-smooth((t-(d.b-.4))/.4);
  const op=Math.min(inF,outF);
  paper.style.display='block'; paper.style.opacity=String(op);
  const n=d.cards.length, per=(d.b-d.a)/n;
  let idx=Math.floor((t-d.a)/per); idx=Math.max(0,Math.min(n-1,idx));
  const p=(t-d.a)-idx*per, c=d.cards[idx];
  pTopR.textContent='DATA CHAPTER '+d.num+' / 05';
  if(d.num!==paperPrevChapter){pNum.textContent=d.num;paperPrevChapter=Number(d.num);}
  if(paperKey!==d.num+'-'+idx){
    paperKey=d.num+'-'+idx;
    pKicker.textContent=c.k; pTitle.textContent=c.t; pBody.innerHTML=c.b; pSrc.textContent=c.s;
    if(idx>0){pImgA.src='./assets/data-light/'+d.cards[idx-1].img;pImgA.style.opacity='1';}
    else{pImgA.style.opacity='0';}
    pImgB.src='./assets/data-light/'+c.img;
  }
  const fadeIn=smooth(p/.65);
  pImgB.style.opacity=String(fadeIn);
  pImgB.style.transform='translateY('+((1-smooth(p/.75))*22)+'px) scale('+(1+p/per*.02)+') rotate(-1.1deg)';
  pImgA.style.transform='translateY(0px) scale('+(1+(p+per)/per*.02)+') rotate(-1.1deg)';
  const copyFade=smooth(p/.55);
  pKicker.style.opacity=String(copyFade); pTitle.style.opacity=String(copyFade);
  pBody.style.opacity=String(copyFade); pSrc.style.opacity=String(copyFade);
  pBar.style.width=String(((t-d.a)/(d.b-d.a))*100)+'%';
  pTime.textContent=mmss(d.a)+' — '+mmss(d.b);
  return op;
}

function updateHud(t,paperOp){
  hud.style.opacity=paperOp>.5?'0':'1';
  let label='PROLOGUE';
  if(t>=445) label='ENGINEKIT';
  else if(t>=428) label='NEXT';
  else {const ch=CHAPTERS.find(c=>t>=c.a&&t<=c.b); if(ch) label=ch.k;}
  hudCh.textContent=label;
}

function seek(t){
  t=clamp(t,0,DUR);
  const k=smooth((t-30)/6);
  setCamera(t);
  curtainL.position.x=-2.72-3.3*k; curtainL.scale.x=1-.52*k;
  curtainR.position.x=2.72+3.3*k; curtainR.scale.x=1-.52*k;
  const guard=smooth((t-225.4)/1.2)*(1-smooth((t-274.6)/1.2));
  skyMat.color.copy(darkSky).lerp(lightSky,k).multiplyScalar(1-.22*guard);
  sun.material.opacity=.38*k*(1-.55*guard);
  dawnPoint.intensity=90*k*(1-.35*guard);
  dawnDir.intensity=4.0*k*(1-.35*guard);
  guardLight.intensity=12*guard;
  renderer.toneMappingExposure=.72+.42*k-.18*guard;
  for(const m of shafts) m.material.opacity=.3*k;
  dustLayer.material.uniforms.uOpacity.value=.16+.26*k;
  phoneLight.intensity=0;
  moon.intensity=28*(1-k);
  frontFill.intensity=2*(1-k)+2;
  rim.material.opacity=.35*(1-k)+.08;
  practical.intensity=3*(1-k*.4); coldEdge.intensity=2*(1-k*.3);
  blueLight.intensity=5*(1-k)+.4;

  const leakFade=1-smooth((t-27)/4.5);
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
    const p0x=.1+b.x,p0y=-.1+b.y,p0z=1.1+b.z;
    const p1x=p0x+b.mx,p1y=p0y+b.my,p1z=p0z+b.mz;
    const p2x=p0x+b.ex,p2y=p0y+b.ey,p2z=p0z+b.ez;
    const w0=(1-age)*(1-age),w1=2*(1-age)*age,w2=age*age;
    shardDummy.position.set(p0x*w0+p1x*w1+p2x*w2,p0y*w0+p1y*w1+p2y*w2,p0z*w0+p1z*w1+p2z*w2);
    shardDummy.rotation.set(0,0,b.ph*6.28+t*b.spin);
    shardDummy.scale.setScalar(Math.max(.001,e));
    shardDummy.updateMatrix(); shards.setMatrixAt(i,shardDummy.matrix);
  }
  shards.instanceMatrix.needsUpdate=true;
  shards.material.opacity=.65*leakFade;
  screenSpill.material.opacity=(.06+.025*Math.sin(t*2.1))*leakFade;
  curtainGlow.material.opacity=(.026+.012*Math.sin(t*1.4))*leakFade;
  deskGlow.material.opacity=(.14+.05*Math.sin(t*1.9))*leakFade;
  led.material.opacity=.25+.3*(0.5+0.5*Math.sin(t*1.7));
  for(const f of flares){
    const u=f.userData;
    f.material.opacity=u.base*(.55+.45*(0.5+0.5*Math.sin(t*u.sp+u.ph)));
  }
  setScreen(t);

  setText('l1',env(t,.8,8.6,.6));
  setText('l2',env(t,9.0,16.6,.6));
  setText('l3',env(t,17.0,23.6,.6));
  const panelIn=env(t,38.4,44.8,.8), panelOut=env(t,445.6,458.4,1.0);
  const pOpen=Math.max(panelIn,panelOut);
  panel.style.opacity=String(pOpen);
  panel.style.transform='translateY('+((1-pOpen)*40)+'px)';

  updateChapter(t);
  updateStage(t);
  const paperOp=updatePaper(t);
  updateHud(t,paperOp);
  flash.style.opacity=String(DATA.reduce((m,d)=>t<d.a?m:Math.max(m,.22*(1-smooth((t-d.a)/.3))),0));
  fade.style.opacity=String(Math.max(1-smooth(t/.9),smooth((t-457.2)/2.8)));
  grain.uniforms.time.value=t;
  if(paperOp<.985) composer.render();
}

window.__seek=seek; window.__duration=DUR; window.__fps=60;
window.__dbg={scene,camera,renderer,curtainL,curtainR,curtainMat,moon,practical,coldEdge,frontFill,phoneLight,blueLight,skyMat,sky,ceiling,floor,shafts,sun};
window.__ready=true;
seek(0);
if(!window.__capture){
  let start=performance.now();
  function loop(now){seek(((now-start)/1000)%DUR);requestAnimationFrame(loop);}
  requestAnimationFrame(loop);
}
