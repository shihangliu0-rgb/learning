// ---------------------------------------------------------------------------
// NEBULA — shared uniforms + custom ShaderMaterials
//   * Facade material : all architectural geometry (glass, metal, ribs, bands)
//   * Ground material : terrain/roads/plaza/grass (procedural markings)
//   * Water material  : planar reflection + waves
//   * Prop material   : instanced props with vertex-colour emissive
//   * Glow material   : additive decals / halos
//   * Depth material  : shadow map override
// ---------------------------------------------------------------------------
import * as THREE from 'three';
import { SKY_COMMON, NOISE_GLSL, FOG_UNIFORMS, FOG_FN, ENV_SHADOW_UNIFORMS, ENV_SHADOW_FN, ENV_BAKE_FRAG } from './glsl.js';

export const U = {
  uTime: { value: 0 },
  uDusk: { value: 1.0 },
  uDay: { value: 0.0 },
  uDayMix: { value: 0.0 },
  uSunDir: { value: new THREE.Vector3(-0.55, 0.075, -0.78).normalize() },
  uMoonDir: { value: new THREE.Vector3(0.42, 0.46, 0.58).normalize() },
  uStars: { value: 1.0 },
  uLit: { value: 0.40 },
  uWinLight: { value: 1.0 },
  uAmbient: { value: new THREE.Color(0.12, 0.15, 0.295) },
  uSunCol: { value: new THREE.Color(0.62, 0.42, 0.48) },
  uFogDensity: { value: 0.00040 },
  uFogHeight: { value: 0.0019 },
  uFogColor: { value: new THREE.Color(0.030, 0.046, 0.132) },
  uEnvMap: { value: null },
  uEnvMaxLod: { value: 9.0 },
  uEnvScale: { value: 1.0 },
  uShadowMap: { value: null },
  uShadowMatrix: { value: new THREE.Matrix4() },
  uShadowTexel: { value: new THREE.Vector2(1 / 2048, 1 / 2048) },
  uShadowOn: { value: 1.0 },
  uShadowStrength: { value: 0.5 },
  uSelA: { value: -1 },
  uSelB: { value: -1 },
  uSelColor: { value: new THREE.Color(0.35, 0.85, 1.35) },
  uReflTex: { value: null },
  uReflMatrix: { value: new THREE.Matrix4() },
  uReflOn: { value: 1.0 },
};

const ENV_FN_FIX = ENV_SHADOW_UNIFORMS + /* glsl */ `
vec2 envUV(vec3 d){ d = normalize(d); return vec2(atan(d.z, d.x) * 0.15915494 + 0.5, acos(clamp(d.y, -1.0, 1.0)) * 0.31830989); }
` + ENV_SHADOW_FN;

const LIGHT_COLOR_FN = /* glsl */ `
vec3 bandCol(float id){
  if (id < 0.5) return vec3(0.52, 0.84, 1.45);   // cool white-blue
  if (id < 1.5) return vec3(1.50, 0.74, 0.30);   // warm amber
  if (id < 2.5) return vec3(0.16, 1.05, 1.35);   // cyan
  if (id < 3.5) return vec3(1.10, 0.28, 1.25);   // magenta / violet
  if (id < 4.5) return vec3(1.80, 0.14, 0.10);   // red beacon
  return vec3(1.15, 1.15, 1.20);                 // white
}
`;

// ===========================================================================
// FACADE MATERIAL
// ===========================================================================
const facadeVert = /* glsl */ `
attribute vec4 aStyle;
attribute vec4 aLight;
attribute vec3 aTint;
attribute vec2 aMeta;
#ifdef USE_FACADE_UV
attribute vec2 aFacUv;
#endif
varying vec3 vWPos;
varying vec3 vWN;
varying vec2 vFacUv;
varying vec4 vStyle;
varying vec4 vLight;
varying vec3 vTint;
varying vec2 vMeta;
void main(){
  vec4 wp = vec4(position, 1.0);
  vec3 wn = normal;
  #ifdef USE_INSTANCING
    wp = instanceMatrix * wp;
    wn = mat3(instanceMatrix) * wn;
  #endif
  wp = modelMatrix * wp;
  wn = normalize(mat3(modelMatrix) * wn);
  vWPos = wp.xyz;
  vWN = wn;
  vStyle = aStyle;
  vLight = aLight;
  vTint = aTint;
  vMeta = aMeta;
  #ifdef USE_INSTANCING_COLOR
    vTint *= instanceColor;
  #endif
  #ifdef USE_FACADE_UV
    vFacUv = aFacUv;
  #else
    // world-projected facade coordinates (for axis-aligned instanced boxes)
    float fx = abs(wn.x), fz = abs(wn.z);
    float u = (fx > fz) ? wp.z * (wn.x > 0.0 ? 1.0 : -1.0) : wp.x * (wn.z > 0.0 ? -1.0 : 1.0);
    vFacUv = vec2(u, wp.y);
  #endif
  gl_Position = projectionMatrix * viewMatrix * wp;
}
`;

const facadeFrag = /* glsl */ `
precision highp float;
uniform float uTime, uLit, uWinLight, uSelA, uSelB;
uniform vec3 uAmbient, uSunCol, uSelColor;
varying vec3 vWPos;
varying vec3 vWN;
varying vec2 vFacUv;
varying vec4 vStyle;
varying vec4 vLight;
varying vec3 vTint;
varying vec2 vMeta;
${NOISE_GLSL}
${FOG_UNIFORMS}
${FOG_FN}
${ENV_FN_FIX}
${LIGHT_COLOR_FN}

void main(){
  vec3 N = normalize(vWN);
  if (!gl_FrontFacing) N = -N;
  vec3 V = normalize(cameraPosition - vWPos);
  int S = int(vStyle.x + 0.5);
  float seed = vStyle.y;
  float cw = max(vStyle.z, 0.25);
  float fh = max(vStyle.w, 0.4);
  vec3 tint = vTint;
  float bandI = vLight.w > 0.01 ? vLight.w : 1.0;
  vec3 lightC = bandCol(vLight.z);

  // ---------- pure emissive strip ----------
  if (S == 7) {
    float pulse = 0.90 + 0.10 * sin(uTime * 1.7 + vStyle.y * 31.0 + vWPos.y * 0.05);
    vec3 c = lightC * bandI * pulse;
    c = computeFog(c, vWPos, cameraPosition);
    gl_FragColor = vec4(c, 1.0);
    return;
  }
  // ---------- energy / holographic glass (ring halos, plasma tubes) ----------
  if (S == 9) {
    float fr = pow(1.0 - abs(dot(N, V)), 2.0);
    float flow = 0.5 + 0.5 * sin(vFacUv.y * 0.05 - uTime * 1.3 + vFacUv.x * 0.02 + seed * 20.0);
    float flow2 = 0.5 + 0.5 * sin(vFacUv.x * 0.04 + uTime * 0.8 + vFacUv.y * 0.03);
    vec3 c = lightC * (0.20 + fr * 1.6 + flow * flow2 * 0.75 + flow * 0.3);
    c = computeFog(c, vWPos, cameraPosition);
    gl_FragColor = vec4(c, 1.0);
    return;
  }

  float u = vFacUv.x;
  float y = vFacUv.y;
  float isRoof = step(0.55, abs(N.y));
  vec2 cc = vec2(u / cw, y / fh);
  vec2 cellF = floor(cc);
  vec2 f = fract(cc);

  // ---------- window apertures per style ----------
  float mx = 1.0, my = 1.0;
  if (S == 0)      { mx = smoothstep(0.0, 0.028, f.x) * smoothstep(1.0, 0.972, f.x); my = smoothstep(0.06, 0.10, f.y) * smoothstep(0.96, 0.90, f.y); }
  else if (S == 1) { mx = smoothstep(0.20, 0.28, f.x) * smoothstep(0.80, 0.72, f.x); my = smoothstep(0.24, 0.32, f.y) * smoothstep(0.88, 0.80, f.y); }
  else if (S == 2) { mx = smoothstep(0.010, 0.035, f.x) * smoothstep(0.990, 0.965, f.x); my = smoothstep(0.36, 0.42, f.y) * smoothstep(0.84, 0.78, f.y); }
  else if (S == 3) { mx = smoothstep(0.02, 0.05, f.x) * smoothstep(0.98, 0.95, f.x); my = smoothstep(0.18, 0.25, f.y) * smoothstep(0.82, 0.75, f.y); }
  else if (S == 4) { mx = smoothstep(0.03, 0.07, f.x) * smoothstep(0.97, 0.93, f.x); my = smoothstep(0.08, 0.13, f.y) * smoothstep(0.92, 0.87, f.y); }
  else if (S == 5) { mx = smoothstep(0.24, 0.32, f.x) * smoothstep(0.76, 0.68, f.x); my = smoothstep(0.28, 0.36, f.y) * smoothstep(0.74, 0.66, f.y); }
  else             { mx = 0.0; my = 0.0; }
  float aperture = mx * my;
  float glass = aperture * (1.0 - isRoof) * step(1.0, y);

  // ---------- metal / frame base colour ----------
  vec3 metalBase;
  if (S == 0)      metalBase = vec3(0.105, 0.118, 0.150);
  else if (S == 1) metalBase = vec3(0.070, 0.076, 0.095);
  else if (S == 2) metalBase = vec3(0.500, 0.540, 0.600);
  else if (S == 3) metalBase = vec3(0.075, 0.082, 0.105);
  else if (S == 4) metalBase = vec3(0.400, 0.440, 0.500);
  else if (S == 5) metalBase = vec3(0.125, 0.130, 0.150);
  else             metalBase = tint;
  vec3 albedo = metalBase * tint;
  if (S == 6) albedo = tint;

  // subtle weathering / panel variation
  float streak = vnoise(vec2(u * 0.22 + seed * 17.0, y * 0.016));
  albedo *= 0.88 + 0.22 * streak;
  // horizontal floor-line shading on the frame (spandrel shadow line at the bottom of each floor)
  float floorLine = smoothstep(0.075, 0.0, f.y) + smoothstep(0.955, 1.0, f.y);
  if (S != 6) albedo *= 1.0 - 0.38 * clamp(floorLine, 0.0, 1.0);
  // deep vertical fins for style 1
  if (S == 1) { float fin = smoothstep(0.15, 0.0, min(f.x, 1.0 - f.x)); albedo *= 1.0 - 0.55 * fin; }
  // titanium panel joints for style 2
  if (S == 2) { float joint = smoothstep(0.022, 0.0, abs(fract(u / (cw * 2.0)) - 0.5) - 0.478); albedo *= 1.0 - 0.30 * joint; }
  // style 6 panel grid
  if (S == 6) { float gx = smoothstep(0.06, 0.0, min(f.x, 1.0 - f.x)); float gy = smoothstep(0.06, 0.0, min(f.y, 1.0 - f.y)); albedo *= 1.0 - 0.34 * max(gx, gy); }

  // ---------- lighting ----------
  float ndl = max(dot(N, uSunDir), 0.0);
  float sh = sampleShadow(vWPos, ndl);
  vec3 amb = uAmbient * mix(0.60, 1.35, N.y * 0.5 + 0.5);
  amb *= mix(0.80, 1.10, smoothstep(0.0, 140.0, y));      // slight base darkening
  vec3 diff = amb + uSunCol * ndl * sh;
  vec3 R = reflect(-V, N);
  float ndv = max(dot(N, V), 0.0);
  float fres = pow(1.0 - ndv, 4.0);

  // metallic surface: diffuse + strong environment reflection
  vec3 metal = albedo * diff;
  float metalRough = (S == 2 || S == 4 || S == 6) ? 0.18 : 0.30;
  vec3 envR = envSample(R, metalRough);
  float envBoost = (S == 2 || S == 4 || S == 6) ? 1.35 : 0.85;
  metal += envR * (albedo * 2.2 + 0.022) * (0.50 + 0.50 * fres) * envBoost;

  // ---------- glass ----------
  float F = 0.07 + 0.93 * pow(1.0 - ndv, 5.0);
  float cellRnd = hash12(cellF + seed * 11.3);
  float paneRnd = hash12(floor(cellF / vec2(2.0, 3.0)) + seed * 5.7);
  vec3 refl = envSample(R, 0.03 + 0.10 * paneRnd);
  vec3 glassBase = vec3(0.012, 0.020, 0.036);
  vec3 glassCol = glassBase * diff * 2.4 + refl * (0.46 + 0.54 * F) * (0.82 + 0.30 * cellRnd);
  // sun glint on glass
  glassCol += uSunCol * pow(max(dot(R, normalize(uSunDir + vec3(0.0, 0.10, 0.0))), 0.0), 120.0) * 1.8 * sh * glass;
  // vertical interior gradient: slightly lighter near the top edge (ceiling reflection)
  glassCol += vec3(0.02, 0.03, 0.05) * smoothstep(0.55, 0.95, f.y) * (0.4 + 0.6 * uDay);

  // ---------- interior emissive windows ----------
  // Coherent office lighting: whole floors / half-floors lit, with per-room variation.
  float floorId = cellF.y;
  float bayId = cellF.x;
  float zoneIdx = floor(floorId / 4.0);
  float grpRnd = hash12(vec2(zoneIdx * 1.7 + seed * 9.1, seed * 3.3));
  float grpRnd2 = hash12(vec2(floor(floorId / 11.0) + seed * 4.1, seed * 7.7));
  float inZone = step(vLight.x, y) * step(y, vLight.y);
  // probability that this stack of floors is active
  float pStack = uLit * (0.30 + 0.70 * grpRnd2) * (0.55 + 0.45 * grpRnd);
  float pFloor = step(hash12(vec2(floorId * 0.73 + seed * 2.1, zoneIdx)), pStack * 0.95 + inZone * 0.55 + 0.10);
  // per-room lit: mostly whole floor when the floor is "on", sparse otherwise
  float rnd = hash12(cellF * 1.37 + seed * 13.7);
  float pRoom = mix(0.16 * uLit, 0.94, pFloor);
  float lit = step(rnd, clamp(pRoom, 0.0, 1.0));
  // a few dark floors even in lit stacks
  lit *= step(0.06, hash12(vec2(floorId * 0.31, seed + 1.7)) + 0.15);

  float vgrad = 0.62 + 0.38 * smoothstep(0.10, 0.85, f.y);
  float blindRnd = hash12(cellF + 5.5 + seed);
  float blinds = 1.0 - 0.40 * smoothstep(0.60, 0.98, f.y + (blindRnd - 0.5) * 0.35);
  float furn = step(0.62, blindRnd) * smoothstep(0.30, 0.06, f.y);
  // colour temperature: warm office, occasional cool/white tech floors
  float tempRnd = hash12(cellF + 2.2 + seed * 0.7);
  vec3 warmC = vec3(1.00, 0.60, 0.30);
  vec3 amberC = vec3(1.00, 0.72, 0.42);
  vec3 coolC = vec3(0.66, 0.82, 1.05);
  float coolFloor = step(0.86, hash12(vec2(floor(floorId / 3.0) * 0.51, seed * 6.1)));
  vec3 wcol = mix(warmC, amberC, tempRnd);
  wcol = mix(wcol, coolC, coolFloor * 0.85);
  float bright = 0.36 + 0.55 * tempRnd + 0.26 * (1.0 - pFloor) + 0.34 * inZone;
  vec3 interior = wcol * vgrad * blinds * (1.0 - 0.45 * furn) * bright;
  interior *= 0.50 + 0.62 * uWinLight;
  interior *= 0.95 + 0.05 * sin(uTime * (0.5 + rnd * 1.5) + rnd * 40.0);
  vec3 emissive = interior * lit * aperture * (1.0 - isRoof) * step(1.0, y);

  // ---------- style 3: parametric horizontal ribbon glow ----------
  vec3 ribbonE = vec3(0.0);
  if (S == 3) {
    float rib = smoothstep(0.105, 0.03, f.y) * (1.0 - isRoof) * step(1.0, y);
    float alt = hash11(seed * 5.1);
    vec3 rc = mix(vec3(0.20, 0.80, 1.35), vec3(0.95, 0.32, 1.20), step(0.66, alt));
    ribbonE = rc * rib * (0.55 + 1.15 * inZone + 0.25 * step(0.5, fract(y / (fh * 9.0)))) * (0.55 + 0.60 * uDusk);
  }
  // ---------- style 4: translucent veil glow ----------
  vec3 veilE = vec3(0.0);
  if (S == 4) {
    float flow = 0.55 + 0.45 * sin(y * 0.040 + seed * 9.0 - uTime * 0.30 + u * 0.015);
    float zone0 = mix(0.65, 1.55, inZone);
    vec3 vc = mix(vec3(0.42, 0.72, 1.10), lightC, 0.55);
    veilE = vc * glass * flow * zone0 * (0.28 + 0.42 * uDusk) * 0.85;
  }

  // ---------- light band zone: glowing floor lines ----------
  vec3 bandE = vec3(0.0);
  if (vLight.y > 0.01) {
    float gline = smoothstep(0.855, 0.965, f.y) * (1.0 - isRoof) * inZone;
    bandE = lightC * gline * bandI * 1.45 * (1.0 - 0.55 * glass);
  }

  // ---------- roof / terrace ----------
  if (isRoof > 0.5) {
    vec3 roofA = (S == 2 || S == 4) ? vec3(0.30, 0.32, 0.36) * tint : vec3(0.050, 0.056, 0.072) * mix(vec3(1.0), tint, 0.6);
    float grid = vnoise(vWPos.xz * 0.11 + seed);
    roofA *= 0.78 + 0.40 * grid;
    vec3 roofC = roofA * (amb * 1.2 + uSunCol * max(N.y, 0.0) * 1.0 * sh) + envSample(vec3(0.0, 1.0, 0.0), 0.45) * roofA * (0.35 + 0.5 * fres);
    gl_FragColor = vec4(computeFog(roofC, vWPos, cameraPosition), 1.0);
    return;
  }

  vec3 col = mix(metal, glassCol, glass) + emissive + ribbonE + veilE + bandE;

  // ---------- selection / hover highlight ----------
  float sel = 0.0;
  if (vMeta.x > 0.5) {
    sel = step(abs(vMeta.x - uSelA), 0.5) * 0.80 + step(abs(vMeta.x - uSelB), 0.5) * 0.42;
    sel = min(sel, 1.0);
  }
  if (sel > 0.001) {
    float rim = pow(1.0 - ndv, 2.2);
    float scan = smoothstep(0.72, 1.0, sin(y * 0.13 - uTime * 2.4 + seed * 9.0));
    float pulse = 0.70 + 0.30 * sin(uTime * 3.0 + vMeta.x);
    col = mix(col, col * vec3(0.82, 0.97, 1.18) + vec3(0.008, 0.026, 0.045), sel * 0.42);
    col += uSelColor * sel * (rim * 2.3 * pulse + 0.075 + scan * 0.34);
  }

  col = computeFog(col, vWPos, cameraPosition);
  gl_FragColor = vec4(col, 1.0);
}
`;

export function makeFacadeMaterial(opts = {}) {
  const uniforms = U;
  return new THREE.ShaderMaterial({
    name: opts.worldUv ? 'NebulaFacadeWorldUV' : 'NebulaFacade',
    uniforms,
    vertexShader: facadeVert,
    fragmentShader: facadeFrag,
    defines: opts.worldUv ? {} : { USE_FACADE_UV: 1 },
    side: THREE.FrontSide,
  });
}

// Remove the stub attr error: geometry without aFacUv when using worldUv is fine.

// ===========================================================================
// GROUND MATERIAL — procedural asphalt/plaza/grass
//   aGnd = (kind, halfWidth, seed, accent)
//   kinds: 0 asphalt road, 1 concrete paving, 2 plaza stone, 3 grass, 4 path, 6 far urban ground
//   uv: x = lateral offset from centreline (m), y = distance along (m)
// ===========================================================================
const groundVert = /* glsl */ `
attribute vec4 aGnd;
varying vec3 vWPos;
varying vec3 vWN;
varying vec2 vGuv;
varying vec4 vGnd;
void main(){
  vec4 wp = modelMatrix * vec4(position, 1.0);
  vWPos = wp.xyz;
  vWN = normalize(mat3(modelMatrix) * normal);
  vGuv = uv;
  vGnd = aGnd;
  gl_Position = projectionMatrix * viewMatrix * wp;
}
`;

const groundFrag = /* glsl */ `
precision highp float;
uniform float uTime;
uniform vec3 uAmbient, uSunCol;
varying vec3 vWPos;
varying vec3 vWN;
varying vec2 vGuv;
varying vec4 vGnd;
${NOISE_GLSL}
${FOG_UNIFORMS}
${FOG_FN}
${ENV_FN_FIX}
${LIGHT_COLOR_FN}

void main(){
  vec3 N = normalize(vWN);
  if (!gl_FrontFacing) N = -N;
  vec3 V = normalize(cameraPosition - vWPos);
  int K = int(vGnd.x + 0.5);
  float halfW = max(vGnd.y, 0.01);
  float seed = vGnd.z;
  float accent = vGnd.a;
  vec3 lightC = bandCol(accent);
  vec2 p = vWPos.xz;

  float ndl = max(dot(N, uSunDir), 0.0);
  float sh = sampleShadow(vWPos, ndl);
  vec3 amb = uAmbient * mix(0.55, 1.45, N.y * 0.5 + 0.5);
  vec3 diff = amb + uSunCol * ndl * sh;
  float ndv = max(dot(N, V), 0.0);
  vec3 R = reflect(-V, N);
  float fres = pow(1.0 - ndv, 4.0);

  vec3 albedo = vec3(0.06);
  vec3 emissive = vec3(0.0);
  float rough = 0.6;
  float nightE = uDusk;

  if (K == 0) {
    // ---------------- asphalt road ----------------
    float n = fbm3(p * 0.35 + seed * 7.0);
    float n2 = vnoise(p * 1.7 + seed * 3.0);
    albedo = vec3(0.028, 0.031, 0.040) * (0.72 + 0.55 * n) * (0.85 + 0.3 * n2);
    float lat = vGuv.x;
    float t = lat / halfW;          // -1..1
    float at = abs(t);
    // edge lines
    float edge = smoothstep(0.035, 0.0, abs(at - 0.90)) ;
    // lane dividers (dashed) at ±0.46 and ±0.16? lanes: 4 lanes → dividers at -0.5, 0.5 ; centre double line at 0
    float dash = step(0.42, fract(vGuv.y / 11.0 + 0.5));
    float lane1 = smoothstep(0.022, 0.0, abs(at - 0.50)) * dash;
    float lane2 = smoothstep(0.022, 0.0, abs(at - 0.82)) * dash * step(0.6, accent);
    float centre = smoothstep(0.045, 0.0, at) * (1.0 - smoothstep(0.02, 0.03, at) * 0.0);
    float centreGap = smoothstep(0.008, 0.016, at);
    float centreLine = centre * centreGap;
    float wear = 0.55 + 0.45 * vnoise(p * 0.9 + 11.0);
    albedo = mix(albedo, vec3(0.42, 0.43, 0.45), (edge + lane1 + lane2 * 0.8) * 0.8 * wear);
    albedo = mix(albedo, vec3(0.55, 0.36, 0.10), centreLine * 0.85 * wear);
    // glowing guide strips (futuristic) at the edges
    float guide = smoothstep(0.018, 0.0, abs(at - 0.965));
    emissive += vec3(0.20, 0.75, 1.25) * guide * 0.24 * nightE * (accent > 0.5 ? 1.0 : 0.5) * (0.7 + 0.3 * sin(vGuv.y * 0.05 + seed));
    rough = 0.62;
  } else if (K == 1) {
    // ---------------- concrete paving ----------------
    vec2 q = p / vec2(3.2, 3.2);
    vec2 fq = abs(fract(q) - 0.5);
    float joint = smoothstep(0.47, 0.5, max(fq.x, fq.y));
    float n = fbm3(p * 0.15 + seed);
    albedo = vec3(0.115, 0.125, 0.145) * (0.72 + 0.5 * n) * (1.0 - 0.35 * joint);
    rough = 0.5;
  } else if (K == 2) {
    // ---------------- plaza stone ----------------
    float r = length(p);
    float ang = atan(p.y, p.x);
    float rings = abs(fract(r / 7.0 + 0.5) - 0.5);
    vec2 q = p / vec2(4.6, 4.6);
    vec2 fq = abs(fract(q) - 0.5);
    float joint = smoothstep(0.455, 0.5, max(fq.x, fq.y));
    float n = fbm3(p * 0.12 + seed);
    float n3 = vnoise(p * 0.8 + seed * 3.0);
    albedo = vec3(0.20, 0.195, 0.185) * (0.70 + 0.55 * n) * (0.85 + 0.3 * n3) * (1.0 - 0.4 * joint);
    // subtle checker
    albedo *= 0.92 + 0.16 * mod(floor(q.x) + floor(q.y), 2.0);
    rough = 0.24;
    // glowing inlay rings
    float inlay = smoothstep(0.028, 0.0, abs(fract(r / 38.0 + 0.5) - 0.5)) * step(18.0, r);
    emissive += lightC * inlay * 0.42 * nightE * (0.75 + 0.25 * sin(uTime * 0.8 + r * 0.03));
  } else if (K == 3) {
    // ---------------- grass / park ----------------
    float n = fbm3(p * 0.22 + seed * 2.0);
    float n2 = vnoise(p * 2.3);
    vec3 g1 = vec3(0.030, 0.070, 0.028);
    vec3 g2 = vec3(0.075, 0.135, 0.045);
    albedo = mix(g1, g2, n) * (0.75 + 0.5 * n2);
    // flower specks
    float sp = step(0.988, hash12(floor(p * 2.6) + seed));
    albedo = mix(albedo, vec3(0.55, 0.42, 0.55), sp * 0.6);
    rough = 0.85;
  } else if (K == 4) {
    // ---------------- garden path ----------------
    float n = fbm3(p * 0.4 + seed);
    float slab = smoothstep(0.42, 0.5, abs(fract(vGuv.y / 2.4) - 0.5));
    albedo = vec3(0.20, 0.185, 0.165) * (0.75 + 0.45 * n) * (1.0 - 0.4 * slab);
    rough = 0.5;
  } else if (K == 5) {
    // ---------------- water edge basin (dark stone) ----------------
    float n = fbm3(p * 0.5 + seed);
    albedo = vec3(0.05, 0.06, 0.075) * (0.7 + 0.5 * n);
    rough = 0.35;
  } else {
    // ---------------- far urban ground ----------------
    float n = fbm3(p * 0.012 + 3.0);
    float g = vnoise(p * 0.09);
    albedo = vec3(0.020, 0.023, 0.032) * (0.65 + 0.5 * n + 0.35 * g);
    // scattered faint lights grid
    vec2 gq = p / 34.0;
    vec2 gf = abs(fract(gq) - 0.5);
    float road = smoothstep(0.46, 0.5, max(gf.x, gf.y));
    albedo = mix(albedo, vec3(0.03, 0.032, 0.04), road);
    emissive += vec3(1.2, 0.7, 0.3) * road * step(0.55, hash12(floor(gq))) * 0.05 * nightE;
    rough = 0.8;
  }

  vec3 col = albedo * diff;
  // environment sheen (wet look for stone/plaza)
  float sheen = (K == 2) ? 0.55 : (K == 1 ? 0.22 : (K == 0 ? 0.28 : 0.05));
  col += envSample(R, rough) * sheen * (0.25 + 0.75 * fres);
  col += emissive;
  col = computeFog(col, vWPos, cameraPosition);
  gl_FragColor = vec4(col, 1.0);
}
`;

export function makeGroundMaterial() {
  return new THREE.ShaderMaterial({
    name: 'NebulaGround',
    uniforms: U,
    vertexShader: groundVert,
    fragmentShader: groundFrag,
    side: THREE.FrontSide,
  });
}

// ===========================================================================
// WATER MATERIAL — planar reflection + procedural waves
// ===========================================================================
const waterVert = /* glsl */ `
varying vec3 vWPos;
varying vec4 vRefl;
uniform mat4 uReflMatrix;
void main(){
  vec4 wp = modelMatrix * vec4(position, 1.0);
  vWPos = wp.xyz;
  vRefl = uReflMatrix * wp;
  gl_Position = projectionMatrix * viewMatrix * wp;
}
`;

const waterFrag = /* glsl */ `
precision highp float;
uniform float uTime;
uniform vec3 uAmbient, uSunCol;
uniform sampler2D uReflTex;
uniform float uReflOn;
varying vec3 vWPos;
varying vec4 vRefl;
${NOISE_GLSL}
${FOG_UNIFORMS}
${FOG_FN}
${ENV_FN_FIX}

void main(){
  vec2 p = vWPos.xz;
  float t = uTime;
  // analytic-ish wave normal from noise gradient
  float e = 1.2;
  float h0 = fbm3(p * 0.055 + vec2(t * 0.05, t * 0.03)) + 0.5 * fbm3(p * 0.16 - vec2(t * 0.09, t * 0.05));
  float hx = fbm3((p + vec2(e, 0.0)) * 0.055 + vec2(t * 0.05, t * 0.03)) + 0.5 * fbm3((p + vec2(e, 0.0)) * 0.16 - vec2(t * 0.09, t * 0.05));
  float hz = fbm3((p + vec2(0.0, e)) * 0.055 + vec2(t * 0.05, t * 0.03)) + 0.5 * fbm3((p + vec2(0.0, e)) * 0.16 - vec2(t * 0.09, t * 0.05));
  vec3 N = normalize(vec3((h0 - hx) * 2.2, 1.0, (h0 - hz) * 2.2));
  vec3 V = normalize(cameraPosition - vWPos);
  float ndv = max(dot(N, V), 0.0);
  float fres = pow(1.0 - ndv, 3.0);

  vec3 col = vec3(0.006, 0.014, 0.026) + uAmbient * 0.22;

  if (uReflOn > 0.5) {
    vec2 ruv = vRefl.xy / max(vRefl.w, 1e-4);
    vec2 dist = N.xz * 0.055;
    // stretch reflection vertically a little for that "long tower streak" look
    vec3 refl = texture2D(uReflTex, clamp(ruv + dist, vec2(0.002), vec2(0.998))).rgb;
    float mixAmt = clamp(0.30 + fres * 0.95, 0.0, 1.0);
    col = mix(col, refl, mixAmt);
  } else {
    col += envSample(reflect(-V, N), 0.08) * (0.25 + 0.75 * fres);
  }
  // specular glints
  vec3 R = reflect(-V, N);
  float sunSpec = pow(max(dot(R, normalize(uSunDir + vec3(0.0, 0.15, 0.0))), 0.0), 220.0);
  col += uSunCol * sunSpec * 2.5;
  // faint ripple sheen
  float ripple = fbm3(p * 0.30 + t * 0.1) ;
  col += vec3(0.02, 0.035, 0.06) * ripple * (0.3 + fres);

  col = computeFog(col, vWPos, cameraPosition);
  gl_FragColor = vec4(col, 1.0);
}
`;

export function makeWaterMaterial() {
  return new THREE.ShaderMaterial({
    name: 'NebulaWater',
    uniforms: U,
    vertexShader: waterVert,
    fragmentShader: waterFrag,
    side: THREE.DoubleSide,
  });
}

// ===========================================================================
// PROP MATERIAL — instanced props with vertex-colour emissive
//   attributes: color (rgb), aEmis (float)
// ===========================================================================
const propVert = /* glsl */ `
attribute float aEmis;
varying vec3 vWPos;
varying vec3 vWN;
varying vec3 vCol;
varying float vEmis;
varying vec3 vTint;
void main(){
  vec4 wp = vec4(position, 1.0);
  vec3 wn = normal;
  #ifdef USE_INSTANCING
    wp = instanceMatrix * wp;
    wn = mat3(instanceMatrix) * wn;
    vTint = vec3(1.0);
    #ifdef USE_INSTANCING_COLOR
      vTint = instanceColor;
    #endif
  #else
    vTint = vec3(1.0);
  #endif
  wp = modelMatrix * wp;
  vWN = normalize(mat3(modelMatrix) * wn);
  vWPos = wp.xyz;
  vCol = color;
  vEmis = aEmis;
  gl_Position = projectionMatrix * viewMatrix * wp;
}
`;

const propFrag = /* glsl */ `
precision highp float;
uniform float uTime;
uniform vec3 uAmbient, uSunCol;
varying vec3 vWPos;
varying vec3 vWN;
varying vec3 vCol;
varying float vEmis;
varying vec3 vTint;
${NOISE_GLSL}
${FOG_UNIFORMS}
${FOG_FN}
${ENV_FN_FIX}
void main(){
  vec3 N = normalize(vWN);
  if (!gl_FrontFacing) N = -N;
  vec3 V = normalize(cameraPosition - vWPos);
  vec3 albedo = vCol * vTint;
  float ndl = max(dot(N, uSunDir), 0.0);
  float sh = sampleShadow(vWPos, ndl);
  vec3 amb = uAmbient * mix(0.55, 1.45, N.y * 0.5 + 0.5);
  vec3 diff = amb + uSunCol * ndl * sh;
  vec3 R = reflect(-V, N);
  float fres = pow(1.0 - max(dot(N, V), 0.0), 4.0);
  // micro leaf-clump noise so foliage doesn't read as plastic
  float nz = 0.58 + 0.84 * fbm3(vWPos.xz * 0.62 + vec2(vWPos.y * 0.47, vWPos.y * 0.31));
  vec3 col = albedo * diff * nz + envSample(R, 0.6) * albedo * (0.10 + 0.42 * fres) * nz;
  col += albedo * vEmis * (0.92 + 0.08 * sin(uTime * 2.0 + vWPos.x * 0.1));
  col = computeFog(col, vWPos, cameraPosition);
  gl_FragColor = vec4(col, 1.0);
}
`;

export function makePropMaterial() {
  return new THREE.ShaderMaterial({
    name: 'NebulaProp',
    uniforms: U,
    vertexShader: propVert,
    fragmentShader: propFrag,
    side: THREE.FrontSide,
    vertexColors: true,
  });
}

// ===========================================================================
// GLOW MATERIAL — additive camera-independent decals & light pools
// ===========================================================================
const glowVert = /* glsl */ `
attribute float aEmis;
varying vec2 vUv;
varying vec3 vCol;
varying float vEmis;
varying vec3 vWPos;
void main(){
  vec4 wp = vec4(position, 1.0);
  #ifdef USE_INSTANCING
    wp = instanceMatrix * wp;
  #endif
  wp = modelMatrix * wp;
  vWPos = wp.xyz;
  vUv = uv;
  vCol = color;
  vEmis = aEmis;
  gl_Position = projectionMatrix * viewMatrix * wp;
}
`;
const glowFrag = /* glsl */ `
precision highp float;
uniform float uTime;
varying vec2 vUv;
varying vec3 vCol;
varying float vEmis;
varying vec3 vWPos;
${FOG_UNIFORMS}
void main(){
  float r = length(vUv - 0.5) * 2.0;
  float fall = pow(max(1.0 - r, 0.0), 2.4);
  vec3 c = vCol * vEmis * fall;
  // fog attenuate
  float d = length(vWPos - cameraPosition);
  c *= exp(-d * uFogDensity * 0.6);
  gl_FragColor = vec4(c, 1.0);
}
`;
export function makeGlowMaterial() {
  return new THREE.ShaderMaterial({
    name: 'NebulaGlow',
    uniforms: U,
    vertexShader: glowVert,
    fragmentShader: glowFrag,
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    side: THREE.DoubleSide,
    vertexColors: true,
  });
}

// ===========================================================================
// SHADOW DEPTH MATERIAL (override during shadow pass)
// ===========================================================================
export function makeShadowDepthMaterial() {
  return new THREE.ShaderMaterial({
    name: 'NebulaShadowDepth',
    uniforms: U,
    vertexShader: /* glsl */ `
      uniform mat4 uShadowMatrix;
      void main(){
        vec4 wp = vec4(position, 1.0);
        #ifdef USE_INSTANCING
          wp = instanceMatrix * wp;
        #endif
        wp = modelMatrix * wp;
        gl_Position = uShadowMatrix * wp;
      }`,
    fragmentShader: /* glsl */ `
      precision highp float;
      void main(){ gl_FragColor = vec4(1.0); }`,
    side: THREE.DoubleSide,
  });
}

// ===========================================================================
// ENV BAKE MATERIAL (equirect sky → texture)
// ===========================================================================
export function makeEnvBakeMaterial() {
  return new THREE.ShaderMaterial({
    name: 'NebulaEnvBake',
    uniforms: { ...U, uEnvScale: { value: 1.0 } },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
    fragmentShader: ENV_BAKE_FRAG,
    depthTest: false,
    depthWrite: false,
  });
}

// Utility: build a radial glow sprite texture procedurally
export function makeGlowTexture(size = 128) {
  const c = document.createElement('canvas');
  c.width = c.height = size;
  const g = c.getContext('2d');
  const grd = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grd.addColorStop(0, 'rgba(255,255,255,1)');
  grd.addColorStop(0.18, 'rgba(255,255,255,0.65)');
  grd.addColorStop(0.45, 'rgba(255,255,255,0.16)');
  grd.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}
