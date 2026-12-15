// ---------------------------------------------------------------------------
// NEBULA — hero buildings (ring A ring, landmark, ring B specials)
// All geometry goes through geo.js primitives (guaranteed winding / normals).
// ---------------------------------------------------------------------------
import {
  loftPart, loftRingsFromSpec, capPart, torusPart, strutPart, sweepPart, ribbonPart, rrectSection,
  gridPatch, ellipse, superellipse, roundedRect, xformPts, signedArea, newPart, transformPart,
  sampleLoftSpec, tubePart, bandTop, wallStrip, polyFlat,
} from './geo.js';
import {
  PI, TAU, ST, NOZ, zone, W, interpSpec, sliceSpecs, loftBand, loftStack, ringPath, glowRing,
  haloPoint, haloRing, specStrip, specStrut, spire, rrPlan, prismBand,
} from './kit.js';

function specEllipse(specs, y) { return interpSpec(specs, y); }

// ===========================================================================
// LANDMARK — NEBULA 星云之塔（600 m）
// ===========================================================================
export function buildLandmark(b, meta) {
  const N = 48;
  const specs = [];
  const Y0 = 24, Y1 = 520, K = 16;
  for (let i = 0; i <= K; i++) {
    const t = i / K;
    const y = Y0 + (Y1 - Y0) * t;
    const R = 40 * Math.pow(1 - t, 1.12) + 14.5;
    specs.push({
      y, rx: R * 1.07, rz: R * 0.93, cx: 12 * Math.sin(t * PI * 1.15) * (1 - 0.25 * t), cz: -8 * Math.sin(t * PI) + 5 * t,
      rot: 0.25 + 2.05 * t, kind: 'lobe', exp: 2.4, lobes: 3, amp: 0.135,
    });
  }

  // --- podium ---
  const podSpecs = [
    { y: 0, rx: 86, rz: 70, cx: 0, cz: 0, rot: 0, kind: 'super', exp: 3.0 },
    { y: 8, rx: 86, rz: 70, cx: 0, cz: 0, rot: 0, kind: 'super', exp: 3.0 },
    { y: 22, rx: 76, rz: 61, cx: 0, cz: 0, rot: 0, kind: 'super', exp: 3.0 },
    { y: 26, rx: 68, rz: 54, cx: 0, cz: 0, rot: 0, kind: 'super', exp: 3.0 },
  ];
  loftStack(b, podSpecs, 56, [
    { y0: 0, y1: 8, style: ST.fins(0.21, 5.2, 4.0), light: NOZ, tint: [0.9, 0.95, 1.05] },
    { y0: 8, y1: 22, style: ST.glass(0.27, 4.2, 4.6), light: zone(15, 22, 1, 1.25), tint: W },
    { y0: 22, y1: 26, style: ST.metal(0.30, 5, 4), light: zone(22, 26, 0, 0.7), tint: W },
  ], meta, { capTop: true });

  // podium roof detail: radial skylight louvres (dark metal fins) + service ring
  {
    const rr = [];
    const yR = 26.35;
    rr.push({ y: yR - 0.6, rx: 67, rz: 53.5, cx: 0, cz: 0, rot: 0, kind: 'super', exp: 3.0 });
    rr.push({ y: yR + 0.4, rx: 64, rz: 50.5, cx: 0, cz: 0, rot: 0, kind: 'super', exp: 3.0 });
    rr.push({ y: yR + 1.1, rx: 42, rz: 32, cx: 0, cz: 0, rot: 0, kind: 'super', exp: 3.0 });
    b.add(loftPart(loftRingsFromSpec(rr, 48, 0), { capTop: true, smooth: false }), ST.metal(0.19, 5, 4), zone(26, 27, 1, 0.55), [0.34, 0.38, 0.46], meta);
    for (let k = 0; k < 24; k++) {
      const a = (k / 24) * TAU;
      const dx = Math.cos(a), dz = Math.sin(a);
      const p0 = [dx * 42.5, yR + 0.9, dz * 32.5], p1 = [dx * 63.5, yR + 0.55, dz * 50.2];
      b.add(strutPart(p0, p1, 0.52, 0.40, 4, { capEnds: true }), ST.metal(0.24 + 0.05 * (k % 3), 3, 2), NOZ, [0.40, 0.44, 0.52], meta);
    }
    glowRing(b, 0, 0, 52.5, 41.2, yR + 1.2, 0, 0.30, 0, 1.5, 1.1, meta, { n: 72 });
  }

  // entrance portals + canopies on the 4 axes
  for (let k = 0; k < 4; k++) {
    const a = k * PI / 2;
    const dx = Math.cos(a), dz = Math.sin(a);
    const px = dx * 77, pz = dz * 66;
    const tx = -dz, tz = dx;
    const w = 13, hgt = 20, r = 1.5;
    const A0 = [px - tx * w + dx * 4, 0, pz - tz * w + dz * 4], A1 = [px - tx * w + dx * 4, hgt, pz - tz * w + dz * 4];
    const B0 = [px + tx * w + dx * 4, 0, pz + tz * w + dz * 4], B1 = [px + tx * w + dx * 4, hgt, pz + tz * w + dz * 4];
    const metal = [0.72, 0.76, 0.84];
    b.add(strutPart(A0, A1, r, r * 0.8, 6, { capEnds: true }), ST.metal(0.40 + k * 0.1, 3, 2), NOZ, metal, meta);
    b.add(strutPart(B0, B1, r, r * 0.8, 6, { capEnds: true }), ST.metal(0.40 + k * 0.1, 3, 2), NOZ, metal, meta);
    b.add(strutPart(A1, B1, r, r, 6, { capEnds: true }), ST.metal(0.44 + k * 0.1, 3, 2), NOZ, metal, meta);
    // canopy: flattened superellipse slab, elongated along the radial (outward) direction
    const can = [];
    for (const [y, rx, rz] of [[15.2, 10, 21], [16.0, 11.5, 22.5], [17.2, 11.5, 22.5], [18.0, 9.5, 21]]) {
      can.push({ y, rx, rz, cx: 0, cz: 0, rot: 0, kind: 'super', exp: 3.4 });
    }
    const canRings = loftRingsFromSpec(can, 28, 0).map((rg) => ({ y: rg.y, pts: xformPts(rg.pts, { rot: a, tx: px + dx * 8, tz: pz + dz * 8 }) }));
    b.add(loftPart(canRings, { capTop: true, capBottom: true }), ST.tita(0.52 + k * 0.1, 4, 3), zone(15.2, 18, 1, 1.0), [0.95, 0.98, 1.05], meta);
    // glow strip under canopy edge
    const gp = [];
    for (let i = 0; i < 36; i++) {
      const th = (i / 36) * TAU;
      const ex = Math.cos(th) * 11.2, ez = Math.sin(th) * 22.2;
      gp.push([px + dx * 8 + ex * Math.cos(a) - ez * Math.sin(a), 15.15, pz + dz * 8 + ex * Math.sin(a) + ez * Math.cos(a)]);
    }
    b.add(sweepPart(gp, rrectSection(0.6, 0.35, 0.1, 1), { closed: true }), ST.glow(0.3 + k), zone(0, 0, 1, 2.1), W, meta);
  }

  // --- shaft bands ---
  const shaftSeed = 0.37;
  loftStack(b, specs, N, [
    { y0: 24, y1: 140, style: ST.glass(shaftSeed, 3.9, 4.5), light: zone(118, 140, 2, 0.85), tint: W },
    { y0: 140, y1: 300, style: ST.glass(shaftSeed, 3.9, 4.5), light: zone(268, 290, 3, 0.9), tint: W },
    { y0: 300, y1: 420, style: ST.glass(shaftSeed, 3.9, 4.5), light: zone(392, 414, 0, 0.85), tint: W },
    { y0: 420, y1: 520, style: ST.glass(shaftSeed, 3.6, 4.5), light: zone(482, 506, 2, 1.05), tint: [1.05, 1.08, 1.16] },
  ], meta, { capTop: false });

  // --- cantilever sky-terraces (4 levels) ---
  const terrY = [122, 222, 322, 420];
  for (let k = 0; k < terrY.length; k++) {
    const y = terrY[k];
    const ang = 0.4 + k * 1.35;
    const s0 = interpSpec(specs, y - 12);
    const baseR = (s0.rx + s0.rz) * 0.5;
    const push = baseR * 0.52;
    const px = Math.cos(ang) * push, pz = Math.sin(ang) * push;
    // stepped, asymmetric sky-deck: narrow soffit → glass body → metal roof with glowing lip
    const flare = [1.0, 1.10, 1.10, 1.02];
    const dy = [0, 1.3, 4.6, 6.0, 6.0];
    const off = [0, 0.42, 0.42, 0.16, 0.02];
    const ts = [];
    for (let i = 0; i < 4; i++) {
      const yy = y - 8 + dy[i];
      const sp = interpSpec(specs, yy);
      ts.push({ y: yy, rx: sp.rx * flare[i], rz: sp.rz * flare[i], cx: sp.cx + px * off[i], cz: sp.cz + pz * off[i], rot: sp.rot, kind: 'lobe', exp: 2.4, lobes: 3, amp: sp.amp });
    }
    const spTop = interpSpec(specs, y - 8 + dy[4]);
    ts.push({ y: y - 8 + dy[4], rx: spTop.rx * 0.90, rz: spTop.rz * 0.90, cx: spTop.cx + px * 0.02, cz: spTop.cz + pz * 0.02, rot: spTop.rot, kind: 'lobe', exp: 2.4, lobes: 3, amp: spTop.amp });
    // soffit (dark metal), glass body band, roof cap
    const g1 = loftPart(loftRingsFromSpec(ts.slice(0, 2), N, 0), { capBottom: true, smooth: true });
    b.add(g1, ST.metal(0.29 + k * 0.05, 6, 4), NOZ, [0.50, 0.54, 0.62], meta);
    const g2 = loftPart(loftRingsFromSpec(ts.slice(1, 3), N, 0), { smooth: true });
    b.add(g2, ST.veil(0.6 + k * 0.17, 4.0, 4.4), zone(y - 7, y + 2, k % 2 ? 3 : 2, 1.15), [0.92, 0.97, 1.10], meta);
    const g3 = loftPart(loftRingsFromSpec(ts.slice(2, 5), N, 0), { capTop: true, smooth: true });
    b.add(g3, ST.metal(0.31 + k * 0.05, 6, 4), NOZ, [0.44, 0.48, 0.56], meta);
    // glowing lip ring at the roof edge
    const e = ts[2];
    glowRing(b, e.cx, e.cz, e.rx * 1.006, e.rz * 1.006, y - 8 + 4.7, e.rot, 0.40, k % 2 ? 3 : 0, 2.1, 0.8 + k, meta, { n: 72 });
    // radial outrigger beams under the deck
    for (let j = -2; j <= 2; j++) {
      const a = ang + j * 0.22;
      const q = sampleLoftSpec(specs, y - 14, a, 0.4);
      const p = sampleLoftSpec(specs, y - 8, a, 0);
      const top = [p[0] + Math.cos(ang) * push * 0.62, y - 7.4, p[2] + Math.sin(ang) * push * 0.62];
      b.add(strutPart([q[0], q[1], q[2]], top, 0.72, 0.36, 6, { capEnds: true }), ST.metal(0.3 + k * 0.1 + j * 0.04, 3, 2), NOZ, [0.54, 0.58, 0.66], meta);
    }
  }

  // --- mega exo-braces (X pattern on the shaft, titanium) ---
  function bracePath(a0, a1, yA, yB, off, n = 16) {
    const pts = [];
    for (let i = 0; i <= n; i++) {
      const t = i / n;
      const y = yA + (yB - yA) * t;
      const a = a0 + (a1 - a0) * t;
      const s = sampleLoftSpec(specs, y, a, off);
      pts.push([s[0], s[1], s[2]]);
    }
    return pts;
  }
  const braceSec = rrectSection(3.2, 2.6, 0.7, 2);
  const braceTint = [0.64, 0.68, 0.76];
  for (const [a0, a1] of [[0.15, 1.12], [1.12, 0.15], [2.24, 3.21]]) {
    b.add(sweepPart(bracePath(a0, a1, 356, 512, 2.4), braceSec, { caps: true }), ST.metal(0.61, 3.2, 2.2), NOZ, braceTint, meta);
  }
  for (const [y, a0, a1] of [[360, 0.15, 1.12], [360, 2.24, 3.21], [510, 0.15, 1.12], [510, 2.24, 3.21]]) {
    b.add(sweepPart(bracePath(a0, a1, y, y, 2.0, 14), rrectSection(2.4, 1.8, 0.5, 2), { caps: true }), ST.metal(0.63, 3.2, 2.2), NOZ, braceTint, meta);
  }

  // --- vertical energy strips in the lobe valleys ---
  for (let k = 0; k < 3; k++) {
    const a = PI / 3 + (k * TAU) / 3;
    b.add(specStrip(specs, a, 28, 514, 0.95, 1.3, 0.85, 30), ST.glow(0.9 + k * 0.2), zone(0, 0, k === 1 ? 3 : 2, 1.8), W, meta);
  }

  // --- crown: crystal lantern 520 → 566 ---
  const crownSpecs = [];
  const sTop = specs[specs.length - 1];
  for (let i = 0; i <= 6; i++) {
    const t = i / 6;
    const y = 519 + 47 * t;
    const R = 14.5 * 1.03 * (1 - 0.80 * Math.pow(t, 1.2));
    crownSpecs.push({ y, rx: R * 1.05, rz: R * 0.92, cx: sTop.cx + 7 * t, cz: sTop.cz + 3 * t, rot: sTop.rot + 0.55 * t, kind: 'lobe', exp: 2.4, lobes: 3, amp: 0.135 });
  }
  b.add(loftPart(loftRingsFromSpec(crownSpecs, N, 0), { capTop: false }), ST.veil(0.71, 3.2, 4.2), zone(519, 566, 2, 1.4), [0.96, 1.0, 1.14], meta);
  // crown fins
  for (let k = 0; k < 12; k++) {
    const a = (k / 12) * TAU;
    const pts = [], scales = [];
    for (let i = 0; i <= 4; i++) {
      const t = i / 4;
      const y = 498 + 62 * t;
      const yy = Math.min(566, Math.max(519, y));
      const s = sampleLoftSpec(crownSpecs, yy, a + PI / 6, 0.7 + 3.6 * Math.sin(t * PI) - 1.0 * t);
      pts.push([s[0], y, s[2]]);
      scales.push(1.05 - 0.6 * t);
    }
    b.add(sweepPart(pts, rrectSection(0.8, 3.2, 0.2, 2), { scales, caps: true }), ST.metal(0.17 + k * 0.03, 3, 3), NOZ, [0.74, 0.78, 0.86], meta);
  }
  const topS = crownSpecs[crownSpecs.length - 1];
  // needle spire 564 → 600
  spire(b, topS.cx, topS.cz, 564, 600, 2.5, 0.42, meta, { colorId: 4, tipGlow: 3.2, tint: [0.7, 0.74, 0.84] });
  // glowing collar at 566
  glowRing(b, topS.cx, topS.cz, topS.rx * 1.3, topS.rz * 1.3, 566, topS.rot, 0.5, 2, 2.5, 0.77, meta, { n: 36 });

  // --- iconic HALO rings ---
  const h1x = topS.cx + 6, h1z = topS.cz - 4, H1 = 543, R1 = 43;
  const o1 = { rotX: 0.26, rotY: 0.55, rotZ: 0.32 };
  haloRing(b, h1x, H1, h1z, R1, 2.4, { ...o1, colorId: 2, intensity: 2.3, seed: 0.55, segMajor: 96, segMinor: 12 }, meta);
  const h2x = topS.cx - 6, h2z = topS.cz + 6, H2 = 582, R2 = 27;
  const o2 = { rotX: -0.28, rotY: 0.25, rotZ: -0.22 };
  haloRing(b, h2x, H2, h2z, R2, 1.8, { ...o2, colorId: 3, intensity: 2.2, seed: 0.83, segMajor: 72, segMinor: 10, tint: [0.5, 0.5, 0.62] }, meta);
  const o3 = { rotX: 0.55, rotY: 0.9, rotZ: -0.32 };
  haloRing(b, topS.cx, 506, topS.cz, 57, 0.75, { ...o3, colorId: 0, intensity: 1.6, seed: 0.95, segMajor: 84, segMinor: 6, tint: [0.36, 0.39, 0.47] }, meta);

  // halo spokes + levitation beams + floating nodes
  for (let k = 0; k < 3; k++) {
    const th = (k / 3) * TAU + 0.4;
    const p0 = [topS.cx + Math.cos(th) * 8.5, 540, topS.cz + Math.sin(th) * 8.5];
    const pl = haloPoint(R1, th, o1.rotX, o1.rotY, o1.rotZ);
    const p1 = [h1x + pl[0] * 0.95, H1 + pl[1] * 0.95, h1z + pl[2] * 0.95];
    b.add(strutPart(p0, p1, 0.8, 0.55, 6, { capEnds: true }), ST.metal(0.73 + k * 0.07, 3, 2), NOZ, [0.62, 0.66, 0.74], meta);
    // levitation beam (emissive)
    const pl2 = haloPoint(R1, th + 0.45, o1.rotX, o1.rotY, o1.rotZ);
    const q0 = [topS.cx + Math.cos(th + 0.45) * 10, 560, topS.cz + Math.sin(th + 0.45) * 10];
    const q1 = [h1x + pl2[0] * 0.98, H1 + pl2[1] * 0.98, h1z + pl2[2] * 0.98];
    b.add(strutPart(q0, q1, 0.30, 0.22, 5), ST.energy(0.81 + k * 0.1), zone(0, 0, 2, 2.3), W, meta);
  }
  // floating diamond nodes on ring 1
  for (let k = 0; k < 6; k++) {
    const th = (k / 6) * TAU + 0.52;
    const pl = haloPoint(R1, th, o1.rotX, o1.rotY, o1.rotZ);
    const nx = h1x + pl[0] * 1.05, ny = H1 + pl[1] * 1.05, nz = h1z + pl[2] * 1.05;
    b.add(strutPart([nx, ny, nz], [nx, ny + 5.2, nz], 1.8, 0.12, 5), ST.energy(0.2 + k * 0.1), zone(0, 0, 2, 2.0), W, meta);
    b.add(strutPart([nx, ny, nz], [nx, ny - 5.2, nz], 1.8, 0.12, 5), ST.energy(0.25 + k * 0.1), zone(0, 0, 2, 2.0), W, meta);
  }
  // energy link arcs between ring 1 & ring 2
  for (let k = 0; k < 3; k++) {
    const th = k * (TAU / 3) + 0.2;
    const a = haloPoint(R1, th, o1.rotX, o1.rotY, o1.rotZ);
    const bb = haloPoint(R2, th + 1.9, o2.rotX, o2.rotY, o2.rotZ);
    const p0 = [h1x + a[0], H1 + a[1], h1z + a[2]];
    const p1 = [h2x + bb[0], H2 + bb[1], h2z + bb[2]];
    const mid = [(p0[0] + p1[0]) / 2 + Math.cos(th) * 4, (p0[1] + p1[1]) / 2 - 2.5, (p0[2] + p1[2]) / 2 + Math.sin(th) * 4];
    b.add(sweepPart([p0, mid, p1], rrectSection(0.45, 0.45, 0.14, 1)), ST.energy(0.6 + k * 0.2), zone(0, 0, 3, 2.1), W, meta);
  }
  return { cx: 0, cz: 0, radius: 88, height: 600 };
}

// ===========================================================================
// 1 — HELIX（螺旋扭转超高层 450 m）
// ===========================================================================
export function buildHelix(b, bx, bz, meta, seed = 0.31) {
  const H = 450, N = 40;
  const specs = [];
  for (let i = 0; i <= 14; i++) {
    const t = i / 14, y = H * t;
    const R = 31 * (1 - 0.42 * Math.pow(t, 1.15)) + 3;
    specs.push({ y, rx: R, rz: R, cx: bx, cz: bz, rot: 0.2 + PI * 0.98 * Math.pow(t, 1.08), kind: 'super', exp: 4.2 });
  }
  loftStack(b, specs, N, [
    { y0: 0, y1: 24, style: ST.fins(seed + 0.05, 4.6, 4.4), light: zone(16, 24, 1, 1.15), tint: [0.95, 0.98, 1.05] },
    { y0: 24, y1: 150, style: ST.ribbon(seed, 4.0, 5.0), light: NOZ },
    { y0: 150, y1: 390, style: ST.ribbon(seed, 4.0, 5.0), light: zone(352, 384, 2, 0.95) },
    { y0: 390, y1: 428, style: ST.glass(seed + 0.2, 3.6, 4.4), light: zone(392, 428, 2, 1.05), tint: [1.0, 1.04, 1.14] },
    { y0: 428, y1: 446, style: ST.veil(seed + 0.4, 3.4, 4.0), light: zone(428, 446, 2, 1.3) },
  ], meta, { capTop: true });
  for (let k = 0; k < 4; k++) {
    const a = PI / 4 + k * PI / 2;
    b.add(specStrip(specs, a, 26, 444, 0.55, 1.0, 0.7, 34), ST.glow(seed + k * 0.17), zone(0, 0, k % 2 ? 2 : 0, 1.6), W, meta);
  }
  for (const [y, w] of [[150, 5.5], [300, 5.0], [386, 6.5]]) {
    const s = interpSpec(specs, y);
    const sp2 = [
      { ...s, y: y - w, rx: s.rx * 1.01, rz: s.rz * 1.01 },
      { ...s, y: y - w + 1.6, rx: s.rx * 1.25, rz: s.rz * 1.25 },
      { ...s, y: y + w - 1.6, rx: s.rx * 1.25, rz: s.rz * 1.25 },
      { ...s, y: y + w, rx: s.rx * 1.01, rz: s.rz * 1.01 },
    ];
    const c = (y >= 380) ? 2 : (y >= 290 ? 3 : 0);
    b.add(loftPart(loftRingsFromSpec(sp2, 36, 0), { capTop: true, capBottom: true }), ST.glass(seed + 0.31, 3.2, 3), zone(y - w, y + w, c, 1.2), [1.06, 1.06, 1.14], meta);
    glowRing(b, s.cx, s.cz, s.rx * 1.255, s.rz * 1.255, y, s.rot, 0.34, 2, 2.1, seed + y, meta, { n: 44 });
  }
  haloRing(b, bx, 447, bz, 13, 1.15, { rotX: 0.12, rotZ: 0.08, rotY: 0.3, colorId: 0, intensity: 1.9, seed: seed + 0.5, segMajor: 40, segMinor: 8 }, meta);
  spire(b, bx, bz, 447, 464, 1.6, seed + 0.7, meta, { colorId: 4, tipGlow: 2.8 });
  return { cx: bx, cz: bz, radius: 38, height: H };
}

// ===========================================================================
// 2 — ECLIPSE TWINS（双塔 + 连廊 380 m）
// ===========================================================================
export function buildEclipse(b, bx, bz, meta, seed = 0.47) {
  const H1 = 380, H2 = 342, dx = 22, dz = 10;
  const mk = (cx, cz, H, s) => {
    const specs = [];
    for (let i = 0; i <= 10; i++) {
      const t = i / 10, y = H * t, R = 1 - 0.34 * Math.pow(t, 1.4);
      specs.push({ y, rx: 15.5 * R, rz: 23.5 * R, cx, cz, rot: 0.35, kind: 'lobe', exp: 2.2, lobes: 2, amp: 0.10 });
    }
    loftStack(b, specs, 32, [
      { y0: 0, y1: 30, style: ST.tita(s + 0.06, 4.4, 4.4), light: zone(20, 30, 1, 1.15) },
      { y0: 30, y1: H * 0.62, style: ST.glass(s, 3.4, 4.4), light: zone(118, 150, 0, 0.8) },
      { y0: H * 0.62, y1: H * 0.90, style: ST.glass(s, 3.4, 4.4), light: zone(H * 0.80, H * 0.90, 3, 0.95), tint: [1.02, 1.02, 1.1] },
      { y0: H * 0.90, y1: H - 6, style: ST.veil(s + 0.3, 3.2, 4.2), light: zone(H * 0.90, H, 3, 1.3) },
    ], meta, { capTop: true });
    for (const a of [PI / 2 - 0.16, -PI / 2 + 0.16]) {
      b.add(specStrip(specs, a + 0.35, 8, H - 10, 0.5, 0.85, 0.6, 24), ST.glow(s + a), zone(0, 0, 3, 1.55), W, meta);
    }
    haloRing(b, cx, H - 2.5, cz, 10.5, 0.8, { rotX: 0.1, rotY: 0.35, colorId: 3, intensity: 1.9, seed: s + 0.6, segMajor: 36, segMinor: 7 }, meta);
    return specs;
  };
  mk(bx - dx / 2, bz - dz / 2, H1, seed);
  mk(bx + dx / 2, bz + dz / 2, H2, seed + 0.19);
  const L = Math.hypot(dx, dz);
  const ux = dx / L, uz = dz / L;
  const links = [[128, 6.5, 7.5], [214, 5.6, 6.2], [296, 5.0, 5.5]];
  for (let i = 0; i < links.length; i++) {
    const [y, w, h] = links[i];
    const ax = bx - dx / 2 - ux * 3 + ux * 10, az = bz - dz / 2 - uz * 3 + uz * 10;
    const px = bx + dx / 2 + ux * 3 - ux * 10, pz = bz + dz / 2 + uz * 3 - uz * 10;
    const pts = [[ax, y, az], [(ax + px) / 2, y + 0.7, (az + pz) / 2], [px, y, pz]];
    b.add(sweepPart(pts, rrectSection(w, h, 1.2, 2), { caps: true }), ST.veil(seed + 0.2 + i * 0.06, 3, 3), zone(y - h, y + h, 2, 1.3), [0.95, 1.0, 1.1], meta);
    b.add(sweepPart(pts.map((p) => [p[0], p[1] - h * 0.5, p[2]]), rrectSection(w * 0.55, 0.34, 0.1, 1), { caps: true }), ST.glow(seed + i * 0.11), zone(0, 0, 2, 2.0), W, meta);
  }
  haloRing(b, bx, H1 - 8, bz, 30, 1.5, { rotX: 0.35, rotZ: 0.5, rotY: 0.2, colorId: 3, intensity: 2.1, seed: seed + 0.9, segMajor: 64, segMinor: 10 }, meta);
  spire(b, bx + dx / 2, bz + dz / 2, H2 - 2, H2 + 12, 1.2, seed + 0.8, meta, { colorId: 4, tipGlow: 2.6 });
  spire(b, bx - dx / 2, bz - dz / 2, H1 - 2, H1 + 16, 1.4, seed + 0.85, meta, { colorId: 4, tipGlow: 2.6 });
  return { cx: bx, cz: bz, radius: 38, height: H1 };
}

// ===========================================================================
// 3 — CASCADE（阶梯退台塔 330 m）
// ===========================================================================
export function buildCascade(b, bx, bz, meta, seed = 0.58) {
  const tiers = [
    [0, 72, 40, 34, 0], [72, 128, 35, 30, 0.10], [128, 180, 30, 26, 0.22],
    [180, 226, 25, 22, 0.34], [226, 266, 20, 18, 0.46], [266, 300, 15, 13.5, 0.58], [300, 330, 10.5, 9.5, 0.70],
  ];
  const zc = [1, 0, 2, 0, 3, 2, 0];
  for (let i = 0; i < tiers.length; i++) {
    const [y0, y1, rx, rz, rot] = tiers[i];
    const specs = [
      { y: y0, rx, rz, cx: bx, cz: bz, rot, kind: 'super', exp: 3.4 },
      { y: y1, rx: rx * 0.90, rz: rz * 0.90, cx: bx, cz: bz, rot, kind: 'super', exp: 3.4 },
    ];
    const style = i % 2 === 0 ? ST.glass(seed + i * 0.13, 3.6, 4.2) : ST.tita(seed + i * 0.17, 4.4, 4.2);
    loftStack(b, specs, 36, [
      { y0, y1: y1 - 3, style, light: zone(y1 - 9, y1 - 3, zc[i], 1.1) },
      { y0: y1 - 3, y1, style: ST.metal(seed + i * 0.2, 4, 3), light: NOZ, tint: [0.8, 0.86, 0.96] },
    ], meta, { capTop: i === tiers.length - 1 });
    if (i < tiers.length - 1) {
      glowRing(b, bx, bz, rx * 0.915, rz * 0.915, y1 + 0.35, rot, 0.34, (i % 2) ? 2 : 3, 1.9, seed + i, meta, { n: 40 });
      for (let k = 0; k < 4; k++) {
        const a = PI / 4 + k * PI / 2 + rot;
        const ex = rx * 0.94, ez = rz * 0.94;
        const p0 = [bx + Math.cos(a) * ex * 0.97, y1, bz + Math.sin(a) * ez * 0.97];
        const p1 = [bx + Math.cos(a) * ex * 1.16, y1 + 8.5, bz + Math.sin(a) * ez * 1.16];
        b.add(strutPart(p0, p1, 1.15, 0.32, 5, { capEnds: true }), ST.metal(seed + i + k * 0.1, 3, 2), NOZ, [0.6, 0.65, 0.74], meta);
      }
    }
  }
  // vertical light blades on the lowest tier
  for (let k = 0; k < 4; k++) {
    const a = PI / 4 + k * PI / 2;
    const ex = 40 * Math.pow(2, -1 / 3.4) * 0.94, ez = 34 * Math.pow(2, -1 / 3.4) * 0.94;
    const x = bx + Math.cos(a) * (ex + 0.55), z = bz + Math.sin(a) * (ez + 0.55);
    b.add(strutPart([x, 6, z], [x, 68, z], 0.42, 0.28, 5), ST.glow(seed + k), zone(0, 0, 1, 1.8), W, meta);
  }
  haloRing(b, bx, 333.5, bz, 7.5, 0.75, { rotX: 0.14, colorId: 2, intensity: 1.9, seed: seed + 0.5, segMajor: 30, segMinor: 7 }, meta);
  spire(b, bx, bz, 330, 354, 1.1, seed + 0.8, meta, { colorId: 4, tipGlow: 2.6 });
  return { cx: bx, cz: bz, radius: 42, height: 354 };
}

// ===========================================================================
// 4 — ORBITAL（悬挑舱体塔 365 m）
// ===========================================================================
export function buildOrbital(b, bx, bz, meta, seed = 0.64) {
  const H = 365, N = 32;
  const specs = [];
  for (let i = 0; i <= 10; i++) {
    const t = i / 10, y = H * t, R = 1 - 0.30 * Math.pow(t, 1.5);
    specs.push({ y, rx: 19.5 * R, rz: 23 * R, cx: bx, cz: bz, rot: 0.2, kind: 'lobe', exp: 2.2, lobes: 2, amp: 0.07 });
  }
  loftStack(b, specs, N, [
    { y0: 0, y1: 34, style: ST.fins(seed + 0.05, 4.4, 4.4), light: zone(24, 34, 1, 1.15) },
    { y0: 34, y1: 300, style: ST.glass(seed, 3.6, 4.4), light: zone(296, 330, 2, 0.9) },
    { y0: 300, y1: H - 10, style: ST.glass(seed, 3.6, 4.4), light: zone(H - 30, H - 10, 2, 1.05), tint: [1.03, 1.05, 1.12] },
    { y0: H - 10, y1: H, style: ST.metal(seed + 0.3, 4, 3), light: NOZ, tint: [0.85, 0.9, 1.0] },
  ], meta, { capTop: true });

  const pods = [
    [92, 0.35, 46, 15, 16, 0], [156, 1.75, 38, 13, 14, 4], [224, 2.95, 48, 16, 17, 0],
    [286, 4.35, 40, 13, 14, 4], [330, 5.45, 34, 11, 12, 2],
  ];
  for (let pi = 0; pi < pods.length; pi++) {
    const [y, ang, len, wdt, hgt, sid] = pods[pi];
    // Pod lofted along +Y then rotated to point outward along `ang`.
    const ps = [];
    const RN = 9;
    for (let i = 0; i <= RN; i++) {
      const t = i / RN;
      const prof = Math.pow(Math.sin(Math.min(1, t * 1.05 + 0.12) * PI * 0.5), 0.75) * (1 - 0.18 * Math.pow(t, 3));
      ps.push({ y: t * len, rx: wdt * 0.5 * prof, rz: hgt * 0.5 * prof * (0.7 + 0.3 * Math.sin(Math.min(1, t * 1.4) * PI * 0.75 + 0.3)), cx: -t * t * 3.0, cz: 0, rot: 0, kind: 'super', exp: 2.8 });
    }
    // build along +Y
    const part = loftPart(loftRingsFromSpec(ps, 26, 0), { capTop: true, capBottom: true });
    // +Y → +X (rotate -90° about Z), then yaw to ang, translate to tower surface
    transformPart(part, { rz: -PI / 2 });
    transformPart(part, { ry: -ang });
    const start = 12;
    const cx0 = bx + Math.cos(ang) * start, cz0 = bz + Math.sin(ang) * start;
    transformPart(part, { tx: cx0, ty: y, tz: cz0 });
    const style = sid === 0 ? ST.glass(seed + pi * 0.13, 3.2, 3.8) : (sid === 4 ? ST.veil(seed + pi * 0.13, 3.4, 4.0) : ST.tita(seed + pi * 0.13, 3.6, 3.6));
    b.add(part, style, zone(y - hgt * 0.5, y + hgt * 0.5, pi % 2 ? 2 : 3, 1.15), sid === 2 ? [0.95, 0.98, 1.05] : [0.98, 1.0, 1.08], meta);
    // tip light ring (facing outward)
    const tipD = start + len - 1.5;
    const tx = bx + Math.cos(ang) * tipD, tz = bz + Math.sin(ang) * tipD;
    b.add(torusPart(3.1, 0.4, { segMajor: 20, segMinor: 5, cx: tx, cz: tz, y, rotX: PI / 2, rotY: -ang }), ST.glow(seed + pi * 0.2), zone(0, 0, pi % 2 ? 2 : 3, 2.2), W, meta);
    // underside strut
    const ax = bx + Math.cos(ang) * (start + 1), az = bz + Math.sin(ang) * (start + 1);
    const bx2 = bx + Math.cos(ang) * (tipD - 13), bz2 = bz + Math.sin(ang) * (tipD - 13);
    b.add(strutPart([ax, y - 17, az], [bx2, y - hgt * 0.30, bz2], 0.95, 0.5, 6, { capEnds: true }), ST.metal(seed + 0.31 + pi * 0.1, 3, 2), NOZ, [0.6, 0.64, 0.72], meta);
  }
  haloRing(b, bx, H + 4, bz, 16, 1.25, { rotX: 0.16, rotZ: 0.12, colorId: 2, intensity: 2.0, seed: seed + 0.5, segMajor: 44, segMinor: 8 }, meta);
  haloRing(b, bx, H - 14, bz, 25, 0.7, { rotX: 0.42, rotY: 0.5, rotZ: -0.2, colorId: 3, intensity: 1.7, seed: seed + 0.7, segMajor: 48, segMinor: 6 }, meta);
  spire(b, bx, bz, H, H + 18, 1.3, seed + 0.8, meta, { colorId: 4, tipGlow: 2.8 });
  return { cx: bx, cz: bz, radius: 46, height: H + 18 };
}

// ===========================================================================
// 5 — AURA（帆形曲面塔 300 m）
// ===========================================================================
export function buildAura(b, bx, bz, meta, seed = 0.72) {
  const H = 300;
  const COLS = 32, ROWS = 14, span = PI * 0.88;
  const prof = (u, t) => {
    const a = -span / 2 + span * u;
    const thick = 21 * (0.22 + 0.78 * Math.sin(u * PI));
    const rOut = 43 * (1 - 0.07 * t);
    const rIn = rOut - thick * (1 - 0.34 * t);
    const bend = 1 - 0.17 * t * t;
    const a2 = a - 0.09 * t * t;
    return { a2, rOut: rOut * bend, rIn: rIn * bend, a };
  };
  const Hf = (u) => H * (0.40 + 0.60 * Math.pow(Math.sin(u * PI * 0.94 + 0.06), 0.72));
  const buildFace = (front) => {
    const rows = [];
    for (let j = 0; j <= ROWS; j++) {
      const t = j / ROWS;
      const row = [];
      for (let i = 0; i <= COLS; i++) {
        const u = i / COLS;
        const p = prof(u, t);
        const r = front ? p.rOut : p.rIn;
        const x = Math.cos(p.a2) * r, z = Math.sin(p.a2) * r;
        const y = Hf(u) * t;
        row.push({ p: [bx + x, y, bz + z], u: u * 130, v: y });
      }
      rows.push(row);
    }
    const out = [];
    for (let j = 0; j <= ROWS; j++) {
      const r = [];
      for (let i = 0; i <= COLS; i++) {
        const ia = Math.max(0, i - 1), ib = Math.min(COLS, i + 1), ja = Math.max(0, j - 1), jb = Math.min(ROWS, j + 1);
        const A = rows[ja][i].p, B = rows[jb][i].p, C = rows[j][ib].p, D = rows[j][ia].p;
        const du = [C[0] - D[0], C[1] - D[1], C[2] - D[2]], dv = [B[0] - A[0], B[1] - A[1], B[2] - A[2]];
        let n = [dv[1] * du[2] - dv[2] * du[1], dv[2] * du[0] - dv[0] * du[2], dv[0] * du[1] - dv[1] * du[0]];
        const l = Math.hypot(n[0], n[1], n[2]) || 1; n = [n[0] / l, n[1] / l, n[2] / l];
        if (!front) n = [-n[0], -n[1], -n[2]];
        r.push({ p: rows[j][i].p, n, u: rows[j][i].u, v: rows[j][i].v });
      }
      out.push(r);
    }
    return out;
  };
  // NOTE: gridPatch winding (a,c,b) ⇒ normal = cross(dv, du) = our n. Front face region
  // covers y in [0, Hf]. gridPatch ignores normals; since all faces are FrontSide we need
  // the triangle winding to match outward normals. We rely on gridPatch's fixed winding and
  // swap u direction for the back face if needed.
  const fFront = buildFace(true);
  // For the back face, flip u so the winding faces inward (negative radial).
  const fBackRows = (() => {
    const g = buildFace(false);
    return g.map((row) => [...row].reverse().map((v, i) => ({ ...v, u: i * 4, v: v.v })));
  })();
  b.add(gridPatch(fFront), ST.glass(seed, 3.6, 4.0), zone(H * 0.62, H * 0.88, 2, 0.95), [1.0, 1.03, 1.12], meta);
  b.add(gridPatch(fBackRows), ST.glass(seed + 0.1, 3.6, 4.0), zone(H * 0.62, H * 0.88, 2, 0.95), [0.96, 0.98, 1.06], meta);

  // rim: top edge joining front & back + glowing crest
  const rimF = [], rimB = [], crest = [];
  for (let i = 0; i <= COLS; i++) {
    const u = i / COLS;
    const p = prof(u, 1);
    rimF.push([bx + Math.cos(p.a2) * p.rOut, Hf(u), bz + Math.sin(p.a2) * p.rOut]);
    rimB.push([bx + Math.cos(p.a2) * p.rIn, Hf(u), bz + Math.sin(p.a2) * p.rIn]);
    crest.push([bx + Math.cos(p.a2) * p.rOut + Math.cos(p.a2) * 0.6, Hf(u) + 1.4, bz + Math.sin(p.a2) * p.rOut + Math.sin(p.a2) * 0.6]);
  }
  for (let i = 0; i < COLS; i++) {
    const a = rimF[i], bb = rimF[i + 1], c = rimB[i + 1], d = rimB[i];
    const part = newPart();
    part.pos.push(a[0], a[1] + 1.2, a[2], bb[0], bb[1] + 1.2, bb[2], c[0], c[1] + 1.2, c[2], d[0], d[1] + 1.2, d[2]);
    for (let k = 0; k < 4; k++) part.nor.push(0, 1, 0);
    part.uv.push(i * 3, 0, i * 3 + 3, 0, i * 3 + 3, 1, i * 3, 1);
    // check winding: want normal up
    part.idx.push(0, 1, 2, 0, 2, 3);
    // signed check happens via normal order (a,b,c): (b-a)×(c-a)
    const ux = bb[0] - a[0], uz = bb[2] - a[2], vx = d[0] - a[0], vz = d[2] - a[2];
    const ny = uz * vx - ux * vz;
    if (ny < 0) { part.idx.length = 0; part.idx.push(0, 2, 1, 0, 3, 2); }
    b.add(part, ST.tita(seed + 0.25, 3.5, 3), NOZ, [0.85, 0.9, 1.0], meta);
  }
  b.add(sweepPart(rimF.map((p, i) => [crest[i][0], crest[i][1], crest[i][2]]), rrectSection(1.0, 0.45, 0.12, 1), { caps: true }), ST.glow(seed + 0.4), zone(0, 0, 2, 2.2), W, meta);
  // vertical spine ribs on the front face
  for (const u of [0.16, 0.5, 0.84]) {
    const pts = [];
    for (let j = 0; j <= 9; j++) {
      const t = j / 9;
      const p = prof(u, t);
      const r = p.rOut + 0.7;
      pts.push([bx + Math.cos(p.a2) * r, Hf(u) * t, bz + Math.sin(p.a2) * r]);
    }
    b.add(sweepPart(pts, rrectSection(0.95, 0.65, 0.16, 1), { caps: true }), ST.glow(seed + u), zone(0, 0, u === 0.5 ? 3 : 2, 1.7), W, meta);
  }
  // podium (plinth)
  const pod = [];
  for (let i = 0; i <= 40; i++) {
    const a = (i / 40) * TAU;
    const c = Math.cos(a), s = Math.sin(a);
    pod.push(a);
  }
  const mkSuper = (rx, rz, y) => superellipse(rx, rz, 40, 2.8, bx + 6, bz + 2).map((p) => [p[0], p[1]]);
  loftStack(b, [
    { y: 0, rx: 49, rz: 46, cx: bx + 6, cz: bz + 2, rot: 0, kind: 'super', exp: 2.8 },
    { y: 14, rx: 49, rz: 46, cx: bx + 6, cz: bz + 2, rot: 0, kind: 'super', exp: 2.8 },
    { y: 17, rx: 43, rz: 40, cx: bx + 6, cz: bz + 2, rot: 0, kind: 'super', exp: 2.8 },
  ], 40, [
    { y0: 0, y1: 14, style: ST.ribbon(seed + 0.06, 4.2, 4.4), light: zone(9, 14, 1, 1.1) },
    { y0: 14, y1: 17, style: ST.tita(seed + 0.07, 4, 3), light: NOZ },
  ], meta, { capTop: true });
  return { cx: bx, cz: bz, radius: 52, height: H };
}

// ===========================================================================
// 6 — PRISM（折面三角晶体塔 + 悬浮晶体 280 m）
// ===========================================================================
export function buildPrism(b, bx, bz, meta, seed = 0.81) {
  const H = 232;
  const specs = [];
  for (let i = 0; i <= 8; i++) {
    const t = i / 8, y = H * t;
    const R = 34 * (1 - 0.30 * t);
    specs.push({ y, rx: R, rz: R, cx: bx, cz: bz, rot: 0.3 + 0.85 * t, kind: 'lobe', exp: 2, lobes: 3, amp: 0.235 });
  }
  // faceted look: build each band with smooth=false so each flat face gets flat normals
  const bands = [
    { y0: 0, y1: 62, style: ST.glass(seed, 5.2, 4.4), light: zone(48, 62, 3, 1.0) },
    { y0: 62, y1: 150, style: ST.tita(seed + 0.1, 5.6, 4.6), light: zone(118, 150, 0, 0.9) },
    { y0: 150, y1: H, style: ST.glass(seed + 0.2, 5.2, 4.4), light: zone(H - 26, H, 3, 1.05) },
  ];
  for (let i = 0; i < bands.length; i++) {
    const bd = bands[i];
    const rings = loftRingsFromSpec(sliceSpecs(specs, bd.y0, bd.y1), 18, 0);
    b.add(loftPart(rings, { capTop: i === bands.length - 1, smooth: false }), bd.style, bd.light, W, meta);
  }
  // crystal crown 232 → 265
  const cs = [];
  for (let i = 0; i <= 4; i++) {
    const t = i / 4;
    cs.push({ y: H + 33 * t, rx: 23.8 * (1 - 0.86 * t), rz: 23.8 * (1 - 0.86 * t), cx: bx + 3 * t, cz: bz - 2 * t, rot: 0.3 + 0.85 + 0.5 * t, kind: 'lobe', exp: 2, lobes: 3, amp: 0.235 });
  }
  b.add(loftPart(loftRingsFromSpec(cs, 18, 0), { capTop: true, smooth: false }), ST.veil(seed + 0.3, 4, 4), zone(H, H + 33, 3, 1.4), [0.95, 1.0, 1.12], meta);
  // corner light blades along the 3 edges
  for (let k = 0; k < 3; k++) {
    const a = 0.3 + (k / 3) * TAU;
    const pts = [];
    for (let i = 0; i <= 10; i++) {
      const y = 6 + (H - 8) * (i / 10);
      const s = sampleLoftSpec(specs, y, a, 0.8);
      pts.push([s[0], s[1], s[2]]);
    }
    b.add(sweepPart(pts, rrectSection(1.15, 0.85, 0.2, 1), { caps: true }), ST.glow(seed + k * 0.2), zone(0, 0, k === 0 ? 3 : 2, 1.7), W, meta);
  }
  // floating crystal shards around the crown
  for (let k = 0; k < 3; k++) {
    const a = k * TAU / 3 + 0.9;
    const px = bx + Math.cos(a) * 20, pz = bz + Math.sin(a) * 20;
    const pts = [[px, 236, pz], [px + Math.cos(a) * 3.5, 251, pz + Math.sin(a) * 3.5], [px + Math.cos(a) * 1.2, 263, pz + Math.sin(a) * 1.2]];
    b.add(sweepPart(pts, rrectSection(3.6, 2.8, 0.5, 1), { scales: [1, 0.92, 0.15], caps: true }), ST.energy(seed + 0.5 + k * 0.1), zone(0, 0, 2, 1.8), W, meta);
  }
  spire(b, bx + 3, bz - 2, H + 32, H + 48, 0.9, seed + 0.8, meta, { colorId: 4, tipGlow: 2.8 });
  return { cx: bx, cz: bz, radius: 38, height: 280 };
}

// ===========================================================================
// 7 — LUMEN（月牙形板式塔 272 m）
// ===========================================================================
export function buildLumen(b, bx, bz, meta, seed = 0.88) {
  const H = 272;
  const M = 22, span = PI * 0.80;
  const cres = (t) => {
    // crescent footprint at height fraction t
    const pts = [];
    const R = 44 * (1 - 0.10 * t);
    const th = 17 * (1 - 0.30 * t);
    const rot = 0.75 - 0.25 * t;
    const a0 = -span / 2, a1 = span / 2;
    for (let i = 0; i <= M; i++) { const a = a0 + (a1 - a0) * (i / M); pts.push([Math.cos(a) * R, Math.sin(a) * R]); }
    for (let i = M; i >= 0; i--) {
      const a = a0 + (a1 - a0) * (i / M);
      const r = R - th * (0.35 + 0.65 * Math.sin((i / M) * PI));
      pts.push([Math.cos(a) * r, Math.sin(a) * r]);
    }
    return xformPts(pts, { rot, tx: bx, tz: bz });
  };
  const mkBand = (y0, y1, style, light, tint, capTop = false, segs = 2) => {
    const rings = [];
    for (let k = 0; k <= segs; k++) { const y = y0 + (y1 - y0) * (k / segs); rings.push({ y, pts: cres(y / H) }); }
    b.add(loftPart(rings, { capTop, smooth: true }), style, light, tint, meta);
  };
  mkBand(0, 30, ST.tita(seed + 0.05, 4.4, 4.2), zone(18, 30, 1, 1.1), [0.95, 0.98, 1.05], false, 1);
  mkBand(30, 150, ST.glass(seed, 3.6, 4.4), zone(122, 150, 2, 0.9), [1.0, 1.02, 1.1], false, 3);
  mkBand(150, 246, ST.ribbon(seed + 0.12, 3.8, 5.0), zone(214, 246, 0, 0.9), W, false, 3);
  mkBand(246, H, ST.veil(seed + 0.25, 3.4, 4.2), zone(246, H, 2, 1.3), [0.98, 1.0, 1.1], true, 1);
  // spine fin along the concave side
  const spinePts = [], glowPts = [], spineUps = [];
  for (let k = 0; k <= 12; k++) {
    const t = k / 12, y = 4 + (H - 4) * t;
    const R = 44 * (1 - 0.10 * t), th = 17 * (1 - 0.30 * t), rot = 0.75 - 0.25 * t;
    const rMid = R - th * 0.35 - 2.4;
    const lx = Math.cos(rot) * rMid, lz = Math.sin(rot) * rMid;
    spinePts.push([bx + lx, y, bz + lz]);
    const gx = Math.cos(rot) * (rMid - 1.8), gz = Math.sin(rot) * (rMid - 1.8);
    glowPts.push([bx + gx, y, bz + gz]);
    spineUps.push([Math.cos(rot), 0, Math.sin(rot)]);
  }
  b.add(sweepPart(spinePts, rrectSection(3.2, 5.2, 0.6, 2), { caps: true }), ST.metal(seed + 0.3, 3.2, 2.4), NOZ, [0.62, 0.66, 0.76], meta);
  b.add(ribbonPart(glowPts, 0.9, 0.9, { ups: spineUps }), ST.glow(seed + 0.35), zone(0, 0, 2, 2.2), W, meta);
  // end trims
  for (const [sgn, u] of [[1, 0], [-1, 1]]) {
    const t = 1, y = H * 0.62;
    const R = 44 * (1 - 0.10 * t), rot = 0.75 - 0.25 * t;
    const aEnd = -span / 2 * sgn;
    const lx = Math.cos(rot + aEnd) * (R - 4), lz = Math.sin(rot + aEnd) * (R - 4);
    b.add(strutPart([bx + lx, 8, bz + lz], [bx + lx, H * 0.94, bz + lz], 0.55, 0.28, 5), ST.glow(seed + u), zone(0, 0, 3, 1.8), W, meta);
  }
  haloRing(b, bx, H + 6, bz, 13, 1.0, { rotX: 0.14, rotZ: -0.08, colorId: 0, intensity: 1.9, seed: seed + 0.5, segMajor: 36, segMinor: 8 }, meta);
  spire(b, bx - 3, bz + 4, H, H + 16, 1.2, seed + 0.8, meta, { colorId: 4, tipGlow: 2.8 });
  return { cx: bx, cz: bz, radius: 46, height: H + 16 };
}

// ===========================================================================
// 8 — VERTEX TWINS（双子塔 + X 斜撑 230 m）
// ===========================================================================
export function buildVertex(b, bx, bz, meta, seed = 0.93) {
  const H1 = 230, H2 = 204, sep = 19, dz = 4;
  const mk = (cx, cz, H, s) => {
    const specs = [];
    for (let i = 0; i <= 8; i++) {
      const t = i / 8, y = H * t, R = 1 - 0.22 * Math.pow(t, 1.3);
      specs.push({ y, rx: 13.5 * R, rz: 13.5 * R, cx, cz, rot: 0, kind: 'super', exp: 5.2 });
    }
    loftStack(b, specs, 32, [
      { y0: 0, y1: 22, style: ST.fins(s + 0.04, 3.8, 4.2), light: zone(14, 22, 1, 1.1) },
      { y0: 22, y1: H - 16, style: ST.tita(s, 3.2, 4.2), light: zone(H - 50, H - 20, 0, 0.9) },
      { y0: H - 16, y1: H, style: ST.veil(s + 0.2, 3.0, 4.0), light: zone(H - 16, H, 2, 1.3) },
    ], meta, { capTop: true });
    haloRing(b, cx, H + 1.2, cz, 10.5, 0.7, { colorId: 2, intensity: 1.8, seed: s + 0.5, segMajor: 32, segMinor: 6 }, meta);
    spire(b, cx, cz, H, H + 16, 0.9, s + 0.6, meta, { colorId: 4, tipGlow: 2.6 });
    return specs;
  };
  mk(bx - sep, bz - dz, H1, seed);
  mk(bx + sep, bz + dz, H2, seed + 0.11);
  const links = [[86, 6.0, 6.5], [150, 5.0, 5.5]];
  for (let i = 0; i < links.length; i++) {
    const [y, w, h] = links[i];
    const pts = [[bx - sep + 10.5, y, bz - dz + dz * 0.53], [bx, y + 1.2, bz], [bx + sep - 10.5, y, bz + dz * 1.47]];
    b.add(sweepPart(pts, rrectSection(w, h, 1.1, 2), { caps: true }), ST.veil(seed + 0.25 + i * 0.05, 3, 3), zone(y - h, y + h, 2, 1.3), [0.95, 1.0, 1.1], meta);
    b.add(sweepPart(pts.map((p) => [p[0], p[1] - h * 0.5, p[2]]), rrectSection(w * 0.5, 0.34, 0.1, 1), { caps: true }), ST.glow(seed + i * 0.11), zone(0, 0, 0, 2.0), W, meta);
  }
  // X bracing on outer sides
  for (const sgn of [-1, 1]) {
    const cz = bz + dz * (sgn > 0 ? 1 : -1);
    const x = bx + sgn * (sep + 13.5);
    for (const [y0, y1] of [[96, 148], [148, 200]]) {
      b.add(strutPart([x, y0, cz - 9], [x - sgn * 2, y1, cz + 9], 0.55, 0.55, 5, { capEnds: true }), ST.metal(seed + 0.3, 3, 2), NOZ, [0.66, 0.7, 0.8], meta);
      b.add(strutPart([x, y0, cz + 9], [x - sgn * 2, y1, cz - 9], 0.55, 0.55, 5, { capEnds: true }), ST.metal(seed + 0.35, 3, 2), NOZ, [0.66, 0.7, 0.8], meta);
    }
  }
  return { cx: bx, cz: bz, radius: 40, height: H1 + 16 };
}

// ===========================================================================
// ring B specials
// ===========================================================================
// Arc hotel (C-shaped curved slab building)
export function buildArch(b, bx, bz, meta, opts = {}) {
  const { R = 44, H = 150, span = PI * 1.12, rot0 = 0.45, seed = 0.4, thick = 17, colorId = 1 } = opts;
  const M = 28;
  const mkPts = (r) => {
    const pts = [];
    for (let i = 0; i <= M; i++) { const a = rot0 - span / 2 + span * (i / M); pts.push([bx + Math.cos(a) * (r + thick * 0.5), bz + Math.sin(a) * (r + thick * 0.5)]); }
    for (let i = M; i >= 0; i--) { const a = rot0 - span / 2 + span * (i / M); pts.push([bx + Math.cos(a) * (r - thick * 0.5), bz + Math.sin(a) * (r - thick * 0.5)]); }
    return pts;
  };
  const tiers = [[0, H * 0.52, 0], [H * 0.52, H * 0.82, 1], [H * 0.82, H, 2]];
  for (let i = 0; i < tiers.length; i++) {
    const [y0, y1] = tiers[i];
    const r0 = R - i * 2.6;
    const steps = Math.max(1, Math.round((y1 - y0) / 36));
    const rings = [];
    for (let k = 0; k <= steps; k++) rings.push({ y: y0 + (y1 - y0) * k / steps, pts: mkPts(r0) });
    b.add(loftPart(rings, { capTop: true, capBottom: i === 0, smooth: false }),
      i === 0 ? ST.glass(seed, 3.6, 4.2) : (i === 1 ? ST.tita(seed + 0.2, 3.6, 4.2) : ST.veil(seed + 0.3, 3.4, 4.0)),
      zone(y1 - 8, y1, colorId, 1.2), [1.0, 0.98, 0.95], meta);
    if (i < 2) {
      // glowing arc ribbon along the roof edge
      const arc = [];
      for (let k = 0; k <= 24; k++) {
        const a = rot0 - span / 2 + span * (k / 24);
        arc.push([bx + Math.cos(a) * r0, y1 + 0.5, bz + Math.sin(a) * r0]);
      }
      b.add(sweepPart(arc, rrectSection(0.8, 0.5, 0.15, 1), { caps: true }), ST.glow(seed + i * 0.13), zone(0, 0, colorId, 1.9), W, meta);
    }
  }
  for (const sgn of [-1, 1]) {
    const a = rot0 + sgn * span / 2;
    const cx = bx + Math.cos(a) * R, cz = bz + Math.sin(a) * R;
    const Hc = H * 1.26;
    const specs = [];
    for (let i = 0; i <= 6; i++) { const t = i / 6; specs.push({ y: Hc * t, rx: 9.5 * (1 - 0.15 * t), rz: 9.5 * (1 - 0.15 * t), cx, cz, rot: a, kind: 'super', exp: 3 }); }
    loftStack(b, specs, 24, [
      { y0: 0, y1: Hc * 0.84, style: ST.tita(seed + 0.4 + sgn * 0.05, 3.4, 4.0), light: zone(Hc * 0.70, Hc * 0.84, colorId, 1.1) },
      { y0: Hc * 0.84, y1: Hc, style: ST.veil(seed + 0.5 + sgn * 0.05, 3, 3.6), light: zone(Hc * 0.84, Hc, 2, 1.3) },
    ], meta, { capTop: true });
    spire(b, cx, cz, Hc, Hc + 12, 0.8, seed + 0.7 + sgn * 0.1, meta, { colorId: 4, tipGlow: 2.4 });
  }
  return { cx: bx, cz: bz, radius: R + 14, height: H * 1.35 };
}

// Twin finned slabs
export function buildSlabPair(b, bx, bz, meta, seed = 0.36) {
  const rot = 0.25;
  for (const [off, H] of [[-15, 186], [15, 212]]) {
    const cx = bx + Math.cos(rot) * off, cz = bz + Math.sin(rot) * off;
    const specs = [];
    for (let i = 0; i <= 8; i++) { const t = i / 8, y = H * t; specs.push({ y, rx: 11.5 * (1 - 0.12 * t), rz: 25 * (1 - 0.10 * t), cx, cz, rot, kind: 'super', exp: 5.5 }); }
    loftStack(b, specs, 28, [
      { y0: 0, y1: 20, style: ST.fins(seed + off * 0.01, 4, 4.2), light: zone(12, 20, 1, 1.1) },
      { y0: 20, y1: H - 14, style: ST.fins(seed + off * 0.007, 3.4, 4.2), light: zone(H - 46, H - 18, 3, 0.9) },
      { y0: H - 14, y1: H, style: ST.veil(seed + off * 0.01 + 0.2, 3, 4), light: zone(H - 14, H, 3, 1.3) },
    ], meta, { capTop: true });
    haloRing(b, cx, H + 2, cz, 11, 0.7, { rotX: 0.05, rotZ: 0.1, colorId: 2, intensity: 1.7, seed: seed + 0.5, segMajor: 30, segMinor: 6 }, meta);
    spire(b, cx, cz, H, H + 12, 0.8, seed + 0.6 + off * 0.01, meta, { colorId: 4, tipGlow: 2.4 });
    // crown fins across the short axis
    for (let k = -1; k <= 1; k++) {
      const lx = k * 7.5, p0 = [cx - Math.sin(rot) * lx, H - 3, cz + Math.cos(rot) * lx];
      b.add(strutPart(p0, [p0[0], H + 11, p0[2]], 0.75, 0.25, 5, { capEnds: true }), ST.metal(seed + k * 0.1, 3, 2), NOZ, [0.62, 0.66, 0.74], meta);
    }
  }
  for (const y of [108, 158]) {
    const ax = bx + Math.cos(rot) * -6, az = bz + Math.sin(rot) * -6, px = bx + Math.cos(rot) * 6, pz = bz + Math.sin(rot) * 6;
    const pts = [[ax, y, az], [bx, y + 1.0, bz], [px, y, pz]];
    b.add(sweepPart(pts, rrectSection(5.2, 5.2, 1.1, 2), { caps: true }), ST.veil(seed + 0.25 + y * 0.003, 3, 3), zone(y - 5, y + 5, 2, 1.3), [0.95, 1.0, 1.1], meta);
  }
  return { cx: bx, cz: bz, radius: 42, height: 224 };
}

// Round drum tower with stacked halos
export function buildDrum(b, bx, bz, meta, seed = 0.62) {
  const H = 236;
  const specs = [];
  for (let i = 0; i <= 10; i++) {
    const t = i / 10, y = H * t;
    const R = 24 * (1 - 0.10 * t + 0.05 * Math.sin(t * PI));
    specs.push({ y, rx: R, rz: R, cx: bx, cz: bz, rot: 0, kind: 'lobe', exp: 2, lobes: 10, amp: 0.045 });
  }
  loftStack(b, specs, 48, [
    { y0: 0, y1: 26, style: ST.ribbon(seed + 0.05, 4.4, 4.2), light: zone(16, 26, 1, 1.15) },
    { y0: 26, y1: 196, style: ST.tita(seed, 2.8, 4.4), light: zone(160, 196, 2, 0.9) },
    { y0: 196, y1: H - 10, style: ST.ribbon(seed + 0.15, 3.0, 4.6), light: zone(196, H, 2, 1.05), tint: [1.02, 1.04, 1.12] },
    { y0: H - 10, y1: H, style: ST.veil(seed + 0.25, 3, 4), light: zone(H - 10, H, 2, 1.3) },
  ], meta, { capTop: true });
  haloRing(b, bx, H + 6, bz, 15, 1.5, { rotX: 0.10, rotZ: 0.06, colorId: 2, intensity: 2.0, seed: seed + 0.5, segMajor: 44, segMinor: 10 }, meta);
  haloRing(b, bx, H + 20, bz, 8, 0.8, { rotX: -0.12, rotZ: 0.14, colorId: 0, intensity: 1.7, seed: seed + 0.6, segMajor: 30, segMinor: 6 }, meta);
  spire(b, bx, bz, H, H + 30, 1.0, seed + 0.7, meta, { colorId: 4, tipGlow: 2.6 });
  for (const a of [0.3, 2.4, 4.5]) b.add(specStrip(specs, a, 28, H - 12, 0.5, 0.9, 0.7, 16), ST.glow(seed + a), zone(0, 0, 2, 1.6), W, meta);
  return { cx: bx, cz: bz, radius: 28, height: H + 30 };
}

// Y-shaped tripod tower
export function buildTripod(b, bx, bz, meta, seed = 0.71) {
  const H = 168;
  const cols = [2, 0, 3];
  for (let k = 0; k < 3; k++) {
    const a = 0.35 + k * TAU / 3;
    const d = 17;
    const cx = bx + Math.cos(a) * d, cz = bz + Math.sin(a) * d;
    const Hk = H * (1 - 0.08 * (k % 2));
    const specs = [];
    for (let i = 0; i <= 7; i++) {
      const t = i / 7, y = Hk * t;
      specs.push({ y, rx: 13 * (1 - 0.30 * t), rz: 12 * (1 - 0.25 * t), cx: cx + Math.cos(a) * 6 * t, cz: cz + Math.sin(a) * 6 * t, rot: a, kind: 'super', exp: 2.6 });
    }
    loftStack(b, specs, 24, [
      { y0: 0, y1: 18, style: ST.glass(seed + 0.04 + k * 0.03, 3.8, 4.0), light: zone(10, 18, 1, 1.1) },
      { y0: 18, y1: Hk - 12, style: ST.glass(seed + k * 0.07, 3.4, 4.2), light: zone(Hk - 42, Hk - 18, cols[k], 0.9) },
      { y0: Hk - 12, y1: Hk, style: ST.veil(seed + 0.3 + k * 0.05, 3.2, 4.0), light: zone(Hk - 12, Hk, cols[k], 1.3) },
    ], meta, { capTop: true });
    spire(b, cx + Math.cos(a) * 6, cz + Math.sin(a) * 6, Hk, Hk + 11, 0.8, seed + 0.5 + k * 0.07, meta, { colorId: 4, tipGlow: 2.4 });
    b.add(specStrip(specs, a, 6, Hk - 14, 0.5, 0.8, 0.6, 12), ST.glow(seed + 0.6 + k * 0.05), zone(0, 0, cols[k], 1.6), W, meta);
  }
  const core = [];
  for (let i = 0; i <= 6; i++) { const t = i / 6; core.push({ y: H * 1.08 * t, rx: 8.5 * (1 - 0.2 * t), rz: 8.5 * (1 - 0.2 * t), cx: bx, cz: bz, rot: 0, kind: 'super', exp: 3 }); }
  loftStack(b, core, 20, [
    { y0: 0, y1: H * 1.04, style: ST.tita(seed + 0.15, 3.2, 4.2), light: zone(H * 0.92, H * 1.04, 2, 0.95) },
    { y0: H * 1.04, y1: H * 1.08, style: ST.veil(seed + 0.2, 3, 3.6), light: zone(H, H * 1.08, 2, 1.3) },
  ], meta, { capTop: true });
  spire(b, bx, bz, H * 1.08, H * 1.2, 0.9, seed + 0.8, meta, { colorId: 4, tipGlow: 2.4 });
  return { cx: bx, cz: bz, radius: 36, height: H * 1.2 };
}
