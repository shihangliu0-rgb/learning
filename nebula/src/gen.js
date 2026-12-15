// ---------------------------------------------------------------------------
// NEBULA — generic parametric towers (ring B/C) + instanced geometries
// ---------------------------------------------------------------------------
import {
  loftPart, loftRingsFromSpec, capPart, torusPart, strutPart, sweepPart, ribbonPart, rrectSection,
  gridPatch, ellipse, superellipse, roundedRect, xformPts, signedArea, newPart, transformPart, sampleLoftSpec,
} from './geo.js';
import * as THREE from 'three';
import {
  PI, TAU, ST, NOZ, zone, W, interpSpec, sliceSpecs, loftBand, loftStack, ringPath, glowRing,
  haloPoint, haloRing, specStrip, specStrut, spire,
} from './kit.js';

// deterministic RNG
export function rng(seed) {
  let a = (seed * 1831565813 + 0x6d2b79f5) >>> 0;
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const LIGHT_COLS = [0, 1, 2, 3];

// ---------------------------------------------------------------------------
// genericTower: builds one parametric tower into facade builder `b`.
// opts: { x, z, h, rx, rz, n, kind, exp, lobes, amp, twist, leanX, leanZ,
//         seed, styleShaft, shaftTint, crownType, crownColor, zoneColor, zoneY,
//         strips, stripColor, bulge, flare, crownStyle, fins, waist }
// ---------------------------------------------------------------------------
export function genericTower(b, o, meta) {
  const { x, z, h } = o;
  const seed = o.seed ?? 0.5;
  const N = o.n ?? 28;
  const kind = o.kind ?? 'super';
  const exp = o.exp ?? 3.0;
  const lobes = o.lobes ?? 0, amp = o.amp ?? 0;
  const baseR = (o.rx + o.rz) / 2;
  const K = 10;
  const specs = [];
  for (let i = 0; i <= K; i++) {
    const t = i / K, y = h * t;
    let R = 1 - 0.28 * Math.pow(t, 1.35);
    if (o.bulge) R += o.bulge * Math.sin(t * PI);
    if (o.waist) R -= o.waist * Math.sin(t * PI);
    if (o.flare && t < 0.14) R += o.flare * (1 - t / 0.14) * 0.5;
    specs.push({
      y, rx: o.rx * R, rz: o.rz * R, cx: x + (o.leanX || 0) * t * t, cz: z + (o.leanZ || 0) * t * t,
      rot: (o.twist || 0) * t + (o.rot0 || 0), kind, exp, lobes, amp,
    });
  }
  const topY = h * 0.985;
  const zc = o.zoneColor ?? 2;
  const zy = o.zoneY ?? 0.80;
  const cc = o.crownColor ?? zc;
  const bands = [];
  if (o.zoneColor !== null && o.zoneColor !== undefined) {
    bands.push({ y0: h * (zy - 0.04), y1: h * (zy - 0.005), style: ST.glass(seed + 0.11, o.cw ?? undefined), light: zone(h * (zy - 0.04), h * (zy - 0.005), zc, o.zoneI ?? 0.95), tint: o.shaftTint ?? W });
  }
  bands.push({ y0: 0, y1: topY, style: o.styleShaft, light: o.light ?? NOZ, tint: o.shaftTint ?? W });
  // crown band
  bands.push({ y0: topY, y1: h - 0.5, style: o.crownStyle || ST.veil(seed + 0.37, 3.6, 4.4), light: zone(topY, h, cc, 1.05), tint: o.crownTint ?? [0.99, 1.0, 1.08] });
  // Avoid overlap between zone band & shaft: sort & clip
  bands.sort((a, d) => a.y0 - d.y0);
  for (let i = 0; i < bands.length - 1; i++) {
    if (bands[i].y1 > bands[i + 1].y0) bands[i].y1 = bands[i + 1].y0;
  }
  loftStack(b, specs, N, bands, meta, { capTop: true, capBottom: false });

  const topSpec = interpSpec(specs, topY);
  const ct = o.crownType ?? 'ring';
  const cs = seed + 0.53;
  if (ct === 'ring') {
    haloRing(b, topSpec.cx, h + 3.0, topSpec.cz, baseR * 0.42, Math.max(0.7, baseR * 0.032), { rotX: 0.12, rotY: 0.3, rotZ: 0.07, colorId: cc, intensity: 1.75, seed: cs, segMajor: 40, segMinor: 8 }, meta);
    spire(b, topSpec.cx, topSpec.cz, h - 1, h + Math.max(9, h * 0.045), Math.max(0.8, baseR * 0.04), seed + 0.7, meta, { colorId: 4, tipGlow: 2.6 });
  } else if (ct === 'spire') {
    spire(b, topSpec.cx, topSpec.cz, h - 1, h + Math.max(14, h * 0.11), Math.max(1.0, baseR * 0.05), seed + 0.7, meta, { colorId: 4, tipGlow: 2.8 });
    glowRing(b, topSpec.cx, topSpec.cz, topSpec.rx * 0.98, topSpec.rz * 0.98, h + 0.2, 0, 0.32, cc, 1.8, seed + 0.2, meta, { n: 36 });
  } else if (ct === 'fins') {
    const nf = o.fins ?? 8;
    for (let i = 0; i < nf; i++) {
      const a = (i / nf) * TAU;
      const p0 = [topSpec.cx + Math.cos(a) * topSpec.rx * 0.78, h - 2, topSpec.cz + Math.sin(a) * topSpec.rz * 0.78];
      const p1 = [topSpec.cx + Math.cos(a) * topSpec.rx * 1.24, h + h * 0.045, topSpec.cz + Math.sin(a) * topSpec.rz * 1.24];
      b.add(strutPart(p0, p1, Math.max(0.5, baseR * 0.032), 0.22, 5, { capEnds: true }), ST.metal(seed + i * 0.06, 3, 2), NOZ, [0.56, 0.6, 0.68], meta);
    }
    spire(b, topSpec.cx, topSpec.cz, h - 1, h + Math.max(10, h * 0.07), Math.max(0.8, baseR * 0.035), seed + 0.7, meta, { colorId: 4, tipGlow: 2.5 });
  } else if (ct === 'crown') {
    // stepped lantern crown
    const tiers = 3;
    for (let tier = 0; tier < tiers; tier++) {
      const y0 = h - 1 + tier * h * 0.028;
      const sc = 0.88 - 0.25 * tier;
      const yy1 = y0 + h * 0.03;
      const cs2 = [
        { y: y0, rx: topSpec.rx * sc, rz: topSpec.rz * sc, cx: topSpec.cx, cz: topSpec.cz, rot: topSpec.rot || 0, kind, exp, lobes, amp },
        { y: yy1, rx: topSpec.rx * sc * 0.90, rz: topSpec.rz * sc * 0.90, cx: topSpec.cx, cz: topSpec.cz, rot: topSpec.rot || 0, kind, exp, lobes, amp },
      ];
      b.add(loftPart(loftRingsFromSpec(cs2, N, 0), { capTop: true }), ST.veil(seed + 0.4 + tier * 0.07, 3.2, 3.4), zone(y0, yy1, cc, 1.25), [0.97, 1.0, 1.1], meta);
    }
    spire(b, topSpec.cx, topSpec.cz, h + h * 0.08, h + h * 0.08 + Math.max(10, h * 0.07), Math.max(0.9, baseR * 0.035), seed + 0.7, meta, { colorId: 4, tipGlow: 2.6 });
  } else if (ct === 'halo') {
    haloRing(b, topSpec.cx, h + 1.5, topSpec.cz, topSpec.rx * 1.05, Math.max(0.6, baseR * 0.03), { rotX: 0.30, rotY: 0.2, rotZ: -0.22, colorId: cc, intensity: 1.8, seed: cs + 0.11, segMajor: 40, segMinor: 7 }, meta);
    spire(b, topSpec.cx, topSpec.cz, h - 1, h + Math.max(10, h * 0.06), Math.max(0.8, baseR * 0.04), seed + 0.7, meta, { colorId: 4, tipGlow: 2.5 });
  } else if (ct === 'lantern') {
    // floating glowing cube/lantern above roof
    const R = Math.max(4, baseR * 0.34);
    const c = [topSpec.cx, h + R * 1.25, topSpec.cz];
    const lan = [];
    for (let i = 0; i <= 3; i++) { const t = i / 3; const rr = R * Math.sin(0.2 + t * PI * 0.80); lan.push({ y: c[1] - R * 0.8 + R * 1.6 * t, rx: rr, rz: rr, cx: c[0], cz: c[2], rot: 0.4 * t, kind: 'super', exp: 3.2 }); }
    b.add(loftPart(loftRingsFromSpec(lan, 20, 0), { capTop: true, smooth: false }), ST.energy(seed + 0.31), zone(0, 0, cc, 1.9), W, meta);
    for (let k = 0; k < 3; k++) {
      const a = k * TAU / 3 + 0.3;
      b.add(strutPart([topSpec.cx + Math.cos(a) * topSpec.rx * 0.7, h - 1, topSpec.cz + Math.sin(a) * topSpec.rz * 0.7], [c[0] + Math.cos(a) * R * 0.7, c[1] - R * 0.7, c[2] + Math.sin(a) * R * 0.7], 0.5, 0.3, 5), ST.metal(seed + 0.2 + k * 0.1, 3, 2), NOZ, [0.6, 0.64, 0.72], meta);
    }
    spire(b, topSpec.cx, topSpec.cz, h - 1, h + 3, Math.max(0.8, baseR * 0.05), seed + 0.7, meta, { colorId: 4, tipGlow: 2.2 });
  }
  // vertical accent strips at silhouette corners
  if (o.strips && o.strips.length) {
    const y0 = h * 0.06, y1 = h * 0.955;
    for (const a of o.strips) {
      b.add(specStrip(specs, a, y0, y1, 0.4, 0.85, 0.6, 14), ST.glow(seed + a * 0.37), zone(0, 0, o.stripColor ?? cc, 1.6), W, meta);
    }
  }
  // fin collar rings on the shaft (structural expression)
  if (o.collars) {
    for (const yy of o.collars) {
      const s = interpSpec(specs, h * yy);
      glowRing(b, s.cx, s.cz, s.rx * 1.015, s.rz * 1.015, h * yy, s.rot || 0, 0.3, cc, 1.9, seed + yy, meta, { n: 40 });
    }
  }
  return specs;
}

// ---------------------------------------------------------------------------
// Instanced facade geometry helpers (used by far skyline & ring D blocks)
// Geometry is unit-normalised: footprint spans [-0.5,0.5] in XZ, height 0..1.
// ---------------------------------------------------------------------------
export function unitShapeGeo(shape = 'box', style = ST.glass(0.5), light = NOZ, n = 16) {
  let pts;
  if (shape === 'cyl') pts = ellipse(0.5, 0.5, n);
  else if (shape === 'diamond') { pts = []; for (let i = 0; i < 4; i++) { const a = PI / 4 + i * PI / 2; pts.push([Math.cos(a) * 0.62, Math.sin(a) * 0.62]); } }
  else if (shape === 'rr') pts = roundedRect(1, 0.78, 0.12, 2);
  else pts = [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]];
  // ensure CCW
  if (signedArea(pts) < 0) pts.reverse();
  const rings = [{ y: 0, pts }, { y: 1, pts }];
  const part = loftPart(rings, { capTop: true, smooth: shape === 'cyl', capBottom: false });
  const geo = partToGeo(part, style, light, [1, 1, 1], [0, 0]);
  return geo;
}

// Convert a single part into BufferGeometry with facade attributes
export function partToGeo(part, style, light = NOZ, tint = [1, 1, 1], meta = [0, 0]) {
  const pos = new Float32Array(part.pos), nor = new Float32Array(part.nor);
  const n = pos.length / 3;
  const T = THREE;
  const geo = new T.BufferGeometry();
  geo.setAttribute('position', new T.BufferAttribute(pos, 3));
  geo.setAttribute('normal', new T.BufferAttribute(nor, 3));
  geo.setAttribute('aFacUv', new T.BufferAttribute(new Float32Array(part.uv), 2));
  const st = new Float32Array(n * 4), lt = new Float32Array(n * 4), tn = new Float32Array(n * 3), mt = new Float32Array(n * 2);
  let cw = style.cw ?? 4;
  if (style.fitCw && part.perimeter > 1) { const k = Math.max(1, Math.round(part.perimeter / cw)); cw = part.perimeter / k; }
  for (let i = 0; i < n; i++) {
    st[i * 4] = style.id; st[i * 4 + 1] = style.seed ?? 0.37; st[i * 4 + 2] = cw; st[i * 4 + 3] = style.fh ?? 4.2;
    lt[i * 4] = light[0]; lt[i * 4 + 1] = light[1]; lt[i * 4 + 2] = light[2]; lt[i * 4 + 3] = light[3];
    tn[i * 3] = tint[0]; tn[i * 3 + 1] = tint[1]; tn[i * 3 + 2] = tint[2];
    mt[i * 2] = meta[0]; mt[i * 2 + 1] = meta[1];
  }
  geo.setAttribute('aStyle', new T.BufferAttribute(st, 4));
  geo.setAttribute('aLight', new T.BufferAttribute(lt, 4));
  geo.setAttribute('aTint', new T.BufferAttribute(tn, 3));
  geo.setAttribute('aMeta', new T.BufferAttribute(mt, 2));
  geo.setIndex(new T.BufferAttribute(n > 65535 ? new Uint32Array(part.idx) : new Uint16Array(part.idx), 1));
  geo.computeBoundingSphere();
  return geo;
}


// Merge multiple facade-attribute BufferGeometries (from partToGeo) into one.
export function mergeFacadeGeos(geos) {
  const pos = [], nor = [], uv = [], st = [], lt = [], tn = [], mt = [], idx = [];
  let vc = 0;
  for (const g of geos) {
    const n = g.attributes.position.count;
    for (const k of ['position', 'normal', 'aFacUv', 'aStyle', 'aLight', 'aTint', 'aMeta']) {
      const a = g.attributes[k], itemSize = a.itemSize, dst = { position: pos, normal: nor, aFacUv: uv, aStyle: st, aLight: lt, aTint: tn, aMeta: mt }[k];
      for (let i = 0; i < n * itemSize; i++) dst.push(a.array[i]);
    }
    const gi = g.index.array;
    for (let i = 0; i < gi.length; i++) idx.push(gi[i] + vc);
    vc += n;
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  out.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  out.setAttribute('aFacUv', new THREE.Float32BufferAttribute(uv, 2));
  out.setAttribute('aStyle', new THREE.Float32BufferAttribute(st, 4));
  out.setAttribute('aLight', new THREE.Float32BufferAttribute(lt, 4));
  out.setAttribute('aTint', new THREE.Float32BufferAttribute(tn, 3));
  out.setAttribute('aMeta', new THREE.Float32BufferAttribute(mt, 2));
  out.setIndex(new THREE.BufferAttribute(vc > 65535 ? new Uint32Array(idx) : new Uint16Array(idx), 1));
  out.computeBoundingSphere();
  return out;
}
