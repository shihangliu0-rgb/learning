// ---------------------------------------------------------------------------
// NEBULA — facade helpers on top of geo.js for hero buildings.
// Provides spec-driven lofts, ribbons, rings, halos etc. with guaranteed
// vertex colours / winding (FrontSide materials everywhere).
// ---------------------------------------------------------------------------
import {
  loftPart, loftRingsFromSpec, capPart, torusPart, strutPart, sweepPart, ribbonPart, rrectSection,
  gridPatch, ellipse, superellipse, xformPts, signedArea, newPart, transformPart, sampleLoftSpec,
} from './geo.js';

export const PI = Math.PI;
export const TAU = Math.PI * 2;

export const ST = {
  glass: (seed, cw = 3.8, fh = 4.2) => ({ id: 0, seed, cw, fh, fitCw: true }),
  fins: (seed, cw = 5.0, fh = 4.4) => ({ id: 1, seed, cw, fh, fitCw: true }),
  tita: (seed, cw = 6.0, fh = 4.6) => ({ id: 2, seed, cw, fh, fitCw: true }),
  ribbon: (seed, cw = 4.0, fh = 5.0) => ({ id: 3, seed, cw, fh, fitCw: true }),
  veil: (seed, cw = 4.5, fh = 5.2) => ({ id: 4, seed, cw, fh, fitCw: true }),
  punched: (seed, cw = 4.2, fh = 3.8) => ({ id: 5, seed, cw, fh, fitCw: true }),
  metal: (seed, cw = 5.0, fh = 3.2) => ({ id: 6, seed, cw, fh, fitCw: true }),
  glow: (seed) => ({ id: 7, seed, cw: 2, fh: 2 }),
  energy: (seed) => ({ id: 9, seed, cw: 8, fh: 8 }),
};
export const NOZ = [0, 0, 0, 0];
export const zone = (y0, y1, color = 0, i = 1) => [y0, y1, color, i];
export const W = [1, 1, 1];

// ---- spec utilities --------------------------------------------------------
export function interpSpec(specs, y) {
  const n = specs.length;
  if (y <= specs[0].y) return { ...specs[0], y };
  if (y >= specs[n - 1].y) return { ...specs[n - 1], y };
  let i = 0;
  while (i < n - 2 && specs[i + 1].y < y) i++;
  const A = specs[i], B = specs[i + 1];
  const t = (y - A.y) / Math.max(1e-6, B.y - A.y);
  const o = { y, kind: t < 0.5 ? (A.kind || 'super') : (B.kind || 'super') };
  for (const k of Object.keys(A)) if (!(k in o)) o[k] = (A[k] ?? 0) + ((B[k] ?? A[k] ?? 0) - (A[k] ?? 0)) * t;
  for (const k of Object.keys(B)) if (!(k in o)) o[k] = (B[k] ?? 0) + ((A[k] ?? B[k] ?? 0) - (B[k] ?? 0)) * t;
  return o;
}
export function sliceSpecs(specs, y0, y1) {
  const ys = new Set([y0, y1]);
  for (const s of specs) if (s.y > y0 + 0.01 && s.y < y1 - 0.01) ys.add(s.y);
  return [...ys].sort((a, b) => a - b).map((y) => interpSpec(specs, y));
}
function specRings(specs, n, y0, y1) {
  return loftRingsFromSpec(sliceSpecs(specs, y0, y1), n, 0);
}

// Loft a vertical band of the spec stack.
export function loftBand(b, specs, n, y0, y1, style, light, tint, meta, opts = {}) {
  const rings = specRings(specs, n, y0, y1);
  const part = loftPart(rings, { capTop: !!opts.capTop, capBottom: !!opts.capBottom, smooth: opts.smooth ?? true });
  b.add(part, style, light, tint, meta);
  return part;
}

// Stack of bands covering [0..top]; adds roof cap with metal style.
export function loftStack(b, specs, n, bands, meta, opts = {}) {
  bands.sort((a, d) => a.y0 - d.y0);
  for (let i = 0; i < bands.length; i++) {
    const bd = bands[i];
    const isLast = i === bands.length - 1;
    loftBand(b, specs, n, bd.y0, bd.y1, bd.style, bd.light ?? NOZ, bd.tint ?? W, meta, { capTop: isLast && opts.capTop !== false });
  }
  if (opts.capBottom) {
    const first = interpSpec(specs, bands[0].y0);
    const part = capPart(ellipse(first.rx * 0.995, first.rz * 0.995, n), bands[0].y0, false);
    const c = Math.cos(first.rot || 0), s = Math.sin(first.rot || 0);
    for (let i = 0; i < part.pos.length; i += 3) {
      const x = part.pos[i], z = part.pos[i + 2];
      part.pos[i] = first.cx + x * c - z * s; part.pos[i + 2] = first.cz + x * s + z * c;
    }
    b.add(part, ST.metal(0.51, 6, 4), NOZ, W, meta);
  }
}

// ---- circular helpers -------------------------------------------------------
export function ringPath(cx, cz, rx, rz, y, n = 48, rot = 0, phase = 0) {
  const pts = [];
  const c = Math.cos(rot), s = Math.sin(rot);
  for (let i = 0; i < n; i++) {
    const a = phase + (i / n) * TAU;
    const x = Math.cos(a) * rx, z = Math.sin(a) * rz;
    pts.push([cx + x * c - z * s, y, cz + x * s + z * c]);
  }
  return pts;
}

// Emissive ring following an ellipse path (in XY plane at height y)
export function glowRing(b, cx, cz, rx, rz, y, rot, tubeR, colorId, intensity, seed, meta, opts = {}) {
  const path = ringPath(cx, cz, rx, rz, y, opts.n ?? 56, rot);
  const part = sweepPart(path, rrectSection(tubeR * 2, tubeR * 1.5, tubeR * 0.6, 2), { closed: true });
  b.add(part, ST.glow(seed), zone(0, 0, colorId, intensity), W, meta);
}

// Tilted halo helper: local point on a ring rotated by rotX(Z) → rotY → rotZ (applied Z, X, Y)
export function haloPoint(R, th, rotX = 0, rotY = 0, rotZ = 0) {
  const x = Math.cos(th) * R, z = Math.sin(th) * R;
  // rotZ (about Z)
  const x1 = x * Math.cos(rotZ) - 0 * Math.sin(rotZ), y1 = x * Math.sin(rotZ);
  // rotX (about X, using y', z)
  const y2 = y1 * Math.cos(rotX) - z * Math.sin(rotX), z2 = y1 * Math.sin(rotX) + z * Math.cos(rotX);
  // rotY
  return [x1 * Math.cos(rotY) + z2 * Math.sin(rotY), y2, -x1 * Math.sin(rotY) + z2 * Math.cos(rotY)];
}

// Halo = titanium band + emissive energy core + glowing outer filament + panel clamps
export function haloRing(b, cx, cy, cz, R, tubeR, opts, meta) {
  const { rotX = 0, rotY = 0, rotZ = 0, colorId = 2, intensity = 2.0, seed = 0.5, segMajor = 72, segMinor = 10, tint = [0.42, 0.46, 0.56] } = opts;
  b.add(torusPart(R, tubeR, { segMajor, segMinor, cx, cz, y: cy, rotX, rotY, rotZ }), ST.metal(seed, 3.0, 2.0), NOZ, tint, meta);
  b.add(torusPart(R, tubeR * 0.42, { segMajor, segMinor: 6, cx, cz, y: cy, rotX, rotY, rotZ }), ST.energy(seed + 0.2), zone(0, 0, colorId, intensity), W, meta);
  b.add(torusPart(R + tubeR * 0.62, tubeR * 0.2, { segMajor, segMinor: 5, cx, cz, y: cy, rotX, rotY, rotZ }), ST.glow(seed + 0.4), zone(0, 0, colorId, intensity * 1.5), W, meta);
  const nClamp = 10;
  for (let i = 0; i < nClamp; i++) {
    const th = (i / nClamp) * TAU + 0.27;
    const p = haloPoint(R, th, rotX, rotY, rotZ);
    b.add(torusPart(tubeR * 1.42, tubeR * 0.6, { segMajor: 8, segMinor: 6, cx: cx + p[0], cz: cz + p[2], y: cy + p[1], rotX, rotY, rotZ }), ST.metal(seed + i * 0.13, 2.0, 2.0), NOZ, [0.14, 0.15, 0.19], meta);
  }
}

// Strip of glow along a spec at fixed local angle (outward offset)
export function specStrip(specs, aLocal, y0, y1, off, w, th, steps = 20) {
  const pts = [], ups = [];
  for (let k = 0; k <= steps; k++) {
    const y = y0 + (y1 - y0) * (k / steps);
    const s = sampleLoftSpec(specs, y, aLocal, off);
    pts.push([s[0], s[1], s[2]]);
    ups.push([s[3], 0, s[4]]);
  }
  return ribbonPart(pts, w, th, { ups });
}

// Strut between two spec-surface points
export function specStrut(a, b, specs, oa, ob, r0, r1, seg = 6) {
  const p = sampleLoftSpec(specs, a[0], a[1], oa);
  const q = sampleLoftSpec(specs, b[0], b[1], ob);
  return strutPart([p[0], p[1], p[2]], [q[0], q[1], q[2]], r0, r1, seg, { capEnds: true });
}

// Antenna / spire with collar rings and beacon
export function spire(b, x, z, y0, y1, r0, seed, meta, opts = {}) {
  const { colorId = 4, tipGlow = 2.6, tint = [0.6, 0.63, 0.70] } = opts;
  b.add(strutPart([x, y0, z], [x, y1 - Math.min(2.0, (y1 - y0) * 0.15), z], r0, r0 * 0.3, 6), ST.metal(seed, 2, 2), NOZ, tint, meta);
  const h = y1 - y0;
  for (let k = 1; k <= 2; k++) {
    const yy = y0 + h * 0.34 * k;
    const rr = r0 * (1 - 0.7 * 0.34 * k) * 1.3;
    b.add(torusPart(rr, Math.max(0.18, r0 * 0.14), { segMajor: 12, segMinor: 5, cx: x, cz: z, y: yy }), ST.glow(seed + k), zone(0, 0, colorId, 1.7), W, meta);
  }
  const tip = strutPart([x, y1 - Math.min(2.0, (y1 - y0) * 0.15), z], [x, y1, z], r0 * 0.36, r0 * 0.42, 6, { capEnds: true });
  b.add(tip, ST.glow(seed + 3), zone(0, 0, 4, tipGlow), W, meta);
}

// Helper: rounded-rect prism footprint
export function rrPlan(w, d, r, cx, cz, rot = 0, seg = 3) {
  const pts = [];
  const hw = w / 2, hd = d / 2;
  r = Math.min(r, hw, hd);
  const corners = [[hw - r, hd - r, 0], [-hw + r, hd - r, PI / 2], [-hw + r, -hd + r, PI], [hw - r, -hd + r, PI * 1.5]];
  for (const [x, z, a0] of corners) for (let i = 0; i <= seg; i++) { const a = a0 + (i / seg) * (PI / 2); pts.push([x + Math.cos(a) * r, z + Math.sin(a) * r]); }
  if (signedArea(pts) < 0) pts.reverse();
  return xformPts(pts, { rot, tx: cx, tz: cz });
}

// Helper: prism band with vertical walls (fast for blocks / plinths)
export function prismBand(b, pts, y0, y1, style, light, tint, meta, opts = {}) {
  const part = loftPart([{ y: y0, pts }, { y: y1, pts }], { capTop: !!opts.capTop, capBottom: !!opts.capBottom, smooth: false });
  b.add(part, style, light, tint, meta);
  return part;
}
