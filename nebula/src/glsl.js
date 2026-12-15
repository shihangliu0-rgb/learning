// ---------------------------------------------------------------------------
// NEBULA — shared GLSL chunks (noise, sky, env sampling, fog, shadows)
// ---------------------------------------------------------------------------

export const NOISE_GLSL = /* glsl */ `
float hash11(float p){ p = fract(p * 0.1031); p *= p + 33.33; p *= p + p; return fract(p); }
float hash12(vec2 p){ vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
float hash13(vec3 p3){ p3 = fract(p3 * 0.1031); p3 += dot(p3, p3.zyx + 31.32); return fract((p3.x + p3.y) * p3.z); }
float vnoise(vec2 p){
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash12(i), hash12(i + vec2(1.0, 0.0)), u.x), mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x), u.y);
}
float fbm(vec2 p){
  float a = 0.5, s = 0.0;
  for (int i = 0; i < 5; i++) { s += a * vnoise(p); p = p * 2.03 + vec2(17.3, 9.1); a *= 0.5; }
  return s;
}
float fbm3(vec2 p){
  float a = 0.5, s = 0.0;
  for (int i = 0; i < 3; i++) { s += a * vnoise(p); p = p * 2.07 + vec2(11.3, 7.1); a *= 0.5; }
  return s;
}
`;

// ---------------------------------------------------------------------------
// Sky radiance model (linear HDR). Also used by env bake and fog tinting.
// ---------------------------------------------------------------------------
export const SKY_COMMON = /* glsl */ `
uniform vec3 uSunDir;
uniform vec3 uMoonDir;
uniform float uDusk;
uniform float uDay;
uniform float uDayMix;

vec3 skyRadiance(vec3 d){
  d = normalize(d);
  float y = d.y;
  float h = max(y, 0.0);
  vec2 dxz = normalize(d.xz + vec2(1e-5));
  vec2 sxz = normalize(uSunDir.xz + vec2(1e-5));
  float sunAz = dot(dxz, sxz) * 0.5 + 0.5;
  float horBand = exp(-h * 6.0);
  float midBand = exp(-h * 2.0);

  // ---------------- dusk (blue hour) ----------------
  vec3 dz = mix(vec3(0.038, 0.060, 0.235), vec3(0.004, 0.009, 0.050), smoothstep(0.0, 0.56, h));
  dz = mix(dz, vec3(0.020, 0.040, 0.200), midBand * 0.50);
  dz += vec3(0.17, 0.040, 0.24) * pow(sunAz, 3.6) * horBand * 0.34;           // restrained violet / magenta glow
  dz += vec3(0.85, 0.26, 0.12) * pow(sunAz, 20.0) * exp(-h * 18.0) * 0.50;   // ember band near the sun
  dz += vec3(1.00, 0.40, 0.20) * pow(sunAz, 80.0) * exp(-h * 40.0) * 0.50;   // hot horizon core
  dz += vec3(0.020, 0.115, 0.300) * pow(1.0 - sunAz, 2.0) * horBand * 0.85;  // cool teal-blue opposite the sun
  dz += vec3(0.030, 0.020, 0.090) * exp(-h * 1.6);                             // purple lift

  // ---------------- day ----------------
  vec3 dy = mix(vec3(0.26, 0.44, 0.86), vec3(0.022, 0.095, 0.44), smoothstep(0.0, 0.66, h));
  dy = mix(dy, vec3(0.12, 0.28, 0.68), midBand * 0.30);
  dy += vec3(0.95, 0.78, 0.52) * pow(max(dot(d, uSunDir), 0.0), 6.0) * 0.22;
  dy += vec3(0.10, 0.16, 0.26) * horBand * 0.20;

  vec3 col = dz * uDusk + dy * uDay;
  vec3 below = vec3(0.020, 0.026, 0.085) * uDusk + vec3(0.12, 0.17, 0.26) * uDay;
  col = mix(col, below, smoothstep(0.0, -0.12, y));
  return col;
}

vec2 envUV(vec3 d){
  d = normalize(d);
  return vec2(atan(d.z, d.x) * 0.15915494 + 0.5, acos(clamp(d.y, -1.0, 1.0)) * 0.31830989);
}
`;

// ---------------------------------------------------------------------------
// Sky dome
// ---------------------------------------------------------------------------
export const SKY_VERT = /* glsl */ `
varying vec3 vDir;
void main(){
  vec4 wp = modelMatrix * vec4(position, 1.0);
  vDir = wp.xyz - cameraPosition;
  gl_Position = projectionMatrix * viewMatrix * wp;
}
`;

export const SKY_FRAG = /* glsl */ `
precision highp float;
uniform float uTime, uStars;
varying vec3 vDir;
${NOISE_GLSL}
${SKY_COMMON}

void main(){
  vec3 d = normalize(vDir);
  vec3 col = skyRadiance(d);

  // ---- sun disc + halo (day) / low ember (dusk)
  float sd = max(dot(d, uSunDir), 0.0);
  col += vec3(1.0, 0.90, 0.74) * pow(sd, 2500.0) * 14.0 * uDay;
  col += vec3(1.0, 0.78, 0.54) * pow(sd, 60.0) * 0.55 * uDay;
  col += vec3(1.0, 0.44, 0.18) * pow(sd, 280.0) * 0.9 * uDusk;

  // ---- moon (dusk)
  float md = max(dot(d, uMoonDir), 0.0);
  float moonDisc = smoothstep(0.99965, 0.99985, md);
  col += vec3(0.80, 0.86, 1.0) * (moonDisc * 6.5 + pow(md, 90.0) * 0.22 + pow(md, 8.0) * 0.045) * uDusk;

  // ---- stars (dusk)
  if (d.y > 0.01 && uStars > 0.001) {
    vec3 sp = d * 170.0;
    vec3 cell = floor(sp);
    float rnd = hash13(cell);
    float rnd2 = hash13(cell + 17.3);
    float star = smoothstep(0.994, 1.0, rnd);
    vec3 f = fract(sp) - 0.5;
    float tw = 0.62 + 0.38 * sin(uTime * (1.2 + rnd2 * 3.5) + rnd * 40.0);
    float core = smoothstep(0.45, 0.0, length(f));
    vec3 sc = mix(vec3(0.72, 0.84, 1.0), vec3(1.0, 0.86, 0.70), rnd2);
    col += sc * star * core * tw * 2.2 * uStars * smoothstep(0.03, 0.34, d.y) * smoothstep(0.85, 0.45, d.y * 0.0 + 0.5) ;
  }

  // ---- clouds (two layers of stretched fbm)
  if (d.y > -0.01) {
    float inv = 1.0 / (d.y + 0.20);
    vec2 cuv = d.xz * inv;
    float c1 = fbm(cuv * vec2(0.55, 1.25) + vec2(uTime * 0.0035, 0.0));
    float c2 = fbm(cuv * vec2(1.9, 3.4) - vec2(uTime * 0.005, 4.0));
    float mask = smoothstep(0.50, 0.82, c1) * 0.72 + smoothstep(0.52, 0.86, c2) * 0.42;
    mask *= smoothstep(0.0, 0.13, d.y);
    float sunAz = dot(normalize(d.xz + 1e-5), normalize(uSunDir.xz + 1e-5)) * 0.5 + 0.5;
    // dusk: shadowy violet bodies, ember-lit undersides near the sun
    vec3 clDusk = mix(vec3(0.022, 0.030, 0.085), vec3(0.10, 0.065, 0.17), 0.30 + 0.5 * c2);
    clDusk += vec3(0.72, 0.22, 0.22) * pow(sunAz, 7.0) * (0.30 + 0.70 * c2) * exp(-d.y * 6.0) * 0.50;
    clDusk += vec3(0.10, 0.16, 0.36) * (1.0 - sunAz) * 0.35;
    // day
    vec3 clDay = mix(vec3(0.40, 0.47, 0.62), vec3(0.72, 0.72, 0.76), c2);
    clDay = mix(clDay, vec3(0.22, 0.30, 0.48), smoothstep(0.5, 0.9, c1) * 0.55);
    clDay += vec3(0.95, 0.72, 0.46) * pow(sunAz, 6.0) * 0.30;
    vec3 cl = clDusk * uDusk + clDay * uDay;
    col = mix(col, cl, clamp(mask, 0.0, 0.86));
  }

  gl_FragColor = vec4(col, 1.0);
}
`;

// ---------------------------------------------------------------------------
// Equirect environment bake (sky only, linear HDR)
// ---------------------------------------------------------------------------
export const ENV_BAKE_FRAG = /* glsl */ `
precision highp float;
uniform float uEnvScale;
varying vec2 vUv;
${NOISE_GLSL}
${SKY_COMMON}

void main(){
  float phi = (vUv.x - 0.5) * 6.2831853;
  float theta = (1.0 - vUv.y) * 3.14159265;
  vec3 d = vec3(sin(theta) * cos(phi), cos(theta), sin(theta) * sin(phi));
  vec3 col = skyRadiance(d);
  // soft cloud light modulation so reflections are not perfectly flat
  float cl = fbm(d.xz / (max(d.y, 0.0) + 0.25) * 1.4) ;
  col *= 0.86 + 0.28 * cl;
  float sd = max(dot(d, uSunDir), 0.0);
  col += vec3(1.0, 0.75, 0.5) * pow(sd, 80.0) * (1.6 * uDay + 0.6 * uDusk);
  // ground bounce
  vec3 gnd = vec3(0.028, 0.024, 0.050) * uDusk + vec3(0.30, 0.27, 0.22) * uDay;
  col = mix(col, gnd, smoothstep(0.0, -0.16, d.y));
  // distant city glow along the horizon at dusk
  col += vec3(1.0, 0.50, 0.24) * exp(-abs(d.y + 0.005) * 34.0) * 0.16 * uDusk;
  gl_FragColor = vec4(col * uEnvScale, 1.0);
}
`;

// ---------------------------------------------------------------------------
// Fog + environment + shadow chunks (uniform declarations are separate)
// ---------------------------------------------------------------------------
export const FOG_UNIFORMS = /* glsl */ `
uniform float uFogDensity;
uniform float uFogHeight;
uniform vec3 uFogColor;
uniform vec3 uSunDir;
uniform float uDusk;
uniform float uDay;
`;

export const FOG_FN = /* glsl */ `
vec3 computeFog(vec3 col, vec3 wp, vec3 camPos){
  vec3 rd = wp - camPos;
  float dist = length(rd);
  vec3 rdn = rd / max(dist, 1e-4);
  // analytically integrated exponential height fog
  float k = rdn.y * uFogHeight;
  float integ = (abs(k) < 1e-5) ? dist : (1.0 - exp(-k * dist)) / k;
  float fd = uFogDensity * exp(-max(camPos.y, 0.0) * uFogHeight) * integ;
  float fog = 1.0 - exp(-fd);
  // low ground mist when the camera is near street level
  float mist = 1.0 - exp(-dist * 0.00075 * exp(-max(camPos.y, 0.0) / 140.0));
  fog = clamp(max(fog, mist * 0.85), 0.0, 0.97);

  vec2 dxz = normalize(rdn.xz + vec2(1e-5));
  vec2 sxz = normalize(uSunDir.xz + vec2(1e-5));
  float sunAz = dot(dxz, sxz) * 0.5 + 0.5;
  vec3 fc = uFogColor;
  fc += vec3(0.42, 0.12, 0.24) * pow(sunAz, 2.2) * 0.80 * uDusk;
  fc += vec3(0.36, 0.30, 0.34) * pow(sunAz, 12.0) * 0.45 * uDusk;
  fc += vec3(0.09, 0.15, 0.28) * pow(1.0 - sunAz, 1.5) * 0.45 * uDusk;
  fc += vec3(0.30, 0.30, 0.33) * uDay;
  fc *= mix(0.62, 1.0, smoothstep(-0.02, 0.38, rdn.y));
  return mix(col, fc, fog);
}
`;

export const ENV_SHADOW_UNIFORMS = /* glsl */ `
uniform sampler2D uEnvMap;
uniform float uEnvMaxLod;
uniform float uEnvScale;
uniform sampler2D uShadowMap;
uniform mat4 uShadowMatrix;
uniform vec2 uShadowTexel;
uniform float uShadowOn;
uniform float uShadowStrength;
`;

export const ENV_SHADOW_FN = /* glsl */ `
vec3 envSample(vec3 d, float rough){
  return texture2D(uEnvMap, envUV(d), clamp(rough, 0.0, 1.0) * uEnvMaxLod).rgb * uEnvScale;
}
float sampleShadow(vec3 wp, float ndl){
  if (uShadowOn < 0.5) return 1.0;
  vec4 sp = uShadowMatrix * vec4(wp, 1.0);
  vec3 s = sp.xyz / sp.w;
  if (s.x < 0.004 || s.x > 0.996 || s.y < 0.004 || s.y > 0.996 || s.z > 1.0 || s.z < 0.0) return 1.0;
  float bias = 0.0010 + 0.0030 * (1.0 - clamp(ndl, 0.0, 1.0));
  float lit = 0.0;
  for (int i = -1; i <= 1; i++) {
    for (int j = -1; j <= 1; j++) {
      float d = texture2D(uShadowMap, s.xy + vec2(float(i), float(j)) * uShadowTexel).x;
      lit += step(s.z - bias, d);
    }
  }
  lit /= 9.0;
  return mix(1.0, lit, uShadowStrength);
}
`;
