// ---------------------------------------------------------------------------
// NEBULA — Future Supercity · main entry
// ---------------------------------------------------------------------------
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { Pass, FullScreenQuad } from 'three/examples/jsm/postprocessing/Pass.js';

import { SKY_VERT, SKY_FRAG } from './glsl.js';
import {
  U, makeFacadeMaterial, makeGroundMaterial, makeWaterMaterial, makePropMaterial, makeGlowMaterial,
  makeShadowDepthMaterial, makeEnvBakeMaterial,
} from './materials.js';
import {
  LAYOUT, RING_A, RING_B, LANDMARK, buildGround, buildWaterGeometry, buildCity,
  treeGeometries, lampGeometry, vehicleGeometry, glowDecalGeometry,
} from './city.js';
import { buildProps, buildFarSkyline } from './props.js';
import { FacadeBuilder, ellipse, loftPart } from './geo.js';
import { ST, NOZ, zone } from './kit.js';
import { genericTower, partToGeo, rng, mergeFacadeGeos } from './gen.js';

const PI = Math.PI, TAU = Math.PI * 2;
const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const nextFrame = () => new Promise((r) => requestAnimationFrame(() => r()));

// ---------------------------------------------------------------------------
// Post-processing passes
// ---------------------------------------------------------------------------
// Depth of field (single-pass gather using linearised depth from a depth texture)
const DOFShader = {
  uniforms: {
    tDiffuse: { value: null }, tDepth: { value: null }, uRes: { value: new THREE.Vector2(1, 1) },
    uFocus: { value: 600 }, uAperture: { value: 0.0 }, uNear: { value: 1 }, uFar: { value: 40000 }, uEnabled: { value: 0 },
  },
  vertexShader: /* glsl */ `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
  fragmentShader: /* glsl */ `
    precision highp float;
    uniform sampler2D tDiffuse, tDepth;
    uniform vec2 uRes;
    uniform float uFocus, uAperture, uNear, uFar, uEnabled;
    varying vec2 vUv;
    float viewZ(vec2 uv){
      float d = texture2D(tDepth, uv).x;
      float z = d * 2.0 - 1.0;
      return (2.0 * uNear * uFar) / (uFar + uNear - z * (uFar - uNear));
    }
    float coc(float z){ return clamp(abs(1.0 - uFocus / max(z, 0.01)) * uAperture, 0.0, 1.0); }
    void main(){
      vec3 col = texture2D(tDiffuse, vUv).rgb;
      if (uEnabled > 0.5) {
        float z0 = viewZ(vUv);
        float c0 = coc(z0);
        if (c0 > 0.02) {
          vec3 acc = col; float wsum = 1.0;
          const int N = 18;
          for (int i = 1; i <= N; i++) {
            float fi = float(i);
            float r = sqrt(fi / float(N)) * c0 * 16.0;
            float an = fi * 2.39996323;
            vec2 off = vec2(cos(an), sin(an)) * r / uRes;
            vec2 uv = vUv + off;
            float zi = viewZ(uv);
            float ci = coc(zi);
            // accept samples that could contribute to this pixel's blur radius
            float w = smoothstep(0.0, 1.0, ci * 16.0 / max(r, 0.001) ) * 0.5 + 0.25;
            w *= zi >= z0 ? 1.0 : smoothstep(0.0, 0.4, ci);
            acc += texture2D(tDiffuse, uv).rgb * w; wsum += w;
          }
          col = acc / wsum;
        }
      }
      gl_FragColor = vec4(col, 1.0);
    }`,
};

// Final grade: exposure, ACES, split-tone, vignette, chromatic fringe, grain, sRGB
const GradeShader = {
  uniforms: {
    tDiffuse: { value: null }, uTime: { value: 0 }, uExposure: { value: 1.12 }, uVignette: { value: 0.34 },
    uSat: { value: 1.06 }, uGrain: { value: 1.0 }, uToneWarm: { value: new THREE.Color(1.0, 0.92, 0.98) },
    uToneCool: { value: new THREE.Color(0.94, 1.0, 1.08) }, uContrast: { value: 1.04 },
  },
  vertexShader: /* glsl */ `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
  fragmentShader: /* glsl */ `
    precision highp float;
    uniform sampler2D tDiffuse;
    uniform float uTime, uExposure, uVignette, uSat, uGrain, uContrast;
    uniform vec3 uToneWarm, uToneCool;
    varying vec2 vUv;
    float hash12(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
    vec3 aces(vec3 x){
      const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
      return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
    }
    vec3 toSRGB(vec3 c){ return mix(c * 12.92, 1.055 * pow(c, vec3(1.0/2.4)) - 0.055, step(0.0031308, c)); }
    void main(){
      vec2 uv = vUv;
      vec2 cc = uv - 0.5;
      float r2 = dot(cc, cc);
      // subtle chromatic fringe toward the corners
      vec2 fr = cc * r2 * 0.012;
      vec3 col;
      col.r = texture2D(tDiffuse, uv - fr).r;
      col.g = texture2D(tDiffuse, uv).g;
      col.b = texture2D(tDiffuse, uv + fr).b;
      col *= uExposure;
      // split-tone: warm highlights, cool shadows
      float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
      vec3 tone = mix(uToneCool, uToneWarm, smoothstep(0.05, 0.75, l));
      col *= tone;
      col = aces(col);
      // saturation + contrast (filmic)
      l = dot(col, vec3(0.2126, 0.7152, 0.0722));
      col = mix(vec3(l), col, uSat);
      col = clamp((col - 0.5) * uContrast + 0.5, 0.0, 1.0);
      col = mix(col, col * col * (3.0 - 2.0 * col), 0.18);       // gentle S-curve
      // vignette
      col *= 1.0 - uVignette * smoothstep(0.18, 0.92, r2 * 1.9);
      col = toSRGB(col);
      // subtle film grain
      float g = hash12(gl_FragCoord.xy + fract(uTime) * 431.7) - 0.5;
      col += g * 0.018 * uGrain;
      gl_FragColor = vec4(col, 1.0);
    }`,
};

class DofPass extends Pass {
  constructor(scene, camera) {
    super();
    this.scene = scene; this.camera = camera;
    this.shader = new THREE.ShaderMaterial(DOFShader);
    this.fsQuad = new FullScreenQuad(this.shader);
    this.uniforms = this.shader.uniforms;
    this.enabled = true;
  }
  setSize(w, h) { this.uniforms.uRes.value.set(w, h); }
  render(renderer, writeBuffer, readBuffer) {
    // fill depth (reuses scene, cheap: no shadow / reflection update inside)
    const rt = this._depthRT;
    if (!rt || rt.width !== readBuffer.width || rt.height !== readBuffer.height) {
      if (rt) rt.dispose();
      const nw = readBuffer.width, nh = readBuffer.height;
      this._depthRT = new THREE.WebGLRenderTarget(nw, nh, { depthBuffer: true });
      this._depthRT.depthTexture = new THREE.DepthTexture(nw, nh);
      this._depthRT.depthTexture.type = THREE.UnsignedIntType;
      this.uniforms.tDepth.value = this._depthRT.depthTexture;
    }
    const oldOverride = this.scene.overrideMaterial;
    const oldBg = this.scene.background;
    const oldClear = renderer.getClearColor(new THREE.Color()), oldAlpha = renderer.getClearAlpha();
    const oldAuto = renderer.autoClear;
    this.scene.overrideMaterial = this._depthMat || (this._depthMat = new THREE.MeshBasicMaterial({ colorWrite: false }));
    this._depthMat.colorWrite = false;
    renderer.setRenderTarget(this._depthRT);
    renderer.setClearColor(0x000000, 1);
    renderer.clear();
    renderer.render(this.scene, this.camera);
    this.scene.overrideMaterial = oldOverride;
    renderer.setClearColor(oldClear, oldAlpha);
    renderer.autoClear = oldAuto;
    // composite
    this.uniforms.tDiffuse.value = readBuffer.texture;
    this.uniforms.uNear.value = this.camera.near; this.uniforms.uFar.value = this.camera.far;
    renderer.setRenderTarget(this.renderToScreen ? null : writeBuffer);
    this.fsQuad.render(renderer);
  }
}

// ---------------------------------------------------------------------------
// Quality presets
// ---------------------------------------------------------------------------
const QUALITY = [
  { name: '极低', dpr: 0.7, shadow: 0, shadowSize: 1024, bloom: true, bloomRes: 0.25, dof: false, refl: false, trees: 900, far: 700, msaa: 0 },
  { name: '低', dpr: 0.9, shadow: 1024, shadowSize: 1024, bloom: true, bloomRes: 0.35, dof: false, refl: false, trees: 1400, far: 1100, msaa: 0 },
  { name: '中', dpr: 1.0, shadow: 2048, shadowSize: 2048, bloom: true, bloomRes: 0.45, dof: true, refl: false, trees: 2000, far: 1500, msaa: 0 },
  { name: '高', dpr: 1.4, shadow: 2048, shadowSize: 2048, bloom: true, bloomRes: 0.5, dof: true, refl: true, trees: 2600, far: 1500, msaa: 2 },
  { name: '极致', dpr: 2.0, shadow: 4096, shadowSize: 4096, bloom: true, bloomRes: 0.55, dof: true, refl: true, trees: 3200, far: 1500, msaa: 4 },
];

// ---------------------------------------------------------------------------
// Global state
// ---------------------------------------------------------------------------
const S = {
  renderer: null, scene: null, camera: null, controls: null,
  composer: null, bloom: null, dof: null, grade: null,
  quality: 2, autoQuality: true,
  mode: 'overview',            // overview | inspect | walk
  env: 0, envTarget: 0,        // 0 dusk, 1 day
  time: 0, lastT: 0, dt: 0,
  buildings: [], byId: new Map(),
  selectedId: -1, hoverId: -1, selA: -1, selB: -1,
  tour: { active: false, t: 0, step: 0, from: null, to: null }, // step -1 → overview orbit
  orbit: { active: false, center: new THREE.Vector3(), radius: 300, height: 200, speed: 0.16, angle: 0 },
  camTween: null,
  walk: { pos: new THREE.Vector3(0, 1.72, 132), yaw: Math.PI, pitch: -0.03, vel: new THREE.Vector3(), keys: {}, bob: 0, drag: false },
  pickables: [], groundMesh: null, waterMesh: null,
  refl: { rt: null, cam: null, on: false, enabled: true },
  shadow: { rt: null, cam: null, on: false },
  envRTs: { dusk: null, day: null },
  fps: { acc: 0, n: 0, t: 0, last: 0 },
  perf: { measured: -1 },
  loading: true,
  sky: null, sunLightDir: new THREE.Vector3(), skyDome: null,
  props: null,
  hud: {}, qualityLocked: false,
};

// ---------------------------------------------------------------------------
// BOOT
// ---------------------------------------------------------------------------
async function boot() {
  const loadBar = $('loadBar'), loadStep = $('loadStep'), loadErr = $('loadErr');
  const setProgress = (p, text) => { if (loadBar) loadBar.style.width = (p * 100).toFixed(0) + '%'; if (text && loadStep) loadStep.textContent = text; };

  try {
    setProgress(0.04, '初始化 WebGL 渲染器…');
    const canvas = $('gl');
    const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance', stencil: false, alpha: false, preserveDrawingBuffer: false });
    if (!renderer.capabilities.isWebGL2) throw new Error('需要 WebGL 2 支持的浏览器（Chrome / Edge / Firefox / Safari 15+）。');
    S.renderer = renderer;
    renderer.setClearColor(0x03040c, 1);
    renderer.toneMapping = THREE.NoToneMapping;   // tone-mapping is done in the grade pass
    renderer.autoClear = true;
    renderer.shadowMap.enabled = false;
    renderer.info.autoReset = false;

    // detect initial quality
    const params = new URLSearchParams(location.search);
    const qParam = params.get('q');
    if (qParam !== null && QUALITY[+qParam]) { S.quality = clamp(+qParam, 0, QUALITY.length - 1); S.autoQuality = false; S.qualityLocked = true; }
    if (params.get('auto') === '0') S.autoQuality = false;
    else {
      const mobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && innerWidth < 1024);
      S.quality = mobile ? 1 : 3;
      if (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 4) S.quality = Math.min(S.quality, 2);
    }
    const Q = () => QUALITY[S.quality];

    S.scene = new THREE.Scene();
    S.camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, 1.0, 26000);
    S.camera.position.set(640, 350, -560);
    S.camera.lookAt(0, 180, 0);

    S.controls = new OrbitControls(S.camera, canvas);
    S.controls.enableDamping = true;
    S.controls.dampingFactor = 0.06;
    S.controls.rotateSpeed = 0.55;
    S.controls.zoomSpeed = 0.9;
    S.controls.panSpeed = 0.8;
    S.controls.screenSpacePanning = false;
    S.controls.minDistance = 12;
    S.controls.maxDistance = 4200;
    S.controls.maxPolarAngle = Math.PI * 0.495;
    S.controls.target.set(0, 176, 0);

    // ---------------- sky dome ----------------
    setProgress(0.08, '生成天空与大气环境…');
    const skyMat = new THREE.ShaderMaterial({
      name: 'NebulaSky', uniforms: U, vertexShader: SKY_VERT, fragmentShader: SKY_FRAG,
      side: THREE.BackSide, depthWrite: false, depthTest: true, fog: false,
    });
    const skyDome = new THREE.Mesh(new THREE.SphereGeometry(16000, 48, 24), skyMat);
    skyDome.frustumCulled = false; skyDome.renderOrder = -10;
    S.scene.add(skyDome); S.skyDome = skyDome;

    // ---------------- materials ----------------
    const facadeMat = makeFacadeMaterial();
    const groundMat = makeGroundMaterial();
    const waterMat = makeWaterMaterial();
    const propMat = makePropMaterial();
    const glowMat = makeGlowMaterial();
    const shadowMat = makeShadowDepthMaterial();
    S.mats = { facadeMat, groundMat, waterMat, propMat, glowMat, shadowMat };

    // ---------------- environment maps (dusk + day) ----------------
    const bakeMat = makeEnvBakeMaterial();
    const bakeScene = new THREE.Scene();
    const bakeQuad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), bakeMat);
    bakeQuad.frustumCulled = false; bakeScene.add(bakeQuad);
    const bakeW = 512, bakeH = 256;
    const bakeEnv = (dusk, day) => {
      const rt = new THREE.WebGLRenderTarget(bakeW, bakeH, {
        type: THREE.HalfFloatType, depthBuffer: false, generateMipmaps: true,
        minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter,
        wrapS: THREE.RepeatWrapping, wrapT: THREE.ClampToEdgeWrapping,
      });
      U.uDusk.value = dusk; U.uDay.value = day; U.uDayMix.value = day;
      bakeMat.uniforms.uEnvScale.value = 1.0;
      const old = renderer.getRenderTarget();
      renderer.setRenderTarget(rt);
      renderer.render(bakeScene, S.camera);
      renderer.setRenderTarget(old);
      return rt;
    };
    S.envRTs.dusk = bakeEnv(1, 0);
    S.envRTs.day = bakeEnv(0, 1);
    // restore dusk
    U.uDusk.value = 1; U.uDay.value = 0; U.uDayMix.value = 0;

    // ---------------- shadow map ----------------
    const SH = Q().shadowSize;
    const shadowRT = new THREE.WebGLRenderTarget(SH, SH, { type: THREE.UnsignedByteType, depthBuffer: true, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter });
    shadowRT.depthTexture = new THREE.DepthTexture(SH, SH);
    shadowRT.depthTexture.type = THREE.UnsignedIntType;
    shadowRT.depthTexture.minFilter = THREE.NearestFilter; shadowRT.depthTexture.magFilter = THREE.NearestFilter;
    S.shadow.rt = shadowRT;
    const SH_EXT = 560;
    S.shadow.cam = new THREE.OrthographicCamera(-SH_EXT, SH_EXT, SH_EXT, -SH_EXT, 10, 3200);
    S.shadow.cam.position.set(-SH_EXT, SH_EXT, 0); // placeholder
    U.uShadowMap.value = shadowRT.depthTexture;
    U.uShadowTexel.value.set(1 / SH, 1 / SH);
    U.uShadowOn.value = 0; U.uShadowStrength.value = 0.5;

    // ---------------- city geometry ----------------
    setProgress(0.16, '构建建筑几何：地标塔与主塔群…');
    await nextFrame();
    const groundGeo = buildGround();
    const groundMesh = new THREE.Mesh(groundGeo, groundMat);
    groundMesh.frustumCulled = false;
    groundMesh.renderOrder = -1;
    S.scene.add(groundMesh);
    S.groundMesh = groundMesh;

    setProgress(0.28, '构建建筑几何：地标塔与主塔群…');
    await nextFrame();
    const city = buildCity();
    S.buildings = city.buildings;
    S.byId = new Map(city.buildings.map((b) => [b.id, b]));
    // meta: [buildingId, kind(1 = real bldg, 0 = infra)]
    // city.fb already has meta filled. Build geometry:
    const facadeGeo = city.fb.build();
    setProgress(0.52, '实例化远景天际线…');
    await nextFrame();
    const cityMesh = new THREE.Mesh(facadeGeo, facadeMat);
    cityMesh.frustumCulled = false;
    cityMesh.renderOrder = 0;
    S.scene.add(cityMesh);
    S.cityMesh = cityMesh;
    S.cityGeo = facadeGeo;

    // ring D instanced towers (adds density + scale between ring C and far city)
    buildRingD(S.scene, facadeMat);

    // far skyline (instanced)
    S.far = buildFarSkyline(S.scene, { facadeMat }, null);

    // ---------------- water ----------------
    setProgress(0.60, '生成水系与反射…');
    await nextFrame();
    const wg = buildWaterGeometry();
    const waterMatRefl = waterMat;
    // river + lake meshes (planar reflection sampled in shader)
    const riverMesh = new THREE.Mesh(wg.river, waterMatRefl); riverMesh.frustumCulled = false; riverMesh.renderOrder = 1;
    const lakeMesh = new THREE.Mesh(wg.lake, waterMatRefl); lakeMesh.frustumCulled = false; lakeMesh.renderOrder = 1;
    const poolMesh = new THREE.Mesh(wg.pool, waterMatRefl); poolMesh.frustumCulled = false; poolMesh.renderOrder = 1;
    S.scene.add(riverMesh, lakeMesh, poolMesh);
    S.waterMeshes = [riverMesh, lakeMesh, poolMesh];
    S.waterMesh = lakeMesh;

    // ---------------- props (instanced) ----------------
    setProgress(0.68, '布置植被、路灯与车流…');
    await nextFrame();
    const mats = {
      facadeMat, propMat, glowMat,
      treeGeo: treeGeometries(), lampGeo: lampGeometry(), vehicleGeo: vehicleGeometry(),
      glowDecalGeo: glowDecalGeometry(), beaconMat: makeGlowMaterial(),
    };
    S.props = buildProps(S.scene, mats);
    S.propMats = mats;

    // ---------------- reflection target ----------------
    const rw = 1024, rh = 512;
    const reflRT = new THREE.WebGLRenderTarget(rw, rh, {
      type: THREE.HalfFloatType, depthBuffer: true, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter,
    });
    S.refl.rt = reflRT;
    S.refl.cam = new THREE.PerspectiveCamera(50, 1, 1, 26000);
    S.refl.cam.layers.set(0);
    U.uReflTex.value = reflRT.texture;

    // ---------------- post-processing ----------------
    setProgress(0.80, '编译后期处理管线…');
    await nextFrame();
    buildPipeline();

    // ---------------- environment defaults (dusk) ----------------
    applyEnv(0, true);
    applyShadowSetup();

    // initial render & warm-up
    setProgress(0.90, '预编译着色器…');
    await nextFrame();
    S.renderer.setPixelRatio(Q().dpr);
    S.renderer.setSize(innerWidth, innerHeight);
    resize();
    // warm-up frame
    renderFrame(0.016, true);

    // ---------------- HUD & events ----------------
    setProgress(0.97, '准备交互…');
    await nextFrame();
    initHUD();
    initEvents();

    // adaptive quality measurement during first seconds
    S.lastT = performance.now();
    requestAnimationFrame(loop);

    setProgress(1.0, '就绪');
    await nextFrame();
    $('loading').classList.add('done');
    setTimeout(() => { $('loading').style.display = 'none'; }, 1000);
    $('hud').classList.add('on');
    S.loading = false;
    // intro camera move (from high orbit to hero view)
    S.camera.position.set(820, 560, -820);
    S.controls.target.set(0, 170, 0);
    S.controls.update();
    window.NEBULA = { S, U, THREE, applyEnv, setMode, selectBuilding, startTour, stopTour, toast, renderFrame, startOrbit, focusSelected, QUALITY };
    setTimeout(() => { toast('欢迎来到 NEBULA 未来超级城市 · 拖拽旋转，滚轮缩放'); }, 1300);
  } catch (err) {
    console.error(err);
    if (loadErr) { loadErr.classList.remove('hidden'); loadErr.textContent = '初始化失败：' + (err && err.message ? err.message : err) + '。请使用支持 WebGL2 的现代浏览器，并确认硬件加速已开启。'; }
    if (loadStep) loadStep.textContent = '初始化失败';
  }
}

// ring D instanced towers
function buildRingD(scene, facadeMat) {
  const rnd = rng(553311);
  const styles = [ST.glass, ST.fins, ST.tita, ST.ribbon, ST.veil, ST.punched];
  const geos = [];
  for (let i = 0; i < 6; i++) geos.push(unitTowerGeo(i, styles[i](0.2 + i * 0.13, 14, 4.4)));
  const lists = geos.map(() => []);
  for (let k = 0; k < 90; k++) {
    const deg = k * 4 + rnd() * 2;
    const a = deg * PI / 180;
    for (const [rad, prob] of [[LAYOUT.ringD, 0.9], [LAYOUT.ringD + 150 + rnd() * 80, 0.55], [LAYOUT.ringD - 80, 0.45]]) {
      if (rnd() > prob) continue;
      const r = rad + (rnd() - 0.5) * 44;
      const x = Math.cos(a + (rnd() - 0.5) * 0.03) * r, z = Math.sin(a + (rnd() - 0.5) * 0.03) * r;
      // avoid water & park
      if (inWaterSimple(x, z)) continue;
      const h = 70 + rnd() * 150;
      const w = 34 + rnd() * 26, d = 32 + rnd() * 24;
      lists[Math.floor(rnd() * 6)].push({ x, z, h, w, d, ry: rnd() * 0.6 });
    }
  }
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3();
  const up = new THREE.Vector3(0, 1, 0);
  const out = [];
  for (let i = 0; i < 6; i++) {
    const L = lists[i];
    if (!L.length) continue;
    const mesh = new THREE.InstancedMesh(geos[i], facadeMat, L.length);
    const col = new Float32Array(L.length * 3);
    for (let j = 0; j < L.length; j++) {
      const it = L[j];
      q.setFromAxisAngle(up, it.ry); p.set(it.x, 0, it.z); s.set(it.w, it.h, it.d);
      m4.compose(p, q, s); mesh.setMatrixAt(j, m4);
      const t = 0.46 + rnd() * 0.22;
      col[j * 3] = t * (0.85 + rnd() * 0.25); col[j * 3 + 1] = t * (0.88 + rnd() * 0.15); col[j * 3 + 2] = t * (0.95 + rnd() * 0.12);
    }
    mesh.instanceColor = new THREE.InstancedBufferAttribute(col, 3);
    mesh.instanceMatrix.needsUpdate = true;
    mesh.frustumCulled = false;
    scene.add(mesh); out.push(mesh);
  }
  return out;
}
function inWaterSimple(x, z) {
  const pts = LAYOUT.riverPts;
  for (let i = 0; i < pts.length - 1; i++) {
    const ax = pts[i][0], az = pts[i][1], bx = pts[i + 1][0], bz = pts[i + 1][1];
    const dx = bx - ax, dz = bz - az;
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz)));
    if (Math.hypot(x - (ax + dx * t), z - (az + dz * t)) < 110) return true;
  }
  const lc = LAYOUT.lakeCenter;
  if (Math.hypot(x - lc[0], z - lc[1]) < LAYOUT.lakeRx * 1.5) return true;
  return false;
}

// unit tower geometry (footprint in [-0.5..0.5], height 0..1) with ring zone near top
function unitTowerGeo(type, style) {
  let pts;
  if (type === 1) pts = ellipse(0.5, 0.5, 18);
  else if (type === 2) pts = ellipse(0.44, 0.42, 18);
  else if (type === 3) pts = [[-0.5, -0.36], [0.5, -0.36], [0.5, 0.36], [-0.5, 0.36]];
  else if (type === 4) { pts = []; for (let i = 0; i < 4; i++) { const a = Math.PI / 4 + i * Math.PI / 2; pts.push([Math.cos(a) * 0.64, Math.sin(a) * 0.64]); } }
  else if (type === 5) pts = [[-0.42, -0.5], [0.42, -0.5], [0.5, 0], [0.42, 0.5], [-0.42, 0.5], [-0.5, 0]];
  else pts = [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]];
  let a = 0; for (let i = 0; i < pts.length; i++) { const p = pts[i], q = pts[(i + 1) % pts.length]; a += p[0] * q[1] - q[0] * p[1]; }
  if (a < 0) pts.reverse();
  const sc = (k) => pts.map((p) => [p[0] * k, p[1] * k]);
  const mkBand = (y0, y1, k0, k1, st, light, capTop) => {
    const part = loftPartLocal([{ y: y0, pts: sc(k0) }, { y: y1, pts: sc(k1) }], capTop, type === 1 || type === 2);
    return partToGeo(part, st, light, [1, 1, 1], [0, 0]);
  };
  const zoneC = [0, 1, 2, 3][type % 4];
  const geos = [
    mkBand(0, 0.80, 1.0, 0.97, style, NOZ, false),
    mkBand(0.80, 0.83, 1.00, 1.00, ST.glass(style.seed + 0.11, 14, 4.4), zone(0.80, 0.83, zoneC, 1.15), false),
    mkBand(0.83, 0.94, 0.94, 0.88, ST.veil(style.seed + 0.37, 12, 4.4), zone(0.83, 0.94, zoneC, 0.8), false),
    mkBand(0.94, 1.0, 0.86, 0.72, ST.metal(style.seed + 0.51, 12, 3), NOZ, true),
  ];
  return mergeFacadeGeos(geos);
}
function loftPartLocal(rings, capTop, smooth) {
  return loftPart(rings, { capTop: !!capTop, smooth: !!smooth });
}

// ---------------------------------------------------------------------------
// PIPELINE + RENDER
// ---------------------------------------------------------------------------
function buildPipeline() {
  const renderer = S.renderer;
  const pr = renderer.getPixelRatio();
  const w = Math.max(2, Math.floor(innerWidth * pr)), h = Math.max(2, Math.floor(innerHeight * pr));
  const rt = new THREE.WebGLRenderTarget(w, h, { type: THREE.HalfFloatType, depthBuffer: true, samples: QUALITY[S.quality].msaa || 0 });
  rt.texture.minFilter = THREE.LinearFilter; rt.texture.magFilter = THREE.LinearFilter;
  const composer = new EffectComposer(renderer, rt);
  composer.setPixelRatio(1);
  composer.setSize(w, h);
  // scene render
  const renderPass = new RenderPassEx(S.scene, S.camera);
  composer.addPass(renderPass);
  // DOF
  const dof = new DofPass(S.scene, S.camera);
  dof.enabled = QUALITY[S.quality].dof;
  composer.addPass(dof);
  // Bloom
  const q = QUALITY[S.quality];
  const bloom = new UnrealBloomPass(new THREE.Vector2(w * 0.5, h * 0.5), 0.36, 0.55, 1.02);
  bloom.enabled = q.bloom;
  // resize internals to lower res for perf
  if (q.bloomRes < 0.99) bloom.setSize(Math.floor(w * q.bloomRes), Math.floor(h * q.bloomRes));
  composer.addPass(bloom);
  // grade (to screen)
  const grade = new ShaderPass(GradeShader);
  composer.addPass(grade);
  S.composer = composer; S.bloom = bloom; S.dof = dof; S.grade = grade;
}

// RenderPass replacement that binds our depth-aware flow & planar reflection
class RenderPassEx extends Pass {
  constructor(scene, camera) {
    super();
    this.scene = scene; this.camera = camera;
    this.needsSwap = false;
  }
  render(renderer, writeBuffer, readBuffer) {
    const target = this.renderToScreen ? null : readBuffer;
    // reflection pass (renders scene mirrored into refl RT; triggers inside first render call via flag)
    if (S.refl.enabled && QUALITY[S.quality].refl) renderReflection(renderer);
    renderer.setRenderTarget(target);
    renderer.clear();
    renderer.render(this.scene, S.mode === 'walk' ? S.camera : S.camera);
  }
}

// ---------------------------------------------------------------------------
// Planar reflection: mirror camera about plane y = waterLevel
// ---------------------------------------------------------------------------
const _reflNormal = new THREE.Vector3(0, 1, 0);
const _reflPos = new THREE.Vector3(0, 0.02, 0);
const _reflPlane = new THREE.Plane();
const _clipPlane = new THREE.Vector4();
const _view = new THREE.Vector3(), _target = new THREE.Vector3(), _q4 = new THREE.Vector4();
const _camPos = new THREE.Vector3(), _rot = new THREE.Matrix4(), _look = new THREE.Vector3();
function renderReflection(renderer) {
  const camera = S.camera, vcam = S.refl.cam, rt = S.refl.rt;
  const waterY = 0.02;
  if (camera.position.y < waterY + 0.5) { U.uReflOn.value = 0; return; }
  U.uReflOn.value = 1;
  const reflMat = new THREE.Matrix4();
  // mirror matrix about plane y = waterY
  reflMat.makeScale(1, -1, 1);
  reflMat.setPosition(0, waterY * 2, 0);
  // Build virtual camera
  _camPos.setFromMatrixPosition(camera.matrixWorld);
  _rot.extractRotation(camera.matrixWorld);
  _look.set(0, 0, -1).applyMatrix4(_rot).add(_camPos);
  // mirrored positions
  const mpos = _camPos.clone(); mpos.y = waterY * 2 - mpos.y;
  const mlook = _look.clone(); mlook.y = waterY * 2 - mlook.y;
  const mup = new THREE.Vector3(0, 1, 0).applyMatrix4(_rot); mup.y = -mup.y;
  vcam.position.copy(mpos);
  vcam.up.copy(mup);
  vcam.lookAt(mlook);
  vcam.near = camera.near; vcam.far = camera.far;
  vcam.updateMatrixWorld();
  vcam.projectionMatrix.copy(camera.projectionMatrix);
  vcam.projectionMatrixInverse.copy(camera.projectionMatrixInverse);
  // oblique near plane clipping (clip below water)
  _reflPlane.setFromNormalAndCoplanarPoint(_reflNormal, _reflPos);
  _reflPlane.applyMatrix4(vcam.matrixWorldInverse);
  _clipPlane.set(_reflPlane.normal.x, _reflPlane.normal.y, _reflPlane.normal.z, _reflPlane.constant);
  const pm = vcam.projectionMatrix;
  _q4.x = (Math.sign(_clipPlane.x) + pm.elements[8]) / pm.elements[0];
  _q4.y = (Math.sign(_clipPlane.y) + pm.elements[9]) / pm.elements[5];
  _q4.z = -1.0;
  _q4.w = (1.0 + pm.elements[10]) / pm.elements[14];
  _clipPlane.multiplyScalar(2.0 / _clipPlane.dot(_q4));
  pm.elements[2] = _clipPlane.x; pm.elements[6] = _clipPlane.y; pm.elements[10] = _clipPlane.z + 1.0 - 0.003; pm.elements[14] = _clipPlane.w;
  // texture matrix: project mirrored world → [0,1] uv
  const texMat = new THREE.Matrix4().set(0.5, 0, 0, 0.5, 0, 0.5, 0, 0.5, 0, 0, 0.5, 0.5, 0, 0, 0, 1);
  texMat.multiply(vcam.projectionMatrix).multiply(vcam.matrixWorldInverse).multiply(reflMat);
  U.uReflMatrix.value.copy(texMat);
  // render
  const oldTarget = renderer.getRenderTarget();
  const waterVisible = S.waterMeshes.map((m) => m.visible);
  S.waterMeshes.forEach((m) => { m.visible = false; });
  const propsVis = S.props ? S.props._trafficMesh.visible : false;
  if (S.props) S.props._trafficMesh.visible = false;
  U.uReflOn.value = 0;
  renderer.setRenderTarget(rt);
  renderer.clear();
  const oldShadowOn = U.uShadowOn.value;
  renderer.render(S.scene, vcam);
  U.uReflOn.value = 1;
  S.waterMeshes.forEach((m, i) => { m.visible = waterVisible[i]; });
  if (S.props) S.props._trafficMesh.visible = propsVis;
  renderer.setRenderTarget(oldTarget);
}

// ---------------------------------------------------------------------------
// Shadow pass
// ---------------------------------------------------------------------------
function applyShadowSetup() {
  // Shadow direction: a fixed elevated key light (moon/sky key) so towers cast readable shadows
  const dir = new THREE.Vector3(-0.42, 0.74, -0.52).normalize();
  const cam = S.shadow.cam;
  cam.position.copy(dir).multiplyScalar(1500);
  cam.lookAt(0, 0, 0);
  cam.updateMatrixWorld(true);
  cam.updateProjectionMatrix();
  U.uShadowMatrix.value.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
}
function renderShadow() {
  if (!QUALITY[S.quality].shadow) { U.uShadowOn.value = 0; return; }
  const renderer = S.renderer;
  const rt = S.shadow.rt, cam = S.shadow.cam;
  const oldOverride = S.scene.overrideMaterial;
  const oldTarget = renderer.getRenderTarget();
  const oldClear = renderer.getClearColor(new THREE.Color()), oldAlpha = renderer.getClearAlpha();
  const waterVis = S.waterMeshes.map((m) => m.visible);
  S.waterMeshes.forEach((m) => { m.visible = false; });
  const skyVis = S.skyDome.visible; S.skyDome.visible = false;
  // hide additive decals & beacons during shadow pass (cheap skip)
  S.scene.overrideMaterial = S.mats.shadowMat;
  renderer.setRenderTarget(rt);
  renderer.setClearColor(0xffffff, 1);
  renderer.clear();
  renderer.render(S.scene, cam);
  S.scene.overrideMaterial = oldOverride;
  renderer.setClearColor(oldClear, oldAlpha);
  renderer.setRenderTarget(oldTarget);
  S.waterMeshes.forEach((m, i) => { m.visible = waterVis[i]; });
  S.skyDome.visible = skyVis;
  U.uShadowOn.value = 1;
}

// ---------------------------------------------------------------------------
// ENVIRONMENT (dusk ↔ day) transition
// ---------------------------------------------------------------------------
const ENV = {
  dusk: {
    ambient: new THREE.Color(0.12, 0.15, 0.295), sunCol: new THREE.Color(0.60, 0.40, 0.46),
    fogColor: new THREE.Color(0.022, 0.036, 0.105), fogDensity: 0.00034, fogHeight: 0.0018, lit: 0.40, winLight: 1.0,
    stars: 1.0, envScale: 1.0, exposure: 1.05, bloomStrength: 0.36, bloomThreshold: 1.02, bloomRadius: 0.55,
    toneWarm: new THREE.Color(1.0, 0.94, 0.98), toneCool: new THREE.Color(0.92, 1.0, 1.09), dofAperture: 0.0,
  },
  day: {
    ambient: new THREE.Color(0.23, 0.31, 0.48), sunCol: new THREE.Color(2.35, 1.95, 1.48),
    fogColor: new THREE.Color(0.26, 0.38, 0.60), fogDensity: 0.00017, fogHeight: 0.0010, lit: 0.03, winLight: 0.08,
    stars: 0.0, envScale: 0.52, exposure: 0.72, bloomStrength: 0.16, bloomThreshold: 1.2, bloomRadius: 0.5,
    toneWarm: new THREE.Color(1.02, 1.0, 0.97), toneCool: new THREE.Color(0.97, 1.0, 1.05), dofAperture: 0.0,
  },
};
function applyEnv(k, instant = false) {
  S.env = k;
  const e = k === 0 ? ENV.dusk : ENV.day;
  S.envCur = S.envCur || {};
  if (instant) {
    S.envCur.dusk = k === 0 ? 1 : 0; S.envCur.day = k === 0 ? 0 : 1;
    for (const key of ['ambient', 'sunCol', 'fogColor', 'toneWarm', 'toneCool']) { S.envCur[key] = (S.envCur[key] || new THREE.Color()).copy(e[key]); }
    for (const key of ['fogDensity', 'fogHeight', 'lit', 'winLight', 'stars', 'envScale', 'exposure', 'bloomStrength', 'bloomThreshold', 'bloomRadius', 'dofAperture']) S.envCur[key] = e[key];
    pushEnvUniforms();
    // environment map swap
    U.uEnvMap.value = k === 0 ? S.envRTs.dusk.texture : S.envRTs.day.texture;
    U.uEnvMaxLod.value = 8.0;
  } else {
    S.envCur.targetDusk = k === 0 ? 1 : 0;
    U.uEnvMap.value = k === 0 ? S.envRTs.dusk.texture : S.envRTs.day.texture;
    U.uEnvMaxLod.value = 8.0;
  }
  S.envCur.t = k === 0 ? 0 : 1;
  S.envCur.target = k === 0 ? 0 : 1;
  // HUD
  const envLabel = $('envLabel'), btn = $('btnEnv');
  if (envLabel) envLabel.textContent = k === 0 ? '蓝调时刻' : '白昼模式';
  if (btn) btn.dataset.on = k === 0 ? '0' : '1';
}
function pushEnvUniforms() {
  const c = S.envCur;
  U.uDusk.value = c.dusk; U.uDay.value = c.day; U.uDayMix.value = c.day;
  U.uAmbient.value.copy(c.ambient); U.uSunCol.value.copy(c.sunCol);
  U.uFogColor.value.copy(c.fogColor); U.uFogDensity.value = c.fogDensity; U.uFogHeight.value = c.fogHeight;
  U.uLit.value = c.lit; U.uWinLight.value = c.winLight; U.uStars.value = c.stars; U.uEnvScale.value = c.envScale;
  if (S.grade) {
    S.grade.uniforms.uExposure.value = c.exposure;
    S.grade.uniforms.uToneWarm.value.copy(c.toneWarm); S.grade.uniforms.uToneCool.value.copy(c.toneCool);
  }
  if (S.bloom) { S.bloom.strength = c.bloomStrength; S.bloom.threshold = c.bloomThreshold; S.bloom.radius = c.bloomRadius; }
}
function stepEnv(dt) {
  const c = S.envCur;
  if (!c || c.t === c.target) return;
  const e = c.target === 0 ? ENV.dusk : ENV.day;
  c.t += (c.target - c.t) * Math.min(1, dt * 2.2);
  if (Math.abs(c.t - c.target) < 0.002) c.t = c.target;
  const f = easeInOut(clamp(c.t, 0, 1));
  c.dusk = 1 - f; c.day = f;
  for (const key of ['ambient', 'sunCol', 'fogColor', 'toneWarm', 'toneCool']) {
    const a = key === 'fogColor' ? ENV.dusk.fogColor : (key === 'toneWarm' || key === 'toneCool' ? ENV.dusk[key] : ENV.dusk[key]);
    const b = e[key];
    c[key].copy(a).lerp(b, f);
  }
  for (const key of ['fogDensity', 'fogHeight', 'lit', 'winLight', 'stars', 'envScale', 'exposure', 'bloomStrength', 'bloomThreshold', 'bloomRadius']) {
    c[key] = lerp(ENV.dusk[key], e[key], f);
  }
  // star & sun uniform tweaks
  pushEnvUniforms();
  // during transition, sun/moon directions remain; shadows strength fades a bit in day
  U.uShadowStrength.value = lerp(0.5, 0.6, f);
  U.uShadowOn.value = QUALITY[S.quality].shadow && S.shadow.valid ? 1 : U.uShadowOn.value;
}

// ---------------------------------------------------------------------------
// MAIN LOOP
// ---------------------------------------------------------------------------
function loop(now) {
  requestAnimationFrame(loop);
  if (S.loading) return;
  const dt = Math.min(0.05, (now - S.lastT) / 1000 || 0.016);
  S.lastT = now;
  renderFrame(dt, false);
  measurePerf(dt, now);
}

function renderFrame(dt, warm) {
  const renderer = S.renderer;
  S.dt = dt;
  S.time += dt;
  U.uTime.value = S.time;
  stepEnv(dt);
  applyShadowSetup();

  // update traffic
  if (S.props && S.props.update) S.props.update(S.time);

  // camera behaviours
  updateTour(dt);
  if (!S.tour.active && !S.tour.returning && S.mode === 'inspect') {
    if (S.orbit.active) updateOrbit(dt);
  }
  if (S.camTween) updateCamTween(dt);
  if (S.mode === 'walk') updateWalk(dt);
  else S.controls.update();

  // selection uniforms
  U.uSelA.value = S.selA; U.uSelB.value = S.selB;

  // sky dome follows camera
  S.skyDome.position.copy(S.camera.position);

  // DOF params
  if (S.dof) {
    S.dof.enabled = QUALITY[S.quality].dof && S.mode !== 'walk';
    S.dof.uniforms.uEnabled.value = S.dof.enabled ? 1 : 0;
    if (S.dof.enabled) {
      const tgt = S.mode === 'inspect' ? S.orbit.center : S.controls.target;
      const d = S.camera.position.distanceTo(tgt);
      S.dof.uniforms.uFocus.value = Math.max(30, d);
      S.dof.uniforms.uAperture.value = S.mode === 'inspect' ? 0.045 : 0.035;
    }
  }
  if (S.grade) {
    S.grade.uniforms.uTime.value = S.time;
  }

  // passes
  const sh = QUALITY[S.quality].shadow;
  if (sh) {
    S.shadow.rt.setSize(sh, sh);
    S.shadow.rt.depthTexture.image.width = sh; S.shadow.rt.depthTexture.image.height = sh;
    renderShadow();
    S.shadow.valid = true;
  } else { U.uShadowOn.value = 0; }
  // reflection target resize (based on canvas size)
  if (S.refl.enabled && QUALITY[S.quality].refl) {
    const rw = clamp(Math.floor(innerWidth * renderer.getPixelRatio() * 0.5), 256, 1024);
    const rh = Math.floor(rw * innerHeight / innerWidth);
    if (S.refl.rt.width !== rw || S.refl.rt.height !== rh) S.refl.rt.setSize(rw, rh);
    S.refl.cam.aspect = innerWidth / innerHeight; S.refl.cam.fov = S.camera.fov;
    S.refl.cam.updateProjectionMatrix();
  }
  U.uReflOn.value = (S.refl.enabled && QUALITY[S.quality].refl) ? 1 : 0;

  // main render via composer
  renderer.info.reset();
  if (S.composer && QUALITY[S.quality].bloom) {
    S.composer.render(dt);
  } else {
    // direct path (bloom off): render scene then grade via composer (cheap) — simpler: always composer
    S.composer.render(dt);
  }
  updateHudLive();
}

// ---------------------------------------------------------------------------
// Perf measurement & auto-quality
// ---------------------------------------------------------------------------
function measurePerf(dt, now) {
  const f = S.fps;
  f.acc += dt; f.n++;
  if (now - f.t > 1500) {
    const fps = f.n / Math.max(1e-3, f.acc);
    f.last = fps;
    f.acc = 0; f.n = 0; f.t = now;
    const el = $('qtext');
    if (el) el.textContent = QUALITY[S.quality].name + ' · ' + Math.round(fps) + 'fps';
    // adaptive downgrade during the first 7 seconds if very slow
    if (S.autoQuality && performance.now() < 12000 && S.time < 11 && fps < 26 && S.quality > 1) {
      S.quality--; applyQuality();
      toast('已自动切换至「' + QUALITY[S.quality].name + '」画质以保持流畅');
    }
  }
}
function applyQuality() {
  const q = QUALITY[S.quality];
  const renderer = S.renderer;
  renderer.setPixelRatio(Math.min(q.dpr, window.devicePixelRatio || 1) * (q.dpr > 1 ? 1 : 1));
  renderer.setPixelRatio(q.dpr);
  renderer.setSize(innerWidth, innerHeight);
  resize();
  // rebuild pipeline for msaa / bloom res
  if (S.composer) {
    const qq = QUALITY[S.quality];
    S.bloom.enabled = qq.bloom;
    S.dof.enabled = qq.dof;
    const pr = renderer.getPixelRatio();
    const w = Math.floor(innerWidth * pr), h = Math.floor(innerHeight * pr);
    if (qq.bloomRes < 0.99) S.bloom.setSize(Math.floor(w * qq.bloomRes), Math.floor(h * qq.bloomRes));
    else S.bloom.setSize(w, h);
    S.refl.enabled = qq.refl;
    const sh = qq.shadow;
    if (sh && S.shadow.rt.width !== sh) {
      S.shadow.rt.setSize(sh, sh);
      U.uShadowTexel.value.set(1 / sh, 1 / sh);
    }
  }
}

// ---------------------------------------------------------------------------
// RESIZE
// ---------------------------------------------------------------------------
function resize() {
  const w = innerWidth, h = innerHeight;
  S.camera.aspect = w / h;
  S.camera.updateProjectionMatrix();
  const pr = S.renderer.getPixelRatio();
  if (S.composer) S.composer.setSize(Math.floor(w * pr), Math.floor(h * pr));
  if (S.refl.cam) { S.refl.cam.aspect = w / h; S.refl.cam.updateProjectionMatrix(); }
}

// ---------------------------------------------------------------------------
// CAMERA BEHAVIOURS
// ---------------------------------------------------------------------------
function flyTo(pos, target, dur = 1.6, onDone = null) {
  S.camTween = {
    t: 0, dur,
    fromPos: S.camera.position.clone(), toPos: new THREE.Vector3(...pos),
    fromTgt: S.controls.target.clone(), toTgt: new THREE.Vector3(...target),
    onDone,
  };
  S.orbit.active = false;
  // cancel tour except when tween is called by tour
}
function updateCamTween(dt) {
  const tw = S.camTween; if (!tw) return;
  tw.t += dt / tw.dur;
  const k = easeInOut(clamp(tw.t, 0, 1));
  // arc the path up a little for cinematic feel
  S.camera.position.lerpVectors(tw.fromPos, tw.toPos, k);
  S.camera.position.y += Math.sin(k * Math.PI) * Math.min(180, tw.fromPos.distanceTo(tw.toPos) * 0.12);
  S.controls.target.lerpVectors(tw.fromTgt, tw.toTgt, k);
  S.camera.lookAt(S.controls.target);
  if (tw.t >= 1) {
    S.camera.position.copy(tw.toPos); S.controls.target.copy(tw.toTgt);
    S.camTween = null;
    if (tw.onDone) tw.onDone();
  }
}

// --- orbit around selected (or landmark) ---
function startOrbit(center, radius, height, speed = 0.16) {
  S.orbit.active = true;
  S.orbit.center.copy(center);
  S.orbit.radius = radius;
  S.orbit.height = height;
  S.orbit.speed = speed;
  S.orbit.angle = Math.atan2(S.camera.position.z - center.z, S.camera.position.x - center.x);
  S.orbit.y0 = S.camera.position.y;
  setMode('inspect', true);
}
function updateOrbit(dt) {
  const o = S.orbit;
  o.angle += dt * o.speed * 2;
  const y = lerp(o.y0, o.height, 0.03);
  o.y0 = y;
  S.camera.position.set(o.center.x + Math.cos(o.angle) * o.radius, y, o.center.z + Math.sin(o.angle) * o.radius);
  S.controls.target.copy(o.center);
  S.camera.lookAt(o.center);
}

// --- tour: sequence of shots ---
const TOUR_SHOTS = [
  { name: '城市全景', dur: 11, pos: [660, 360, -520], tgt: [0, 185, 0] },
  { name: '地标塔近景', dur: 12, pos: [165, 275, 150], tgt: [0, 315, 0] },
  { name: '地标塔光环', dur: 13, pos: [-112, 566, 96], tgt: [2, 548, -2] },
  { name: '广场与礼宾拱门', dur: 11, pos: [-58, 16, 112], tgt: [12, 26, -4] },
  { name: 'A 环双塔之间穿行', dur: 12, pos: [-20, 120, -150], tgt: [95, 190, -150] },
  { name: '水系与天际线', dur: 12, pos: [420, 130, 620], tgt: [120, 140, 90] },
  { name: '高空俯瞰', dur: 12, pos: [-120, 880, -540], tgt: [0, 70, 0] },
];
function startTour() {
  S.tour.active = true; S.tour.step = -1; S.tour.t = 0; S.tour.name = 'tour';
  S.orbit.active = false; S.camTween = null;
  if (S.mode === 'walk') setMode('inspect', true);
  document.body.classList.add('tour');
  S.controls.enabled = false;
  nextTourStep();
}
function stopTour(silent = false) {
  if (!S.tour.active) return;
  S.tour.active = false;
  document.body.classList.remove('tour');
  S.controls.enabled = true;
  S.tour.step = 0;
  if (!silent) toast('已退出自动巡演');
}
function nextTourStep() {
  S.tour.step++;
  S.tour.t = 0;
  const shot = TOUR_SHOTS[S.tour.step % TOUR_SHOTS.length];
  S.tour.from = { pos: S.camera.position.clone(), tgt: S.controls.target.clone() };
  S.tour.to = { pos: new THREE.Vector3(...shot.pos), tgt: new THREE.Vector3(...shot.tgt) };
  S.tour.dur = shot.dur;
  S.tour.name = shot.name;
}
function updateTour(dt) {
  if (!S.tour.active) return;
  const tr = S.tour;
  tr.t += dt;
  const shot = TOUR_SHOTS[tr.step % TOUR_SHOTS.length];
  const moveT = 3.2;
  if (tr.t < moveT) {
    const k = easeInOut(tr.t / moveT);
    S.camera.position.lerpVectors(tr.from.pos, tr.to.pos, k);
    S.camera.position.y += Math.sin(k * Math.PI) * 40;
    S.controls.target.lerpVectors(tr.from.tgt, tr.to.tgt, k);
  } else {
    // slow drift / orbit around shot target
    const d = tr.t - moveT;
    const rel = tr.to.pos.clone().sub(tr.to.tgt);
    const ang = d * 0.045;
    rel.applyAxisAngle(new THREE.Vector3(0, 1, 0), ang * 0.6);
    S.camera.position.copy(tr.to.tgt).add(rel);
    S.camera.position.y += Math.sin(d * 0.22) * 7;
    S.controls.target.copy(tr.to.tgt).lerp(tr.to.pos, 0).add(new THREE.Vector3(0, Math.sin(d * 0.3) * 4, 0));
  }
  S.camera.lookAt(S.controls.target);
  // progress UI
  const fill = $('tourFill'), stepEl = $('tourStep');
  const prog = clamp(tr.t / tr.dur, 0, 1);
  if (fill) fill.style.width = (prog * 100).toFixed(1) + '%';
  if (stepEl) stepEl.textContent = String((tr.step % TOUR_SHOTS.length) + 1).padStart(2, '0') + ' / ' + String(TOUR_SHOTS.length).padStart(2, '0') + ' · ' + shot.name;
  if (tr.t > tr.dur) nextTourStep();
}

// --- walk (first person) ---
function updateWalk(dt) {
  const w = S.walk, cam = S.camera;
  // keys
  const k = w.keys;
  const fwd = (k['KeyW'] || k['ArrowUp'] ? 1 : 0) - (k['KeyS'] || k['ArrowDown'] ? 1 : 0);
  const str = (k['KeyD'] || k['ArrowRight'] ? 1 : 0) - (k['KeyA'] || k['ArrowLeft'] ? 1 : 0);
  const boost = (k['ShiftLeft'] || k['ShiftRight']) ? 3.4 : 1.0;
  const speed = 16 * boost;
  // direction vectors from yaw
  const sinY = Math.sin(w.yaw), cosY = Math.cos(w.yaw);
  const fx = -sinY, fz = -cosY;      // forward (camera looks toward -Z at yaw=0)
  const rx = cosY, rz = -sinY;       // right
  let mx = fx * fwd + rx * str, mz = fz * fwd + rz * str;
  const ml = Math.hypot(mx, mz);
  if (ml > 0.001) { mx /= ml; mz /= ml; }
  const targetVx = mx * speed, targetVz = mz * speed;
  w.vel.x += (targetVx - w.vel.x) * Math.min(1, dt * 8);
  w.vel.z += (targetVz - w.vel.z) * Math.min(1, dt * 8);
  w.pos.x += w.vel.x * dt; w.pos.z += w.vel.z * dt;
  // simple collision: plaza obelisk pool & keep out of a few big footprints (approx circles from buildings near walkable area)
  const distC = Math.hypot(w.pos.x, w.pos.z);
  if (distC < 48) { // reflecting pool + obelisk in plaza centre
    const s = 48 / Math.max(1e-3, distC); w.pos.x *= s; w.pos.z *= s;
  }
  // keep inside city
  const rr = Math.hypot(w.pos.x, w.pos.z);
  if (rr > 1400) { w.pos.x *= 1400 / rr; w.pos.z *= 1400 / rr; }
  // bob
  const moving = Math.hypot(w.vel.x, w.vel.z);
  w.bob += dt * (4.5 + moving * 0.42);
  const bobY = Math.sin(w.bob * 2.0) * Math.min(0.06, moving * 0.004) * 2.2;
  cam.position.set(w.pos.x, 1.72 + bobY, w.pos.z);
  // orientation
  const e = new THREE.Euler(w.pitch, w.yaw, 0, 'YXZ');
  cam.quaternion.setFromEuler(e);
}

// ---------------------------------------------------------------------------
// MODES
// ---------------------------------------------------------------------------
function setMode(mode, silent) {
  if (S.loading) return;
  const prev = S.mode;
  if (mode === prev && !silent) { /* still refresh UI */ }
  if (mode === 'walk') {
    if (S.tour.active) stopTour(true);
    S.orbit.active = false; S.camTween = null;
    // start at a nice spot near the plaza looking at the landmark
    if (prev !== 'walk') {
      const p = $('plaza') ? null : null;
      const start = new THREE.Vector3(0, 1.72, 128);
      // if a building is selected, walk near it
      if (S.selectedId > 0 && S.byId.get(S.selectedId)) {
        const b = S.byId.get(S.selectedId);
        const d = Math.hypot(b.cx, b.cz) || 1;
        const r = Math.max(20, b.radius + 26);
        start.set(b.cx - (b.cx / d) * r, 1.72, b.cz - (b.cz / d) * r);
      }
      S.walk.pos.copy(start);
      const dx = -start.x, dz = -start.z; // face city centre
      S.walk.yaw = Math.atan2(-dx, -dz);
      S.walk.pitch = 0.08;
      S.walk.vel.set(0, 0, 0);
    }
    S.controls.enabled = false;
    document.body.classList.add('walk');
    S.mode = 'walk';
    // request pointer lock on user gesture (click will also do)
    if (!silent) toast('第一人称漫游：W A S D 移动，鼠标环视，Esc 退出');
  } else {
    if (prev === 'walk') {
      document.body.classList.remove('walk');
      if (document.pointerLockElement) document.exitPointerLock();
      S.controls.enabled = true;
      // restore orbit camera near walk pos
      S.controls.target.set(S.walk.pos.x * 0.2, 60, S.walk.pos.z * 0.2);
      S.camera.position.set(S.walk.pos.x, 120, S.walk.pos.z + 160);
      S.controls.update();
    }
    S.mode = mode;
    if (mode === 'overview' && prev !== 'overview') {
      S.orbit.active = false;
      flyTo([640, 350, -560], [0, 176, 0], 1.5);
    }
    if (mode === 'inspect' && prev === 'overview') {
      // if nothing selected, target landmark
      if (S.selectedId <= 0) selectBuilding(1, true);
      else focusSelected(true);
    }
  }
  // UI buttons
  document.querySelectorAll('#modes button').forEach((btn) => btn.classList.toggle('active', btn.dataset.mode === S.mode));
}

function focusSelected(silent) {
  const b = S.byId.get(S.selectedId);
  if (!b) return;
  const target = new THREE.Vector3(b.cx, b.h * 0.48, b.cz);
  const radius = Math.max(b.radius * 2.6, b.h * 0.95, 140);
  const ang = Math.atan2(S.camera.position.z - b.cz, S.camera.position.x - b.cx);
  const pos = [b.cx + Math.cos(ang) * radius, b.h * 0.55 + radius * 0.28, b.cz + Math.sin(ang) * radius];
  stopTour(true);
  S.orbit.active = false;
  flyTo(pos, [target.x, target.y, target.z], 1.7);
}

// ---------------------------------------------------------------------------
// SELECTION / INFO
// ---------------------------------------------------------------------------
function selectBuilding(id, fly) {
  S.selectedId = id;
  S.selA = id;
  if (id > 0 && S.byId.get(id)) {
    const b = S.byId.get(id);
    showInfo(b);
    if (fly) focusSelected(true);
    startOrbit(new THREE.Vector3(b.cx, b.h * 0.45, b.cz), Math.max(b.radius * 3.0, b.h * 1.05, 150), b.h * 0.56 + 56, 0.14);
    // highlight index
    document.querySelectorAll('.iitem').forEach((el) => el.classList.toggle('sel', +el.dataset.id === id));
  } else {
    hideInfo();
  }
}
function showInfo(b) {
  const info = $('info');
  $('infoName').textContent = b.name;
  $('infoEn').textContent = b.en;
  $('infoH').innerHTML = Math.round(b.h) + '<i>m</i>';
  $('infoF').innerHTML = Math.max(2, Math.round(b.h / 4.2)) + '<i>层</i>';
  $('infoD').innerHTML = Math.round(Math.hypot(b.cx, b.cz)) + '<i>m</i>';
  $('infoDesc').textContent = b.desc || '';
  const tag = { landmark: 'LANDMARK · 中央地标', supertall: 'SUPERTALL · A 环主塔', tower: 'TOWER · 城市塔楼', hub: 'TRANSIT · 交通枢纽' }[b.kind] || 'BUILDING';
  $('infoTag').textContent = tag;
  info.classList.add('on');
}
function hideInfo() { $('info').classList.remove('on'); }

// Raycast picking on the facade mesh using meta attribute (per-vertex building id)
const _ray = new THREE.Raycaster();
function pickBuilding(clientX, clientY) {
  const rect = S.renderer.domElement.getBoundingClientRect();
  const nx = ((clientX - rect.left) / rect.width) * 2 - 1;
  const ny = -((clientY - rect.top) / rect.height) * 2 + 1;
  _ray.setFromCamera(new THREE.Vector2(nx, ny), S.camera);
  _ray.far = 6000;
  const hits = _ray.intersectObject(S.cityMesh, false);
  if (!hits.length) {
    // check water/ground? no building
    return 0;
  }
  const hit = hits[0];
  const geo = S.cityGeo;
  const metaAttr = geo.attributes.aMeta;
  if (!metaAttr) return 0;
  const id = Math.round(metaAttr.getX(hit.face.a));
  const kind = Math.round(metaAttr.getY(hit.face.a));
  return kind > 0.5 ? id : 0;
}

// ---------------------------------------------------------------------------
// HUD
// ---------------------------------------------------------------------------
function toast(msg, ms = 2600) {
  const el = $('toast'); if (!el) return;
  el.textContent = msg; el.classList.add('on');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.remove('on'), ms);
}
function updateHudLive() {
  // nothing per-frame for now
}
function buildIndex() {
  const list = $('indexList');
  if (!list) return;
  const groups = [
    ['中央地标', (b) => b.kind === 'landmark'],
    ['A 环主塔群', (b) => b.kind === 'supertall'],
    ['交通枢纽', (b) => b.kind === 'hub'],
    ['B / C 环塔楼', (b) => b.kind === 'tower'],
  ];
  let html = '';
  for (const [title, pred] of groups) {
    const items = S.buildings.filter(pred);
    if (!items.length) continue;
    html += `<div class="igrp">${title} · ${items.length}</div>`;
    for (const b of items) {
      html += `<button class="iitem" data-id="${b.id}"><span class="num">${String(b.id).padStart(2, '0')}</span><span class="nm">${b.name}</span><span class="ht">${Math.round(b.h)}<i>m</i></span></button>`;
    }
  }
  list.innerHTML = html;
  list.querySelectorAll('.iitem').forEach((el) => {
    el.addEventListener('click', () => {
      const id = +el.dataset.id;
      S.orbit.active = false;
      selectBuilding(id, true);
      setMode('inspect', true);
    });
  });
}
function initHUD() {
  buildIndex();
  $('btnEnv').addEventListener('click', () => { applyEnv(S.env === 0 ? 1 : 0); toast(S.env === 0 ? '蓝调时刻' : '白昼模式'); });
  $('btnTour').addEventListener('click', () => { if (S.tour.active) stopTour(); else startTour(); });
  $('btnOrbit').addEventListener('click', () => {
    if (S.orbit.active) { S.orbit.active = false; toast('已停止自动环绕'); return; }
    let b = S.byId.get(S.selectedId);
    if (!b) { b = S.byId.get(1); selectBuilding(1, false); }
    setMode('inspect', true);
    S.tour && stopTour(true);
    const c = new THREE.Vector3(b.cx, b.h * 0.45, b.cz);
    const radius = Math.max(b.radius * 3.0, b.h * 1.02, 150);
    flyTo([c.x + radius * 0.8, b.h * 0.56 + 40, c.z + radius * 0.8], [c.x, c.y, c.z], 1.4, () => {
      startOrbit(c, radius, b.h * 0.56 + 56, 0.16);
    });
    toast('自动环绕：' + b.name);
  });
  $('btnIndex').addEventListener('click', () => { $('index').classList.toggle('hidden'); });
  $('btnHelp').addEventListener('click', () => { $('help').classList.toggle('on'); });
  document.querySelectorAll('[data-close]').forEach((btn) => btn.addEventListener('click', () => {
    const t = btn.dataset.close;
    if (t === 'index') $('index').classList.add('hidden'); else $('help').classList.remove('on');
  }));
  $('infoClose').addEventListener('click', () => { selectBuilding(-1); });
  $('infoFocus').addEventListener('click', () => { if (S.selectedId > 0) { setMode('inspect', true); focusSelected(); } });
  $('infoWalk').addEventListener('click', () => { setMode('walk'); });
  document.querySelectorAll('#modes button').forEach((btn) => {
    btn.addEventListener('click', () => {
      const m = btn.dataset.mode;
      if (m === 'walk') setMode('walk');
      else if (m === 'inspect') { if (S.mode !== 'inspect') setMode('inspect'); }
      else { stopTour(true); setMode('overview'); startOrbitOverviewReturn(); }
    });
  });
  // index panel closed by default (toggle via top bar / key I)
  $('index').classList.add('hidden');
  // quality badge
  const el = $('qtext'); if (el) el.textContent = QUALITY[S.quality].name + ' · --fps';
}
function startOrbitOverviewReturn() {
  S.orbit.active = false;
  stopTour(true);
  flyTo([640, 350, -560], [0, 176, 0], 1.5);
}

// ---------------------------------------------------------------------------
// EVENTS
// ---------------------------------------------------------------------------
function initEvents() {
  const canvas = S.renderer.domElement;
  window.addEventListener('resize', () => { resize(); });

  // --- pointer picking (click without drag) ---
  let downX = 0, downY = 0, downT = 0, moved = false;
  canvas.addEventListener('pointerdown', (e) => {
    downX = e.clientX; downY = e.clientY; downT = performance.now(); moved = false;
    if (S.mode === 'walk') {
      S.walk.drag = true;
      if (!document.pointerLockElement && canvas.requestPointerLock) canvas.requestPointerLock();
    }
    if (S.tour.active) stopTour();
  });
  window.addEventListener('pointermove', (e) => {
    if (Math.hypot(e.clientX - downX, e.clientY - downY) > 5) moved = true;
    if (S.mode === 'walk' && S.walk.drag) {
      if (document.pointerLockElement === canvas) {
        S.walk.yaw -= e.movementX * 0.0022;
        S.walk.pitch = clamp(S.walk.pitch - e.movementY * 0.0022, -1.45, 1.45);
      } else {
        // drag-look fallback when pointer lock unavailable
        S.walk.yaw -= e.movementX * 0.0032;
        S.walk.pitch = clamp(S.walk.pitch - e.movementY * 0.0032, -1.45, 1.45);
      }
    } else if (S.mode !== 'walk' && !S.tour.active) {
      // hover highlight (throttled)
      if (performance.now() - (initEvents._lastHover || 0) > 90 && e.target === canvas) {
        initEvents._lastHover = performance.now();
        const id = pickBuilding(e.clientX, e.clientY);
        if (id !== S.selB) { S.selB = id; S.hoverId = id; }
        canvas.style.cursor = id > 0 ? 'pointer' : 'grab';
      }
    }
  });
  window.addEventListener('pointerup', (e) => {
    S.walk.drag = false;
    if (e.target !== canvas) return;
    if (S.mode === 'walk' || S.tour.active) return;
    if (!moved && performance.now() - downT < 420) {
      const id = pickBuilding(e.clientX, e.clientY);
      if (id > 0) {
        setMode('inspect', true);
        selectBuilding(id, false);
        S.orbit.active = false;
        focusSelected();
        startOrbit(new THREE.Vector3(S.byId.get(id).cx, S.byId.get(id).h * 0.45, S.byId.get(id).cz), Math.max(S.byId.get(id).radius * 3.0, S.byId.get(id).h * 1.05, 150), S.byId.get(id).h * 0.56 + 56, 0.14);
      } else if (S.selectedId > 0) {
        selectBuilding(-1);
      }
    }
  });
  canvas.addEventListener('dblclick', (e) => {
    if (S.mode === 'walk' || S.tour.active) return;
    const id = pickBuilding(e.clientX, e.clientY);
    if (id > 0) { setMode('inspect', true); selectBuilding(id, true); }
  });
  // stop orbit & tour as soon as user grabs the camera
  S.controls.addEventListener('start', () => {
    if (S.orbit.active) { S.orbit.active = false; }
    if (S.tour.active) stopTour();
    if (S.camTween) { S.camTween = null; }
  });
  document.addEventListener('pointerlockchange', () => {
    if (S.mode === 'walk' && document.pointerLockElement !== canvas) {
      // don't auto-exit; drag-look fallback continues
    }
  });

  // --- keyboard ---
  window.addEventListener('keydown', (e) => {
    if (e.target && /INPUT|TEXTAREA/.test(e.target.tagName)) return;
    const code = e.code;
    if (S.mode === 'walk') {
      S.walk.keys[code] = true;
      if (code === 'Escape') { setMode('inspect'); }
      if (code === 'KeyR') { S.walk.pos.set(0, 1.72, 128); S.walk.yaw = Math.PI; S.walk.pitch = 0.08; S.walk.vel.set(0, 0, 0); }
      if (code === 'Digit1' || code === 'Digit2') { S.walk.keys[code] = false; }
      if (code === 'Space') e.preventDefault();
      return;
    }
    if (code === 'KeyW' || code === 'KeyA' || code === 'KeyS' || code === 'KeyD') {
      // ignore
    }
    if (code === 'Digit1') { stopTour(true); setMode('overview'); startOrbitOverviewReturn(); }
    else if (code === 'Digit2') { setMode('inspect'); }
    else if (code === 'Digit3') { setMode('walk'); }
    else if (code === 'KeyN') { applyEnv(S.env === 0 ? 1 : 0); toast(S.env === 0 ? '蓝调时刻' : '白昼模式'); }
    else if (code === 'KeyT') { if (S.tour.active) stopTour(); else startTour(); }
    else if (code === 'KeyO') { $('btnOrbit').click(); }
    else if (code === 'KeyI') { $('index').classList.toggle('hidden'); }
    else if (code === 'KeyR') { if (S.selectedId > 0) focusSelected(); else startOrbitOverviewReturn(); }
    else if (code === 'Escape') { if (S.tour.active) stopTour(); else if (S.selectedId > 0) selectBuilding(-1); else $('help').classList.remove('on'); }
    else if (code === 'Slash' || (code === 'Slash' && e.shiftKey)) { $('help').classList.toggle('on'); }
    else if (code === 'F1') { e.preventDefault(); $('help').classList.toggle('on'); }
  });
  window.addEventListener('keyup', (e) => { S.walk.keys[e.code] = false; });
  window.addEventListener('blur', () => { S.walk.keys = {}; });
  // wheel zoom is OrbitControls; in walk mode use wheel to adjust speed? keep default (prevent page scroll)
  canvas.addEventListener('wheel', (e) => { if (S.mode === 'walk') e.preventDefault(); }, { passive: false });
  canvas.addEventListener('contextmenu', (e) => e.preventDefault());
}


// ---------------------------------------------------------------------------
// GO
// ---------------------------------------------------------------------------
boot();
