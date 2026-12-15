// ---------------------------------------------------------------------------
// NEBULA — procedural architectural geometry kit.
// Parts carry arc-length facade UVs + per-part style/light/tint metadata so the
// single merged building shader can render rich facades for everything.
// ---------------------------------------------------------------------------
import * as THREE from 'three';

const TAU = Math.PI * 2;

export function newPart() {
  return { pos: [], nor: [], uv: [], idx: [], perimeter: 0 };
}

export function signedArea(pts) {
  let a = 0;
  for (let i = 0; i < pts.length; i++) {
    const p = pts[i], q = pts[(i + 1) % pts.length];
    a += p[0] * q[1] - q[0] * p[1];
  }
  return a * 0.5;
}

// ---- 2D footprint helpers (returned as [[x,z],...], CCW in (x,z)) ----------
export function ellipse(rx, rz = rx, n = 32, cx = 0, cz = 0, phase = 0) {
  const pts = [];
  for (let i = 0; i < n; i++) {
    const a = phase + (i / n) * TAU;
    pts.push([cx + Math.cos(a) * rx, cz + Math.sin(a) * rz]);
  }
  return pts;
}

export function superellipse(rx, rz, n = 40, exp = 3.2, cx = 0, cz = 0, phase = 0) {
  const pts = [];
  const e = 2 / exp;
  for (let i = 0; i < n; i++) {
    const a = phase + (i / n) * TAU;
    const c = Math.cos(a), s = Math.sin(a);
    pts.push([cx + Math.sign(c) * Math.pow(Math.abs(c), e) * rx, cz + Math.sign(s) * Math.pow(Math.abs(s), e) * rz]);
  }
  return pts;
}

export function roundedRect(w, d, r = 4, seg = 4, cx = 0, cz = 0) {
  const hw = w / 2, hd = d / 2;
  r = Math.min(r, hw, hd);
  const pts = [];
  const corners = [
    [hw - r, hd - r, 0],
    [-hw + r, hd - r, Math.PI / 2],
    [-hw + r, -hd + r, Math.PI],
    [hw - r, -hd + r, Math.PI * 1.5],
  ];
  for (const [x, z, a0] of corners) {
    for (let i = 0; i <= seg; i++) {
      const a = a0 + (i / seg) * (Math.PI / 2);
      pts.push([cx + x + Math.cos(a) * r, cz + z + Math.sin(a) * r]);
    }
  }
  // The above traverses corners in order (+x,+z) -> (-x,+z) -> (-x,-z) -> (+x,-z)
  // with angles increasing: yields CCW in (x,z)? signedArea check below fixes it.
  if (signedArea(pts) < 0) pts.reverse();
  return pts;
}

// scale/rotate a footprint about origin
export function xformPts(pts, { sx = 1, sz = 1, rot = 0, tx = 0, tz = 0 } = {}) {
  const c = Math.cos(rot), s = Math.sin(rot);
  return pts.map(([x, z]) => {
    const X = x * sx, Z = z * sz;
    return [X * c - Z * s + tx, X * s + Z * c + tz];
  });
}

// A "soft triangle / lens" asymmetric section used by the landmark
export function lobedRing(n, R, lobes = 3, lobeAmp = 0.08, lobePhase = 0, cx = 0, cz = 0, biasX = 0, biasZ = 0) {
  const pts = [];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * TAU;
    let r = R * (1 + lobeAmp * Math.cos(lobes * (a - lobePhase)));
    // asymmetric elongation along +X / -Z to break symmetry
    r *= 1 + biasX * Math.cos(a) + biasZ * Math.sin(a);
    pts.push([cx + Math.cos(a) * r, cz + Math.sin(a) * r]);
  }
  return pts;
}

// ---- low level ------------------------------------------------------------
function ringArc(pts) {
  const n = pts.length;
  const cum = new Array(n + 1).fill(0);
  for (let i = 0; i < n; i++) {
    const a = pts[i], b = pts[(i + 1) % n];
    cum[i + 1] = cum[i] + Math.hypot(b[0] - a[0], b[1] - a[1]);
  }
  return cum;
}

// Loft through rings: [{ y, pts }] with the same vertex count. Closed (ring) by default.
export function loftPart(rings, opts = {}) {
  const { capTop = false, capBottom = false, smooth = true, cw = 4 } = opts;
  const part = newPart();
  // ensure CCW in (x,z)
  if (signedArea(rings[0].pts) < 0) rings = rings.map((r) => ({ y: r.y, pts: [...r.pts].reverse() }));
  const m = rings[0].pts.length;
  const R = rings.length;
  const arcs = rings.map((r) => ringArc(r.pts));
  const mids = [];
  for (let j = 0; j < R; j++) mids.push(arcs[j][m]);

  const P = (j, i) => {
    const r = rings[j], p = r.pts[((i % m) + m) % m];
    return [p[0], r.y, p[1]];
  };
  // arc-length u for ring j, vertex i (i in 0..m, wraps to u = perimeter)
  const U = (j, i) => (i <= m ? arcs[j][i] : arcs[j][i % m]);

  for (let j = 0; j < R; j++) {
    const r = rings[j];
    for (let i = 0; i < m; i++) {
      const p = r.pts[i];
      let nx = 0, ny = 0, nz = 0;
      if (smooth) {
        const jp = Math.max(0, j - 1), jn = Math.min(R - 1, j + 1);
        const a = P(jp, i), b = P(jn, i);
        const upx = b[0] - a[0], upy = b[1] - a[1], upz = b[2] - a[2];
        // around tangent: use neighbouring points within ring; if ring is degenerate (pole) reuse up
        const pa = rings[j].pts[(i - 1 + m) % m], pb = rings[j].pts[(i + 1) % m];
        const dgx = pb[0] - pa[0], dgz = pb[1] - pa[1];
        // normal = cross(up, ring)
        nx = upy * dgz - upz * 0;
        ny = upz * dgx - upx * dgz;
        nz = upx * 0 - upy * dgx;
        let l = Math.hypot(nx, ny, nz);
        if (l < 1e-6) { nx = p[0]; nz = p[1]; ny = 0; l = Math.hypot(nx, ny, nz) || 1; }
        nx /= l; ny /= l; nz /= l;
      } else {
        const pa = r.pts[i], pb = r.pts[(i + 1) % m];
        const dx = pb[0] - pa[0], dz = pb[1] - pa[1];
        const l = Math.hypot(dx, dz) || 1;
        nx = dz / l; ny = 0; nz = -dx / l;
      }
      part.pos.push(p[0], r.y, p[1]);
      part.nor.push(nx, ny, nz);
      part.uv.push(U(j, i), r.y);
    }
  }
  for (let j = 0; j < R - 1; j++) {
    for (let i = 0; i < m; i++) {
      const i1 = (i + 1) % m;
      const a = j * m + i, b = j * m + i1, c = (j + 1) * m + i1, d = (j + 1) * m + i;
      part.idx.push(a, c, b, a, d, c);
    }
  }
  // caps
  if (capTop) {
    const j = R - 1, y = rings[j].y, base = part.pos.length / 3;
    for (let i = 0; i < m; i++) {
      const p = rings[j].pts[i];
      part.pos.push(p[0], y, p[1]); part.nor.push(0, 1, 0); part.uv.push(p[0], p[1]);
    }
    for (let i = 1; i < m - 1; i++) part.idx.push(base, base + i + 1, base + i);
  }
  if (capBottom) {
    const j = 0, y = rings[j].y, base = part.pos.length / 3;
    for (let i = 0; i < m; i++) {
      const p = rings[j].pts[i];
      part.pos.push(p[0], y, p[1]); part.nor.push(0, -1, 0); part.uv.push(p[0], p[1]);
    }
    for (let i = 1; i < m - 1; i++) part.idx.push(base, base + i, base + i + 1);
  }
  part.perimeter = mids[Math.floor(R / 2)];
  return part;
}

// Straight prism from a footprint polygon
export function prismPart(pts, y0, y1, opts = {}) {
  return loftPart([{ y: y0, pts }, { y: y1, pts }], { capTop: true, capBottom: true, smooth: false, ...opts });
}

// Tapered prism (two different footprints, same vertex count)
export function taperPart(pts0, y0, pts1, y1, opts = {}) {
  return loftPart([{ y: y0, pts: pts0 }, { y: y1, pts: pts1 }], { capTop: true, capBottom: true, ...opts });
}

// Horizontal polygon cap (fan) at height y
export function capPart(pts, y, up = true) {
  const part = newPart();
  if (signedArea(pts) < 0) pts = [...pts].reverse();
  for (const p of pts) { part.pos.push(p[0], y, p[1]); part.nor.push(0, up ? 1 : -1, 0); part.uv.push(p[0], p[1]); }
  for (let i = 1; i < pts.length - 1; i++) {
    if (up) part.idx.push(0, i + 1, i); else part.idx.push(0, i, i + 1);
  }
  return part;
}

// Ring / torus around Y axis (optionally tilted). Major radius R, tube radius r.
export function torusPart(R, r, opts = {}) {
  const { segMajor = 64, segMinor = 10, cx = 0, cz = 0, y = 0, rotX = 0, rotZ = 0, rotY = 0, arc = 1 } = opts;
  const part = newPart();
  const rm = buildRot(rotX, rotY, rotZ);
  const full = arc >= 0.999;
  const NM = full ? segMajor : segMajor;
  for (let j = 0; j < segMinor; j++) {
    const phi = (j / segMinor) * TAU;
    const cr = Math.cos(phi), sr = Math.sin(phi);
    for (let i = 0; i < NM; i++) {
      const th = (i / segMajor) * TAU * arc;
      const rad = [Math.cos(th), 0, Math.sin(th)];
      const px = rad[0] * (R + cr * r), py = sr * r, pz = rad[2] * (R + cr * r);
      const nx = rad[0] * cr, ny = sr, nz = rad[2] * cr;
      const [rx1, ry1, rz1] = applyRot(rm, px, py, pz);
      const [rx2, ry2, rz2] = applyRot(rm, nx, ny, nz);
      part.pos.push(cx + rx1, y + ry1, cz + rz1);
      part.nor.push(rx2, ry2, rz2);
      part.uv.push((i / segMajor) * TAU * R, (j / segMinor) * TAU * r);
    }
  }
  const rows = full ? segMinor : segMinor;
  for (let j = 0; j < rows; j++) {
    const j1 = (j + 1) % segMinor;
    for (let i = 0; i < NM - (full ? 0 : 1); i++) {
      const i1 = full ? (i + 1) % NM : i + 1;
      const a = j * NM + i, b = j * NM + i1, c = j1 * NM + i1, d = j1 * NM + i;
      part.idx.push(a, c, b, a, d, c);
    }
  }
  part.perimeter = TAU * R;
  return part;
}

// Cylinder / cone between two 3D points
export function strutPart(a, b, r0, r1 = r0, seg = 6, opts = {}) {
  const { capEnds = false } = opts;
  const part = newPart();
  const ax = b[0] - a[0], ay = b[1] - a[1], az = b[2] - a[2];
  const len = Math.hypot(ax, ay, az) || 1;
  const A = [ax / len, ay / len, az / len];
  // orthonormal basis (e1, e2, A) right-handed
  const ref = Math.abs(A[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0];
  let e1 = cross3(ref, A); e1 = norm3(e1);
  const e2 = norm3(cross3(A, e1));
  // Use clockwise parameterisation around A (see notes) so the loft winding is outward
  const ring = (c, r, yUp) => {
    for (let i = 0; i < seg; i++) {
      const t = (i / seg) * TAU;
      const c1 = Math.cos(t), s1 = -Math.sin(t);
      const nx = e1[0] * c1 + e2[0] * s1, ny = e1[1] * c1 + e2[1] * s1, nz = e1[2] * c1 + e2[2] * s1;
      part.pos.push(c[0] + nx * r, c[1] + ny * r, c[2] + nz * r);
      part.nor.push(nx, ny, nz);
      part.uv.push(t * r, yUp);
    }
  };
  ring(a, r0, 0);
  ring(b, r1, len);
  for (let i = 0; i < seg; i++) {
    const i1 = (i + 1) % seg;
    const A0 = i, B0 = i1, C0 = seg + i1, D0 = seg + i;
    // ring goes clockwise around axis → emit (a, c, b) style from loft? verify: loft with CCW ring in (x,z) & up=+Y.
    // Our basis: e1 = x', e2 = y' where x'×y' = A (up). Ring param (cos t, -sin t) is CW in (e1,e2). Matches (x, z) case where basis (x, z) has x×z = -Y. Good → same winding as loft.
    part.idx.push(A0, C0, B0, A0, D0, C0);
  }
  if (capEnds) {
    const pushCap = (c, r, dir) => {
      const base = part.pos.length / 3;
      for (let i = 0; i < seg; i++) {
        const t = (i / seg) * TAU;
        const c1 = Math.cos(t), s1 = -Math.sin(t);
        const nx = e1[0] * c1 + e2[0] * s1, ny = e1[1] * c1 + e2[1] * s1, nz = e1[2] * c1 + e2[2] * s1;
        part.pos.push(c[0] + nx * r, c[1] + ny * r, c[2] + nz * r);
        part.nor.push(A[0] * dir, A[1] * dir, A[2] * dir);
        part.uv.push(0, 0);
      }
      for (let i = 1; i < seg - 1; i++) {
        if (dir > 0) part.idx.push(base, base + i + 1, base + i);
        else part.idx.push(base, base + i, base + i + 1);
      }
    };
    pushCap(b, r1, 1); pushCap(a, r0, -1);
  }
  part.perimeter = TAU * Math.max(r0, r1);
  return part;
}

// Closed tube swept along a 3D polyline (for cables / rails). Points: [x,y,z]
export function tubePart(points, r, seg = 6, opts = {}) {
  const { closed = false } = opts;
  const part = newPart();
  const n = points.length;
  let prevE1 = null;
  let dist = 0;
  const rings = [];
  for (let k = 0; k < n; k++) {
    const p = points[k];
    const pPrev = points[closed ? (k - 1 + n) % n : Math.max(0, k - 1)];
    const pNext = points[closed ? (k + 1) % n : Math.min(n - 1, k + 1)];
    let T = norm3([pNext[0] - pPrev[0], pNext[1] - pPrev[1], pNext[2] - pPrev[2]]);
    let e1;
    if (closed) {
      // consistent frame for closed loops (no seam twist)
      const ref = Math.abs(T[1]) < 0.95 ? [0, 1, 0] : [1, 0, 0];
      e1 = norm3(cross3(ref, T));
    } else if (prevE1) {
      // parallel transport-ish: project prev e1 onto plane ⟂ T
      const d = prevE1[0] * T[0] + prevE1[1] * T[1] + prevE1[2] * T[2];
      e1 = norm3([prevE1[0] - T[0] * d, prevE1[1] - T[1] * d, prevE1[2] - T[2] * d]);
    } else {
      const ref = Math.abs(T[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0];
      e1 = norm3(cross3(ref, T));
    }
    prevE1 = e1;
    const e2 = norm3(cross3(T, e1));
    if (k > 0) dist += Math.hypot(p[0] - points[k - 1][0], p[1] - points[k - 1][1], p[2] - points[k - 1][2]);
    rings.push({ p, e1, e2, d: dist });
  }
  for (const rg of rings) {
    for (let i = 0; i < seg; i++) {
      const t = (i / seg) * TAU;
      const c1 = Math.cos(t), s1 = -Math.sin(t);
      const nx = rg.e1[0] * c1 + rg.e2[0] * s1, ny = rg.e1[1] * c1 + rg.e2[1] * s1, nz = rg.e1[2] * c1 + rg.e2[2] * s1;
      part.pos.push(rg.p[0] + nx * r, rg.p[1] + ny * r, rg.p[2] + nz * r);
      part.nor.push(nx, ny, nz);
      part.uv.push(t * r, rg.d);
    }
  }
  const R = n;
  for (let k = 0; k < (closed ? R : R - 1); k++) {
    const k1 = (k + 1) % R;
    for (let i = 0; i < seg; i++) {
      const i1 = (i + 1) % seg;
      const a = k * seg + i, b = k * seg + i1, c = k1 * seg + i1, d = k1 * seg + i;
      part.idx.push(a, c, b, a, d, c);
    }
  }
  part.perimeter = TAU * r;
  return part;
}

// Flat rectangular ribbon following a 3D polyline (for glowing bands / barriers / deck edges)
// cross-section: width w (horizontal, perpendicular to path), thickness th (vertical, or along up)
export function ribbonPart(points, w, th, opts = {}) {
  const { closed = false, up = [0, 1, 0], ups = null } = opts;
  const part = newPart();
  const n = points.length;
  const P = [];
  for (let k = 0; k < n; k++) {
    const p = points[k];
    const u0 = ups ? ups[k] : up;
    const pPrev = points[closed ? (k - 1 + n) % n : Math.max(0, k - 1)];
    const pNext = points[closed ? (k + 1) % n : Math.min(n - 1, k + 1)];
    const T = norm3([pNext[0] - pPrev[0], pNext[1] - pPrev[1], pNext[2] - pPrev[2]]);
    let side = cross3(T, u0);
    if (Math.hypot(side[0], side[1], side[2]) < 1e-4) side = cross3(T, [0, 0, 1]);
    side = norm3(side);
    let nrm = norm3(cross3(side, T));
    P.push({ p, side, nrm, T });
  }
  // 4 quads around: top, right, bottom, left. Build as loft-like rings of 4 points (CCW around T?)
  // ring points: top-left, top-right, bottom-right, bottom-left  (in side/nrm basis, CW around T gives outward normals with loft winding)
  const ringPts = [];
  for (const q of P) {
    const hw = w / 2, ht = th / 2;
    const corner = (ss, sn) => [
      q.p[0] + q.side[0] * ss * hw + q.nrm[0] * sn * ht,
      q.p[1] + q.side[1] * ss * hw + q.nrm[1] * sn * ht,
      q.p[2] + q.side[2] * ss * hw + q.nrm[2] * sn * ht,
    ];
    ringPts.push([corner(-1, 1), corner(1, 1), corner(1, -1), corner(-1, -1)]);
  }
  // emit 4 faces per segment with flat normals
  const face = (getA, getB, nrmFn) => {
    for (let k = 0; k < (closed ? n : n - 1); k++) {
      const k1 = (k + 1) % n;
      const a = ringPts[k][getA], b = ringPts[k][getB], c = ringPts[k1][getB], d = ringPts[k1][getA];
      const ux = b[0] - a[0], uy = b[1] - a[1], uz = b[2] - a[2];
      const vx = d[0] - a[0], vy = d[1] - a[1], vz = d[2] - a[2];
      let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
      const l = Math.hypot(nx, ny, nz) || 1; nx /= l; ny /= l; nz /= l;
      const base = part.pos.length / 3;
      part.pos.push(a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2], d[0], d[1], d[2]);
      for (let k2 = 0; k2 < 4; k2++) part.nor.push(nx, ny, nz);
      part.uv.push(k * 2, 0, k * 2 + 2, 0, k * 2 + 2, 1, k * 2, 1);
      part.idx.push(base, base + 1, base + 2, base, base + 2, base + 3);
    }
  };
  // corner order: 0=(-s,+n) 1=(+s,+n) 2=(+s,-n) 3=(-s,-n)
  face(0, 1, null); // top
  face(2, 3, null); // bottom
  face(1, 2, null); // right
  face(3, 0, null); // left
  // NOTE winding above: ring is ordered CW around T; test shows (a, c, b) maps to outward for CW-in-(x,z) rings.
  part.perimeter = 2 * (w + th);
  return part;
}

// ---- transforms -------------------------------------------------------------
function buildRot(rx = 0, ry = 0, rz = 0) {
  const cx = Math.cos(rx), sx = Math.sin(rx), cy = Math.cos(ry), sy = Math.sin(ry), cz = Math.cos(rz), sz = Math.sin(rz);
  // R = Ry * Rx * Rz  (apply Z, then X, then Y) — row-major 3x3
  const m = [
    cy * cz + sy * sx * sz, -cy * sz + sy * sx * cz, sy * cx,
    cx * sz, cx * cz, -sx,
    -sy * cz + cy * sx * sz, sy * sz + cy * sx * cz, cy * cx,
  ];
  return m;
}
function applyRot(m, x, y, z) {
  return [
    m[0] * x + m[1] * y + m[2] * z,
    m[3] * x + m[4] * y + m[5] * z,
    m[6] * x + m[7] * y + m[8] * z,
  ];
}
export function transformPart(part, { tx = 0, ty = 0, tz = 0, rx = 0, ry = 0, rz = 0, s = 1 } = {}) {
  const m = buildRot(rx, ry, rz);
  const { pos, nor } = part;
  for (let i = 0; i < pos.length; i += 3) {
    const [x, y, z] = applyRot(m, pos[i] * s, pos[i + 1] * s, pos[i + 2] * s);
    pos[i] = x + tx; pos[i + 1] = y + ty; pos[i + 2] = z + tz;
    const [a, b, c] = applyRot(m, nor[i], nor[i + 1], nor[i + 2]);
    nor[i] = a; nor[i + 1] = b; nor[i + 2] = c;
  }
  return part;
}

function cross3(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
function norm3(a) { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }

// ---------------------------------------------------------------------------
// FacadeBuilder — merges parts into one BufferGeometry with style attributes
// ---------------------------------------------------------------------------
export class FacadeBuilder {
  constructor() {
    this.pos = []; this.nor = []; this.uv = []; this.style = []; this.light = []; this.tint = []; this.meta = [];
    this.idx = []; this.vertCount = 0;
  }
  /**
   * @param part      part from loftPart/prismPart/...
   * @param style     { id, seed, cw, fh, fitCw }
   * @param light     [y0, y1, colorId, flags]
   * @param tint      [r,g,b]
   * @param meta      [bldgId, kind]
   */
  add(part, style, light = [0, 0, 0, 0], tint = [1, 1, 1], meta = [0, 0]) {
    let cw = style.cw ?? 4;
    if (style.fitCw && part.perimeter > 1) {
      const n = Math.max(1, Math.round(part.perimeter / cw));
      cw = part.perimeter / n;
    }
    const st = [style.id, style.seed ?? 0.37, cw, style.fh ?? 4.2];
    const vt = this.vertCount;
    const n = part.pos.length / 3;
    for (let i = 0; i < part.pos.length; i++) { this.pos.push(part.pos[i]); this.nor.push(part.nor[i]); }
    for (let i = 0; i < part.uv.length; i++) this.uv.push(part.uv[i]);
    for (let v = 0; v < n; v++) {
      this.style.push(st[0], st[1], st[2], st[3]);
      this.light.push(light[0], light[1], light[2], light[3]);
      this.tint.push(tint[0], tint[1], tint[2]);
      this.meta.push(meta[0], meta[1]);
    }
    for (let i = 0; i < part.idx.length; i++) this.idx.push(part.idx[i] + vt);
    this.vertCount += n;
    return this;
  }
  build() {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(this.pos, 3));
    geo.setAttribute('normal', new THREE.Float32BufferAttribute(this.nor, 3));
    geo.setAttribute('aFacUv', new THREE.Float32BufferAttribute(this.uv, 2));
    geo.setAttribute('aStyle', new THREE.Float32BufferAttribute(this.style, 4));
    geo.setAttribute('aLight', new THREE.Float32BufferAttribute(this.light, 4));
    geo.setAttribute('aTint', new THREE.Float32BufferAttribute(this.tint, 3));
    geo.setAttribute('aMeta', new THREE.Float32BufferAttribute(this.meta, 2));
    const big = this.vertCount > 65535;
    geo.setIndex(new THREE.BufferAttribute(big ? new Uint32Array(this.idx) : new Uint16Array(this.idx), 1));
    geo.computeBoundingSphere();
    geo.computeBoundingBox();
    return geo;
  }
}

// Shared low-poly prop geometry helpers (used with InstancedMesh)
export function mergeSimple(parts) {
  // parts: [{ geo: BufferGeometry, matrix?: Matrix4, color?: [r,g,b] }] → merged non-indexed geometry w/ color attribute
  const pos = [], nor = [], col = [];
  const v = new THREE.Vector3(), n = new THREE.Vector3(), nm = new THREE.Matrix3();
  for (const p of parts) {
    const g = p.geo.index ? p.geo.toNonIndexed() : p.geo;
    const gp = g.attributes.position, gn = g.attributes.normal;
    const mtx = p.matrix || new THREE.Matrix4();
    nm.getNormalMatrix(mtx);
    const c = p.color || [1, 1, 1];
    for (let i = 0; i < gp.count; i++) {
      v.fromBufferAttribute(gp, i).applyMatrix4(mtx); pos.push(v.x, v.y, v.z);
      n.fromBufferAttribute(gn, i).applyMatrix3(nm).normalize(); nor.push(n.x, n.y, n.z);
      col.push(c[0], c[1], c[2]);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  return geo;
}

// ---------------------------------------------------------------------------
// Extra helpers: walls, bands, paths, loft specs
// ---------------------------------------------------------------------------
const TAU2 = Math.PI * 2;

// Vertical curtain-wall strip following a 2D polyline. Normal points to the
// LEFT of travel when flip=false (travel along +pts), or right when flip=true.
export function wallStrip(pts2d, y0, y1, flip = false) {
  const part = newPart();
  const n = pts2d.length;
  if (signedArea(pts2d) < 0) { pts2d = [...pts2d].reverse(); flip = !flip; }
  const cum = [0];
  for (let i = 0; i < n; i++) {
    const a = pts2d[i], b = pts2d[(i + 1) % n];
    cum.push(cum[i] + Math.hypot(b[0] - a[0], b[1] - a[1]));
  }
  // emit as strip of quads along the (closed) polyline
  for (let i = 0; i < n; i++) {
    const a = pts2d[i], b = pts2d[(i + 1) % n];
    const pa = pts2d[(i - 1 + n) % n], pb = pts2d[(i + 2) % n];
    // smooth-ish normals from adjacent segments
    const segN = (p, q) => { const dx = q[0] - p[0], dz = q[1] - p[1]; const l = Math.hypot(dx, dz) || 1; return [dz / l, -dx / l]; };
    let na = segN(pa, a), nb = segN(a, b), nc = segN(b, pb);
    if (flip) { na = [-na[0], -na[1]]; nb = [-nb[0], -nb[1]]; nc = [-nc[0], -nc[1]]; }
    let n1 = [na[0] + nb[0], na[1] + nb[1]], n2 = [nb[0] + nc[0], nb[1] + nc[1]];
    const l1 = Math.hypot(n1[0], n1[1]) || 1, l2 = Math.hypot(n2[0], n2[1]) || 1;
    n1 = [n1[0] / l1, n1[1] / l1]; n2 = [n2[0] / l2, n2[1] / l2];
    const base = part.pos.length / 3;
    const ys = [y0, y1];
    const vs = [a, b];
    const ns = [n1, n2];
    for (let k = 0; k < 2; k++) {
      for (let j = 0; j < 2; j++) {
        part.pos.push(vs[k][0], ys[j], vs[k][1]);
        part.nor.push(ns[k][0], 0, ns[k][1]);
        part.uv.push(k === 0 ? cum[i] : cum[i + 1], ys[j]);
      }
    }
    // indices: (a0,b0,a1),(a1,b0,b1) with outward normal = n
    if (!flip) part.idx.push(base, base + 1, base + 2, base + 1, base + 3, base + 2);
    else part.idx.push(base, base + 2, base + 1, base + 1, base + 2, base + 3);
  }
  part.perimeter = cum[n];
  return part;
}

// Flat horizontal band between two matched polylines (e.g. roof ring of an arc)
export function bandTop(outer, inner, y, up = true) {
  const part = newPart();
  const n = outer.length;
  if (signedArea(outer) < 0) { outer = [...outer].reverse(); inner = [...inner].reverse(); }
  const cum = [0];
  for (let i = 0; i < n; i++) {
    const a = outer[i], b = outer[(i + 1) % n];
    cum.push(cum[i] + Math.hypot(b[0] - a[0], b[1] - a[1]));
  }
  for (let i = 0; i < n; i++) {
    const i1 = (i + 1) % n;
    const q = [outer[i], outer[i1], inner[i1], inner[i]];
    const uu = [cum[i], cum[i + 1], cum[i + 1], cum[i]];
    const base = part.pos.length / 3;
    for (let k = 0; k < 4; k++) {
      part.pos.push(q[k][0], y, q[k][1]);
      part.nor.push(0, up ? 1 : -1, 0);
      part.uv.push(uu[k], q[k][0] * 0.0);
    }
    if (up) part.idx.push(base, base + 2, base + 1, base, base + 3, base + 2);
    else part.idx.push(base, base + 1, base + 2, base, base + 2, base + 3);
  }
  part.perimeter = cum[n];
  return part;
}

// Flat horizontal strip for arbitrary open polyline (roads / river / paths)
// pts: [[x,z],...]; halfW may be number or function(t 0..1) → width; y height
export function pathStrip(pts, halfW, y = 0, opts = {}) {
  const { uvX = 'lateral', vScale = 1 } = opts;
  const part = newPart();
  const n = pts.length;
  const cum = [0];
  for (let i = 1; i < n; i++) cum[i] = cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  const total = cum[n - 1] || 1;
  const left = [], right = [];
  for (let i = 0; i < n; i++) {
    const p = pts[i];
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)];
    let dx = b[0] - a[0], dz = b[1] - a[1];
    const l = Math.hypot(dx, dz) || 1; dx /= l; dz /= l;
    const nx = dz, nz = -dx; // left normal
    const hw = typeof halfW === 'function' ? halfW(cum[i] / total, i) : halfW;
    left.push([p[0] + nx * hw, p[1] + nz * hw]);
    right.push([p[0] - nx * hw, p[1] - nz * hw]);
  }
  for (let i = 0; i < n; i++) {
    // two verts per point: left, right  (CCW when viewed from +Y with travel along path: left is on +side)
    part.pos.push(left[i][0], y, left[i][1], right[i][0], y, right[i][1]);
    part.nor.push(0, 1, 0, 0, 1, 0);
    const hw = typeof halfW === 'function' ? halfW(cum[i] / total, i) : halfW;
    part.uv.push(hw, cum[i] * vScale, -hw, cum[i] * vScale);
  }
  for (let i = 0; i < n - 1; i++) {
    const a = i * 2, b = i * 2 + 1, c = (i + 1) * 2, d = (i + 1) * 2 + 1;
    // check winding: a=left_i, b=right_i, c=left_{i+1}, d=right_{i+1}
    part.idx.push(a, b, c, b, d, c);
  }
  part.perimeter = total;
  return part;
}

// 2D polygon fan (flat) at height y. pts CCW in (x,z)
export function polyFlat(pts, y = 0) {
  const part = newPart();
  if (signedArea(pts) < 0) pts = [...pts].reverse();
  // centroid fan (handles star-shaped) — add centre vertex
  let cx = 0, cz = 0;
  for (const p of pts) { cx += p[0]; cz += p[1]; }
  cx /= pts.length; cz /= pts.length;
  part.pos.push(cx, y, cz); part.nor.push(0, 1, 0); part.uv.push(0, 0);
  for (const p of pts) { part.pos.push(p[0], y, p[1]); part.nor.push(0, 1, 0); part.uv.push(p[0] - cx, p[1] - cz); }
  for (let i = 0; i < pts.length; i++) {
    const a = 1 + i, b = 1 + ((i + 1) % pts.length);
    part.idx.push(0, b, a);
  }
  return part;
}

// Flat ring/band between two different CCW polygons (not used for complex shapes)
export function catmull2D(points, samplesPerSeg = 8, closed = false) {
  const out = [];
  const n = points.length;
  const get = (i) => closed ? points[(i + n) % n] : points[Math.max(0, Math.min(n - 1, i))];
  const segs = closed ? n : n - 1;
  for (let i = 0; i < segs; i++) {
    const p0 = get(i - 1), p1 = get(i), p2 = get(i + 1), p3 = get(i + 2);
    const k = closed || i < segs - 1 ? samplesPerSeg : samplesPerSeg + 1;
    for (let j = 0; j < k; j++) {
      const t = j / samplesPerSeg, t2 = t * t, t3 = t2 * t;
      out.push([
        0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3),
        0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3),
      ]);
    }
  }
  if (!closed) out.push(points[n - 1].slice());
  return out;
}

// Offset a closed/open polyline by d (positive = left)
export function offsetLine(pts, d, closed = false) {
  const n = pts.length;
  return pts.map((p, i) => {
    const a = closed ? pts[(i - 1 + n) % n] : pts[Math.max(0, i - 1)];
    const b = closed ? pts[(i + 1) % n] : pts[Math.min(n - 1, i + 1)];
    let dx = b[0] - a[0], dz = b[1] - a[1];
    const l = Math.hypot(dx, dz) || 1; dx /= l; dz /= l;
    return [p[0] + dz * d, p[1] - dx * d];
  });
}

// ---- parametric loft spec ------------------------------------------------
// section kinds: 'ellipse' | 'super' | 'lobe'
export function sectionPoint(kind, a, exp = 2.6, lobes = 0, lobeAmp = 0, lobePhase = 0) {
  const c = Math.cos(a), s = Math.sin(a);
  if (kind === 'super') {
    const e = 2 / exp;
    return [Math.sign(c) * Math.pow(Math.abs(c), e), Math.sign(s) * Math.pow(Math.abs(s), e)];
  }
  if (kind === 'lobe') {
    const r = 1 + lobeAmp * Math.cos(lobes * (a - lobePhase));
    return [c * r, s * r];
  }
  return [c, s];
}

// specs: [{ y, cx, cz, rx, rz, rot, kind, exp, lobes, amp }]
export function loftRingsFromSpec(specs, n, phase = 0) {
  const rings = [];
  for (const sp of specs) {
    const pts = [];
    const c = Math.cos(sp.rot || 0), s = Math.sin(sp.rot || 0);
    for (let i = 0; i < n; i++) {
      const a = phase + (i / n) * TAU2;
      const [lx, lz] = sectionPoint(sp.kind || 'super', a, sp.exp ?? 2.6, sp.lobes ?? 0, sp.amp ?? 0, sp.lobePhase ?? 0);
      const x = lx * sp.rx, z = lz * sp.rz;
      pts.push([sp.cx + x * c - z * s, sp.cz + x * s + z * c]);
    }
    rings.push({ y: sp.y, pts });
  }
  return rings;
}

// Sample a point on the loft spec surface at height y and angle a, offset outward by `off`
export function sampleLoftSpec(specs, y, a, off = 0) {
  let i = 0;
  while (i < specs.length - 2 && specs[i + 1].y < y) i++;
  const A = specs[i], B = specs[i + 1];
  const t = Math.max(0, Math.min(1, (y - A.y) / Math.max(1e-6, B.y - A.y)));
  const L = (k, d = 0) => (A[k] ?? d) + ((B[k] ?? d) - (A[k] ?? d)) * t;
  const rx = L('rx'), rz = L('rz'), cx = L('cx'), cz = L('cz'), rot = L('rot', 0);
  const kind = t < 0.5 ? (A.kind || 'super') : (B.kind || 'super');
  const exp = L('exp', 2.6), lobes = L('lobes', 0), amp = L('amp', 0);
  const [lx, lz] = sectionPoint(kind, a, exp, lobes, amp, 0);
  const c = Math.cos(rot), s = Math.sin(rot);
  let x = lx * rx, z = lz * rz;
  const wx = cx + x * c - z * s, wz = cz + x * s + z * c;
  // outward normal approx (radial in local space, ignoring rotation derivative)
  const c2 = Math.cos(rot), s2 = Math.sin(rot);
  let nx = lx / Math.max(rx, 0.01), nz = lz / Math.max(rz, 0.01);
  const nl = Math.hypot(nx, nz) || 1; nx /= nl; nz /= nl;
  const wnx = nx * c2 - nz * s2, wnz = nx * s2 + nz * c2;
  return [wx + wnx * off, y, wz + wnz * off, wnx, wnz];
}

// Ring point helper for tilted halos
export function ringPoint(cx, cy, cz, R, theta, rotX = 0, rotZ = 0, rotY = 0) {
  let x = Math.cos(theta) * R, y = 0, z = Math.sin(theta) * R;
  // rotZ
  let x1 = x * Math.cos(rotZ) - y * Math.sin(rotZ), y1 = x * Math.sin(rotZ) + y * Math.cos(rotZ);
  // rotX
  let y2 = y1 * Math.cos(rotX) - z * Math.sin(rotX), z2 = y1 * Math.sin(rotX) + z * Math.cos(rotX);
  // rotY
  let x3 = x1 * Math.cos(rotY) + z2 * Math.sin(rotY), z3 = -x1 * Math.sin(rotY) + z2 * Math.cos(rotY);
  return [cx + x3, cy + y2, cz + z3];
}

// ---------------------------------------------------------------------------
// Sweep a 2D cross-section along a 3D polyline.
//   section: [[sx, sy], ...] CCW in (side, up) plane; side = T × up
//   opts: { closed, caps, up: [x,y,z], scales: [s0..sn] optional per-point scale }
// ---------------------------------------------------------------------------
export function sweepPart(points, section, opts = {}) {
  const { closed = false, caps = false, up = [0, 1, 0], scales = null } = opts;
  const part = newPart();
  const n = points.length;
  const m = section.length;
  // centroid of section for pseudo normals
  let sx0 = 0, sy0 = 0;
  for (const s of section) { sx0 += s[0]; sy0 += s[1]; }
  sx0 /= m; sy0 /= m;
  const arc = [0];
  const frames = [];
  for (let k = 0; k < n; k++) {
    const p = points[k];
    const pPrev = points[closed ? (k - 1 + n) % n : Math.max(0, k - 1)];
    const pNext = points[closed ? (k + 1) % n : Math.min(n - 1, k + 1)];
    const T = norm3([pNext[0] - pPrev[0], pNext[1] - pPrev[1], pNext[2] - pPrev[2]]);
    let side = cross3(T, up);
    if (Math.hypot(side[0], side[1], side[2]) < 1e-4) side = cross3(T, [0, 0, 1]);
    side = norm3(side);
    const nrm = norm3(cross3(side, T)); // points "up"-ish
    if (k > 0) arc[k] = arc[k - 1] + Math.hypot(p[0] - points[k - 1][0], p[1] - points[k - 1][1], p[2] - points[k - 1][2]);
    const sc = scales ? scales[Math.min(k, scales.length - 1)] : 1;
    frames.push({ p, side, nrm, sc, d: arc[k] });
  }
  for (const fr of frames) {
    for (let i = 0; i < m; i++) {
      const s = section[i];
      const a = s[0] * fr.sc, b = s[1] * fr.sc;
      const px = fr.p[0] + fr.side[0] * a + fr.nrm[0] * b;
      const py = fr.p[1] + fr.side[1] * a + fr.nrm[1] * b;
      const pz = fr.p[2] + fr.side[2] * a + fr.nrm[2] * b;
      let nx = fr.side[0] * (s[0] - sx0) + fr.nrm[0] * (s[1] - sy0);
      let ny = fr.side[1] * (s[0] - sx0) + fr.nrm[1] * (s[1] - sy0);
      let nz = fr.side[2] * (s[0] - sx0) + fr.nrm[2] * (s[1] - sy0);
      const l = Math.hypot(nx, ny, nz) || 1;
      part.pos.push(px, py, pz);
      part.nor.push(nx / l, ny / l, nz / l);
      part.uv.push(i === 0 ? 0 : arcSection(section, i), fr.d);
    }
  }
  const segs = closed ? n : n - 1;
  for (let k = 0; k < segs; k++) {
    const k1 = (k + 1) % n;
    for (let i = 0; i < m; i++) {
      const i1 = (i + 1) % m;
      const a = k * m + i, b = k * m + i1, c = k1 * m + i1, d = k1 * m + i;
      part.idx.push(a, c, b, a, d, c);
    }
  }
  if (caps && !closed) {
    const cap = (k, front) => {
      const fr = frames[k];
      const base = part.pos.length / 3;
      for (const s of section) {
        const a = s[0] * fr.sc, b = s[1] * fr.sc;
        part.pos.push(fr.p[0] + fr.side[0] * a + fr.nrm[0] * b, fr.p[1] + fr.side[1] * a + fr.nrm[1] * b, fr.p[2] + fr.side[2] * a + fr.nrm[2] * b);
        const pPrev = points[closed ? (k - 1 + n) % n : Math.max(0, k - 1)];
        const pNext = points[closed ? (k + 1) % n : Math.min(n - 1, k + 1)];
        const T = norm3([pNext[0] - pPrev[0], pNext[1] - pPrev[1], pNext[2] - pPrev[2]]);
        part.nor.push(T[0] * (front ? 1 : -1), T[1] * (front ? 1 : -1), T[2] * (front ? 1 : -1));
        part.uv.push(0, 0);
      }
      for (let i = 1; i < m - 1; i++) {
        if (front) part.idx.push(base, base + i + 1, base + i);
        else part.idx.push(base, base + i, base + i + 1);
      }
    };
    cap(n - 1, true); cap(0, false);
  }
  part.perimeter = Math.max(1, arcSection(section, m));
  return part;
}
function arcSection(section, count) {
  let s = 0;
  for (let i = 0; i < count; i++) {
    const a = section[i], b = section[(i + 1) % section.length];
    s += Math.hypot(b[0] - a[0], b[1] - a[1]);
  }
  return s;
}

// Rounded-rectangle cross-section (CCW) in (side, up) plane for sweepPart
export function rrectSection(w, h, r = 1, seg = 3) {
  const hw = w / 2, hh = h / 2;
  r = Math.min(r, hw, hh);
  const pts = [];
  const corners = [
    [hw - r, hh - r, 0],
    [-hw + r, hh - r, Math.PI / 2],
    [-hw + r, -hh + r, Math.PI],
    [hw - r, -hh + r, Math.PI * 1.5],
  ];
  for (const [x, y, a0] of corners) {
    for (let i = 0; i <= seg; i++) {
      const a = a0 + (i / seg) * (Math.PI / 2);
      pts.push([x + Math.cos(a) * r, y + Math.sin(a) * r]);
    }
  }
  return pts;
}

// Patch grid: rows[j][i] = { p:[x,y,z], n:[nx,ny,nz], u, v }
export function gridPatch(rows, opts = {}) {
  const { caps = false } = opts;
  const part = newPart();
  const R = rows.length, M = rows[0].length;
  for (let j = 0; j < R; j++) {
    for (let i = 0; i < M; i++) {
      const v = rows[j][i];
      part.pos.push(v.p[0], v.p[1], v.p[2]);
      part.nor.push(v.n[0], v.n[1], v.n[2]);
      part.uv.push(v.u ?? i, v.v ?? j);
    }
  }
  for (let j = 0; j < R - 1; j++) {
    for (let i = 0; i < M - 1; i++) {
      const a = j * M + i, b = j * M + i + 1, c = (j + 1) * M + i + 1, d = (j + 1) * M + i;
      part.idx.push(a, c, b, a, d, c);
    }
  }
  part.perimeter = M * 2;
  return part;
}

// vertical ribbon helper: build path + radial ups from a loft spec at fixed angle
export function loftLine(specs, a, off, y0, y1, steps = 24) {
  const pts = [], ups = [];
  for (let k = 0; k <= steps; k++) {
    const y = y0 + (y1 - y0) * (k / steps);
    const s = sampleLoftSpec(specs, y, a, off);
    pts.push([s[0], s[1], s[2]]);
    ups.push([s[3], 0, s[4]]);
  }
  return { pts, ups };
}
