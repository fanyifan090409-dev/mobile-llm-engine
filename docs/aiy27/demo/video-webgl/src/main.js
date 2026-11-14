import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { RGBShiftShader } from 'three/addons/shaders/RGBShiftShader.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

const W = 1920, H = 1080;
const DURATION = 20;
const FPS = 30;

const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: 'high-performance' });
renderer.setSize(W, H);
renderer.setPixelRatio(1);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.78;
renderer.setClearColor(0x000000, 1);
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x000000, 0.008);

const camera = new THREE.PerspectiveCamera(58, W / H, 0.1, 300);
camera.position.set(0, 0, 24);

const ambient = new THREE.AmbientLight(0xffffff, 0.55);
scene.add(ambient);
const key = new THREE.DirectionalLight(0xffffff, 2.2);
key.position.set(4, 6, 9);
scene.add(key);
const blue = new THREE.PointLight(0x2e5bff, 120, 30, 2);
blue.position.set(0, 0.5, 3);
scene.add(blue);
const rim = new THREE.PointLight(0x9db9ff, 40, 20, 2);
rim.position.set(0, -2, 4);
scene.add(rim);

// ---------- post ----------
const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(W, H), 0.38, 0.5, 0.82);
composer.addPass(bloom);
const rgb = new ShaderPass(RGBShiftShader);
rgb.uniforms.amount.value = 0.0018;
composer.addPass(rgb);

const GrainShader = {
  uniforms: { tDiffuse: { value: null }, time: { value: 0 }, amount: { value: 0.065 }, vignette: { value: 0.85 } },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform float time; uniform float amount; uniform float vignette;
    varying vec2 vUv;
    float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
    void main(){
      vec4 c = texture2D(tDiffuse, vUv);
      float n = hash(vUv * vec2(1920.0, 1080.0) + time * 60.0) - 0.5;
      c.rgb += n * amount;
      float d = distance(vUv, vec2(0.5));
      float v = 1.0 - smoothstep(0.32, 0.86, d) * vignette;
      c.rgb *= v;
      gl_FragColor = c;
    }`
};
const grain = new ShaderPass(GrainShader);
composer.addPass(grain);

// ---------- helpers ----------
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const smooth = x => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
const mix = (a, b, x) => a + (b - a) * clamp(x, 0, 1);

function mulberry32(a) {
  return function () {
    a |= 0; a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}
const rand = mulberry32(20261112);

function canvasTexture(w, h, draw) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const ctx = c.getContext('2d');
  draw(ctx, w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  t.needsUpdate = true;
  return t;
}

function radialTexture() {
  return canvasTexture(512, 512, (ctx, w, h) => {
    const g = ctx.createRadialGradient(w/2, h/2, 0, w/2, h/2, w/2);
    g.addColorStop(0, 'rgba(255,255,255,1)');
    g.addColorStop(0.18, 'rgba(120,160,255,.9)');
    g.addColorStop(0.55, 'rgba(46,91,255,.25)');
    g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0,0,w,h);
  });
}

function wordmarkTexture() {
  return canvasTexture(2048, 512, (ctx, w, h) => {
    ctx.clearRect(0, 0, w, h);
    ctx.textBaseline = 'middle';
    ctx.font = '700 290px "Space Grotesk"';
    const a = 'Engine', b = 'Kit';
    const wa = ctx.measureText(a).width;
    const wb = ctx.measureText(b).width;
    const x = (w - wa - wb) / 2;
    ctx.shadowColor = 'rgba(46,91,255,.85)';
    ctx.shadowBlur = 55;
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText(a, x, h / 2);
    ctx.fillStyle = '#2e5bff';
    ctx.fillText(b, x + wa, h / 2);
    ctx.shadowBlur = 0;
  });
}

function titleTexture() {
  return canvasTexture(2048, 640, (ctx, w, h) => {
    ctx.clearRect(0, 0, w, h);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = '700 150px "PingFang SC", "Hiragino Sans GB", sans-serif';
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText('把 AI 装进口袋', w / 2, 200);
    ctx.font = '600 62px "PingFang SC", "Hiragino Sans GB", sans-serif';
    ctx.fillStyle = '#9db9ff';
    ctx.fillText('推理、工具、确认，全在一台手机里', w / 2, 360);
    ctx.font = '700 90px "Space Grotesk"';
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText('EngineKit', w / 2, 510);
  });
}

function numberTexture(main, unit, sub) {
  return canvasTexture(1024, 512, (ctx, w, h) => {
    ctx.clearRect(0, 0, w, h);
    ctx.textAlign = 'left';
    ctx.textBaseline = 'alphabetic';
    ctx.font = '700 280px "Space Grotesk"';
    ctx.shadowColor = 'rgba(46,91,255,.8)';
    ctx.shadowBlur = 40;
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText(main, 40, 330);
    ctx.shadowBlur = 0;
    ctx.font = '700 72px "Space Grotesk"';
    ctx.fillStyle = '#2e5bff';
    ctx.fillText(unit, 44, 410);
    ctx.font = '500 28px "PingFang SC", sans-serif';
    ctx.fillStyle = '#8b8d96';
    ctx.fillText(sub, 44, 466);
  });
}

function layerTexture(name, sub) {
  return canvasTexture(1024, 256, (ctx, w, h) => {
    ctx.clearRect(0, 0, w, h);
    ctx.textBaseline = 'middle';
    ctx.font = '700 86px "PingFang SC", "Hiragino Sans GB", sans-serif';
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText(name, 40, 100);
    ctx.font = '600 32px "Space Grotesk"';
    ctx.fillStyle = '#8b8d96';
    ctx.fillText(sub, 44, 176);
  });
}

function phoneScreenTexture() {
  return canvasTexture(1024, 2048, (ctx, w, h) => {
    ctx.fillStyle = '#050508'; ctx.fillRect(0, 0, w, h);
    ctx.textAlign = 'center';
    ctx.font = '700 72px "Space Grotesk"';
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText('EngineKit', w/2, 170);
    ctx.font = '500 38px "PingFang SC", sans-serif';
    ctx.fillStyle = '#8b8d96';
    ctx.fillText('设备跑分', w/2, 240);
    const cx = w/2, cy = 760, r = 260;
    ctx.lineWidth = 26;
    ctx.strokeStyle = 'rgba(70,220,160,.25)';
    ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI*2); ctx.stroke();
    ctx.strokeStyle = '#46dca0';
    ctx.beginPath(); ctx.arc(cx, cy, r, -Math.PI*0.72, Math.PI*0.9); ctx.stroke();
    ctx.font = '700 230px "Space Grotesk"';
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText('89', cx, cy + 82);
    ctx.font = '500 34px "PingFang SC", sans-serif';
    ctx.fillStyle = '#8b8d96';
    ctx.fillText('设备分', cx, cy + 150);
    ctx.font = '700 54px "PingFang SC", sans-serif';
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText('强 · 80–100', cx, 1140);
    ctx.font = '500 32px "PingFang SC", sans-serif';
    ctx.fillStyle = '#8b8d96';
    ctx.fillText('基于 Q4_K_M · 4K', cx, 1200);
    ctx.textAlign = 'left';
    ctx.font = '700 46px "Space Grotesk"';
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText('78.3', 90, 1450);
    ctx.font = '500 30px "PingFang SC", sans-serif';
    ctx.fillStyle = '#8b8d96';
    ctx.fillText('tok/s', 240, 1450);
    ctx.fillText('1871 MB 峰值', 90, 1520);
    ctx.strokeStyle = 'rgba(255,255,255,.12)';
    ctx.lineWidth = 2;
    ctx.strokeRect(70, 1380, w-140, 190);
    ctx.font = '500 28px "PingFang SC", sans-serif';
    ctx.fillStyle = '#9db9ff';
    ctx.fillText('本机推理 · 0 上传', 90, 1650);
  });
}

function layerCardTexture(name, sub) {
  return canvasTexture(1200, 300, (ctx, w, h) => {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = 'rgba(8,8,12,.92)';
    ctx.strokeStyle = 'rgba(46,91,255,.85)';
    ctx.lineWidth = 4;
    const r = 34;
    ctx.beginPath();
    ctx.roundRect(4, 4, w-8, h-8, r);
    ctx.fill(); ctx.stroke();
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.font = '700 100px "PingFang SC", "Hiragino Sans GB", sans-serif';
    ctx.fillStyle = '#f3f2ef';
    ctx.fillText(name, 56, 118);
    ctx.font = '600 36px "Space Grotesk"';
    ctx.fillStyle = '#8b8d96';
    ctx.fillText(sub, 58, 208);
  });
}

function setOpacity(group, opacity) {
  group.visible = opacity > 0.005;
  group.traverse(o => {
    if (!o.material) return;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    mats.forEach(m => {
      m.transparent = true;
      m.opacity = opacity;
      m.depthWrite = opacity > 0.97;
    });
  });
}

// ---------- assets ----------
const POSTERS = [
  'enginekit-cover.jpg', 'toolkit-cover.jpg', 'date-cover.jpg', 'math-cover.jpg',
  'ocr-cover.jpg', 'safety-cover.jpg', 'ios-cover.jpg', 'enginekit-detail.jpg',
  'toolkit-detail.jpg', 'date-detail.jpg', 'math-detail.jpg', 'ocr-detail.jpg',
  'safety-detail.jpg', 'ios-detail.jpg'
];

let posterTextures = [];
let enginekitTexture = null;
let tunnelGroup, wallGroup, phoneGroup, layerGroup, numberGroup, titleGroup;
let coreSprite, dataGlow, speedItems = [];
let tunnelItems = [];
let wallItems = [];
let numberItems = [];
let wordmarkMesh, titleMesh, blueLine, phoneScreen, phoneBody;
let layerItems = [];
let wordmarkO = 0, numberO = 0;

async function loadAssets() {
  await document.fonts.load('700 290px "Space Grotesk"');
  await document.fonts.ready;
  const loader = new THREE.TextureLoader();
  posterTextures = await Promise.all(POSTERS.map(n => loader.loadAsync('./assets/posters/' + n)));
  posterTextures.forEach(t => {
    t.colorSpace = THREE.SRGBColorSpace;
    t.minFilter = THREE.LinearFilter;
    t.magFilter = THREE.LinearFilter;
  });
  enginekitTexture = posterTextures[0].clone();
  enginekitTexture.wrapS = enginekitTexture.wrapT = THREE.ClampToEdgeWrapping;
  enginekitTexture.repeat.set(0.688, 1);
  enginekitTexture.offset.set(0.156, 0);
  enginekitTexture.needsUpdate = true;
}

// ---------- scene ----------
function buildTunnel() {
  tunnelGroup = new THREE.Group();
  scene.add(tunnelGroup);
  const geo = new THREE.PlaneGeometry(2.7, 4.05);
  for (let i = 0; i < 150; i++) {
    const tex = posterTextures[i % posterTextures.length];
    const mat = new THREE.MeshBasicMaterial({
      map: tex, color: 0x9a9a9a, side: THREE.DoubleSide, transparent: true, opacity: 1,
      depthWrite: false, toneMapped: true
    });
    const mesh = new THREE.Mesh(geo, mat);
    const angle = i * 0.618 + rand() * 0.35;
    const radius = 6.2 + rand() * 2.4;
    const baseZ = -70 + (i / 150) * 92 + rand() * 0.6;
    mesh.position.set(Math.cos(angle) * radius, Math.sin(angle) * radius * 0.72, baseZ);
    mesh.lookAt(0, mesh.position.y * 0.15, baseZ);
    mesh.rotation.z = (rand() - 0.5) * 0.22;
    tunnelGroup.add(mesh);
    tunnelItems.push({ mesh, baseZ, speed: 3.4 + rand() * 1.4 });
  }
  coreSprite = new THREE.Sprite(new THREE.SpriteMaterial({
    map: radialTexture(), color: 0x7fa2ff, transparent: true, opacity: 0,
    blending: THREE.AdditiveBlending, depthWrite: false
  }));
  coreSprite.position.set(0, 0, -55);
  coreSprite.scale.set(28, 28, 1);
  scene.add(coreSprite);

  const lineGeo = new THREE.BoxGeometry(0.018, 0.018, 2.2);
  for (let i = 0; i < 90; i++) {
    const mat = new THREE.MeshBasicMaterial({
      color: i % 4 === 0 ? 0xffffff : 0x9db9ff, transparent: true, opacity: 0,
      blending: THREE.AdditiveBlending, depthWrite: false
    });
    const mesh = new THREE.Mesh(lineGeo, mat);
    const a = rand() * Math.PI * 2;
    const r = 2.8 + rand() * 6.0;
    const baseZ = -70 + rand() * 92;
    mesh.position.set(Math.cos(a) * r, Math.sin(a) * r * 0.72, baseZ);
    scene.add(mesh);
    speedItems.push({ mesh, baseZ, speed: 9 + rand() * 7 });
  }
}

function buildWall() {
  wallGroup = new THREE.Group();
  scene.add(wallGroup);
  const geo = new THREE.PlaneGeometry(2.1, 3.15);
  for (let gy = -3; gy <= 3; gy++) {
    for (let gx = -4; gx <= 4; gx++) {
      const tex = posterTextures[(gx + 4 + (gy + 3) * 9) % posterTextures.length];
      const mat = new THREE.MeshBasicMaterial({
        map: tex, color: 0x9a9a9a, transparent: true, opacity: 0, depthWrite: false, toneMapped: true
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.set(gx * 2.35, gy * 3.35, -14 - Math.abs(gx) * 0.15);
      mesh.rotation.z = (gx * 0.01) + (gy * 0.008);
      wallGroup.add(mesh);
      wallItems.push({ mesh, baseY: mesh.position.y, baseZ: mesh.position.z, phase: gx * 0.6 + gy * 0.4 });
    }
  }
  wordmarkMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(18.0, 4.5),
    new THREE.MeshBasicMaterial({ map: wordmarkTexture(), transparent: true, opacity: 0, depthWrite: false, toneMapped: false })
  );
  wordmarkMesh.position.set(0, 1.2, -12.0);
  scene.add(wordmarkMesh);
  blueLine = new THREE.Mesh(
    new THREE.PlaneGeometry(9.5, 0.04),
    new THREE.MeshBasicMaterial({ color: 0x2e5bff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false })
  );
  blueLine.position.set(0, -0.8, -11.9);
  scene.add(blueLine);
}

function buildPhone() {
  phoneGroup = new THREE.Group();
  phoneGroup.position.set(0, -0.3, -3.5);
  phoneGroup.scale.set(1.7, 1.7, 1.7);
  scene.add(phoneGroup);

  phoneBody = new THREE.Mesh(
    new RoundedBoxGeometry(2.2, 4.6, 0.22, 10, 0.18),
    new THREE.MeshStandardMaterial({ color: 0x0a0a10, metalness: 0.85, roughness: 0.25, transparent: true })
  );
  phoneGroup.add(phoneBody);
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(phoneBody.geometry, 30),
    new THREE.LineBasicMaterial({ color: 0x2e5bff, transparent: true, opacity: 0.55 })
  );
  phoneGroup.add(edges);
  const glow = new THREE.Sprite(new THREE.SpriteMaterial({
    map: radialTexture(), color: 0x2e5bff, transparent: true, opacity: 0.35,
    blending: THREE.AdditiveBlending, depthWrite: false
  }));
  glow.scale.set(9, 9, 1);
  glow.position.set(0, 0, -0.6);
  phoneGroup.add(glow);

  phoneScreen = new THREE.Mesh(
    new THREE.PlaneGeometry(2.0, 4.36),
    new THREE.MeshBasicMaterial({ map: phoneScreenTexture(), toneMapped: true, transparent: true })
  );
  phoneScreen.position.z = 0.12;
  phoneGroup.add(phoneScreen);

  const island = new THREE.Mesh(
    new RoundedBoxGeometry(0.5, 0.12, 0.03, 6, 0.05),
    new THREE.MeshBasicMaterial({ color: 0x000000 })
  );
  island.position.set(0, 2.0, 0.14);
  phoneGroup.add(island);

  layerGroup = new THREE.Group();
  layerGroup.position.copy(phoneGroup.position);
  layerGroup.scale.set(1.0, 1.0, 1.0);
  scene.add(layerGroup);
  const layerNames = [
    ['模型', 'MODEL · 1.7B'],
    ['工具', 'TOOLS · JSON SCHEMA'],
    ['确认', 'CONFIRM · HUMAN IN THE LOOP']
  ];
  layerItems = [];
  for (let i = 0; i < 3; i++) {
    const g = new THREE.Group();
    const panel = new THREE.Mesh(
      new THREE.PlaneGeometry(2.7, 0.675),
      new THREE.MeshBasicMaterial({ map: layerCardTexture(layerNames[i][0], layerNames[i][1]), transparent: true, opacity: 0, depthWrite: false, toneMapped: false })
    );
    g.add(panel);
    const y = 1.2 - i * 1.2;
    g.position.set(0, y, -0.25);
    layerGroup.add(g);
    layerItems.push({ group: g, panel, label: panel, baseY: y });
  }
}

function buildNumbers() {
  const data = [
    ['78.3', 'tok/s', 'iPhone 18 Pro Max · 1.7B Q4_K_M · 4K', -3.0, 0.8, -11],
    ['1871', 'MB', '峰值内存 · 设备分 89', 3.2, -0.2, -13],
    ['16/16', 'checks', '13 个功能场景 + 3 项语音', -1.2, -2.0, -15]
  ];
  numberGroup = new THREE.Group();
  scene.add(numberGroup);
  dataGlow = new THREE.Sprite(new THREE.SpriteMaterial({ map: radialTexture(), color: 0x2e5bff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false }));
  dataGlow.position.set(0, 0, -8);
  dataGlow.scale.set(22, 22, 1);
  scene.add(dataGlow);
  for (const [main, unit, sub, x, y, z] of data) {
    const mesh = new THREE.Mesh(
      new THREE.PlaneGeometry(3.8, 1.9),
      new THREE.MeshBasicMaterial({ map: numberTexture(main, unit, sub), transparent: true, opacity: 0, depthWrite: false, toneMapped: false })
    );
    mesh.position.set(x, y, z);
    numberGroup.add(mesh);
    numberItems.push({ mesh, base: new THREE.Vector3(x, y, z) });
  }
}

function buildTitle() {
  titleGroup = new THREE.Group();
  scene.add(titleGroup);
  titleMesh = new THREE.Mesh(
    new THREE.PlaneGeometry(12.0, 3.8),
    new THREE.MeshBasicMaterial({ map: titleTexture(), transparent: true, opacity: 0, depthWrite: false, toneMapped: false })
  );
  titleMesh.position.set(0, 0.5, -6.0);
  titleGroup.add(titleMesh);
  const under = new THREE.Mesh(
    new THREE.PlaneGeometry(5.2, 0.035),
    new THREE.MeshBasicMaterial({ color: 0x2e5bff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false })
  );
  under.position.set(0, -1.5, -5.9);
  titleGroup.add(under);
  titleGroup.userData.line = under;
}

function buildParticles() {
  const n = 1600;
  const geo = new THREE.BufferGeometry();
  const pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const r = 8 + rand() * 42;
    const a = rand() * Math.PI * 2;
    pos[i * 3] = Math.cos(a) * r;
    pos[i * 3 + 1] = (rand() - 0.5) * 32;
    pos[i * 3 + 2] = (rand() - 0.5) * 90;
  }
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const mat = new THREE.PointsMaterial({
    color: 0x9db9ff, size: 0.035, transparent: true, opacity: 0.5,
    blending: THREE.AdditiveBlending, depthWrite: false
  });
  const points = new THREE.Points(geo, mat);
  scene.add(points);
}

// ---------- timeline ----------
function seek(t) {
  t = clamp(t, 0, DURATION);

  // camera shots
  let cx = 0, cy = 0, cz = 18, tx = 0, ty = 0, tz = -8;
  if (t < 4.5) {
    cz = mix(18, 1.0, smooth(t / 4.5));
    cy = Math.sin(t * 0.7) * 0.16;
    tz = -12;
  } else if (t < 7.0) {
    cz = mix(1.0, 10.5, smooth((t - 4.5) / 2.5));
    tz = -11;
  } else if (t < 12.5) {
    cz = mix(7.6, 7.1, smooth((t - 7.0) / 5.5));
    cx = Math.sin((t - 7.0) * 0.55) * 0.9;
    cy = 0.15;
    tz = -3.5;
    ty = -0.2;
  } else if (t < 16.5) {
    cz = mix(8.4, 0.8, smooth((t - 12.5) / 4.0));
    tz = -3.5;
  } else {
    cz = mix(0.8, 7.0, smooth((t - 16.5) / 3.5));
    tz = -6;
    ty = 0.2;
  }
  camera.position.set(cx, cy, cz);
  camera.lookAt(tx, ty, tz);
  if (t < 4.5) camera.rotateZ(Math.sin(t * 1.8) * 0.035 * (1 - smooth((t - 3.2) / 1.2)));

  // tunnel
  const tunnelO = 1 - smooth((t - 4.0) / 1.4);
  setOpacity(tunnelGroup, tunnelO);
  for (let i = 0; i < tunnelItems.length; i++) {
    const it = tunnelItems[i];
    const z = -70 + ((it.baseZ + 70 + t * it.speed) % 92);
    it.mesh.position.z = z;
    it.mesh.rotation.z += 0.0001;
    if (tunnelO > 0.005) {
      it.mesh.material.opacity = tunnelO * (0.55 + 0.45 * Math.sin(i * 0.8 + t * 2) ** 2);
    }
  }

  if (coreSprite) {
    coreSprite.material.opacity = tunnelO * 0.55;
    coreSprite.visible = tunnelO > 0.01;
  }
  for (const it of speedItems) {
    const z = -70 + ((it.baseZ + 70 + t * it.speed) % 92);
    it.mesh.position.z = z;
    it.mesh.material.opacity = tunnelO * 0.45;
    it.mesh.visible = tunnelO > 0.01;
  }

  // wall
  let wallO;
  if (t < 4.2) wallO = 0;
  else if (t < 6.5) wallO = smooth((t - 4.2) / 1.2);
  else if (t < 12.5) wallO = 0.18;
  else if (t < 16.0) wallO = 0;
  else wallO = 0.45 * smooth((t - 16.0) / 1.2);
  for (let i = 0; i < wallItems.length; i++) {
    const it = wallItems[i];
    it.mesh.position.y = it.baseY + Math.sin(t * 0.7 + it.phase) * 0.12;
    it.mesh.position.z = it.baseZ + Math.cos(t * 0.5 + it.phase) * 0.18;
    it.mesh.rotation.y = Math.sin(t * 0.35 + it.phase) * 0.08;
  }
  setOpacity(wallGroup, wallO);
  wordmarkO = smooth((t - 1.7) / 0.8) * (1 - smooth((t - 4.2) / 0.5));
  if (wordmarkMesh) wordmarkMesh.material.opacity = wordmarkO;
  if (blueLine) blueLine.material.opacity = wordmarkO * 0.9;
  if (wordmarkMesh) {
    const s = mix(0.92, 1.0, smooth((t - 4.6) / 1.2));
    wordmarkMesh.scale.set(s, s, 1);
  }

  // phone
  const phoneO = smooth((t - 6.1) / 0.9) * (1 - smooth((t - 12.0) / 0.7));
  setOpacity(phoneGroup, phoneO);
  const ph = phoneGroup;
  ph.rotation.y = Math.sin(t * 0.45) * 0.14;
  ph.rotation.x = Math.sin(t * 0.33) * 0.04;
  ph.position.y = -0.3 + Math.sin(t * 0.9) * 0.04;

  // layers
  const sep = smooth((t - 7.3) / 1.2) * (1 - smooth((t - 11.4) / 0.7));
  for (let i = 0; i < layerItems.length; i++) {
    const it = layerItems[i];
    const side = i === 1 ? 0 : (i === 0 ? -1 : 1);
    const targetX = side * 2.2;
    const targetY = it.baseY + (i === 1 ? 0.1 : (i === 0 ? 1.1 : -1.1));
    it.group.position.x = mix(0, targetX, sep);
    it.group.position.y = mix(it.baseY, targetY, sep);
    it.group.position.z = mix(-0.25, 0.7, sep);
    it.group.rotation.y = mix(0, side * 0.18, sep);
    const lo = smooth((t - 7.3) / 0.8) * (1 - smooth((t - 12.2) / 0.4));
    it.panel.material.opacity = lo;
    it.group.visible = lo > 0.01;
  }
  layerGroup.visible = sep > 0.01 || (t > 7.0 && t < 12.5);

  // numbers
  const numO = smooth((t - 12.5) / 0.5) * (1 - smooth((t - 16.2) / 0.5));
  numberO = numO;
  if (dataGlow) dataGlow.material.opacity = numO * 0.16;
  for (let i = 0; i < numberItems.length; i++) {
    const it = numberItems[i];
    const p = clamp((t - 12.5) / 4.0, 0, 1);
    const z = it.base.z + p * 16;
    it.mesh.position.set(it.base.x * (1 - p * 0.5), it.base.y + Math.sin(p * 3 + i) * 0.2, z);
    it.mesh.rotation.y = Math.sin(p * 2 + i) * 0.12;
    it.mesh.material.opacity = numO;
    it.mesh.visible = numO > 0.01;
  }

  // title
  const titleO = smooth((t - 16.0) / 0.9);
  if (titleMesh) titleMesh.material.opacity = titleO;
  if (titleGroup.userData.line) {
    const line = titleGroup.userData.line;
    line.material.opacity = titleO;
    line.scale.x = mix(0.02, 1, smooth((t - 16.1) / 1.2));
  }
  titleGroup.visible = titleO > 0.01;

  // flash / fade
  const flashEl = document.getElementById('flash');
  const fadeEl = document.getElementById('fade');
  const hit = (a, b = 0.16) => (t >= a && t < a + b ? (1 - (t - a) / b) : 0);
  flashEl.style.opacity = String(0.28 * Math.max(hit(3.1), hit(7.0), hit(12.6), hit(16.1)));
  fadeEl.style.opacity = String(clamp((t - 19.1) / 0.9, 0, 1));

  grain.uniforms.time.value = t;
  rgb.uniforms.amount.value = 0.0015 + 0.0025 * Math.max(hit(3.1), hit(7.0), hit(12.6), hit(16.1));
  composer.render();
  window.__time = t;
}

// ---------- boot ----------
(async () => {
  await loadAssets();
  buildTunnel();
  buildWall();
  buildPhone();
  buildNumbers();
  buildTitle();
  buildParticles();
  seek(0);
  window.__ready = true;
  window.__duration = DURATION;
  window.__fps = FPS;
  window.__seek = seek;
  let start = performance.now();
  function loop(now) {
    if (window.__capture) return;
    const t = ((now - start) / 1000) % DURATION;
    seek(t);
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);
})();
