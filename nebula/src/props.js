// ---------------------------------------------------------------------------
// NEBULA — instanced props: trees, lamps, street lights, traffic, sky traffic,
// beacons, far skyline. Returns { meshes, update(t, dt) }
// ---------------------------------------------------------------------------
import * as THREE from 'three';
import { LAYOUT, RING_A, RING_B, RING_C, inWater, inPark, riverDistance } from './city.js';
import { catmull2D, mergeSimple, ellipse, superellipse } from './geo.js';
import { rng } from './gen.js';
import { ST, NOZ, zone } from './kit.js';
import { unitShapeGeo, partToGeo } from './gen.js';
import { loftPart, loftRingsFromSpec } from './geo.js';

const TAU = Math.PI * 2;

function makeInstanced(geo, mat, transforms, opts = {}) {
  const { colors = null, castShadow = false, receiveShadow = false, frustumCulled = false } = opts;
  const mesh = new THREE.InstancedMesh(geo, mat, transforms.length);
  const m = new THREE.Matrix4();
  for (let i = 0; i < transforms.length; i++) {
    const t = transforms[i];
    if (t.isMatrix4) { mesh.setMatrixAt(i, t); continue; }
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(t.rx || 0, t.ry || 0, t.rz || 0));
    m.compose(new THREE.Vector3(t.x, t.y || 0, t.z), q, new THREE.Vector3(t.sx ?? t.s ?? 1, t.sy ?? t.s ?? 1, t.sz ?? t.s ?? 1));
    mesh.setMatrixAt(i, m);
  }
  if (colors) {
    mesh.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(colors), 3);
    mesh.instanceColor.needsUpdate = true;
  }
  mesh.instanceMatrix.needsUpdate = true;
  mesh.castShadow = castShadow;
  mesh.receiveShadow = receiveShadow;
  mesh.frustumCulled = frustumCulled;
  return mesh;
}

// ---------------------------------------------------------------------------
export function buildProps(scene, mats) {
  const rnd = rng(20260615);
  const out = { meshes: [], update: null };
  const add = (m) => { scene.add(m); out.meshes.push(m); return m; };

  // ===================== 1) TREES =====================
  {
    const list = [], col = [];
    const pushTree = (x, z, s) => {
      list.push({ x, y: 0.03, z, ry: rnd() * TAU, s: 2.4 + rnd() * 2.2 * s, sy: 2.2 + rnd() * 2.0 * s });
      const g = 0.42 + rnd() * 0.36;
      col.push(0.075 + rnd() * 0.06, g * 0.56, 0.085 + rnd() * 0.07);
    };
    // park dense cluster
    const pc = LAYOUT.parkCenter;
    for (let i = 0; i < 620; i++) {
      const a = rnd() * TAU, rr = Math.sqrt(rnd()) * 0.94;
      const lx = Math.cos(a) * rr * LAYOUT.parkRx, lz = Math.sin(a) * rr * LAYOUT.parkRz;
      const c = Math.cos(LAYOUT.parkRot), s = Math.sin(LAYOUT.parkRot);
      const x = pc[0] + lx * c - lz * s, z = pc[1] + lx * s + lz * c;
      if (!inPark(x, z, -6) || inWater(x, z, 14)) continue;
      // keep the winding paths mostly clear
      if (Math.hypot(x - (pc[0] - 100), z - (pc[1] + 20)) < 8 || Math.hypot(x - (pc[0] + 50), z - (pc[1])) < 7) { if (rnd() < 0.8) continue; }
      pushTree(x, z, 1.15);
    }
    // lake shore trees
    for (let i = 0; i < 150; i++) {
      const a = rnd() * TAU;
      const rr = 1.06 + rnd() * 0.16;
      const lx = Math.cos(a) * LAYOUT.lakeRx * rr, lz = Math.sin(a) * LAYOUT.lakeRz * rr;
      const c = Math.cos(LAYOUT.lakeRot), s = Math.sin(LAYOUT.lakeRot);
      const x = LAYOUT.lakeCenter[0] + lx * c - lz * s, z = LAYOUT.lakeCenter[1] + lx * s + lz * c;
      if (inWater(x, z, 6)) continue;
      pushTree(x, z, 0.9);
    }
    // riverside promenade trees along river banks
    const rv = catmull2D(LAYOUT.riverPts, 8);
    for (let i = 2; i < rv.length - 2; i += 1) {
      const p = rv[i], a = rv[i - 1], b = rv[i + 1];
      let dx = b[0] - a[0], dz = b[1] - a[1]; const l = Math.hypot(dx, dz) || 1; dx /= l; dz /= l;
      const d = Math.hypot(p[0], p[1]);
      if (d > 1350) continue;
      for (const sgn of [-1, 1]) {
        if (rnd() < 0.45) continue;
        const off = (62 + rnd() * 10) * sgn;
        const x = p[0] + dz * off, z = p[1] - dx * off;
        if (inWater(x, z, 2) || inPark(x, z, 0) || Math.hypot(x, z) < 175) continue;
        pushTree(x, z, 1.0);
      }
    }
    // boulevard trees (both sides of the 8 radial roads)
    for (let k = 0; k < 8; k++) {
      const a = (22.5 + k * 45) * Math.PI / 180;
      const ux = Math.cos(a), uz = Math.sin(a), nx = -uz, nz = ux;
      for (let r = 330; r < 1380; r += 17) {
        for (const sgn of [-1, 1]) {
          const x = ux * r + nx * 23 * sgn, z = uz * r + nz * 23 * sgn;
          if (inWater(x, z, 8) || inPark(x, z, -10)) continue;
          if (Math.hypot(x, z) < 380 && Math.abs(Math.sin(a * 2 + r * 0.01)) > 0.2 && rnd() < 0.3) continue;
          if (rnd() < 0.25) continue;
          pushTree(x, z, 0.85);
        }
      }
    }
    // plaza ring trees (8 groups)
    for (let k = 0; k < 16; k++) {
      const a = k * TAU / 16 + 0.12;
      for (let j = 0; j < 4; j++) {
        const r = 104 + j * 5.5;
        pushTree(Math.cos(a) * r + (rnd() - 0.5) * 4, Math.sin(a) * r + (rnd() - 0.5) * 4, 0.75);
      }
    }
    // ring A plaza corners & B ring greenery
    for (const rA of RING_A) {
      const a = rA.deg * Math.PI / 180;
      for (let j = 0; j < 12; j++) {
        const aa = a + 0.30 + j * 0.022 * (j % 2 ? 1 : -1), r = 240 + 30 + rnd() * 10;
        const x = Math.cos(aa) * r, z = Math.sin(aa) * r;
        if (inWater(x, z, 6)) continue;
        if (rnd() < 0.25) continue;
        pushTree(x, z, 0.8);
      }
    }
    const mesh = makeInstanced(mats.treeGeo, mats.propMat, list, { colors: col, castShadow: true });
    add(mesh);
  }

  // ===================== 2) STREET LAMPS =====================
  {
    const list = [];
    const addLamp = (x, z, ry) => list.push({ x, y: 0.05, z, ry });
    // radial boulevards: both sides, every 34 m
    for (let k = 0; k < 8; k++) {
      const a = (22.5 + k * 45) * Math.PI / 180;
      const ux = Math.cos(a), uz = Math.sin(a), nx = -uz, nz = ux;
      for (let r = 176; r < 1380; r += 34) {
        for (const sgn of [-1, 1]) {
          const x = ux * r + nx * 17.5 * sgn, z = uz * r + nz * 17.5 * sgn;
          if (inWater(x, z, 0)) continue;
          addLamp(x, z, Math.atan2(-nx * sgn, -nz * sgn));
        }
      }
    }
    // ring roads A/B/C/D every ~40 m arc
    for (const r of [95, 340, 616, 900, 1180]) {
      const n = Math.round(TAU * r / 44);
      for (let i = 0; i < n; i++) {
        const a = (i / n) * TAU;
        const x = Math.cos(a) * (r + 16), z = Math.sin(a) * (r + 16);
        if (inWater(x, z, 0)) continue;
        addLamp(x, z, Math.atan2(-Math.cos(a), -Math.sin(a)));
      }
    }
    // plaza rim
    for (let i = 0; i < 16; i++) {
      const a = (i / 16) * TAU + 0.1;
      addLamp(Math.cos(a) * 97, Math.sin(a) * 97, Math.atan2(-Math.cos(a), -Math.sin(a)));
    }
    // park path lights
    const pc = LAYOUT.parkCenter;
    for (let i = 0; i < 26; i++) {
      const t = i / 25;
      const x = pc[0] - 210 + 410 * t, z = pc[1] - 60 + 130 * t + Math.sin(t * 9) * 28;
      if (!inWater(x, z, 4)) addLamp(x, z, rnd() * TAU);
    }
    const mesh = makeInstanced(mats.lampGeo, mats.propMat, list);
    add(mesh);
  }

  // ===================== 3) VEHICLES (instanced pods on road & sky paths) =====================
  {
    // --- paths definition: each = { pts: [[x,z,y],...], closed, speed, n, scale, color, yOff }
    const paths = [];
    const roads = [];
    // radial boulevards (dual carriageways 2 lanes each side): 8 streets
    for (let k = 0; k < 8; k++) {
      const a = (22.5 + k * 45) * Math.PI / 180;
      const ux = Math.cos(a), uz = Math.sin(a), nx = -uz, nz = ux;
      for (const sgn of [-1, 1]) {
        for (const lane of [4.6, 9.6]) {     // lateral offset from centre
          const P = [];
          for (let r = 160; r <= 1430; r += 38) P.push([ux * r + nx * lane * sgn, 0.9, uz * r + nz * lane * sgn]);
          paths.push({ pts: P, closed: false, speed: 14 + rnd() * 6, gap: 26 + rnd() * 26, scale: 1.0, yOff: 0, rev: sgn > 0, color: [rnd() < 0.7 ? 0.85 : 1.4, 0.85, 1.1] });
        }
      }
    }
    // ring roads (r=112, 356, 632, 916, 1196): 2 lanes each
    for (const [r, y] of [[112, 0.9], [356, 0.9], [632, 0.9], [916, 0.9], [1196, 0.9]]) {
      for (const lane of [-5, 5]) {
        const P = [];
        const N = Math.round(TAU * r / 46);
        for (let i = 0; i < N; i++) { const a = (i / N) * TAU + 0.01; P.push([Math.cos(a) * (r + lane), y, Math.sin(a) * (r + lane)]); }
        paths.push({ pts: P, closed: true, speed: 15 + rnd() * 5, gap: 30 + rnd() * 22, scale: 1.0, yOff: 0, color: [1.3, 0.9, 0.75] });
      }
    }
    // viaducts: radial at y=28 (2 lanes), ring 58, ring 112
    for (let k = 0; k < 8; k++) {
      const a = (22.5 + k * 45) * Math.PI / 180;
      const ux = Math.cos(a), uz = Math.sin(a), nx = -uz, nz = ux;
      for (const lane of [-2.6, 2.6]) {
        const P = [];
        for (let r = 156; r <= 1176; r += 34) {
          const sway = Math.sin(((r - 152) / (1180 - 152)) * 6 * 0.9 + k) * 6 * Math.sin(((r - 152) / (1180 - 152)) * Math.PI);
          P.push([ux * r + nx * (lane + sway), 30.8, uz * r + nz * (lane + sway)]);
        }
        paths.push({ pts: P, closed: false, speed: 24 + rnd() * 8, gap: 40 + rnd() * 25, scale: 1.05, yOff: 0, rev: lane > 0, color: [0.8, 1.2, 1.5] });
      }
    }
    for (const [r, y] of [[632, 60.8], [188, 114.8]]) {
      for (const lane of [-2.4, 2.4]) {
        const P = [];
        const N = 56;
        for (let i = 0; i < N; i++) {
          const a = (i / N) * TAU;
          const rr = (r === 632 ? 632 + Math.sin(a * 6) * 12 : 188 + Math.sin(a * 4 + 0.6) * 14) + lane;
          P.push([Math.cos(a) * rr, y, Math.sin(a) * rr]);
        }
        paths.push({ pts: P, closed: true, speed: 28 + rnd() * 8, gap: 34 + rnd() * 20, scale: 1.05, yOff: 0, color: [0.8, 1.3, 1.6] });
      }
    }
    // precompute arc lengths and car lists
    const cars = [];   // { path, s0, speed }
    const pathData = [];
    for (const p of paths) {
      const pts = p.pts, n = pts.length;
      const cum = [0];
      for (let i = 1; i < n; i++) cum[i] = cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1], pts[i][2] - pts[i - 1][2]);
      let total = cum[n - 1];
      if (p.closed) total += Math.hypot(pts[0][0] - pts[n - 1][0], pts[0][1] - pts[n - 1][1], pts[0][2] - pts[n - 1][2]);
      pathData.push({ ...p, cum, total, n });
      const count = Math.max(2, Math.round(total / p.gap));
      for (let i = 0; i < count; i++) cars.push({ pi: pathData.length - 1, s0: (i + rnd() * 0.7) / count * total, sp: 0.85 + rnd() * 0.35 });
    }
    out._traffic = { pathData, cars };
    // build instanced mesh
    const count = cars.length;
    const mesh = new THREE.InstancedMesh(mats.vehicleGeo, mats.propMat, count);
    mesh.frustumCulled = false;
    const colArr = new Float32Array(count * 3);
    for (let i = 0; i < cars.length; i++) {
      const p = pathData[cars[i].pi];
      const c = p.color;
      const w = rnd();
      colArr[i * 3] = c[0] * (0.8 + rnd() * 0.5); colArr[i * 3 + 1] = c[1] * (0.8 + rnd() * 0.3); colArr[i * 3 + 2] = c[2] * (0.85 + rnd() * 0.3);
    }
    mesh.instanceColor = new THREE.InstancedBufferAttribute(colArr, 3);
    const tmpM = new THREE.Matrix4(), tmpQ = new THREE.Quaternion(), tmpP = new THREE.Vector3(), tmpS = new THREE.Vector3();
    const up = new THREE.Vector3(0, 1, 0), dir = new THREE.Vector3();
    const sample = (pd, s) => {
      // returns [pos, dir]
      let d = ((s % pd.total) + pd.total) % pd.total;
      const cum = pd.cum, pts = pd.pts, n = pd.n;
      // binary search
      let lo = 0, hi = n - 1;
      while (lo < hi - 1) { const mid = (lo + hi) >> 1; if (cum[mid] <= d) lo = mid; else hi = mid; }
      const a = pts[lo], b = pts[pd.closed ? (lo + 1) % n : Math.min(n - 1, lo + 1)];
      const seg = (pd.cum[lo + 1] ?? pd.total) - cum[lo];
      const t = Math.max(0, Math.min(1, (d - cum[lo]) / Math.max(1e-4, seg)));
      // smooth position using neighbours for curves
      const x = a[0] + (b[0] - a[0]) * t, y = a[1] + (b[1] - a[1]) * t, z = a[2] + (b[2] - a[2]) * t;
      return [x, y, z, b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    };
    out.update = (time) => {
      for (let i = 0; i < cars.length; i++) {
        const car = cars[i];
        const pd = pathData[car.pi];
        const s = car.s0 + time * pd.speed * car.sp * (pd.rev ? -1 : 1);
        const r = sample(pd, s);
        const r2 = sample(pd, s + (pd.rev ? -2.5 : 2.5));
        let dx = r2[0] - r[0], dy = r2[1] - r[1], dz = r2[2] - r[2];
        const L = Math.hypot(dx, dz) || 1; dx /= L; dz /= L;
        const yaw = Math.atan2(dx, dz);
        // gentle banking on curves
        const r3 = sample(pd, s + (pd.rev ? -10 : 10));
        let ax = r3[0] - r[0], az = r3[2] - r[2]; const AL = Math.hypot(ax, az) || 1; ax /= AL; az /= AL;
        const turn = dx * az - dz * ax; // signed curvature proxy
        tmpP.set(r[0] + (rnd_static(i, 0) - 0.5) * 0.0, r[1], r[2]);
        tmpQ.setFromEuler(new THREE.Euler(0, yaw, -turn * 0.25, 'YXZ'));
        const sc = pd.scale;
        tmpS.set(sc, sc, sc);
        tmpM.compose(tmpP, tmpQ, tmpS);
        mesh.setMatrixAt(i, tmpM);
      }
      mesh.instanceMatrix.needsUpdate = true;
    };
    function rnd_static() { return 0.5; }
    // init
    out.update(0);
    out._trafficMesh = mesh;
    add(mesh);
  }

  // ===================== 4) BEACONS (glow points at tower tops, spires, poles) =====================
  {
    const pts = [];
    for (const rA of RING_A) {
      const a = rA.deg * Math.PI / 180;
      const x = Math.cos(a) * LAYOUT.ringA, z = Math.sin(a) * LAYOUT.ringA;
      pts.push({ x, y: rA.h + 8, z, s: 26, c: [1.0, 0.22, 0.16] });        // red beacon
      pts.push({ x, y: rA.h * 0.62, z: z + 0, s: 46, c: [0.25, 0.65, 1.0], yOnly: false });
    }
    pts.push({ x: 0, y: 602, z: 0, s: 46, c: [1.0, 0.25, 0.18] });
    pts.push({ x: 0, y: 546, z: 0, s: 120, c: [0.25, 0.7, 1.0] });
    pts.push({ x: 0, y: 584, z: 0, s: 80, c: [0.7, 0.35, 1.0] });
    for (const rB of RING_B) {
      const a = rB.deg * Math.PI / 180;
      const x = Math.cos(a) * LAYOUT.ringB, z = Math.sin(a) * LAYOUT.ringB;
      if (inWater(x, z, 20)) continue;
      pts.push({ x, y: rB.h + 6, z, s: 22, c: [1.0, 0.24, 0.18] });
    }
    for (const [deg, o] of RING_C) {
      const a = deg * Math.PI / 180;
      const x = Math.cos(a) * LAYOUT.ringC, z = Math.sin(a) * LAYOUT.ringC;
      if (inWater(x, z, 30)) continue;
      pts.push({ x, y: o.h + 8, z, s: 20, c: [1.0, 0.24, 0.18] });
    }
    pts.push({ x: Math.cos(0.52) * 780, y: 374, z: Math.sin(0.52) * 780, s: 30, c: [1.0, 0.25, 0.2] });
    // build as instanced additive sprites using glow material (camera-facing handled in shader via billboard? use plane with lookAt camera each frame is costly; use simple 2 crossed quads in geometry)
    const g = new THREE.BufferGeometry();
    // two crossed quads
    const h = 0.5;
    const verts = new Float32Array([
      -h, -h, 0, h, -h, 0, h, h, 0, -h, h, 0,
      0, -h, -h, 0, -h, h, 0, h, h, 0, h, -h,
    ]);
    const uvs = new Float32Array([0, 0, 1, 0, 1, 1, 0, 1, 0, 0, 1, 0, 1, 1, 0, 1]);
    const idx = [0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7];
    g.setAttribute('position', new THREE.BufferAttribute(verts, 3));
    g.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
    g.setIndex(idx);
    g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(8 * 3).fill(1), 3));
    g.setAttribute('aEmis', new THREE.BufferAttribute(new Float32Array(8), 1));
    const colors = new Float32Array(pts.length * 3);
    pts.forEach((p, i) => { colors[i * 3] = p.c[0]; colors[i * 3 + 1] = p.c[1]; colors[i * 3 + 2] = p.c[2]; });
    const mesh = makeInstanced(g, mats.beaconMat, pts.map((p) => ({ x: p.x, y: p.y, z: p.z, s: p.s })), { colors });
    add(mesh);
  }

  // ===================== 5) street-level light pools (additive glow decals on road) =====================
  {
    const list = [], col = [];
    // pool under each lamp on major roads: sample from lamp placement logic (coarser)
    const addPool = (x, z, s, r, g, b) => { list.push({ x, y: 0.115, z, rx: -Math.PI / 2, s }); col.push(r, g, b); };
    for (let k = 0; k < 8; k++) {
      const a = (22.5 + k * 45) * Math.PI / 180;
      const ux = Math.cos(a), uz = Math.sin(a), nx = -uz, nz = ux;
      for (let r = 176; r < 1380; r += 68) {
        for (const sgn of [-1, 1]) {
          const x = ux * r + nx * 12 * sgn, z = uz * r + nz * 12 * sgn;
          if (inWater(x, z, 0)) continue;
          addPool(x, z, 30, 0.85, 0.50, 0.24);
        }
      }
    }
    for (const r of [95, 340, 616]) {
      const n = Math.round(TAU * r / 88);
      for (let i = 0; i < n; i++) {
        const a = (i / n) * TAU;
        const x = Math.cos(a) * r, z = Math.sin(a) * r;
        if (inWater(x, z, 0)) continue;
        addPool(x, z, 28, 0.85, 0.50, 0.24);
      }
    }
    // plaza ambient pools (cool white clusters)
    for (let i = 0; i < 24; i++) {
      const a = i * TAU / 24;
      addPool(Math.cos(a) * 78, Math.sin(a) * 78, 34, 0.30, 0.55, 0.95);
    }
    // park glowing bollards
    const pc = LAYOUT.parkCenter;
    for (let i = 0; i < 70; i++) {
      const a = rnd() * TAU, rr = Math.sqrt(rnd()) * 0.88;
      const x = pc[0] + Math.cos(a) * rr * LAYOUT.parkRx, z = pc[1] + Math.sin(a) * rr * LAYOUT.parkRz;
      if (inWater(x, z, 6)) continue;
      addPool(x, z, 9 + rnd() * 6, 0.9, 0.6, 0.32);
    }
    const mesh = makeInstanced(mats.glowDecalGeo, mats.glowMat, list, { colors: col });
    mesh.renderOrder = 5;
    add(mesh);
  }

  return out;
}

// ---------------------------------------------------------------------------
// FAR SKYLINE (instanced boxes / cylinders / prisms) + distant towers
// 4 geometry types × mesh each, with per-instance matrix + color and aLight
// attributes from geometry.
// ---------------------------------------------------------------------------
export function buildFarSkyline(scene, mats, matFactory) {
  const rnd = rng(777001);
  const meshes = [];
  // shapes: [geo, list of {x,z,h,w,d,rot,r,g,b}]
  const groups = {};
  const makeGroup = (key, shape, style, light) => {
    groups[key] = { geo: unitShapeGeo(shape, style, light), list: [] };
  };
  makeGroup('glassBox', 'box', ST.glass(0.21, 14, 4.4), zone(0, 0.0001, 2, 1.0));
  makeGroup('glassCyl', 'cyl', ST.glass(0.37, 14, 4.4), zone(0, 0.0001, 0, 1.0));
  makeGroup('ribbonCyl', 'cyl', ST.ribbon(0.53, 14, 5.2), zone(0, 0.0001, 3, 1.0));
  makeGroup('titaBox', 'rr', ST.tita(0.69, 16, 4.6), zone(0, 0.0001, 2, 1.0));
  // NOTE: aLight zone [0, 0.0001] does nothing for unit height because y in geometry is 0..1!
  // For instanced far towers the facade shader uses world y = 0..h, so a zone would mark the
  // bottom of the tower. Instead rely on window lights + crown colours via instance colour.
  const keys = Object.keys(groups);
  const tints = [
    [0.80, 0.86, 1.0], [0.95, 0.90, 0.85], [0.72, 0.80, 0.95], [1.0, 0.95, 0.92], [0.85, 0.85, 0.95], [0.66, 0.74, 0.9],
  ];
  // far city: annulus from r=1350 to r=6200, denser centre
  const total = 1500;
  let placed = 0, guard = 0;
  while (placed < total && guard++ < total * 30) {
    const a = rnd() * Math.PI * 2;
    const rr = 1380 + Math.pow(rnd(), 1.6) * 5200;
    const x = Math.cos(a) * rr, z = Math.sin(a) * rr;
    // skip river corridor & lake
    if (riverDistance(x, z) < 120) continue;
    const lc = LAYOUT.lakeCenter;
    if (Math.hypot(x - lc[0], z - lc[1]) < LAYOUT.lakeRx * 1.7) continue;
    // taller near the city, shorter far away → skyline
    const prox = Math.exp(-(rr - 1380) / 2200);
    const h = 36 + Math.pow(rnd(), 2.4) * (150 + 330 * prox);
    const w = 34 + rnd() * 46 + h * 0.10;
    const d = 30 + rnd() * 40 + h * 0.08;
    const key = keys[Math.floor(rnd() * keys.length)];
    const t = tints[Math.floor(rnd() * tints.length)];
    const br = 0.30 + rnd() * 0.30;
    groups[key].list.push({ x, z, h, w, d, rot: rnd() < 0.7 ? 0 : rnd() * Math.PI, r: t[0] * br, g: t[1] * br, b: t[2] * br });
    placed++;
  }
  // distant mega towers (far landmarks taller, to break the horizon)
  const mega = [[ -2600, 1900, 470], [ 3000, -900, 520], [ 4200, 2400, 560], [-4300, -2600, 600], [ 900, 4800, 490], [-800, -4700, 530], [5600, 300, 620], [-5600, 1500, 480]];
  for (const [x, z, h] of mega) {
    groups.glassCyl.list.push({ x, z, h, w: 120, d: 120, rot: 0, r: 0.55, g: 0.62, b: 0.8 });
    groups.ribbonCyl.list.push({ x: x + 140, z: z - 90, h: h * 0.62, w: 90, d: 90, rot: 0, r: 0.62, g: 0.62, b: 0.75 });
  }
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3();
  for (const key of keys) {
    const g = groups[key];
    if (!g.list.length) continue;
    const mesh = new THREE.InstancedMesh(g.geo, mats.facadeMat, g.list.length);
    const col = new Float32Array(g.list.length * 3);
    for (let i = 0; i < g.list.length; i++) {
      const it = g.list[i];
      q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), it.rot);
      p.set(it.x, -1.5, it.z);
      s.set(it.w, it.h + 1.5, it.d);
      m4.compose(p, q, s);
      mesh.setMatrixAt(i, m4);
      col[i * 3] = it.r; col[i * 3 + 1] = it.g; col[i * 3 + 2] = it.b;
    }
    mesh.instanceColor = new THREE.InstancedBufferAttribute(col, 3);
    mesh.instanceMatrix.needsUpdate = true;
    mesh.frustumCulled = false;
    scene.add(mesh);
    meshes.push(mesh);
  }
  return { meshes, groups };
}
