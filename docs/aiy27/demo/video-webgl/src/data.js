import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { RGBShiftShader } from 'three/addons/shaders/RGBShiftShader.js';

const W = 1920, H = 1080, DUR = 20;
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
renderer.setSize(W, H); renderer.setPixelRatio(1);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.95;
renderer.setClearColor(0x000000, 1);
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x000000, 0.012);
const camera = new THREE.PerspectiveCamera(50, W / H, 0.1, 200);
camera.position.set(0, 0.2, 10);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), 0.42, 0.55, 0.55));
const rgb = new ShaderPass(RGBShiftShader); rgb.uniforms.amount.value = 0.0012; composer.addPass(rgb);

const Grain = {
  uniforms: { tDiffuse: { value: null }, time: { value: 0 }, amount: { value: 0.055 }, vignette: { value: 0.9 } },
  vertexShader: `varying vec2 vUv; void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}`,
  fragmentShader: `uniform sampler2D tDiffuse;uniform float time,amount,vignette;varying vec2 vUv;
  float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
  void main(){vec4 c=texture2D(tDiffuse,vUv);float n=hash(vUv*vec2(1920.,1080.)+time*60.)-0.5;c.rgb+=n*amount;
  float d=distance(vUv,vec2(.5));c.rgb*=1.0-smoothstep(.3,.85,d)*vignette;gl_FragColor=c;}`
};
const grain = new ShaderPass(Grain); composer.addPass(grain);

const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const smooth = x => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
const rand = (() => { let s = 20261112; return () => { s = (s * 1103515245 + 12345) & 0x7fffffff; return s / 0x7fffffff; }; })();

const FILES = ['a1-train.png', 'b1-tools.png', 'd1-perf.png'];
let cards = [], group, glow;

function canvasTexture(w, h, draw) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

async function init() {
  await document.fonts.ready;
  const loader = new THREE.TextureLoader();
  const textures = await Promise.all(FILES.map(f => loader.loadAsync('./assets/data/' + f)));
  textures.forEach(t => { t.colorSpace = THREE.SRGBColorSpace; });
  group = new THREE.Group(); scene.add(group);
  for (let i = 0; i < FILES.length; i++) {
    const mat = new THREE.MeshBasicMaterial({ map: textures[i], transparent: true, opacity: 1, toneMapped: false });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(3.0, 4.0), mat);
    const edge = new THREE.LineSegments(
      new THREE.EdgesGeometry(mesh.geometry),
      new THREE.LineBasicMaterial({ color: 0x2e5bff, transparent: true, opacity: 0.5 })
    );
    mesh.add(edge);
    group.add(mesh);
    cards.push(mesh);
  }
  // 地面网格
  const grid = new THREE.GridHelper(60, 60, 0x2e5bff, 0x121218);
  grid.material.transparent = true; grid.material.opacity = 0.22;
  grid.position.y = -4.2; scene.add(grid);
  // 粒子
  const n = 1200, pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    pos[i*3] = (rand()-0.5)*50; pos[i*3+1] = (rand()-0.5)*30; pos[i*3+2] = -30 + rand()*40;
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos,3));
  const pts = new THREE.Points(g, new THREE.PointsMaterial({ color: 0x9db9ff, size: 0.03, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false }));
  scene.add(pts);
  // 光晕
  glow = new THREE.Sprite(new THREE.SpriteMaterial({
    map: canvasTexture(512,512,(ctx,w,h)=>{const gr=ctx.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2);gr.addColorStop(0,'rgba(120,160,255,.8)');gr.addColorStop(.5,'rgba(46,91,255,.2)');gr.addColorStop(1,'rgba(0,0,0,0)');ctx.fillStyle=gr;ctx.fillRect(0,0,w,h);}),
    color: 0x2e5bff, transparent: true, opacity: 0.35, blending: THREE.AdditiveBlending, depthWrite: false
  }));
  glow.scale.set(30, 30, 1); glow.position.set(0,0,-7); scene.add(glow);

  window.__seek = seek; window.__duration = DUR; window.__fps = 60; window.__ready = true;
  seek(0);
  let start = performance.now();
  function loop(now) {
    if (window.__capture) return;
    seek(((now - start) / 1000) % DUR);
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
}

function seek(t) {
  t = clamp(t, 0, DUR);
  const activeF = clamp((t - 0.4) / 6.5, 0, 2);
  for (let i = 0; i < cards.length; i++) {
    const d = i - activeF;
    const ad = Math.abs(d);
    const k = Math.exp(-ad * 1.6);
    cards[i].position.set(d * 3.8, 0.15 + Math.sin(t * 0.7 + i) * 0.04, -8.0 + 3.5 * k);
    cards[i].rotation.y = -d * 0.10;
    cards[i].scale.setScalar(1.5 - 0.24 * ad);
    cards[i].material.opacity = 0.28 + 0.72 * k;
    cards[i].visible = ad < 3.2;
    // edge opacity
    const edge = cards[i].children[0];
    if (edge) edge.material.opacity = 0.15 + 0.45 * k;
  }
  camera.position.x = Math.sin(t * 0.12) * 0.35;
  camera.position.y = 0.2 + Math.sin(t * 0.4) * 0.05;
  camera.position.z = 7.6 - 0.4 * Math.sin(t * 0.25);
  camera.lookAt(0, 0, -5.0);
  if (glow) glow.material.opacity = 0.22 + 0.12 * Math.sin(t * 1.2) ** 2;
  grain.uniforms.time.value = t;
  const fade = document.getElementById('fade');
  fade.style.opacity = String(clamp((t - 19.0) / 0.9, 0, 1));
  composer.render();
}

init();
