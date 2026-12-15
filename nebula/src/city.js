// ---------------------------------------------------------------------------
// NEBULA — city masterplan: terrain, water, roads, skyways, props, rings B/C/D
// ---------------------------------------------------------------------------
import * as THREE from 'three';
import {
  newPart, loftPart, loftRingsFromSpec, capPart, torusPart, strutPart, tubePart, ribbonPart, sweepPart,
  rrectSection, gridPatch, ellipse, superellipse, roundedRect, xformPts, signedArea, transformPart,
  sampleLoftSpec, wallStrip, bandTop, pathStrip, polyFlat, catmull2D, offsetLine, mergeSimple, FacadeBuilder,
} from './geo.js';
import {
  PI, TAU, ST, NOZ, zone, W, interpSpec, loftStack, loftBand, glowRing, haloRing, haloPoint, spire,
  ringPath, rrPlan, prismBand,
} from './kit.js';
import { genericTower, unitShapeGeo, partToGeo, rng } from './gen.js';
import * as HERO from './bldg.js';

// ---------------------------------------------------------------------------
// Masterplan layout
// ---------------------------------------------------------------------------
export const LAYOUT = {
  riverPts: [
    [2600, 1900], [1500, 1500], [760, 1180], [430, 1000], [300, 720], [400, 420], [560, 200], [540, -80],
    [330, -320], [150, -560], [190, -800], [420, -1080], [860, -1260], [1600, -1500], [2600, -1720],
  ],
  lakeCenter: [-1010, 860], lakeRx: 330, lakeRz: 250, lakeRot: -0.35,
  parkCenter: [-760, -60], parkRx: 300, parkRz: 230, parkRot: 0.25,
  plazaCenter: [0, 0], plazaRx: 128, plazaRz: 108,
  ringA: 240,
  ringB: 480,
  ringC: 780,
  ringD: 1060,
};
// ring A heroes: angle(deg), builder, name, desc
export const RING_A = [
  { deg: 22.5, fn: (b, x, z, m) => HERO.buildHelix(b, x, z, m), name: 'HELIX 螺旋塔', en: 'Helix Tower', h: 464, desc: '450 米扭转超高层，塔身自下而上旋转约 180°，高技派斜交网格立面。' },
  { deg: 67.5, fn: (b, x, z, m) => HERO.buildEclipse(b, x, z, m), name: 'ECLIPSE 双子塔', en: 'Eclipse Twins', h: 396, desc: '380 米与 342 米的双塔，通过三道空中连廊与倾斜巨环相连。' },
  { deg: 112.5, fn: (b, x, z, m) => HERO.buildCascade(b, x, z, m), name: 'CASCADE 阶梯塔', en: 'Cascade Terraces', h: 354, desc: '七级退台构成的阶梯式塔楼，每级屋顶设空中花园与环形灯带。' },
  { deg: 157.5, fn: (b, x, z, m) => HERO.buildAura(b, x, z, m), name: 'AURA 帆形塔', en: 'Aura Sail', h: 316, desc: '参数化曲面帆形塔楼，月牙形平面向上收束成薄翼。' },
  { deg: 202.5, fn: (b, x, z, m) => HERO.buildOrbital(b, x, z, m), name: 'ORBITAL 悬挑塔', en: 'Orbital Cantilevers', h: 383, desc: '365 米塔身外悬挑五组胶囊式空中舱体，如轨道站般环绕塔身。' },
  { deg: 247.5, fn: (b, x, z, m) => HERO.buildVertex(b, x, z, m), name: 'VERTEX 双子塔', en: 'Vertex Twins', h: 246, desc: '两座方尖碑式塔楼，外立面设有 X 形巨型斜撑与双道连廊。' },
  { deg: 292.5, fn: (b, x, z, m) => HERO.buildPrism(b, x, z, m), name: 'PRISM 棱晶塔', en: 'Prism Crystal', h: 280, desc: '折面三角晶体塔，顶部为发光晶体冠与三枚悬浮晶片。' },
  { deg: 337.5, fn: (b, x, z, m) => HERO.buildLumen(b, x, z, m), name: 'LUMEN 月牙塔', en: 'Lumen Crescent', h: 288, desc: '272 米月牙形板式塔，凹面设钛金属脊柱鳍与光带。' },
];
export const LANDMARK = { name: 'NEBULA 星云之塔', en: 'Nebula Spire', h: 600, desc: '600 米城市地标：三叶扭转塔身、四层不对称悬挑空中露台、三重倾斜光环与发光晶体冠。' };
// ring B specials
export const RING_B = [
  { deg: 10, fn: (b, x, z, m) => HERO.buildArch(b, x, z, m, { rot0: 0.45, colorId: 1 }), name: 'ARC 弧形酒店', en: 'Arc Hotel', h: 196, desc: 'C 形弧面酒店，两端以 190 米核心筒收束。' },
  { deg: 40, fn: (b, x, z, m) => HERO.buildSlabPair(b, x, z, m), name: 'SLATE 板式双塔', en: 'Slate Slabs', h: 224, desc: '两座带深翼鳍的板式塔，由空中连桥相接。' },
  { deg: 70, fn: (b, x, z, m) => HERO.buildDrum(b, x, z, m), name: 'DRUM 鼓形塔', en: 'Drum Tower', h: 266, desc: '236 米鼓形塔，顶部悬浮双重钛金光环。' },
  { deg: 100, fn: (b, x, z, m) => HERO.buildTripod(b, x, z, m), name: 'TRIPOD 三叉塔', en: 'Tripod', h: 202, desc: 'Y 形三翼塔楼围绕中央核心筒展开。' },
  { deg: 130, fn: (b, x, z, m) => HERO.buildArch(b, x, z, m, { rot0: 2.6, seed: 0.55, colorId: 3, H: 168, R: 46 }), name: 'CRESCENT 弧塔', en: 'Crescent', h: 224, desc: '第二座弧形塔楼，与 ARC 遥相呼应。' },
  { deg: 160, fn: (b, x, z, m) => HERO.buildSlabPair(b, x, z, m, 0.66), name: 'SLATE II 双塔', en: 'Slate II', h: 224, desc: '板式双塔的变体，塔冠采用紫色灯带。' },
  { deg: 190, fn: (b, x, z, m) => HERO.buildDrum(b, x, z, m, 0.21), name: 'DRUM II 鼓形塔', en: 'Drum II', h: 266, desc: '鼓形塔的变体。' },
  { deg: 220, fn: (b, x, z, m) => HERO.buildArch(b, x, z, m, { rot0: 4.5, seed: 0.77, colorId: 0, H: 140, R: 40 }), name: 'ARC II 弧塔', en: 'Arc II', h: 190, desc: '低矮弧形塔，形成 B 环的南侧入口。' },
];
// hand-tuned ring C towers (angle deg, opts for genericTower)
export const RING_C = [
  [5, { h: 262, rx: 24, rz: 24, kind: 'lobe', lobes: 8, amp: 0.05, styleShaft: ST.tita(0.51, 3.0, 4.4), crownType: 'halo', zoneColor: 2, twist: 0.3, strips: [0.4, 2.0] }],
  [20, { h: 318, rx: 22, rz: 26, styleShaft: ST.ribbon(0.52, 3.8, 5.0), crownType: 'spire', zoneColor: 3, twist: 0.9, strips: [0.79, 2.36, 3.93], stripColor: 2 }],
  [35, { h: 228, rx: 28, rz: 20, styleShaft: ST.glass(0.53, 3.6, 4.2), crownType: 'crown', zoneColor: 0, exp: 2.2 }],
  [50, { h: 344, rx: 21, rz: 21, kind: 'super', exp: 2.2, styleShaft: ST.fins(0.54, 4.6, 4.4), crownType: 'fins', zoneColor: 1, flare: 0.55, strips: [0.79, 3.93], stripColor: 2 }],
  [65, { h: 246, rx: 20, rz: 24, styleShaft: ST.tita(0.55, 3.2, 4.4), crownType: 'lantern', zoneColor: 3, twist: -0.7, bulge: 0.10 }],
  [80, { h: 286, rx: 26, rz: 26, styleShaft: ST.veil(0.56, 4.0, 5.0), crownType: 'halo', zoneColor: 2, waist: 0.10, crownColor: 2 }],
  [95, { h: 334, rx: 24, rz: 18, styleShaft: ST.glass(0.57, 3.6, 4.2), crownType: 'spire', zoneColor: 1, leanX: -8, strips: [0.79, 3.93], stripColor: 0 }],
  [110, { h: 258, rx: 23, rz: 23, kind: 'lobe', lobes: 3, amp: 0.11, styleShaft: ST.ribbon(0.58, 3.6, 5.0), crownType: 'crown', zoneColor: 2, twist: 0.5 }],
  [125, { h: 298, rx: 20, rz: 28, styleShaft: ST.punched(0.59, 4, 3.8), crownType: 'ring', zoneColor: 0, rot0: 0.4 }],
  [140, { h: 218, rx: 30, rz: 22, styleShaft: ST.glass(0.60, 3.8, 4.2), crownType: 'halo', zoneColor: 3, exp: 3.2 }],
  [155, { h: 312, rx: 22, rz: 22, kind: 'super', exp: 4.6, styleShaft: ST.tita(0.61, 2.8, 4.6), crownType: 'spire', zoneColor: 2, twist: 1.3, collars: [0.3, 0.62] }],
  [170, { h: 246, rx: 24, rz: 24, styleShaft: ST.fins(0.62, 4.4, 4.2), crownType: 'fins', zoneColor: 0, flare: 0.42 }],
  [185, { h: 280, rx: 27, rz: 21, styleShaft: ST.veil(0.63, 4.2, 5.0), crownType: 'lantern', zoneColor: 2, twist: 0.6 }],
  [200, { h: 356, rx: 22, rz: 22, kind: 'lobe', lobes: 5, amp: 0.06, styleShaft: ST.glass(0.64, 3.4, 4.4), crownType: 'spire', zoneColor: 3, strips: [0.3, 1.55, 2.8, 4.05], stripColor: 2 }],
  [215, { h: 238, rx: 26, rz: 24, styleShaft: ST.tita(0.65, 3.4, 4.4), crownType: 'ring', zoneColor: 1 }],
  [230, { h: 304, rx: 23, rz: 19, styleShaft: ST.ribbon(0.66, 3.6, 5.0), crownType: 'crown', zoneColor: 2, twist: -1.0 }],
  [245, { h: 262, rx: 25, rz: 25, styleShaft: ST.glass(0.67, 3.8, 4.2), crownType: 'halo', zoneColor: 0, waist: 0.08 }],
  [260, { h: 326, rx: 24, rz: 20, styleShaft: ST.fins(0.68, 4.2, 4.4), crownType: 'spire', zoneColor: 1, strips: [0.79, 3.93], stripColor: 3 }],
  [275, { h: 224, rx: 28, rz: 22, styleShaft: ST.glass(0.69, 3.8, 4.2), crownType: 'crown', zoneColor: 2, exp: 2.4 }],
  [290, { h: 292, rx: 22, rz: 26, styleShaft: ST.veil(0.70, 4.0, 5.0), crownType: 'fins', zoneColor: 3, twist: 0.4 }],
  [305, { h: 248, rx: 24, rz: 24, kind: 'lobe', lobes: 4, amp: 0.09, styleShaft: ST.tita(0.71, 3.0, 4.4), crownType: 'halo', zoneColor: 2 }],
  [320, { h: 340, rx: 21, rz: 25, styleShaft: ST.glass(0.72, 3.4, 4.4), crownType: 'spire', zoneColor: 0, twist: 0.8, strips: [0.79, 2.36, 3.93], stripColor: 2 }],
  [335, { h: 268, rx: 26, rz: 22, styleShaft: ST.ribbon(0.73, 3.8, 5.0), crownType: 'lantern', zoneColor: 1 }],
  [350, { h: 236, rx: 25, rz: 25, styleShaft: ST.punched(0.74, 4, 3.8), crownType: 'ring', zoneColor: 2, rot0: 0.2 }],
];

// ---------------------------------------------------------------------------
// TERRAIN / WATER / ROADS
// ---------------------------------------------------------------------------
export function buildGround() {
  // ground parts: { kind, halfW, seed, accent, part }
  const defs = [];
  const addFlat = (pts, y, kind, halfW, seed, accent) => {
    const part = polyFlat(pts, y);
    defs.push({ part, gnd: [kind, halfW, seed, accent] });
  };
  const addStrip = (pts, halfW, y, kind, seed, accent, closed = false) => {
    const p = closed ? [...pts, pts[0], pts[1]] : pts;
    const part = pathStrip(p, halfW, y);
    defs.push({ part, gnd: [kind, halfW, seed, accent] });
  };
  // 1) far urban ground: huge ring (hole around the detailed city r≈1450)
  {
    const N = 72;
    const inner = ellipse(1420, 1420, N), outer = ellipse(26000, 26000, N);
    const part = bandTop(outer, inner, 0, true);
    defs.push({ part, gnd: [6, 1, 0.3, 0] });
  }
  // 2) inner base ground (asphalt-ish dark) as a fan at y=-0.02
  addFlat(ellipse(1440, 1440, 72), -0.02, 1, 1, 0.5, 0);

  // 3) radial boulevards (8 × 2 sides) + ring roads
  const radAngles = [];
  for (let k = 0; k < 8; k++) radAngles.push((22.5 + k * 45) * PI / 180);
  for (const a of radAngles) {
    // from 150 to 1420
    const p0 = [Math.cos(a) * 150, Math.sin(a) * 150];
    const p1 = [Math.cos(a) * 1420, Math.sin(a) * 1420];
    const n = 16, pts = [];
    for (let i = 0; i <= n; i++) pts.push([p0[0] + (p1[0] - p0[0]) * i / n, p0[1] + (p1[1] - p0[1]) * i / n]);
    // slice into 4 pieces so uv/seed vary, slight lateral polish
    for (let s = 0; s < 4; s++) {
      const seg = pts.slice(s * 4, s * 4 + 5);
      addStrip(seg, 15, 0.07, 0, 0.2 + s * 0.13 + a, 1);
    }
  }
  // ring roads A / B / C / D
  const rings = [[112, 13, 0.3], [356, 15, 0.45], [632, 15, 0.6], [916, 15, 0.75], [1196, 15, 0.9]];
  for (const [r, hw, sd] of rings) {
    const N = 96;
    for (let k = 0; k < 8; k++) {
      const pts = [];
      for (let i = 0; i <= 13; i++) {
        const a = (k * 12 + i) / N * TAU;
        pts.push([Math.cos(a) * r, Math.sin(a) * r]);
      }
      addStrip(pts, hw, 0.08, 0, sd + k * 0.07, 1);
    }
  }
  // 4) central plaza disc (stone)
  addFlat(ellipse(100, 100, 56), 0.035, 2, 100, 0.2, 2);
  // 5) ring A block pads (paved plinths under towers, R 24 each)
  for (const rA of RING_A) {
    const a = rA.deg * PI / 180;
    const cx = Math.cos(a) * LAYOUT.ringA, cz = Math.sin(a) * LAYOUT.ringA;
    addFlat(ellipse(50, 50, 28, cx, cz), 0.05, 2, 50, 0.1 + rA.deg, 0);
  }
  // 6) park: green belt with paths
  {
    const pc = LAYOUT.parkCenter, pr = LAYOUT.parkRx, pz = LAYOUT.parkRz, rot = LAYOUT.parkRot;
    // irregular blob
    const pts = [];
    const M = 44;
    for (let i = 0; i < M; i++) {
      const a = (i / M) * TAU;
      const rr = 1 + 0.12 * Math.sin(a * 3 + 0.4) + 0.07 * Math.sin(a * 5 + 1.2);
      const x = Math.cos(a) * pr * rr, z = Math.sin(a) * pz * rr;
      pts.push([pc[0] + x * Math.cos(rot) - z * Math.sin(rot), pc[1] + x * Math.sin(rot) + z * Math.cos(rot)]);
    }
    addFlat(pts, 0.055, 3, 200, 0.3, 0);
    // winding paths
    const pathA = catmull2D([[pc[0] - 210, pc[1] - 60], [pc[0] - 80, pc[1] + 40], [pc[0] + 40, pc[1] - 30], [pc[0] + 200, pc[1] + 70]], 10);
    addStrip(pathA, 3.2, 0.085, 4, 0.41, 0);
    const pathB = catmull2D([[pc[0] - 60, pc[1] - 180], [pc[0] - 20, pc[1] - 40], [pc[0] + 90, pc[1] + 80], [pc[0] + 40, pc[1] + 190]], 10);
    addStrip(pathB, 2.8, 0.085, 4, 0.47, 0);
  }
  // 7) river banks (dark concrete embankment strips either side of the river)
  {
    const rv = catmull2D(LAYOUT.riverPts, 10);
    addStrip(offsetLine(rv, 36), 3, 0.045, 1, 0.66, 0);
    addStrip(offsetLine(rv, -36), 3, 0.045, 1, 0.67, 0);
  }
  // 8) lake border
  {
    const lc = LAYOUT.lakeCenter;
    const pts = ellipse(LAYOUT.lakeRx + 20, LAYOUT.lakeRz + 20, 40, lc[0], lc[1], LAYOUT.lakeRot);
    addFlat(pts, 0.04, 1, 40, 0.52, 0);
  }

  const fb = new FacadeBuilder();  // reuse pos/nor/idx machinery for ground
  // build geometry manually (needs uv + custom aGnd)
  const pos = [], nor = [], uv = [], gnd = [], idx = [];
  let vc = 0;
  for (const d of defs) {
    const p = d.part;
    const n = p.pos.length / 3;
    for (let i = 0; i < p.pos.length; i++) pos.push(p.pos[i]);
    for (let i = 0; i < p.nor.length; i++) nor.push(p.nor[i]);
    for (let i = 0; i < p.uv.length; i++) uv.push(p.uv[i]);
    for (let i = 0; i < n; i++) gnd.push(d.gnd[0], d.gnd[1], d.gnd[2], d.gnd[3]);
    for (let i = 0; i < p.idx.length; i++) idx.push(p.idx[i] + vc);
    vc += n;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geo.setAttribute('aGnd', new THREE.Float32BufferAttribute(gnd, 4));
  geo.setIndex(new THREE.BufferAttribute(new Uint32Array(idx), 1));
  geo.computeBoundingSphere();
  return geo;
}

// ---------------------------------------------------------------------------
// WATER — river ribbon + lake disc + reflecting pool (geometry only; meshes added in main)
// ---------------------------------------------------------------------------
export function buildWaterGeometry() {
  // river: strip with uv = (lateral -1..1, dist)
  const rv = catmull2D(LAYOUT.riverPts, 10);
  const n = rv.length;
  const cum = [0];
  for (let i = 1; i < n; i++) cum[i] = cum[i - 1] + Math.hypot(rv[i][0] - rv[i - 1][0], rv[i][1] - rv[i - 1][1]);
  const total = cum[n - 1];
  const pos = [], uv = [], idx = [];
  for (let i = 0; i < n; i++) {
    const t = cum[i] / total;
    // width varies: wide near lake & city, narrower far away
    const hw = 34 + 22 * Math.exp(-Math.pow((t - 0.52) / 0.26, 2)) + 16 * Math.exp(-Math.pow((t - 0.30) / 0.12, 2));
    const p = rv[i];
    const a = rv[Math.max(0, i - 1)], b = rv[Math.min(n - 1, i + 1)];
    let dx = b[0] - a[0], dz = b[1] - a[1];
    const l = Math.hypot(dx, dz) || 1; dx /= l; dz /= l;
    const nx = dz, nz = -dx;
    pos.push(p[0] + nx * hw, 0.02, p[1] + nz * hw, p[0] - nx * hw, 0.02, p[1] - nz * hw);
    uv.push(cum[i], 0, cum[i], 1);
  }
  for (let i = 0; i < n - 1; i++) {
    const a = i * 2, b = i * 2 + 1, c = (i + 1) * 2, d = (i + 1) * 2 + 1;
    idx.push(a, b, c, b, d, c);
  }
  const river = new THREE.BufferGeometry();
  river.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  river.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  river.setIndex(idx);
  // compute cheap normals (up)
  const nrm = new Float32Array(pos.length);
  for (let i = 1; i < nrm.length; i += 3) nrm[i] = 1;
  river.setAttribute('normal', new THREE.BufferAttribute(nrm, 3));

  // lake: fan ellipse
  const lc = LAYOUT.lakeCenter;
  const lp = polyFlat(ellipse(LAYOUT.lakeRx, LAYOUT.lakeRz, 48, lc[0], lc[1], LAYOUT.lakeRot), 0.03);
  const lake = new THREE.BufferGeometry();
  lake.setAttribute('position', new THREE.Float32BufferAttribute(lp.pos, 3));
  const ln = new Float32Array(lp.pos.length); for (let i = 1; i < ln.length; i += 3) ln[i] = 1;
  lake.setAttribute('normal', new THREE.BufferAttribute(ln, 3));
  lake.setAttribute('uv', new THREE.Float32BufferAttribute(lp.uv, 2));
  lake.setIndex(lp.idx);

  // reflecting pool at plaza (annular segment, light stone-not; water)
  const pool = polyFlat(ellipse(44, 36, 40, 0, 0), 0.06);
  const poolGeo = new THREE.BufferGeometry();
  poolGeo.setAttribute('position', new THREE.Float32BufferAttribute(pool.pos, 3));
  const pn2 = new Float32Array(pool.pos.length); for (let i = 1; i < pn2.length; i += 3) pn2[i] = 1;
  poolGeo.setAttribute('normal', new THREE.BufferAttribute(pn2, 3));
  poolGeo.setAttribute('uv', new THREE.Float32BufferAttribute(pool.uv, 2));
  poolGeo.setIndex(pool.idx);

  return { river, lake, pool: poolGeo };
}

// river centerline helper to keep buildings / trees off the water
export function riverDistance(x, z) {
  // coarse projection against river polyline
  const pts = LAYOUT.riverPts;
  let best = 1e9;
  for (let i = 0; i < pts.length - 1; i++) {
    const ax = pts[i][0], az = pts[i][1], bx = pts[i + 1][0], bz = pts[i + 1][1];
    const dx = bx - ax, dz = bz - az;
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz)));
    const px = ax + dx * t, pz = az + dz * t;
    best = Math.min(best, Math.hypot(x - px, z - pz));
  }
  return best;
}
export function inWater(x, z, margin = 0) {
  if (riverDistance(x, z) < 66 + margin) return true;
  const lc = LAYOUT.lakeCenter;
  const c = Math.cos(-LAYOUT.lakeRot), s = Math.sin(-LAYOUT.lakeRot);
  const lx = (x - lc[0]) * c - (z - lc[1]) * s, lz = (x - lc[0]) * s + (z - lc[1]) * c;
  if ((lx * lx) / ((LAYOUT.lakeRx + 26 + margin) ** 2) + (lz * lz) / ((LAYOUT.lakeRz + 26 + margin) ** 2) < 1) return true;
  return false;
}
export function inPark(x, z, margin = 0) {
  const pc = LAYOUT.parkCenter;
  const c = Math.cos(-LAYOUT.parkRot), s = Math.sin(-LAYOUT.parkRot);
  const lx = (x - pc[0]) * c - (z - pc[1]) * s, lz = (x - pc[0]) * s + (z - pc[1]) * c;
  return (lx * lx) / ((LAYOUT.parkRx + margin) ** 2) + (lz * lz) / ((LAYOUT.parkRz + margin) ** 2) < 1;
}

// ---------------------------------------------------------------------------
// SKYWAYS / VIADUCTS / HUB
// ---------------------------------------------------------------------------
// deck: swept rrect; rails: thin glow ribbons; pylons: piers; optional under-glow
export function addViaduct(b, pts, width, thick, y, meta, opts = {}) {
  const { pylonStep = 46, pylonR = 1.6, railColor = 2, railI = 1.25, deckStyle = ST.metal(0.15, 4, 3), tint = [0.44, 0.48, 0.56], glowEvery = 0 } = opts;
  // build smooth curve from control points
  const ctrl = opts.smooth === false ? pts : catmull2D(pts, opts.sub ?? 6);
  const P = ctrl.map((p) => [p[0], y, p[1]]);
  const sec = rrectSection(width, thick, thick * 0.32, 2);
  b.add(sweepPart(P, sec, { caps: true }), deckStyle, NOZ, tint, meta);
  // glowing edge rails
  for (const sgn of [-1, 1]) {
    const rp = [], ups = [];
    for (let i = 0; i < P.length; i++) {
      const a = P[Math.max(0, i - 1)], c = P[Math.min(P.length - 1, i + 1)];
      let dx = c[0] - a[0], dz = c[2] - a[2];
      const l = Math.hypot(dx, dz) || 1; dx /= l; dz /= l;
      rp.push([P[i][0] + dz * sgn * (width / 2 - 0.25), y + thick * 0.5 + 0.05, P[i][2] - dx * sgn * (width / 2 - 0.25)]);
      ups.push([0, 1, 0]);
    }
    b.add(ribbonPart(rp, 0.34, 0.30, { ups }), ST.glow(0.31 + sgn * 0.07), zone(0, 0, railColor, railI), W, meta);
  }
  // piers
  const cum = [0];
  for (let i = 1; i < P.length; i++) cum[i] = cum[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][2] - P[i - 1][2]);
  const total = cum[P.length - 1];
  const nP = Math.max(2, Math.round(total / pylonStep));
  for (let k = 0; k <= nP; k++) {
    const d = total * k / nP;
    let i = 1; while (i < P.length - 1 && cum[i] < d) i++;
    const t = (d - cum[i - 1]) / Math.max(1e-6, cum[i] - cum[i - 1]);
    const px = P[i - 1][0] + (P[i][0] - P[i - 1][0]) * t, pz = P[i - 1][2] + (P[i][2] - P[i - 1][2]) * t;
    const h = y - thick * 0.5;
    if (h < 3) continue;
    if (inWater(px, pz, 4)) {
      // pier in water: twin columns with cap
      b.add(strutPart([px - 2.2, 0.0, pz], [px - 1.9, h, pz], pylonR * 0.75, pylonR * 0.6, 6), ST.metal(0.17 + k * 0.01, 4, 3), NOZ, [0.42, 0.46, 0.52], meta);
      b.add(strutPart([px + 2.2, 0.0, pz], [px + 1.9, h, pz], pylonR * 0.75, pylonR * 0.6, 6), ST.metal(0.18 + k * 0.01, 4, 3), NOZ, [0.42, 0.46, 0.52], meta);
    } else {
      // tapered pylon with collar lights
      b.add(strutPart([px, 0.0, pz], [px, h, pz], pylonR, pylonR * 0.72, 8), ST.metal(0.19 + k * 0.013, 4, 3), NOZ, [0.44, 0.48, 0.55], meta);
      b.add(torusPart(pylonR * 0.95, 0.22, { segMajor: 12, segMinor: 5, cx: px, cz: pz, y: h * 0.55 }), ST.glow(0.4 + k * 0.03), zone(0, 0, railColor, 1.6), W, meta);
      // Y-head bracket
      b.add(strutPart([px, h - 4, pz], [px - width * 0.30, h, pz], pylonR * 0.55, pylonR * 0.4, 5), ST.metal(0.21, 4, 3), NOZ, [0.44, 0.48, 0.55], meta);
      b.add(strutPart([px, h - 4, pz], [px + width * 0.30, h, pz], pylonR * 0.55, pylonR * 0.4, 5), ST.metal(0.22, 4, 3), NOZ, [0.44, 0.48, 0.55], meta);
    }
  }
  return { mid: ctrl[Math.floor(ctrl.length / 2)], length: total };
}

// Skybridge between two points (curved gently, with truss + glow)
export function addSkybridge(b, a, c, y, w, h, meta, opts = {}) {
  const { colorId = 2, seed = 0.41, dip = 0.0, glowI = 1.45, truss = true } = opts;
  const mid = [(a[0] + c[0]) / 2, y + dip, (a[1] + c[1]) / 2];
  const pts = [[a[0], y, a[1]], mid, [c[0], y, c[1]]];
  const curve = catmull2D([[a[0], a[1]], mid.map((v, i) => i === 1 ? v : 0), [c[0], c[1]]], 6).length ? null : null;
  // resample smooth 3D path via quadratic bezier in 3D
  const P = [];
  const NP = 14;
  for (let i = 0; i <= NP; i++) {
    const t = i / NP, u = 1 - t;
    P.push([
      u * u * a[0] + 2 * u * t * mid[0] + t * t * c[0],
      u * u * y + 2 * u * t * mid[1] + t * t * y,
      u * u * a[1] + 2 * u * t * mid[2] + t * t * c[1],
    ]);
  }
  b.add(sweepPart(P, rrectSection(w, h, Math.min(w, h) * 0.22, 2), { caps: true }), ST.veil(seed, 3, 3.2), zone(y - h, y + h, colorId, 1.3), [0.96, 1.0, 1.1], meta);
  // glow underlip
  b.add(sweepPart(P.map((p) => [p[0], p[1] - h * 0.5 - 0.1, p[2]]), rrectSection(w * 0.55, 0.36, 0.1, 1), { caps: true }), ST.glow(seed + 0.12), zone(0, 0, colorId, glowI), W, meta);
  // glowing side rails
  if (truss) {
    for (const sgn of [-1, 1]) {
      const rp = [];
      for (let i = 0; i < P.length; i++) {
        const p = P[i], pa = P[Math.max(0, i - 1)], pc = P[Math.min(P.length - 1, i + 1)];
        let dx = pc[0] - pa[0], dz = pc[2] - pa[2];
        const l = Math.hypot(dx, dz) || 1; dx /= l; dz /= l;
        rp.push([p[0] + dz * sgn * (w / 2 + 0.05), p[1] + h * 0.5 + 0.1, p[2] - dx * sgn * (w / 2 + 0.05)]);
      }
      b.add(ribbonPart(rp, 0.3, 0.28), ST.glow(seed + 0.2 + sgn * 0.05), zone(0, 0, colorId, glowI * 0.9), W, meta);
    }
    // vertical hangers / truss ribs along the bridge
    for (let i = 2; i < NP - 1; i += 2) {
      const p = P[i], pn = P[Math.min(NP, i + 1)];
      let dx = pn[0] - p[0], dz = pn[2] - p[2];
      const l = Math.hypot(dx, dz) || 1; dx /= l; dz /= l;
      for (const sgn of [-1, 1]) {
        const ox = dz * sgn * (w * 0.5), oz = -dx * sgn * (w * 0.5);
        b.add(strutPart([p[0] + ox, p[1] - h * 0.45, p[2] + oz], [p[0] + ox, p[1] + h * 0.62, p[2] + oz], 0.22, 0.22, 4), ST.metal(seed + 0.3, 3, 2), NOZ, [0.62, 0.66, 0.74], meta);
      }
    }
  }
}

// Floating transit hub (ring C, near angle 30°)
export function buildHub(b, cx, cz, meta) {
  const topY = 168;
  // 1) slim needle core
  b.add(strutPart([cx, 0, cz], [cx, 350, cz], 5.5, 0.9, 10), ST.metal(0.27, 4, 3), NOZ, [0.62, 0.66, 0.74], meta);
  // 2) upper saucer (double disc + glowing rim)
  const disc = (yMid, R, T, style, light) => {
    const rings = [];
    for (const [dy, f] of [[-T / 2, 0.55], [-T / 4, 0.9], [0, 1.0], [T / 4, 0.9], [T / 2, 0.55]]) {
      rings.push({ y: yMid + dy, pts: ellipse(R * f, R * f, 56, cx, cz) });
    }
    b.add(loftPart(rings, { capTop: true, capBottom: true }), style, light, [0.86, 0.92, 1.02], meta);
  };
  disc(topY, 58, 15, ST.glass(0.42, 4.0, 3.2), zone(topY - 8, topY + 8, 2, 1.5));
  // glowing rim ring on the saucer
  glowRing(b, cx, cz, 58.6, 58.6, topY, 0, 0.62, 2, 2.4, 0.44, meta, { n: 80 });
  glowRing(b, cx, cz, 40, 40, topY + 8.6, 0, 0.36, 0, 1.8, 0.45, meta, { n: 64 });
  // 3) lower collar (secondary disc)
  disc(topY - 46, 34, 9, ST.tita(0.43, 4, 3.0), zone(topY - 52, topY - 40, 0, 1.2));
  glowRing(b, cx, cz, 34.5, 34.5, topY - 46, 0, 0.42, 3, 2.2, 0.46, meta, { n: 64 });
  // 4) floodlights
  const rnd = rng(77);
  for (let k = 0; k < 10; k++) {
    const a = k * TAU / 10;
    b.add(strutPart([cx + Math.cos(a) * 46, topY - 6, cz + Math.sin(a) * 46], [cx + Math.cos(a) * 50, topY - 16, cz + Math.sin(a) * 50], 0.5, 0.9, 5), ST.metal(0.47 + k * 0.02, 3, 2), NOZ, [0.5, 0.54, 0.62], meta);
  }
  // 5) docking tubes (4 arms)
  for (let k = 0; k < 4; k++) {
    const a = k * TAU / 4 + 0.3;
    const p0 = [cx + Math.cos(a) * 40, topY - 2, cz + Math.sin(a) * 40];
    const p1 = [cx + Math.cos(a) * 78, topY - 10, cz + Math.sin(a) * 78];
    b.add(sweepPart([p0, [(p0[0] + p1[0]) / 2, topY + 1, (p0[2] + p1[2]) / 2], p1], rrectSection(6.5, 5.5, 1.6, 2), { caps: true }), ST.veil(0.48 + k * 0.05, 3, 3), zone(topY - 8, topY + 4, 2, 1.35), [0.95, 1.0, 1.1], meta);
    b.add(torusPart(5.4, 0.5, { segMajor: 18, segMinor: 5, cx: p1[0], cz: p1[2], y: p1[1], rotX: PI / 2, rotY: -a }), ST.glow(0.5 + k * 0.07), zone(0, 0, 2, 2.2), W, meta);
  }
  // 6) aerial tram cables to nearby towers
  const towerEnds = [
    [Math.cos(0.4) * 780, 250, Math.sin(0.4) * 780],
    [Math.cos(1.15) * 780, 214, Math.sin(1.15) * 780],
    [Math.cos(-0.35) * 780, 232, Math.sin(-0.35) * 780],
  ];
  for (let k = 0; k < towerEnds.length; k++) {
    const e = towerEnds[k];
    const a0 = [cx + Math.cos(k * 1.7 + 0.4) * 56, topY + 6, cz + Math.sin(k * 1.7 + 0.4) * 56];
    const mid = [(a0[0] + e[0]) / 2, Math.min(a0[1], e[1]) - 26, (a0[2] + e[2]) / 2];
    const P = [];
    for (let i = 0; i <= 20; i++) { const t = i / 20, u = 1 - t; P.push([u * u * a0[0] + 2 * u * t * mid[0] + t * t * e[0], u * u * a0[1] + 2 * u * t * mid[1] + t * t * e[1], u * u * a0[2] + 2 * u * t * mid[2] + t * t * e[2]]); }
    b.add(tubePart(P, 0.45, 5), ST.metal(0.52, 3, 2), NOZ, [0.3, 0.32, 0.38], meta);
    // cable car at 40%
    const t = 0.42, u = 1 - t;
    const carP = [u * u * a0[0] + 2 * u * t * mid[0] + t * t * e[0], u * u * a0[1] + 2 * u * t * mid[1] + t * t * e[1] - 2.2, u * u * a0[2] + 2 * u * t * mid[2] + t * t * e[2]];
    const car = loftPart(loftRingsFromSpec([
      { y: -3, rx: 2.6, rz: 2.0, kind: 'super', exp: 2.6, cx: carP[0], cz: carP[2] },
      { y: 0, rx: 3.4, rz: 2.6, kind: 'super', exp: 2.6, cx: carP[0], cz: carP[2] },
      { y: 3.2, rx: 2.8, rz: 2.2, kind: 'super', exp: 2.6, cx: carP[0], cz: carP[2] },
    ], 16, 0), { capTop: true, capBottom: true });
    transformPart(car, { ty: carP[1] });
    b.add(car, ST.glass(0.55 + k * 0.1, 1.8, 2.2), zone(carP[1] - 3, carP[1] + 3, 1, 1.4), W, meta);
    b.add(tubePart([[carP[0], carP[1] + 3.2, carP[2]], [carP[0], carP[1] + 7, carP[2]]], 0.3, 4), ST.metal(0.56, 3, 2), NOZ, [0.4, 0.42, 0.48], meta);
  }
  // 7) top beacon
  spire(b, cx, cz, 350, 372, 1.4, 0.6, meta, { colorId: 4, tipGlow: 3.2, tint: [0.7, 0.74, 0.82] });
  haloRing(b, cx, 330, cz, 16, 0.9, { rotX: 0.14, rotZ: 0.08, colorId: 2, intensity: 2.0, seed: 0.63, segMajor: 36, segMinor: 7 }, meta);
  return { cx, cz, radius: 78, height: 372 };
}

// ---------------------------------------------------------------------------
// Full city assembly. Returns:
//   fb (FacadeBuilder), buildings info list, groundGeo, waterGeos, hub info
// ---------------------------------------------------------------------------
export function buildCity() {
  const fb = new FacadeBuilder();
  const buildings = [];   // { id, name, en, h, cx, cz, radius, desc, kind }
  let nextId = 1;
  const reg = (name, en, h, cx, cz, radius, desc, kind) => {
    const id = nextId++;
    buildings.push({ id, name, en, h, cx, cz, radius, desc, kind });
    return id;
  };

  // ---- 0. Landmark ----
  {
    const info = LANDMARK;
    const id = reg(info.name, info.en, info.h, 0, 0, 100, info.desc, 'landmark');
    HERO.buildLandmark(fb, [id, 1]);
  }
  // ---- 1. Ring A heroes ----
  for (const rA of RING_A) {
    const a = rA.deg * PI / 180;
    const x = Math.cos(a) * LAYOUT.ringA, z = Math.sin(a) * LAYOUT.ringA;
    const id = reg(rA.name, rA.en, rA.h, x, z, 48, rA.desc, 'supertall');
    rA.fn(fb, x, z, [id, 1]);
  }
  // ---- 2. Ring B specials ----
  for (let i = 0; i < RING_B.length; i++) {
    const rB = RING_B[i];
    const a = rB.deg * PI / 180;
    const x = Math.cos(a) * LAYOUT.ringB, z = Math.sin(a) * LAYOUT.ringB;
    // avoid river & lake
    if (inWater(x, z, 20)) continue;
    const id = reg(rB.name, rB.en, rB.h, x, z, 52, rB.desc, 'tower');
    rB.fn(fb, x, z, [id, 1]);
  }
  // additional 16 ring B generic towers between specials
  {
    const rnd = rng(4242);
    const angles = [];
    for (let k = 0; k < 24; k++) angles.push(k * 15 + 3);
    const styles = [ST.glass, ST.fins, ST.tita, ST.ribbon, ST.veil, ST.punched];
    let count = 0;
    for (const deg of angles) {
      const a = deg * PI / 180;
      const x = Math.cos(a) * LAYOUT.ringB, z = Math.sin(a) * LAYOUT.ringB;
      if (inWater(x, z, 40)) continue;
      // skip if close to a special
      let nearSpecial = false;
      for (const rB of RING_B) {
        const b2 = rB.deg * PI / 180;
        const dx = Math.cos(b2) * LAYOUT.ringB - x, dz = Math.sin(b2) * LAYOUT.ringB - z;
        if (Math.hypot(dx, dz) < 92) { nearSpecial = true; break; }
      }
      if (nearSpecial) continue;
      const h = 120 + rnd() * 100;
      const rx = 20 + rnd() * 9, rz = 18 + rnd() * 10;
      const seed = rnd() * 0.9 + 0.05;
      const st = styles[Math.floor(rnd() * styles.length)];
      const ct = ['ring', 'spire', 'fins', 'crown', 'lantern', 'halo'][Math.floor(rnd() * 6)];
      const opts = {
        x, z, h, rx, rz, seed, styleShaft: st(seed, 3.4 + rnd() * 1.2, 4.2),
        crownType: ct, zoneColor: [0, 1, 2, 3][Math.floor(rnd() * 4)], zoneY: 0.72 + rnd() * 0.16,
        exp: 2.2 + rnd() * 2.6, twist: (rnd() - 0.5) * 0.9, flare: rnd() < 0.4 ? 0.35 + rnd() * 0.3 : 0,
        strips: rnd() < 0.5 ? [0.785, 3.927] : null, stripColor: 2 + Math.floor(rnd() * 2),
        kind: rnd() < 0.35 ? 'lobe' : 'super', lobes: 3 + Math.floor(rnd() * 4), amp: 0.05 + rnd() * 0.05,
      };
      const id = reg('B 环塔楼 ' + (++count), 'Ring B Tower', h, x, z, 36, 'B 环综合塔楼，参数化生成的玻璃幕墙塔楼。', 'tower');
      genericTower(fb, opts, [id, 1]);
    }
  }
  // ---- 3. Ring C hand-tuned tower wall ----
  for (let i = 0; i < RING_C.length; i++) {
    const [deg, o] = RING_C[i];
    const a = deg * PI / 180;
    const x = Math.cos(a) * LAYOUT.ringC, z = Math.sin(a) * LAYOUT.ringC;
    if (inWater(x, z, 30)) continue;
    // skip where the hub stands
    if (Math.hypot(x - Math.cos(0.52) * 780, z - Math.sin(0.52) * 780) < 125) continue;
    const seed = 0.51 + i * 0.037;
    const id = reg(o.name || ('C 环高塔 ' + (i + 1)), 'Ring C Tower', o.h, x, z, 34, 'C 环高塔：' + o.h + ' 米参数化塔楼。', 'tower');
    genericTower(fb, { ...o, x, z, seed }, [id, 1]);
  }
  // ---- 4. Ring C generic fillers (between hand-tuned) ----
  {
    const rnd = rng(9182);
    const styles = [ST.glass, ST.fins, ST.ribbon, ST.punched, ST.tita, ST.veil];
    let count = 0;
    for (let k = 0; k < 44; k++) {
      const deg = k * 8.2 + 12.5;
      const a = deg * PI / 180;
      const r = LAYOUT.ringC + (rnd() - 0.5) * 26;
      const x = Math.cos(a) * r, z = Math.sin(a) * r;
      if (inWater(x, z, 45)) continue;
      if (Math.hypot(x - Math.cos(0.52) * 780, z - Math.sin(0.52) * 780) < 130) continue;
      let clash = false;
      for (const [d2] of RING_C) {
        const a2 = d2 * PI / 180;
        if (Math.hypot(Math.cos(a2) * LAYOUT.ringC - x, Math.sin(a2) * LAYOUT.ringC - z) < 56) { clash = true; break; }
      }
      if (clash) continue;
      const h = 110 + rnd() * 120;
      const seed = rnd();
      const st = styles[Math.floor(rnd() * styles.length)];
      const opts = {
        x, z, h, rx: 17 + rnd() * 9, rz: 16 + rnd() * 9, seed, styleShaft: st(seed, 3.4 + rnd(), 4.2),
        crownType: ['ring', 'spire', 'fins', 'crown', 'lantern'][Math.floor(rnd() * 5)], zoneColor: [0, 1, 2, 3][Math.floor(rnd() * 4)],
        zoneY: 0.7 + rnd() * 0.18, exp: 2.2 + rnd() * 2.2, twist: (rnd() - 0.5) * 0.8,
        kind: rnd() < 0.3 ? 'lobe' : 'super', lobes: 3 + Math.floor(rnd() * 3), amp: 0.05,
      };
      const id = reg('C 环塔楼 ' + (++count), 'Ring C Tower', h, x, z, 30, 'C 环住宅/办公塔楼。', 'tower');
      genericTower(fb, opts, [id, 1]);
    }
  }
  // ---- 5. Outer ring D — 4 instanced block types handled in main (instanced) ----
  // ---- 6. Transit hub ----
  const hubFake = { id: nextId++, name: 'SKYHUB 悬浮交通枢纽', en: 'Skyhub Transit', h: 372, cx: Math.cos(0.52) * 780, cz: Math.sin(0.52) * 780, radius: 80, desc: 'C 环上空 168 米处的悬浮交通枢纽：椭圆飞碟形枢纽站 + 四向登机廊桥 + 三条通向 C 环塔顶的空中缆车。', kind: 'hub' };
  buildings.push(hubFake);
  buildHub(fb, hubFake.cx, hubFake.cz, [hubFake.id, 1]);

  // ---- 7. Skyways (infra, meta building id 0) ----
  const INF = [0, 0];
  // A) radial viaducts at 22.5° + k·45° from r=150 to r=1180, level 28 m
  for (let k = 0; k < 8; k++) {
    const a = (22.5 + k * 45) * PI / 180;
    const pts = [];
    for (let i = 0; i <= 6; i++) {
      const r = 152 + (1180 - 152) * i / 6;
      // slight sinusoidal lateral sway for organic feel
      const sway = Math.sin(i * 0.9 + k) * 6 * Math.sin((i / 6) * PI);
      pts.push([Math.cos(a) * r - Math.sin(a) * sway, Math.sin(a) * r + Math.cos(a) * sway]);
    }
    addViaduct(fb, pts, 13, 2.6, 28, INF, { pylonStep: 64, pylonR: 1.9, railColor: 2, tint: [0.42, 0.46, 0.54] });
  }
  // B) elevated ring at 58 m (r = 632 between B and C) with gentle wave
  {
    const N = 72, r0 = 632;
    const pts = [];
    for (let i = 0; i < N; i++) {
      const a = (i / N) * TAU;
      const r = r0 + Math.sin(a * 6) * 12;
      pts.push([Math.cos(a) * r, Math.sin(a) * r]);
    }
    // closed loop: append first two points for sweep seam
    const loop = [...pts, pts[0], pts[1]];
    const P = loop.map((p) => [p[0], 58, p[1]]);
    fb.add(sweepPart(P, rrectSection(12, 2.4, 0.8, 2)), ST.metal(0.16, 4, 3), NOZ, [0.46, 0.5, 0.58], INF);
    for (const sgn of [-1, 1]) {
      const rp = [];
      for (const p of P) {
        const l = Math.hypot(p[0], p[2]) || 1;
        rp.push([p[0] + (p[0] / l) * sgn * 5.8, 58 + 1.3, p[2] + (p[2] / l) * sgn * 5.8]);
      }
      fb.add(ribbonPart(rp, 0.30, 0.26), ST.glow(0.33 + sgn * 0.04), zone(0, 0, sgn > 0 ? 2 : 0, 1.25), W, INF);
    }
    // ring piers
    for (let i = 0; i < 36; i++) {
      const a = (i / 36) * TAU + 0.04;
      const r = r0 + Math.sin(a * 6) * 12;
      const px = Math.cos(a) * r, pz = Math.sin(a) * r;
      if (inWater(px, pz, 5)) continue;
      fb.add(strutPart([px, 0, pz], [px, 56.8, pz], 1.5, 1.1, 8), ST.metal(0.185 + i * 0.007, 4, 3), NOZ, [0.44, 0.48, 0.55], INF);
      fb.add(torusPart(1.5, 0.22, { segMajor: 10, segMinor: 5, cx: px, cz: pz, y: 30 }), ST.glow(0.36 + i * 0.02), zone(0, 0, 2, 1.5), W, INF);
    }
  }
  // C) upper sky-loop at 112 m around landmark (r = 186), organic wave, glows cyan
  {
    const N = 64, r0 = 188;
    const loop = [];
    for (let i = 0; i < N; i++) { const a = (i / N) * TAU; const r = r0 + Math.sin(a * 4 + 0.6) * 14; loop.push([Math.cos(a) * r, Math.sin(a) * r]); }
    loop.push(loop[0], loop[1]);
    const P = loop.map((p) => [p[0], 112, p[1]]);
    fb.add(sweepPart(P, rrectSection(9, 2.0, 0.7, 2)), ST.metal(0.165, 4, 3), NOZ, [0.5, 0.54, 0.62], INF);
    fb.add(sweepPart(P.map((p) => { const l = Math.hypot(p[0], p[2]); return [p[0] * 1.0 - (p[0] / l) * 0.0, p[1] - 1.08, p[2]]; }), rrectSection(4.4, 0.34, 0.1, 1)), ST.glow(0.37), zone(0, 0, 2, 1.3), W, INF);
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * TAU + 0.2;
      const r = r0 + Math.sin(a * 4 + 0.6) * 14;
      const px = Math.cos(a) * r, pz = Math.sin(a) * r;
      fb.add(strutPart([px, 0, pz], [px, 110.8, pz], 1.35, 0.95, 8), ST.metal(0.19 + i * 0.02, 4, 3), NOZ, [0.46, 0.5, 0.58], INF);
      fb.add(torusPart(1.35, 0.2, { segMajor: 10, segMinor: 5, cx: px, cz: pz, y: 56 }), ST.glow(0.38 + i * 0.02), zone(0, 0, 2, 1.5), W, INF);
    }
  }
  // D) skybridges between adjacent ring A towers at ~55% height + B↔C links + plaza↔A links
  {
    const rApos = RING_A.map((rA) => { const a = rA.deg * PI / 180; return { x: Math.cos(a) * LAYOUT.ringA, z: Math.sin(a) * LAYOUT.ringA, a, h: rA.h }; });
    for (let i = 0; i < rApos.length; i++) {
      const p = rApos[i], q = rApos[(i + 1) % rApos.length];
      const y = Math.min(p.h, q.h) * 0.55;
      const dx = q.x - p.x, dz = q.z - p.z, L = Math.hypot(dx, dz);
      const a = [p.x + dx / L * 17, p.z + dz / L * 17], c = [q.x - dx / L * 17, q.z - dz / L * 17];
      addSkybridge(fb, a, c, y, 5.5, 5.2, INF, { colorId: (i % 2) ? 2 : 0, seed: 0.41 + i * 0.07, dip: -6 });
    }
    // plaza ring ↔ A towers: dark bridges at y=18 from plaza rim (r=86) to tower base (~r=192)
    for (const t of rApos) {
      const ux = Math.cos(t.a), uz = Math.sin(t.a);
      const a = [ux * 88, uz * 88], c = [(ux * (t.x) + uz * t.z) * 0 + Math.cos(t.a) * 192, Math.sin(t.a) * 192];
      addSkybridge(fb, a, c, 18, 5.0, 4.6, INF, { colorId: 1, seed: 0.51 + t.a, truss: true, glowI: 1.7 });
    }
    // B↔C connectors
    for (let k = 0; k < 6; k++) {
      const a = (k * 60 + 15) * PI / 180;
      const r1 = LAYOUT.ringB + 30, r2 = LAYOUT.ringC - 30;
      const a2 = [Math.cos(a) * r1, Math.sin(a) * r1], c2 = [Math.cos(a + 0.12) * r2, Math.sin(a + 0.12) * r2];
      if (inWater(a2[0], a2[1], 0) || inWater(c2[0], c2[1], 0)) continue;
      addSkybridge(fb, a2, c2, 74, 5.2, 4.8, INF, { colorId: 2, seed: 0.61 + k * 0.05, dip: -4 });
    }
  }
  // ---- 8. Plaza landmark: ring arch / gate + obelisk light needles ----
  {
    // four glowing light needles around the plaza at r=92
    for (let k = 0; k < 4; k++) {
      const a = k * PI / 2 + PI / 4;
      const x = Math.cos(a) * 88, z = Math.sin(a) * 88;
      fb.add(strutPart([x, 0, z], [x, 42, z], 1.4, 0.25, 8), ST.metal(0.77, 3, 2), NOZ, [0.66, 0.7, 0.8], INF);
      fb.add(strutPart([x, 30, z], [x, 42.5, z], 0.5, 0.55, 6, { capEnds: true }), ST.glow(0.78 + k * 0.1), zone(0, 0, 2, 2.6), W, INF);
      fb.add(torusPart(1.25, 0.28, { segMajor: 12, segMinor: 5, cx: x, cz: z, y: 14 }), ST.glow(0.79 + k * 0.1), zone(0, 0, 0, 2.0), W, INF);
      // ring of benches / planters near needles
    }
    // grand arch on the north axis (toward river/ring C direction 292.5°) — a sculptural gate
    const ga = (112.5) * PI / 180;
    const gx = Math.cos(ga) * 112, gz = Math.sin(ga) * 112;
    const arcPts = [];
    for (let i = 0; i <= 20; i++) {
      const t = i / 20;
      const th = t * PI;
      const r = 30;
      const lx = -Math.cos(th) * r, ly = Math.sin(th) * r * 1.15 + 0.5;
      arcPts.push([gx + lx * Math.cos(ga + PI / 2), ly, gz + lx * Math.sin(ga + PI / 2)]);
    }
    fb.add(sweepPart(arcPts, rrectSection(3.2, 4.6, 1.0, 2), { caps: true }), ST.metal(0.82, 3, 2.5), NOZ, [0.72, 0.76, 0.86], INF);
    fb.add(sweepPart(arcPts.map((p) => [p[0], p[1] - 2.5, p[2]]), rrectSection(0.8, 0.5, 0.12, 1), { caps: true }), ST.glow(0.83), zone(0, 0, 2, 2.3), W, INF);
    // twin pylons holding the arch ends (they are at ground)
    for (const sgn of [-1, 1]) {
      const t = sgn < 0 ? 0 : 20;
      const p = arcPts[t];
      fb.add(loftPart(loftRingsFromSpec([{ y: 0, rx: 3.6, rz: 3.2, cx: p[0], cz: p[2], kind: 'super', exp: 3 }, { y: 2.6, rx: 2.6, rz: 2.4, cx: p[0], cz: p[2], kind: 'super', exp: 3 }], 16, 0), { capTop: true }), ST.tita(0.84 + sgn * 0.02, 3, 2.5), zone(0, 2.6, 1, 1.2), [0.9, 0.94, 1.0], INF);
    }
    // central obelisk in reflecting pool (light needle “Nebula Seed”)
    fb.add(strutPart([0, 2, 0], [0, 48, 0], 1.7, 0.22, 8), ST.metal(0.86, 3, 2), NOZ, [0.7, 0.74, 0.84], INF);
    fb.add(strutPart([0, 34, 0], [0, 48, 0], 0.42, 0.5, 6, { capEnds: true }), ST.energy(0.87), zone(0, 0, 2, 1.5), W, INF);
    for (const y of [8, 16, 24]) fb.add(torusPart(1.45 * (1 - y / 60), 0.2, { segMajor: 14, segMinor: 5, cx: 0, cz: 0, y }), ST.glow(0.88 + y * 0.01), zone(0, 0, 2, 1.5), W, INF);
  }

  // ---- 9. Return result ----
  return { fb, buildings, hub: hubFake };
}

// ---------------------------------------------------------------------------
// Forest / tree + street furniture instancing data
// ---------------------------------------------------------------------------
export function treeGeometries() {
  const T = THREE;
  // canopy: low-poly icosahedron, trunk: 5-sided cylinder. Merge w/ vertex colors.
  const canopy = new T.IcosahedronGeometry(1, 1);
  const trunk = new T.CylinderGeometry(0.09, 0.13, 1, 5, 1, true);
  trunk.translate(0, 0.5, 0);
  const m1 = new T.Matrix4().makeTranslation(0, 1.25, 0);
  const m2 = new T.Matrix4().makeScale(1.0, 0.85, 1.0).premultiply(new T.Matrix4().makeTranslation(0, 1.15, 0));
  const geo = mergeSimple([
    { geo: canopy, matrix: new T.Matrix4().makeScale(1.0, 0.9, 1.0).premultiply(new T.Matrix4().makeTranslation(0, 2.05, 0)), color: [1, 1, 1] },
    { geo: canopy, matrix: new T.Matrix4().makeScale(0.62, 0.6, 0.62).premultiply(new T.Matrix4().makeTranslation(0.45, 1.55, 0.2)), color: [0.85, 0.95, 0.9] },
    { geo: trunk, matrix: new T.Matrix4().makeScale(1, 1.8, 1), color: [0.42, 0.24, 0.12] },
  ]);
  // add aEmis attribute = 0
  const n = geo.attributes.position.count;
  geo.setAttribute('aEmis', new T.BufferAttribute(new Float32Array(n), 1));
  // base color: trunk vertices should be brown-ish. We merged with colors; canopy=1,1,1 multiplies instance color.
  return geo;
}

// Street lamp geometry (pole + head), emissive head uses vertex color + aEmis
export function lampGeometry() {
  const T = THREE;
  const pole = new T.CylinderGeometry(0.06, 0.09, 5.2, 5, 1, true);
  pole.translate(0, 2.6, 0);
  const arm = new T.BoxGeometry(0.12, 0.12, 1.3);
  arm.translate(0, 5.15, 0.6);
  const head = new T.BoxGeometry(0.34, 0.1, 0.9);
  head.translate(0, 5.06, 1.05);
  const geo = mergeSimple([
    { geo: pole, color: [0.55, 0.58, 0.64] },
    { geo: arm, color: [0.55, 0.58, 0.64] },
    { geo: head, color: [1.0, 0.72, 0.42] },
  ]);
  const n = geo.attributes.position.count;
  const emis = new Float32Array(n);
  // head vertices are last (BoxGeometry non-indexed = 36 verts)
  for (let i = n - 36; i < n; i++) emis[i] = 3.2;
  geo.setAttribute('aEmis', new T.BufferAttribute(emis, 1));
  return geo;
}

// Hover vehicle geometry (streamlined pod): body + canopy + emissive strips + rear lights
export function vehicleGeometry() {
  const T = THREE;
  // teardrop body from lathe-like rings
  const body = new T.SphereGeometry(1, 10, 7);
  body.scale(2.1, 0.52, 0.78);
  const belly = new T.BoxGeometry(1.5, 0.18, 0.9);
  belly.translate(0, -0.38, 0);
  const fin = new T.BoxGeometry(0.7, 0.35, 0.06);
  fin.translate(-1.2, 0.42, 0);
  const geo = mergeSimple([
    { geo: body, color: [1, 1, 1] },
    { geo: belly, color: [0.75, 0.78, 0.85] },
    { geo: fin, color: [0.8, 0.82, 0.9] },
  ]);
  const n = geo.attributes.position.count;
  geo.setAttribute('aEmis', new T.BufferAttribute(new Float32Array(n), 1));
  return geo;
}

// tiny light dot geometry for glow decals (crossed quad billboard-ish)
export function glowDecalGeometry() {
  const T = THREE;
  const g = new T.PlaneGeometry(1, 1);
  g.rotateX(-Math.PI / 2);
  const n = g.attributes.position.count;
  const col = new Float32Array(n * 3).fill(1);
  g.setAttribute('color', new T.BufferAttribute(col, 3));
  g.setAttribute('aEmis', new T.BufferAttribute(new Float32Array(n), 1));
  return g;
}

// soft beacon sprite geometry for billboard glow points
export function beaconGeometry() {
  const T = THREE;
  const g = new T.PlaneGeometry(1, 1);
  const n = g.attributes.position.count;
  g.setAttribute('color', new T.BufferAttribute(new Float32Array(n * 3).fill(1), 3));
  g.setAttribute('aEmis', new T.BufferAttribute(new Float32Array(n), 1));
  return g;
}
