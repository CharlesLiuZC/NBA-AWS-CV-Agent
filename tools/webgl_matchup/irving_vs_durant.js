import * as THREE from 'three';
import { GLTFLoader } from './vendor/loaders/GLTFLoader.js';
import { OrbitControls } from './vendor/OrbitControls.js';
import { MeshoptDecoder } from './vendor/meshopt_decoder.module.js';

/* 替换槽：欧文动作段 / 篮筐资产 / 比赛轨迹到位时只改这里 */
const CONFIG = {
  courtUrl: '../../artifacts/nba_web_environment_v1/court_web.glb',
  ballUrl: '../../artifacts/nba_web_environment_v1/ball_web.glb',
  durantClipUrl: '../../artifacts/durant_web_v6/assets/clip_03.glb',
  irvingClipUrl: '../../artifacts/irving_v1/irving_clip_05.glb', // clip_05=cheer 前4s双手高举=举臂干扰帧
  hoopUrl: '../../artifacts/hoop_v1/hoop_web.glb',
  hoopYawDeg: 0,            // 篮筐朝向微调(截图核验后定 0/90/180/270)
  irvingFreezeLocal: 1.0,   // 欧文定格时刻(秒, cheer举手段)
  rimCenter: new THREE.Vector3(0, 3.048, 12.7254),
  durantAnchor: new THREE.Vector3(0, 0, 5.2),
  irvingAnchor: new THREE.Vector3(0, 0, 6.75),
  g: 9.81,
};

const $ = s => document.querySelector(s);
const root = $('#viewport');
const loader = new GLTFLoader();
loader.setMeshoptDecoder(MeshoptDecoder);
let scene, renderer, camera, controls;
let durant, ball, annotations, labels = [];
let playing = false, previewTime = 0, previousWallTime = null;
const state = { ready: false, tPeak: null, tFreeze: null, release: null, velocity: null, metrics: {}, errors: [] };

/* ---------- 场景 ---------- */
function initScene() {
  renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  root.prepend(renderer.domElement);
  scene = new THREE.Scene();
  scene.background = new THREE.Color('#e9eeeb');
  scene.fog = new THREE.Fog('#e9eeeb', 26, 80);
  camera = new THREE.PerspectiveCamera(34, 1, 0.05, 200);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.maxPolarAngle = Math.PI * 0.495;
  controls.minDistance = 0.5;
  controls.maxDistance = 70;
  scene.add(new THREE.HemisphereLight(0xf0f5ff, 0x8e9b94, 2.4));
  const key = new THREE.DirectionalLight(0xfff4e8, 3.2); key.position.set(-5, 9, 4); scene.add(key);
  const rim2 = new THREE.DirectionalLight(0xdde8ff, 1.1); rim2.position.set(6, 6, -5); scene.add(rim2);
  setView('hero');
  new ResizeObserver(resize).observe(root); resize();
}

function resize() {
  renderer.setSize(root.clientWidth, root.clientHeight);
  camera.aspect = root.clientWidth / root.clientHeight;
  camera.updateProjectionMatrix();
}

const VIEWS = {
  hero() { controls.target.set(0.2, 1.75, 7.0); camera.position.set(-6.2, 2.05, 2.3); },
  side() { controls.target.set(0, 1.9, 8.4); camera.position.set(14.5, 2.3, 8.4); },
  top() { controls.target.set(0, 0, 7.4); camera.position.set(0, 15.5, 7.4); },
  rim() { controls.target.set(0, 2.5, 8.0); camera.position.set(0, 2.6, 15.6); },
};
function setView(name) { VIEWS[name](); controls.update(); for (const id of ['hero','side','top','rim']) $(`#v-${id}`).setAttribute('aria-pressed', id === name); }

/* ---------- HTML 标注(投影式) ---------- */
function addLabel(html, pos, cls = '') {
  const el = document.createElement('div');
  el.className = `lbl ${cls}`;
  el.innerHTML = html;
  root.appendChild(el);
  labels.push({ el, pos });
  return el;
}
function updateLabels() {
  const w = root.clientWidth, h = root.clientHeight;
  for (const { el, pos } of labels) {
    const v = pos.clone().project(camera);
    const visible = annotations.visible && v.z < 1 && Math.abs(v.x) < 1.15 && Math.abs(v.y) < 1.15;
    el.style.display = visible ? 'block' : 'none';
    if (visible) { el.style.left = `${(v.x + 1) / 2 * w}px`; el.style.top = `${(1 - v.y) / 2 * h}px`; }
  }
}


/* ---------- 杜兰特: clip 自带模型+动画, anchor 补偿组保持站位 ---------- */
async function loadDurant() {
  const gltf = await loader.loadAsync(CONFIG.durantClipUrl);
  const clip = gltf.animations[0];
  if (!clip) throw new Error('clip_03 缺少动画轨道');
  const model = gltf.scene;
  const anchor = new THREE.Group();
  const compensation = new THREE.Group();
  compensation.add(model); anchor.add(compensation);
  anchor.position.copy(CONFIG.durantAnchor);
  scene.add(anchor);
  const mixer = new THREE.AnimationMixer(model);
  const action = mixer.clipAction(clip);
  action.setLoop(THREE.LoopOnce, 1); action.clampWhenFinished = true; action.play();
  let hips, hand;
  model.traverse(n => {
    if (n.isBone && /Hips$/i.test(n.name)) hips = n;
    if (n.isBone && /RightHand$/i.test(n.name)) hand = n;
  });
  if (!hand) throw new Error('找不到 mixamorig RightHand 骨骼');
  const entry = { model, anchor, compensation, mixer, action, clip, hips, hand, duration: clip.duration };
  durant = entry;
  return entry;
}

function poseDurant(t) {
  const d = durant;
  d.action.enabled = true; d.action.paused = false;
  d.mixer.setTime(Math.max(0, Math.min(t, d.duration)));
  d.compensation.position.set(0, 0, 0);
  d.anchor.updateMatrixWorld(true);
  if (d.hips) { // 站位补偿: 保持 hips 的 XZ 在锚点, 保留跳跃的 Y
    const local = d.anchor.worldToLocal(d.hips.getWorldPosition(new THREE.Vector3()));
    d.compensation.position.set(-local.x, 0, -local.z);
    d.anchor.updateMatrixWorld(true);
  }
}

function sampleBody(t) {
  poseDurant(t);
  const hand = durant.hand.getWorldPosition(new THREE.Vector3());
  const feet = [];
  durant.model.traverse(n => {
    if (n.isBone && /(LeftFoot|RightFoot)$/i.test(n.name)) feet.push(n.getWorldPosition(new THREE.Vector3()).y);
  });
  return { hand, feetY: Math.min(...feet), feet };
}

/* ---------- 出手探测: 峰值帧定位 + 上升段最大垂直速度帧=真实出手 ---------- */
function probeRelease() {
  const dt = 1 / 24;
  let best = { t: 0, y: -1 };
  for (let t = 0; t <= durant.duration; t += dt / 2) {
    const s = sampleBody(t);
    if (s.hand.y > best.y) best = { t, y: s.hand.y };
  }
  const tPeak = best.t;
  // 离手点=手部峰值前2帧; 速度=进入峰值的2帧平均(覆盖手腕前拨的离手窗口)
  const tRelease = Math.max(0, tPeak - 2 * dt);
  const s1 = sampleBody(tRelease);
  const s2 = sampleBody(tPeak);
  const velocity = s2.hand.clone().sub(s1.hand).divideScalar(tPeak - tRelease || dt);
  const rel = { t: tRelease };
  const stand = sampleBody(0);
  return {
    tPeak, tRelease: rel.t, release: s1.hand, velocity,
    jumpClearance: s1.feetY - stand.feetY,
    standFeetY: stand.feetY, feetY: s1.feetY, feet: s1.feet,
  };
}

/* ---------- 标注几何: 标尺/角度弧/箭头/抛物线/防守线 ---------- */
function buildAnnotations(probe) {
  const g = new THREE.Group(); g.name = 'Annotations';
  const amber = new THREE.LineBasicMaterial({ color: 0xb06a12 });
  const blue = new THREE.LineBasicMaterial({ color: 0x2d5fa1 });
  const cyan = new THREE.LineBasicMaterial({ color: 0x0e7f8c });

  const r = probe.release;
  // 竖直标尺 + 0.5m 刻度
  const ruler = [new THREE.Vector3(r.x, 0, r.z), new THREE.Vector3(r.x, r.y, r.z)];
  for (let h = 0.5; h < r.y; h += 0.5) ruler.push(new THREE.Vector3(r.x - 0.09, h, r.z), new THREE.Vector3(r.x + 0.09, h, r.z));
  g.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(ruler), amber));
  // 出手角度弧: 出手点在竖直平面内(指向篮筐水平向 vs 速度向)
  const horiz = CONFIG.rimCenter.clone().sub(r); horiz.y = 0; horiz.normalize();
  const vhat = probe.velocity.clone().normalize();
  const angle = Math.acos(THREE.MathUtils.clamp(horiz.dot(vhat), -1, 1));
  const arc = [];
  for (let i = 0; i <= 24; i++) {
    const a = angle * i / 24;
    arc.push(r.clone().add(new THREE.Vector3().addScaledVector(horiz, Math.cos(a) * 0.85).add(new THREE.Vector3(0, Math.sin(a) * 0.85, 0))));
  }
  g.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(arc), cyan));
  const arrow = new THREE.ArrowHelper(vhat, r, 1.15, 0xb06a12, 0.16, 0.09);
  g.add(arrow);
  // 水平基准短线(角度参考)
  g.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([r.clone(), r.clone().addScaledVector(horiz, 0.85)]), amber));
  // 示意弧线: 方向=实测出手角, 初速=按命中篮筐解算(演示动作离手速度未按真实动力学校准)
  const distHoriz0 = r.clone().sub(CONFIG.rimCenter).setY(0).length();
  const dyRim = CONFIG.rimCenter.y - r.y;
  const cosA = Math.cos(angle), tanA = Math.tan(angle);
  let vIllustrative = null;
  if (distHoriz0 * tanA - dyRim > 0.05) {
    vIllustrative = Math.sqrt(CONFIG.g * distHoriz0 * distHoriz0 / (2 * cosA * cosA * (distHoriz0 * tanA - dyRim)));
  }
  const launch = vIllustrative !== null
    ? vhat.clone().multiplyScalar(vIllustrative)
    : probe.velocity.clone();
  const pts = []; let arrival = null, apex = r.y;
  for (let s = 0; s <= 2.6; s += 0.02) {
    const p = r.clone().addScaledVector(launch, s); p.y -= 0.5 * CONFIG.g * s * s;
    apex = Math.max(apex, p.y); pts.push(p);
    if (p.z >= CONFIG.rimCenter.z - 0.02) { arrival = s; break; }  // 穿越环口平面才断线
    if (p.y < 0.12) break;
  }
  const parab = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineDashedMaterial({ color: 0xb06a12, dashSize: 0.16, gapSize: 0.1 }));
  parab.computeLineDistances(); g.add(parab);
  // 防守间距线(地板)
  const dFeet = new THREE.Vector3(r.x, 0.02, r.z);
  const iFeet = CONFIG.irvingAnchor.clone().setY(0.02);
  g.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([dFeet, iFeet]), blue));

  scene.add(g); annotations = g;

  // HTML 标注
  const deg = THREE.MathUtils.radToDeg(angle);
  addLabel(`出手点 <b>${r.y.toFixed(2)}m</b>`, r.clone().add(new THREE.Vector3(-0.45, 0.22, 0)));
  addLabel(`出手角度 <b>${deg.toFixed(1)}°</b>`, r.clone().addScaledVector(horiz, 1.6).add(new THREE.Vector3(0, 1.0, 0)), 'blue');
  addLabel(`起跳离地 <b>${probe.jumpClearance.toFixed(2)}m</b>`, new THREE.Vector3(r.x, Math.max(probe.feetY, 0.4), r.z).add(new THREE.Vector3(0.5, -0.1, 0)));
  addLabel(`防守间距 <b>${CONFIG.durantAnchor.distanceTo(CONFIG.irvingAnchor).toFixed(2)}m</b>`, dFeet.clone().lerp(iFeet, 0.5).setY(0.06), 'blue');
  addLabel(`杜兰特`, new THREE.Vector3(CONFIG.durantAnchor.x, 2.45, CONFIG.durantAnchor.z).add(new THREE.Vector3(-0.5, 0, 0)));
  addLabel(`欧文(你)`, CONFIG.irvingAnchor.clone().add(new THREE.Vector3(0.35, 2.15, 0)), 'blue');

  const distHoriz = r.clone().sub(CONFIG.rimCenter).setY(0).length();
  return { angleDeg: deg, dist: distHoriz, apex, arrival, launch, speedMeasured: probe.velocity.length() };
}

/* ---------- 欧文: 真实模型+动作 clip GLB 直接驱动(与杜兰特同款补偿组) ---------- */
async function loadCharacter(clipUrl, anchorPos, yaw) {
  const gltf = await loader.loadAsync(clipUrl);
  const clip = gltf.animations[0];
  if (!clip) throw new Error(`${clipUrl} 缺少动画轨道`);
  const model = gltf.scene;
  const anchor = new THREE.Group();
  const compensation = new THREE.Group();
  compensation.add(model); anchor.add(compensation);
  anchor.position.copy(anchorPos);
  anchor.rotation.y = yaw;
  scene.add(anchor);
  const mixer = new THREE.AnimationMixer(model);
  const action = mixer.clipAction(clip);
  action.setLoop(THREE.LoopOnce, 1); action.clampWhenFinished = true; action.play();
  let hips;
  model.traverse(n => { if (n.isBone && /Hips$/i.test(n.name)) hips = n; });
  return { model, anchor, compensation, mixer, action, clip, hips, duration: clip.duration };
}

let irving = null;
function poseCharacter(entry, t) {
  entry.action.enabled = true; entry.action.paused = false;
  entry.mixer.setTime(Math.max(0, Math.min(t, entry.duration)));
  entry.compensation.position.set(0, 0, 0);
  entry.anchor.updateMatrixWorld(true);
  if (entry.hips) {
    const local = entry.anchor.worldToLocal(entry.hips.getWorldPosition(new THREE.Vector3()));
    entry.compensation.position.set(-local.x, 0, -local.z);
    entry.anchor.updateMatrixWorld(true);
  }
}

async function loadIrving() {
  irving = await loadCharacter(CONFIG.irvingClipUrl, CONFIG.irvingAnchor, Math.PI); // 面向杜兰特
}

/* ---------- 真实篮筐(v7烘焙: 枢轴=环心, 板面已正对-Z球场, 页面只把枢轴放到环心) ---------- */
async function loadHoop() {
  const gltf = await loader.loadAsync(CONFIG.hoopUrl);
  const hoop = gltf.scene;
  hoop.name = 'User_NBA_Hoop';
  hoop.position.copy(CONFIG.rimCenter);
  hoop.rotation.y = THREE.MathUtils.degToRad(CONFIG.hoopYawDeg);
  scene.add(hoop);
  hoop.updateMatrixWorld(true);
  // 落地自检: 滚轮底面必须贴地板(替换篮筐资产时自动兜底)
  const box = new THREE.Box3().setFromObject(hoop);
  if (Math.abs(box.min.y) > 0.02) hoop.position.y -= box.min.y;
  return hoop;
}

/* ---------- 球: 出手前跟手, 出手后走抛物线 ---------- */
async function loadBall() {
  const gltf = await loader.loadAsync(CONFIG.ballUrl);
  ball = gltf.scene; ball.name = 'MatchupBall';
  scene.add(ball);
}
function updateBall(t) {
  if (!ball || !state.release) return;
  if (t <= state.tPeak) {
    ball.position.copy(durant.hand.getWorldPosition(new THREE.Vector3()));
  } else {
    const s = t - state.tPeak;
    const p = state.release.clone().addScaledVector(state.ballVelocity || state.velocity, s);
    p.y = Math.max(0.1195, p.y - 0.5 * CONFIG.g * s * s);
    ball.position.copy(p);
  }
}

/* ---------- 主循环与 UI ---------- */
function setPlaying(v) { playing = v; previousWallTime = null; $('#play').textContent = v ? '暂停' : '播放'; }
function applyTime(t) {
  previewTime = Math.max(0, Math.min(t, durant.duration));
  poseDurant(previewTime);
  if (irving) poseCharacter(irving, playing ? previewTime : CONFIG.irvingFreezeLocal);
  updateBall(previewTime);
  $('#seek').value = previewTime;
  $('#time-label').textContent = `${previewTime.toFixed(3)} / ${durant.duration.toFixed(3)} s`;
}

function fillMetrics(probe, an) {
  $('#m-release').textContent = `${probe.release.y.toFixed(2)} m`;
  $('#m-angle').textContent = `${an.angleDeg.toFixed(1)}°`;
  $('#m-jump').textContent = `${probe.jumpClearance.toFixed(2)} m`;
  $('#m-dist').textContent = `${an.dist.toFixed(2)} m`;
  $('#m-speed').textContent = `${an.speedMeasured.toFixed(1)} m/s`;
  $('#m-def').textContent = `${CONFIG.durantAnchor.distanceTo(CONFIG.irvingAnchor).toFixed(2)} m`;
  $('#m-time').textContent = `T+${state.tFreeze.toFixed(2)} s`;
  $('#m-apex').textContent = `${an.apex.toFixed(2)} m`;
  $('#stage-title').textContent = `杜兰特 三分出手 · 欧文扑防 · 定格 T+${state.tFreeze.toFixed(2)}s`;
  $('#pack-status').textContent = '2 人对位 · 数值实测';
}

async function init() {
  initScene();
  $('#status').textContent = '加载球场、篮筐与篮球…';
  const [courtGltf] = await Promise.all([
    loader.loadAsync(CONFIG.courtUrl),
    loadHoop(),
    loadBall(),
    (async () => { $('#status').textContent = '加载欧文(真实模型)…'; await loadIrving(); })(),
    (async () => { $('#status').textContent = '加载杜兰特投篮动作…'; await loadDurant(); })(),
  ]);
  scene.add(courtGltf.scene);

  $('#status').textContent = '逐帧探测出手瞬间…';
  await new Promise(r => setTimeout(r, 30));
  const probe = probeRelease();
  state.tPeak = probe.tRelease;   // 球离手=上升段出手帧
  state.tFreeze = probe.tRelease + 0.06;
  state.release = probe.release.clone();
  state.velocity = probe.velocity.clone();
  const an = buildAnnotations(probe);
  state.ballVelocity = an.launch;

  $('#seek').max = durant.duration;
  $('#seek').disabled = false; $('#play').disabled = false; $('#freeze').disabled = false;
  applyTime(state.tFreeze);
  fillMetrics(probe, an);
  state.ready = true;
  $('#status').textContent = '已定格出手瞬间 · 数值为演示动作实测';

  renderer.setAnimationLoop(now => {
    if (playing) {
      const dt = previousWallTime === null ? 0 : Math.min((now - previousWallTime) / 1000, 0.1);
      let t = previewTime + dt;
      if (t >= durant.duration) { t = durant.duration; setPlaying(false); }
      applyTime(t);
    }
    previousWallTime = now;
    controls.update();
    updateLabels();
    renderer.render(scene, camera);
  });
}

$('#play').addEventListener('click', () => { if (!state.ready) return; if (previewTime >= durant.duration) applyTime(0); setPlaying(!playing); });
$('#freeze').addEventListener('click', () => { if (!state.ready) return; setPlaying(false); applyTime(state.tFreeze); });
$('#seek').addEventListener('input', e => { setPlaying(false); applyTime(Number(e.target.value)); });
for (const id of ['hero', 'side', 'top', 'rim']) $(`#v-${id}`).addEventListener('click', () => setView(id));
$('#overlay').addEventListener('click', e => {
  const on = e.currentTarget.getAttribute('aria-pressed') !== 'true';
  e.currentTarget.setAttribute('aria-pressed', on);
  if (annotations) annotations.visible = on;
});

init().catch(error => {
  state.errors.push(String(error));
  console.error(error);
  $('#status').textContent = '加载失败';
});
