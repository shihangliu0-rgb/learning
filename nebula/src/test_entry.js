import * as THREE from 'three';
import { FacadeBuilder, ellipse, superellipse, prismPart } from './geo.js';
import { U, makeFacadeMaterial, makeEnvBakeMaterial, makeShadowDepthMaterial } from './materials.js';
import { SKY_VERT, SKY_FRAG } from './glsl.js';
import * as B from './bldg.js';

const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setSize(innerWidth, innerHeight);
renderer.setPixelRatio(1);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.15;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(48, innerWidth / innerHeight, 2, 30000);
const params = new URLSearchParams(location.search);
camera.position.set(+(params.get('cx') ?? 520), +(params.get('cy') ?? 380), +(params.get('cz') ?? 760));
camera.lookAt(+(params.get('lx') ?? 0), +(params.get('ly') ?? 160), +(params.get('lz') ?? 0));

// sky
const sky = new THREE.Mesh(new THREE.SphereGeometry(14000, 48, 24), new THREE.ShaderMaterial({
  uniforms: { ...U, uStars: U.uStars }, vertexShader: SKY_VERT, fragmentShader: SKY_FRAG, side: THREE.BackSide, depthWrite: false,
}));
sky.frustumCulled = false;
scene.add(sky);

// env bake
const bakeMat = makeEnvBakeMaterial();
const bakeScene = new THREE.Scene();
const bakeQuad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), bakeMat);
bakeQuad.frustumCulled = false;
bakeScene.add(bakeQuad);
const envRT = new THREE.WebGLRenderTarget(1024, 512, { type: THREE.HalfFloatType, depthBuffer: false, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, generateMipmaps: true });
renderer.setRenderTarget(envRT);
renderer.render(bakeScene, camera);
renderer.setRenderTarget(null);
U.uEnvMap.value = envRT.texture;
U.uEnvMaxLod.value = 9;

// shadow map (directional, top-down ortho)
const SH = 2048, SH_EXT = 520;
const shadowRT = new THREE.WebGLRenderTarget(SH, SH, { type: THREE.HalfFloatType, depthBuffer: true });
shadowRT.depthTexture = new THREE.DepthTexture(SH, SH);
shadowRT.depthTexture.type = THREE.UnsignedIntType;
const sunCam = new THREE.OrthographicCamera(-SH_EXT, SH_EXT, SH_EXT, -SH_EXT, 1, 2600);
const sd = U.uSunDir.value.clone(); sd.y = 0.62; sd.normalize();
sunCam.position.copy(sd).multiplyScalar(1300);
sunCam.lookAt(0, 0, 0);
sunCam.updateMatrixWorld();
sunCam.updateProjectionMatrix();
U.uShadowMatrix.value.multiplyMatrices(sunCam.projectionMatrix, sunCam.matrixWorldInverse);
U.uShadowMap.value = shadowRT.depthTexture;
U.uShadowTexel.value.set(1 / SH, 1 / SH);

// buildings
const fb = new FacadeBuilder();
const hero = [
  ['NEBULA 星云之塔', (m) => B.buildLandmark(fb, m)],
  ['HELIX 螺旋塔', (m) => B.buildHelix(fb, 222, 92, m)],
  ['ECLIPSE 双子塔', (m) => B.buildEclipse(fb, 92, 222, m)],
  ['CASCADE 阶梯塔', (m) => B.buildCascade(fb, -92, 222, m)],
  ['ORBITAL 轨道塔', (m) => B.buildOrbital(fb, -222, -92, m)],
  ['AURA 帆塔', (m) => B.buildAura(fb, -222, 92, m)],
  ['PRISM 棱晶塔', (m) => B.buildPrism(fb, 92, -222, m)],
  ['LUMEN 月牙塔', (m) => B.buildLumen(fb, 222, -92, m)],
  ['VERTEX 双子塔', (m) => B.buildVertex(fb, -92, -222, m)],
];
const before = fb.vertCount;
const t0 = performance.now();
const solo = +(params.get('solo') ?? 0);
let centers = [];
hero.forEach(([n, f], i) => { if (solo && i + 1 !== solo) return; centers[i] = f([i + 1, 0]); });
if (solo && centers[solo-1]) { const c = centers[solo-1]; const cyFrac = params.get('cyFrac'); const r = params.get('r') ? +params.get('r') : c.height * 1.15; const ang = +(params.get('ang') ?? 0.9); const el = +(params.get('el') ?? 0.22); const cy0 = c.height*(cyFrac ? +cyFrac : 0.52); camera.position.set(c.cx + Math.sin(ang)*Math.cos(el)*r, cy0 + Math.sin(el)*r, c.cz + Math.cos(ang)*Math.cos(el)*r); camera.lookAt(c.cx, cy0, c.cz); }
console.log('hero verts', fb.vertCount - before, 'ms', (performance.now() - t0).toFixed(0));

const geo = fb.build();
const mat = makeFacadeMaterial();
const mesh = new THREE.Mesh(geo, mat);
scene.add(mesh);

// ground plane placeholder
const gmat = new THREE.MeshBasicMaterial({ color: 0x0a0c15 });
const ground = new THREE.Mesh(new THREE.CircleGeometry(4000, 48), gmat);
ground.rotation.x = -Math.PI / 2;
ground.position.y = -0.05;
scene.add(ground);
// water disc placeholder
const wmat = new THREE.MeshBasicMaterial({ color: 0x101828 });
const water = new THREE.Mesh(new THREE.CircleGeometry(1, 24), wmat);

// lights uniforms for dusk
U.uDusk.value = 1.0; U.uDay.value = 0.0; U.uDayMix.value = 0.0;
U.uAmbient.value.setRGB(0.135, 0.165, 0.31);
U.uSunCol.value.setRGB(0.62, 0.42, 0.48);
U.uLit.value = 0.50;

// shadow pass
const shadowMat = makeShadowDepthMaterial();
scene.overrideMaterial = shadowMat;
const oldBg = scene.background;
renderer.setRenderTarget(shadowRT);
renderer.setClearColor(0xffffff, 1);
renderer.clear();
renderer.render(scene, sunCam);
renderer.setRenderTarget(null);
scene.overrideMaterial = null;
renderer.setClearColor(0x000000, 1);

renderer.render(scene, camera);
console.log('render calls', renderer.info.render.calls, 'tris', renderer.info.render.triangles, 'programs', renderer.info.programs.length);
window.__info = { verts: geo.attributes.position.count, tris: geo.index.count / 3 };
window.__done = true;
