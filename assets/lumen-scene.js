/* トップ冒頭の場面。光る綿毛と、テーマごとのガラスの花を WebGL2 で描く（外部ライブラリなし）。
   光の粒ひとつが公開資料ひとつ。使えない端末では静止画（assets/lumen/poster-*.webp）のままになる。
   呼び出しは assets/lumen-ui.js。 */
(function () {
  'use strict';

  var TAU = Math.PI * 2, DIST = 5.2, ROOT_R = 0.1;

  function mulberry(a) {
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      var t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  function clamp(x, a, b) { return x < a ? a : x > b ? b : x; }
  function smooth(x) { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); }

  /* ---------- シェーダー ---------- */
  var COMMON = `#version 300 es
precision highp float;
precision highp int;
const float PI = 3.14159265, TAU = 6.2831853, D = ${DIST.toFixed(1)}, ROOT_R = ${ROOT_R.toFixed(2)};
uniform vec2 uRes, uC;
uniform float uR, uPx, uT, uBurst, uMorph, uFocus, uAperture;
uniform mat3 uRot;
uniform sampler2D uSeedTex;
vec2 toPx(vec3 p, out float persp) {
  persp = D / max(D - p.z, .35);
  return uC + vec2(p.x, -p.y) * uR * persp;
}
vec4 toClip(vec2 px) { vec2 n = px / uRes * 2. - 1.; return vec4(n.x, -n.y, 0., 1.); }
vec3 arc(vec3 v, vec3 a, vec3 b) {
  vec3 c = cross(a, b); float d = dot(a, b);
  return v * d + cross(c, v) + c * dot(c, v) / (1.001 + d);
}
void basis(vec3 n, out vec3 u, out vec3 v) {
  float s = n.z >= 0. ? 1. : -1., a = -1. / (s + n.z), b = n.x * n.y * a;
  u = vec3(1. + s * n.x * n.x * a, s * b, -s * n.x);
  v = vec3(b, s + n.y * n.y * a, -n.y);
}
/* 1つの綿毛（種）の根元 P と向き U,V,N。付いている間・飛んでいる間・漂う種を同じ式で扱う。 */
void seedFrame(vec4 sd, vec4 rn, out vec3 P, out vec3 U, out vec3 V, out vec3 N, out float size, out float fade) {
  if (rn.w > 1.5) {
    float x = mod(sd.x * 5.5 + uT * (.028 + rn.x * .05) + 55., 11.) - 5.5;
    P = vec3(x, sd.y * 2.1 + sin(uT * .19 + rn.y * TAU) * .2 + cos(uT * .11 + rn.x * 9.) * .12, sd.z * 2.3 - .5);
    N = normalize(vec3(sin(uT * .27 + rn.y * TAU) * .4 + .22, 1., cos(uT * .21 + rn.x * TAU) * .35));
    basis(N, U, V);
    float a = uT * (.12 + rn.z * .2) + rn.y * TAU, c = cos(a), s = sin(a); vec3 u = U;
    U = u * c + V * s; V = V * c - u * s;
    size = .5 + rn.z * .4; fade = smoothstep(5.5, 4.3, abs(x)) * (uR < uPx * 200. ? 1. - uMorph : 1.); return;
  }
  vec3 u0, v0; basis(sd.xyz, u0, v0);
  N = uRot * sd.xyz; U = uRot * u0; V = uRot * v0; P = N * ROOT_R;
  size = .95 + rn.z * .1; fade = 1.;
  float q = clamp((uBurst - rn.x * .13) / .87, 0., 1.);
  float e = sin(PI * pow(q, .56)); e *= e;
  float m = clamp(uMorph * 1.45 - rn.x * .45, 0., 1.);
  float away = e + m;
  if (away > .0005) {
    float a = e * (1.1 + rn.y * 2.6) + m * (.6 + rn.y * 1.6), c = cos(a), s = sin(a);
    mat3 ry = mat3(c, 0., -s, 0., 1., 0., s, 0., c);
    N = ry * N; U = ry * U; V = ry * V;
    P = N * (ROOT_R + e * (.75 + rn.z * 1.7) + m * (.5 + rn.z * 1.2));
    P.y += e * (rn.y - .3) * 1.1 + m * (.25 + rn.y * .5);
    P.x += m * .5;
    vec3 up = normalize(vec3(.25 + sin(rn.y * 40.) * .4, 1., sin(rn.x * 50.) * .4));
    vec3 to = normalize(mix(N, up, min(away, 1.) * .72) + 1e-4);
    U = arc(U, N, to); V = arc(V, N, to); N = to;
    /* 飛んでいる間は光を抑える。細い線が速く動くと、ちらついて見えるため。 */
    fade = (1. - smoothstep(.28, .86, m)) * (1. - .46 * min(away, 1.));
  }
}
vec3 local(vec3 P, vec3 U, vec3 V, vec3 N, float size, vec3 l, vec4 rn) {
  vec3 p = P + (U * l.x + V * l.y + N * l.z) * size;
  float k = l.z * l.z;
  p += vec3(sin(uT * .8 + rn.y * TAU + p.y * 1.7), cos(uT * .63 + rn.x * TAU) * .5, sin(uT * .7 + p.x * 2.)) * .013 * k;
  return p;
}
`;

  var FILAMENT_VS = COMMON + `
layout(location=0) in vec4 aSeed;
layout(location=1) in vec4 aRnd;
layout(location=2) in vec4 aFil;
uniform int uMode; uniform float uSeg, uGain;
out float vSide; out vec3 vCol; out float vBody;
vec3 curve(float t) {
  if (uMode == 1) return vec3(0., 0., mix(.07, .60, t));
  if (uMode == 2) return vec3(0., 0., mix(-.012, .115, t));
  float g = aFil.y * (pow(t, 1.12) - .10 * t * t * t) * (aRnd.w > 1.5 ? 1.3 : 1.), h = .60 + aFil.z * (aRnd.w > 1.5 ? .95 * t - .62 * t * t : 1.32 * t - .42 * t * t);
  float phi = aFil.x + (aFil.w - .5) * .22 * t;
  return vec3(cos(phi) * g, sin(phi) * g, h);
}
void main() {
  float t = float(gl_VertexID >> 1) / uSeg, side = float(gl_VertexID & 1) * 2. - 1.;
  vec3 P, U, V, N; float size, fade; seedFrame(aSeed, aRnd, P, U, V, N, size, fade);
  vec3 a = local(P, U, V, N, size, curve(t), aRnd), b = local(P, U, V, N, size, curve(t + .05), aRnd);
  float pa, pb; vec2 pxA = toPx(a, pa), pxB = toPx(b, pb);
  vec2 dir = pxB - pxA; dir /= max(length(dir), 1e-4);
  vec3 T = normalize(b - a);
  float coc = abs(a.z - uFocus) * uAperture * uPx * (aRnd.w > 1.5 ? .6 : uMode == 2 ? .35 : 1.);
  float fine = clamp(uR / (uPx * 290.), .55, 1.);   /* 小さく描くときは線も細くする */
  float w = uMode == 2 ? uR * pa * size * .0135 * sin(PI * clamp(t * .86 + .1, 0., 1.)) + .25 * uPx
                       : uPx * fine * (uMode == 1 ? .85 : mix(.72, .5, t));
  float full = w + coc;
  vec2 px = pxA + vec2(-dir.y, dir.x) * side * full;
  gl_Position = fade < .004 ? vec4(2., 2., 2., 1.) : toClip(px);
  vSide = side; vBody = uMode == 2 ? 1. : 0.;
  /* 髪の毛と同じ光の当て方。右下の奥から暖かい光、左上の手前から涼しい光。 */
  vec3 Lw = normalize(vec3(.74, -.34, -.36)), Lc = normalize(vec3(-.58, .62, .4)), Hc = normalize(Lc + vec3(0., 0., 1.));
  float sw = sqrt(max(0., 1. - pow(dot(T, Lw), 2.))), sc = sqrt(max(0., 1. - pow(dot(T, Lc), 2.)));
  float sh = pow(sqrt(max(0., 1. - pow(dot(T, Hc), 2.))), 90.);
  float fw = pow(.5 + .5 * dot(N, Lw), 2.4), fc = pow(.5 + .5 * dot(N, Lc), 1.5);
  vec3 cool = vec3(.58, .84, .86), warm = vec3(1., .64, .37);
  vec3 col = cool * (.10 + .62 * fc * sc) + warm * (1.55 * fw * sw) + vec3(1., .98, .94) * sh * (.35 + .9 * fc);
  if (uMode == 1) col = mix(col, vec3(1., .80, .55) * (.35 + fw * 1.3 + fc * .5), .55);
  if (uMode == 2) col = vec3(.74, .37, .13) * (.04 + fw * .60 + fc * .15) * (.45 + .9 * smoothstep(.2, 1., t)) * (aRnd.w > 1.5 ? 2.4 : 1.);
  if (uMode == 0) col *= mix(.72, 1.18, smoothstep(.1, 1., t)) * smoothstep(-.02, .06, t);
  vec4 glow = texelFetch(uSeedTex, ivec2(int(aSeed.w) & 255, 0), 0);
  col += (glow.rgb * 1.6 + .5) * glow.a * 1.5;
  float depth = mix(.3, 1.12, smoothstep(-1.05, .75, a.z));
  if (aRnd.w > 1.5) { depth = uMode == 0 ? 2.1 : uMode == 1 ? 4.2 : 2.2; col = mix(col, vec3(.86, .93, .90) * (.35 + .5 * sh), .45); }
  vCol = col * depth * fade * uGain * (w / full) * mix(1., .8, clamp(coc / (6. * uPx), 0., 1.));
}`;

  var FILAMENT_FS = `#version 300 es
precision highp float;
in float vSide; in vec3 vCol; in float vBody; out vec4 o;
void main() {
  float s = 1. - vSide * vSide;
  float a = mix(s, smoothstep(0., .45, s), vBody);
  float hi = vBody * smoothstep(.25, 0., abs(vSide + .35)) * .8;
  o = vec4(vCol * (a + hi), 1.);
}`;

  var POINT_VS = COMMON + `
layout(location=0) in vec4 aSeed;
layout(location=1) in vec4 aRnd;
layout(location=2) in vec4 aLoc;   /* 局所座標 xyz、資料の番号（粒だけなら -1） */
layout(location=3) in vec4 aOwn;   /* 粒ごとの乱数 */
layout(location=4) in vec4 aTA;    /* 花の上の位置 xyz、明るさ */
layout(location=5) in vec4 aCA;
layout(location=6) in vec4 aTB;
layout(location=7) in vec4 aCB;
uniform vec4 uFlower;              /* 花の中心 xy と高さ（綿毛の半径を1とする）、AからBへの割合 */
uniform float uMix, uReveal, uDust, uDocs, uDot;
uniform sampler2D uDocTex;
out vec3 vCol; out float vSoft;
vec3 onFlower(vec4 t) { return vec3((t.x - .5) * .8 * uFlower.z + uFlower.x, (.5 - t.y) * uFlower.z + uFlower.y, t.z); }
void main() {
  vec3 P, U, V, N; float size, fade; seedFrame(aSeed, aRnd, P, U, V, N, size, fade);
  vec3 a = local(P, U, V, N, size, aLoc.xyz, aRnd);
  bool isDoc = aLoc.w >= 0.;
  float d = clamp(uMorph * 1.5 - aOwn.x * .5, 0., 1.), s = d * d * (3. - 2. * d);
  float x = clamp(uMix * 1.4 - aOwn.y * .4, 0., 1.); x = x * x * (3. - 2. * x);
  vec3 b = mix(onFlower(aTA), onFlower(aTB), x);
  vec4 fc = mix(aCA, aCB, x);
  float turn = sin(PI * s) * (.9 + aOwn.z) + sin(PI * x) * (.5 + aOwn.z * .8);
  vec3 p = mix(a, b, s);
  vec3 swirl = vec3(sin(aOwn.w * TAU + p.y * 2.4 + uT * .5), cos(aOwn.z * TAU + p.x * 2.1 + uT * .4), sin(aOwn.x * TAU + p.x * 1.7));
  p += swirl * turn * .34;
  float cs = cos(turn * .55), sn = sin(turn * .55); p.xz = mat2(cs, -sn, sn, cs) * p.xz;
  p += swirl * .006 * s;
  float persp; vec2 px = toPx(p, persp);
  float coc = abs(p.z - mix(uFocus, 0., s)) * uAperture * uPx;
  float tw = .72 + .28 * sin(uT * (.5 + aOwn.w * .9) + aOwn.z * TAU);
  vec3 col; float sz, al;
  if (isDoc) {
    int id = int(aLoc.w); vec4 doc = texelFetch(uDocTex, ivec2(id & 63, id >> 6), 0);
    float lit = doc.a;                     /* .4 がふだん、1 が選ばれた資料 */
    col = doc.rgb;
    sz = uPx * uDot * mix(2.2, mix(6.6, 3.1, s), smoothstep(.4, 1., lit)) * (.8 + aOwn.y * .5);
    al = mix(.10, .95, smoothstep(.0, .4, lit)) * tw + smoothstep(.4, 1., lit) * mix(1.7, .55, s);
    al *= mix(mix(.34, 1., smoothstep(-.9, .6, p.z)), 1., s) * uDocs;
    vec4 g = texelFetch(uSeedTex, ivec2(int(aSeed.w) & 255, 0), 0); al += g.a * .9;
  } else {
    col = mix(vec3(.92, .95, .90), fc.rgb * 1.25 + .05, smoothstep(.15, .9, s));
    sz = uPx * mix(1.15, 1.75, s) * (.7 + aOwn.y * .8);
    al = mix(.30, .95 * fc.a, s) * (.55 + .45 * tw) * uDust;
    al *= mix(1., .16, uReveal * s) * (1. - .6 * sin(PI * s)) * (1. - .62 * sin(PI * x));
    vec4 g = texelFetch(uSeedTex, ivec2(int(aSeed.w) & 255, 0), 0); al += g.a * mix(.35, .8, s); col = mix(col, g.rgb, g.a * .6);
  }
  al *= 1. - .34 * sin(PI * uBurst);
  float full = sz + coc * 1.5;
  vSoft = clamp(coc / (3. * uPx), 0., 1.);
  gl_PointSize = min(full * 2.6, 110. * uPx);
  vCol = col * al * pow(sz / full, 1.35);
  gl_Position = max(vCol.r, max(vCol.g, vCol.b)) < .002 ? vec4(2., 2., 2., 1.) : toClip(px);
}`;

  var POINT_FS = `#version 300 es
precision highp float;
in vec3 vCol; in float vSoft; out vec4 o;
void main() {
  vec2 c = gl_PointCoord * 2. - 1.; float r = dot(c, c); if (r > 1.) discard;
  float sharp = exp(-r * 7.5) * 1.5 + exp(-r * 2.) * .14 * (1. - r);
  float disc = smoothstep(1., .72, r) * .55;
  o = vec4(vCol * mix(sharp, disc, vSoft), 1.);
}`;

  /* 茎と花托。 */
  var STEM_VS = COMMON + `
uniform vec2 uFoot; uniform float uStem;
out vec2 vUv;
void main() {
  float t = float(gl_VertexID >> 1) / 40., side = float(gl_VertexID & 1) * 2. - 1.;
  vec2 a = vec2(0., -.03), b = vec2(.06, -1.25), c = uFoot;
  vec2 p = mix(mix(a, b, t), mix(b, c, t), t), g = normalize(mix(b - a, c - b, t));
  p.x += sin(uT * .5 + t * 2.) * .008 * t;
  float w = mix(.0165, .027, t); p += vec2(-g.y, g.x) * side * w;
  float persp; vec2 px = toPx(vec3(p, 0.), persp);
  gl_Position = toClip(px); vUv = vec2(side, t);
}`;
  var STEM_FS = `#version 300 es
precision highp float;
in vec2 vUv; uniform float uStem; out vec4 o;
void main() {
  float x = vUv.x, e = 1. - x * x;
  float rim = pow(abs(x), 5.) * smoothstep(1., .9, abs(x));
  float hi = exp(-pow((x + .42) * 7., 2.)) * .9 + exp(-pow((x - .55) * 9., 2.)) * .55;
  vec3 col = mix(vec3(.62, .66, .36), vec3(.34, .60, .48), vUv.y) * e * (.20 + .10 * sin(vUv.y * 34.) * e);
  col += vec3(1., .74, .48) * rim * smoothstep(-.4, 1., x) * 1.1 + vec3(.62, .92, .88) * rim * smoothstep(.4, -1., x) * .7;
  col += vec3(1., .97, .86) * hi * .55;
  o = vec4(col * uStem * smoothstep(1., .35, vUv.y), 1.);
}`;
  var CORE_VS = COMMON + `
out vec2 vUv; uniform float uStem;
void main() {
  vec2 q = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2. - 1.;
  float persp; vec2 px = toPx(vec3(0.), persp); vUv = q;
  gl_Position = toClip(px + q * uR * .128);
}`;
  var CORE_FS = `#version 300 es
precision highp float;
in vec2 vUv; uniform float uStem; uniform mat3 uRot; out vec4 o;
void main() {
  float r = length(vUv); if (r > 1.) discard;
  vec3 n = vec3(vUv.x, -vUv.y, sqrt(1. - r * r)), m = transpose(uRot) * n;
  float g = 1e3; float best = 0.;
  for (int i = 0; i < 90; i++) {
    float y = 1. - (float(i) + .5) / 45., a = float(i) * 2.39996; float s = sqrt(1. - y * y);
    float d = dot(m, vec3(cos(a) * s, y, sin(a) * s)); if (d > best) best = d;
  }
  float cell = smoothstep(.972, .996, best);
  float lw = max(dot(n, normalize(vec3(.7, -.4, .35))), 0.), lc = max(dot(n, normalize(vec3(-.6, .6, .5))), 0.);
  vec3 col = vec3(.50, .22, .07) * (.10 + lw * .75 + lc * .22) * (.35 + cell * 1.1) + vec3(1., .58, .27) * pow(1. - n.z, 3.) * .28;
  o = vec4(col * uStem * smoothstep(1., .9, r), 1.);
}`;

  /* 花の写真（背景を引いて光だけにした画像）を、粒の上に溶かし込む。 */
  var FLOWER_VS = COMMON + `
uniform vec4 uFlower; out vec2 vUv;
void main() {
  vec2 q = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)); vUv = q;
  vec3 p = vec3((q.x - .5) * .8 * uFlower.z + uFlower.x, (.5 - q.y) * uFlower.z + uFlower.y, 0.);
  float persp; gl_Position = toClip(toPx(p, persp));
}`;
  var FLOWER_FS = `#version 300 es
precision highp float;
in vec2 vUv; uniform sampler2D uTex; uniform float uShow, uT, uLight; uniform vec2 uPoint; out vec4 o;
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
void main() {
  float up = 1. - vUv.y, k = up * up;
  vec2 uv = vUv + vec2(sin(uT * .55 + up * 2.2) * .006 * k + sin(uT * .9 + vUv.x * 9. + up * 7.) * .0014 * k, 0.);
  vec3 t = texture(uTex, uv).rgb; t = t * (.34 + .66 * t) * 1.22;
  float n = noise(vUv * 7.) * .6 + noise(vUv * 23.) * .4;
  float cut = uShow * 1.35 - .1, seen = smoothstep(n - .06, n + .22, cut);
  float edge = smoothstep(.0, .5, seen) * (1. - smoothstep(.5, 1., seen));
  float band = exp(-pow((vUv.x * .7 + vUv.y - fract(uT * .055) * 2.6 + .45) * 5., 2.));
  float near = exp(-dot(vUv - uPoint, vUv - uPoint) * 14.) * uLight;
  float lum = dot(t, vec3(.3, .5, .2));
  vec3 c = t * (1. + band * .45 + near * .55) + vec3(1., .86, .66) * edge * lum * 1.5;
  o = vec4(c * seen * .98, 1.);
}`;

  /* 鍵盤や検索から場面へ昇る光。 */
  var SPARK_VS = COMMON + `
layout(location=0) in vec4 aFrom;  /* 画面上の始点 xy（実画素）、開始時刻、乱数 */
layout(location=1) in vec4 aTo;    /* 終点 xy（実画素）、長さ（秒）、大きさ */
layout(location=2) in vec4 aTint;
out vec3 vCol; out float vSoft;
void main() {
  float t = (uT - aFrom.z) / aTo.z;
  if (t <= 0. || t >= 1.) { gl_Position = vec4(2., 2., 2., 1.); gl_PointSize = 1.; vCol = vec3(0.); vSoft = 0.; return; }
  float e = 1. - pow(1. - t, 2.2); vec2 a = aFrom.xy, b = aTo.xy, d = b - a;
  vec2 p = mix(a, b, e) + vec2(-d.y, d.x) * sin(PI * e) * (aFrom.w - .5) * .7;
  p += vec2(sin(t * 9. + aFrom.w * 40.), cos(t * 7. + aFrom.w * 60.)) * 6. * uPx * (1. - e);
  vCol = aTint.rgb * sin(PI * pow(t, .6)) * 1.5; vSoft = 0.;
  gl_PointSize = aTo.w * uPx * (1.2 - .7 * e) * 2.6; gl_Position = toClip(p);
}`;

  var QUAD_VS = `#version 300 es
out vec2 vUv;
void main() { vec2 q = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2)); vUv = q; gl_Position = vec4(q * 2. - 1., 0., 1.); }`;
  var DOWN_FS = `#version 300 es
precision highp float;
in vec2 vUv; uniform sampler2D uTex; uniform vec2 uTexel; uniform float uCut; out vec4 o;
vec3 s(vec2 d) { vec3 c = texture(uTex, vUv + d * uTexel).rgb; if (uCut > 0.) { float l = max(c.r, max(c.g, c.b)); c *= smoothstep(uCut * .4, uCut * 1.6, l); c = min(c, vec3(6.)); } return c; }
void main() {
  vec3 c = s(vec2(0.)) * 4.;
  c += s(vec2(-1., -1.)) + s(vec2(1., -1.)) + s(vec2(-1., 1.)) + s(vec2(1., 1.));
  o = vec4(c / 8., 1.);
}`;
  var UP_FS = `#version 300 es
precision highp float;
in vec2 vUv; uniform sampler2D uTex; uniform vec2 uTexel; uniform float uK; out vec4 o;
void main() {
  vec3 c = vec3(0.);
  c += texture(uTex, vUv + vec2(-2., 0.) * uTexel).rgb + texture(uTex, vUv + vec2(2., 0.) * uTexel).rgb;
  c += texture(uTex, vUv + vec2(0., -2.) * uTexel).rgb + texture(uTex, vUv + vec2(0., 2.) * uTexel).rgb;
  c += 2. * (texture(uTex, vUv + vec2(-1., 1.) * uTexel).rgb + texture(uTex, vUv + vec2(1., 1.) * uTexel).rgb);
  c += 2. * (texture(uTex, vUv + vec2(1., -1.) * uTexel).rgb + texture(uTex, vUv + vec2(-1., -1.) * uTexel).rgb);
  o = vec4(c / 12. * uK, 1.);
}`;
  /* 背景（夜の温室）と、光の合成。 */
  var FINAL_FS = `#version 300 es
precision highp float;
in vec2 vUv; uniform sampler2D uTex, uGlow; uniform vec2 uRes, uC; uniform float uR, uT, uGlowK, uMorph, uPlain, uShade; uniform vec3 uSun; uniform vec3 uTint; out vec4 o;
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
vec3 tone(vec3 c) { return 1. - exp(-c * 1.18); }
void main() {
  vec2 px = vec2(vUv.x, 1. - vUv.y) * uRes; vec3 lightc = texture(uTex, vUv).rgb + texture(uGlow, vUv).rgb * uGlowK;
  if (uPlain > .5) { o = vec4(tone(lightc), 1.); return; }
  vec2 q = px / uRes; float y = q.y;
  vec3 bg = mix(vec3(.012, .078, .102), vec3(.026, .150, .172), smoothstep(-.1, 1.05, y));
  vec2 dc = (px - uC) / uR; float r = length(dc);
  bg += mix(vec3(.018, .100, .112), uTint * .13, uMorph) * exp(-r * r * .42);
  vec2 sun = dc - uSun.xy; sun.x *= .74; float g = exp(-dot(sun, sun) * .40) * (1. - uMorph * .30) * uSun.z;
  bg = mix(bg, vec3(.205, .190, .262), smoothstep(.02, .50, g) * .62);
  bg = mix(bg, vec3(.560, .300, .270), smoothstep(.30, .92, g) * .62);
  bg = mix(bg, vec3(.960, .600, .390), smoothstep(.66, 1.12, g) * .72);
  float ang = atan(sun.y + 2.6, sun.x - 1.5), ray = noise(vec2(ang * 9., uT * .035)) * noise(vec2(ang * 23. + 4., uT * .05));
  bg += vec3(.34, .24, .19) * ray * .20 * exp(-length(sun) * .62);
  bg += (noise(q * vec2(3.2, 2.1) + uT * .012) - .5) * vec3(.006, .016, .018);
  bg *= mix(1., .80, uShade * smoothstep(.60, .05, q.x));
  vec3 c = bg + tone(lightc) * (1. - bg * .55);
  float vg = length((q - vec2(.56, .5)) * vec2(1.05, 1.1)); c *= 1. - .30 * smoothstep(.45, 1.0, vg);
  c += (hash(px + 7.) + hash(px * 1.7 + 3.) - 1.) / 255. * 1.4;
  o = vec4(c, 1.);
}`;

  /* ---------- WebGL の下回り ---------- */
  function makeProgram(gl, vs, fs) {
    var p = gl.createProgram();
    [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]].forEach(function (x) {
      var s = gl.createShader(x[0]); gl.shaderSource(s, x[1]); gl.compileShader(s); gl.attachShader(p, s);
      p.shaders = (p.shaders || []).concat(s);
    });
    gl.linkProgram(p);
    return p;
  }
  function finish(gl, p) {
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      throw new Error((gl.getProgramInfoLog(p) || '') + p.shaders.map(function (s) { return gl.getShaderInfoLog(s); }).join('\n'));
    }
    p.u = {};
    var n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (var i = 0; i < n; i++) { var name = gl.getActiveUniform(p, i).name; p.u[name] = gl.getUniformLocation(p, name); }
  }

  /* ---------- 形 ---------- */
  function buildShape(q, docs) {
    var rnd = mulberry(20261223), seeds = [], golden = Math.PI * (3 - Math.sqrt(5)), i, k;
    var want = q.seeds, total = Math.ceil(want * 1.02);
    for (i = 0; i < total && seeds.length < want; i++) {
      var y = 1 - (i + 0.5) / total * 2, r = Math.sqrt(1 - y * y), a = i * golden;
      if (y < -0.955) continue;                                   // 茎が付く場所
      var j = 0.045, d = [Math.cos(a) * r + (rnd() - 0.5) * j, y + (rnd() - 0.5) * j, Math.sin(a) * r + (rnd() - 0.5) * j];
      var l = Math.hypot(d[0], d[1], d[2]);
      seeds.push({ d: [d[0] / l, d[1] / l, d[2] / l], r: [rnd(), rnd(), rnd(), 0] });
    }
    var attached = seeds.length;
    for (i = 0; i < q.free; i++) seeds.push({ d: [rnd() * 2 - 1, rnd() * 2 - 1, rnd() * 2 - 1], r: [rnd(), rnd(), rnd(), 2] });
    // 種を先に並べると描く本数を減らしても全体が均等に薄くなる。
    var fil = new Float32Array(seeds.length * q.hairs * 12), o = 0, hairs = [];
    seeds.forEach(function (s, si) { hairs[si] = []; });
    for (k = 0; k < q.hairs; k++) {
      var kk = (k * 7) % q.hairs;
      for (i = 0; i < seeds.length; i++) {
        var s = seeds[i], phi = (kk + rnd() * 0.7) / q.hairs * TAU, spread = 0.215 + rnd() * 0.06, lift = 0.185 + rnd() * 0.065, w = rnd();
        hairs[i].push([phi, spread, lift, w]);
        fil.set([s.d[0], s.d[1], s.d[2], i, s.r[0], s.r[1], s.r[2], s.r[3], phi, spread, lift, w], o); o += 12;
      }
    }
    var one = new Float32Array(seeds.length * 12);
    seeds.forEach(function (s, si) { one.set([s.d[0], s.d[1], s.d[2], si, s.r[0], s.r[1], s.r[2], s.r[3], 0, 0, 0, 0], si * 12); });
    // 粒：先に資料、そのあとに飾りの粒。
    var n = docs + q.dust, pt = new Float32Array(n * 16);
    for (i = 0; i < n; i++) {
      var doc = i < docs, si2 = doc ? i % attached : Math.floor(rnd() * attached), sd = seeds[si2], h, t;
      if (doc) { h = hairs[si2][Math.floor(i / attached) * 3 % q.hairs]; t = 0.97; } else { h = hairs[si2][Math.floor(rnd() * q.hairs)]; t = 0.08 + Math.pow(rnd(), 0.6) * 0.9; }
      var ph = h[0] + (h[3] - 0.5) * 0.22 * t, g = h[1] * (Math.pow(t, 1.12) - 0.10 * t * t * t), hh = 0.60 + h[2] * (1.32 * t - 0.42 * t * t);
      pt.set([sd.d[0], sd.d[1], sd.d[2], si2, sd.r[0], sd.r[1], sd.r[2], sd.r[3], Math.cos(ph) * g, Math.sin(ph) * g, hh, doc ? i : -1, rnd(), rnd(), rnd(), rnd()], i * 16);
    }
    return { seeds: seeds, attached: attached, fil: fil, one: one, pt: pt, points: n, docs: docs };
  }

  var QUALITY = {
    high: { seeds: 196, free: 16, hairs: 34, seg: 9, dust: 15000, scale: 1.75, levels: 5 },
    mid: { seeds: 170, free: 12, hairs: 28, seg: 8, dust: 10000, scale: 1.5, levels: 4 },
    low: { seeds: 132, free: 8, hairs: 22, seg: 6, dust: 6000, scale: 1.25, levels: 4 }
  };
  var ATTR = { loc: [4, 4, 4], size: 12 };

  function create(canvas, opt) {
    opt = opt || {};
    var gl = canvas.getContext('webgl2', { alpha: false, antialias: false, depth: false, stencil: false, powerPreference: 'default',
      failIfMajorPerformanceCaveat: opt.anyDevice ? false : true, preserveDrawingBuffer: !!opt.keep });
    if (!gl) return null;
    var hdr = gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float');
    var background = gl.getExtension('KHR_parallel_shader_compile');
    var q = Object.assign({}, QUALITY[opt.quality] || QUALITY.high), shape = null, progs = {}, bufs = {}, vaos = {}, tex = {}, fbo = null, ready = false, lost = false;
    if (opt.scale) q.scale = opt.scale;
    var nDocs = opt.docs || 2400;
    var view = { w: 1, h: 1, dpr: 1, x: 0.5, y: 0.5, r: 1, fx: 0, fy: 0, fh: 2, footX: -0.5, footY: -2.4, sunX: 1, sunY: 1.55, sunK: 1 };
    var S = {
      t: 0, yaw: 0.4, pitch: 0.16, vyaw: 0, vpitch: 0, px: 0, py: 0, tx: 0, ty: 0, spin: 1, hold: false, drag: false,
      burst: 0, bursting: false, morph: 0, morphTo: 0, mix: 0, mixing: false, reveal: 0, revealTo: 0, revealB: 0, slug: '', next: null,
      tint: [0.6, 0.8, 0.8], tintTo: [0.6, 0.8, 0.8], intro: opt.intro === false ? 1 : 0, light: 0, lx: 0.5, ly: 0.4, gain: 1
    };
    var seedGlow = new Float32Array(256 * 4), seedBytes = new Uint8Array(256 * 4), glowAlive = false;
    var docRows = Math.ceil(nDocs / 64), docNow = new Float32Array(nDocs), docTo = new Float32Array(nDocs), docRgb = new Uint8Array(nDocs * 3), docBytes = new Uint8Array(64 * docRows * 4), docDirty = true;
    docNow.fill(0.4); docTo.fill(0.4); docRgb.fill(235);
    var sparkAt = 0, SPARKS = 240, sparkData = new Float32Array(SPARKS * 12);
    var flowers = {}, targets = null, pending = null;
    var rot = new Float32Array(9);

    function texture(w, h, internal, format, type, filter, data) {
      var t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, internal, w, h, 0, format, type, data || null);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    }
    function target(w, h) {
      var t = hdr ? texture(w, h, gl.RGBA16F, gl.RGBA, gl.HALF_FLOAT, gl.LINEAR) : texture(w, h, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, gl.LINEAR);
      var f = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, f);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
      return { t: t, f: f, w: w, h: h };
    }
    function instanced(buffer, stride, sizes) {
      var v = gl.createVertexArray(); gl.bindVertexArray(v); gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      var off = 0;
      sizes.forEach(function (n, i) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, stride * 4, off * 4); gl.vertexAttribDivisor(i, 1); off += n; });
      gl.bindVertexArray(null); return v;
    }
    function upload(data, usage) { var b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, usage || gl.STATIC_DRAW); return b; }

    /* 準備は小さな段に分ける。1段ごとに画面の操作へ順番を返す。 */
    var steps = [
      function () {
        progs.fil = makeProgram(gl, FILAMENT_VS, FILAMENT_FS); progs.point = makeProgram(gl, POINT_VS, POINT_FS);
        progs.stem = makeProgram(gl, STEM_VS, STEM_FS); progs.core = makeProgram(gl, CORE_VS, CORE_FS);
        progs.flower = makeProgram(gl, FLOWER_VS, FLOWER_FS); progs.spark = makeProgram(gl, SPARK_VS, POINT_FS);
        progs.down = makeProgram(gl, QUAD_VS, DOWN_FS); progs.up = makeProgram(gl, QUAD_VS, UP_FS); progs.final = makeProgram(gl, QUAD_VS, FINAL_FS);
      },
      function () { shape = buildShape(q, nDocs); },
      function () {
        bufs.fil = upload(shape.fil); bufs.one = upload(shape.one); shape.fil = null;
        vaos.fil = instanced(bufs.fil, 12, ATTR.loc); vaos.one = instanced(bufs.one, 12, ATTR.loc);
      },
      function () {
        bufs.pt = upload(shape.pt); bufs.ta = gl.createBuffer(); bufs.tb = gl.createBuffer();
        targets = { a: new Float32Array(shape.points * 5), b: null };
        [bufs.ta, bufs.tb].forEach(function (b) { gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, shape.points * 20, gl.DYNAMIC_DRAW); });
        vaos.pt = gl.createVertexArray(); gl.bindVertexArray(vaos.pt); gl.bindBuffer(gl.ARRAY_BUFFER, bufs.pt);
        for (var i = 0; i < 4; i++) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 4, gl.FLOAT, false, 64, i * 16); }
        bindTargets();
        bufs.spark = upload(sparkData, gl.DYNAMIC_DRAW);
        vaos.spark = gl.createVertexArray(); gl.bindVertexArray(vaos.spark); gl.bindBuffer(gl.ARRAY_BUFFER, bufs.spark);
        for (i = 0; i < 3; i++) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 4, gl.FLOAT, false, 48, i * 16); }
        vaos.none = gl.createVertexArray(); gl.bindVertexArray(null);
        tex.seed = texture(256, 1, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, gl.NEAREST, seedBytes);
        tex.doc = texture(64, docRows, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, gl.NEAREST, docBytes);
        tex.black = texture(1, 1, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, gl.LINEAR, new Uint8Array(4));
      },
    ];
    ['fil', 'point', 'stem', 'core', 'flower', 'spark', 'down', 'up', 'final'].forEach(function (k) { steps.push(function () { finish(gl, progs[k]); }); });
    steps.push(function () { ready = true; resize(); });
    function bindTargets() {
      gl.bindVertexArray(vaos.pt);
      [bufs.ta, bufs.tb].forEach(function (b, i) {
        gl.bindBuffer(gl.ARRAY_BUFFER, b);
        gl.enableVertexAttribArray(4 + i * 2); gl.vertexAttribPointer(4 + i * 2, 4, gl.FLOAT, false, 20, 0);
        gl.enableVertexAttribArray(5 + i * 2); gl.vertexAttribPointer(5 + i * 2, 4, gl.UNSIGNED_BYTE, true, 20, 16);
      });
      gl.bindVertexArray(null);
    }
    /* 計算式の準備は裏で進む。済んでいないうちに結果を聞くと画面が止まるので、済むまで間をおいて確かめる。 */
    function compiled() {
      return new Promise(function (ok) {
        var from = performance.now();
        (function look() {
          var done = !background || lost || performance.now() - from > 8000 || Object.keys(progs).every(function (k) { return gl.getProgramParameter(progs[k], background.COMPLETION_STATUS_KHR); });
          if (done) ok(); else setTimeout(look, 50);
        }());
      });
    }
    function prepare() {
      if (opt.sync) { steps.forEach(function (f) { f(); }); return Promise.resolve(); }
      return steps.reduce(function (p, f, i) {
        return p.then(function () { return new Promise(function (ok) { (window.requestIdleCallback || function (g) { return setTimeout(g, 16); })(ok, { timeout: 400 }); }); }).then(i === 4 ? compiled : null).then(f);
      }, Promise.resolve());
    }

    function resize() {
      if (!ready) return;
      var s = Math.min(view.dpr, q.scale), w = Math.max(2, Math.round(view.w * s)), h = Math.max(2, Math.round(view.h * s));
      if (fbo && fbo.w === w && fbo.h === h) return;
      if (fbo) { gl.deleteTexture(fbo.main.t); gl.deleteFramebuffer(fbo.main.f); fbo.chain.forEach(function (c) { gl.deleteTexture(c.t); gl.deleteFramebuffer(c.f); }); }
      canvas.width = w; canvas.height = h;
      fbo = { w: w, h: h, s: s, main: target(w, h), chain: [] };
      var cw = w, ch = h;
      for (var i = 0; i < q.levels; i++) { cw = Math.max(2, cw >> 1); ch = Math.max(2, ch >> 1); fbo.chain.push(target(cw, ch)); }
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }

    function rotation() {
      var y = S.yaw + S.px * 0.22, x = S.pitch + S.py * 0.16, cy = Math.cos(y), sy = Math.sin(y), cx = Math.cos(x), sx = Math.sin(x);
      // 列優先。先に Y、次に X を回す。
      rot[0] = cy; rot[1] = sx * sy; rot[2] = -cx * sy; rot[3] = 0; rot[4] = cx; rot[5] = sx; rot[6] = sy; rot[7] = -sx * cy; rot[8] = cx * cy;
    }
    function common(p) {
      gl.useProgram(p); var u = p.u, s = fbo.s;
      if (u.uRes) gl.uniform2f(u.uRes, fbo.w, fbo.h);
      if (u.uC) gl.uniform2f(u.uC, view.x * s, view.y * s);
      if (u.uR) gl.uniform1f(u.uR, view.r * s * (0.9 + 0.1 * smooth(S.intro)));
      if (u.uPx) gl.uniform1f(u.uPx, s); if (u.uT) gl.uniform1f(u.uT, S.t);
      if (u.uBurst) gl.uniform1f(u.uBurst, S.burst); if (u.uMorph) gl.uniform1f(u.uMorph, S.morph);
      if (u.uFocus) gl.uniform1f(u.uFocus, 0.42); if (u.uAperture) gl.uniform1f(u.uAperture, clamp(view.r / 300, 0.45, 1.15) * 2.1);
      if (u.uRot) gl.uniformMatrix3fv(u.uRot, false, rot);
      if (u.uSeedTex) { gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, tex.seed); gl.uniform1i(u.uSeedTex, 1); }
      if (u.uFlower) gl.uniform4f(u.uFlower, (view.fx - view.x) / view.r, (view.y - view.fy) / view.r, view.fh / view.r, 0);
      return u;
    }
    function drawScene() {
      var show = smooth(S.intro), u;
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo.main.f); gl.viewport(0, 0, fbo.w, fbo.h);
      gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
      var stem = (1 - smooth(S.morph * 1.6)) * show * (1 - 0.5 * Math.sin(Math.PI * S.burst));
      if (stem > 0.01) {
        gl.bindVertexArray(vaos.none);
        u = common(progs.stem); gl.uniform1f(u.uStem, stem); gl.uniform2f(u.uFoot, view.footX, view.footY); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 82);
        u = common(progs.core); gl.uniform1f(u.uStem, stem); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }
      u = common(progs.fil);
      var thin = q.hairs / 34, count = Math.floor(shape.seeds.length * q.hairs * q.draw);
      {  // 実と柄。花になっている間も、漂う種の分は描く（付いていた種は fade で消えている）
        gl.bindVertexArray(vaos.one);
        gl.uniform1i(u.uMode, 2); gl.uniform1f(u.uSeg, 4); gl.uniform1f(u.uGain, 0.85 * show); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 10, shape.seeds.length);
        gl.uniform1i(u.uMode, 1); gl.uniform1f(u.uSeg, 3); gl.uniform1f(u.uGain, 0.34 * show); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 8, shape.seeds.length);
      }
      gl.bindVertexArray(vaos.fil);
      gl.uniform1i(u.uMode, 0); gl.uniform1f(u.uSeg, q.seg); gl.uniform1f(u.uGain, 0.40 / Math.sqrt(thin * q.draw) * show * S.gain); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, (q.seg + 1) * 2, count);
      // 花の写真
      if (S.morph > 0.3 && (S.reveal > 0.003 || S.revealB > 0.003)) {
        gl.bindVertexArray(vaos.none); u = common(progs.flower);
        gl.uniform1f(u.uLight, S.light); gl.uniform2f(u.uPoint, S.lx, S.ly); gl.uniform1i(u.uTex, 0); gl.activeTexture(gl.TEXTURE0);
        var a = flowers[S.slug], b = S.next && flowers[S.next];
        if (a && a.tex && S.reveal > 0.003) { gl.bindTexture(gl.TEXTURE_2D, a.tex); gl.uniform1f(u.uShow, S.reveal); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }
        if (b && b.tex && S.revealB > 0.003) { gl.bindTexture(gl.TEXTURE_2D, b.tex); gl.uniform1f(u.uShow, S.revealB); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }
      }
      // 粒
      u = common(progs.point); gl.bindVertexArray(vaos.pt);
      gl.uniform1f(u.uMix, S.mix); gl.uniform1f(u.uReveal, Math.max(S.reveal, S.revealB)); gl.uniform1f(u.uDust, show * 0.9); gl.uniform1f(u.uDocs, show); gl.uniform1f(u.uDot, clamp(0.1 + view.r / 310, 0.5, 1.05));
      gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, tex.doc); gl.uniform1i(u.uDocTex, 2);
      gl.drawArrays(gl.POINTS, 0, shape.docs + Math.floor((shape.points - shape.docs) * q.draw));
      u = common(progs.spark); gl.bindVertexArray(vaos.spark); gl.drawArrays(gl.POINTS, 0, SPARKS);
      gl.disable(gl.BLEND);
    }
    function pass(p, to, from, w, h, fn) {
      gl.useProgram(p); gl.bindFramebuffer(gl.FRAMEBUFFER, to ? to.f : null); gl.viewport(0, 0, w, h);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, from.t || from); gl.uniform1i(p.u.uTex, 0); fn(p.u); gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    function drawPost() {
      gl.bindVertexArray(vaos.none);
      var src = fbo.main, i, c = fbo.chain;
      for (i = 0; i < c.length; i++) { (function (from, to, first) { pass(progs.down, to, from, to.w, to.h, function (u) { gl.uniform2f(u.uTexel, 1 / from.w, 1 / from.h); gl.uniform1f(u.uCut, first ? (hdr ? 0.55 : 0.4) : 0); }); }(src, c[i], i === 0)); src = c[i]; }
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
      for (i = c.length - 1; i > 0; i--) { (function (from, to) { pass(progs.up, to, from, to.w, to.h, function (u) { gl.uniform2f(u.uTexel, 1 / from.w, 1 / from.h); gl.uniform1f(u.uK, 0.86); }); }(c[i], c[i - 1])); }
      gl.disable(gl.BLEND);
      gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D, c[0].t);
      pass(progs.final, null, fbo.main, fbo.w, fbo.h, function (u) {
        gl.uniform1i(u.uGlow, 3); gl.uniform2f(u.uRes, fbo.w, fbo.h); gl.uniform2f(u.uC, view.x * fbo.s, view.y * fbo.s); gl.uniform1f(u.uR, view.r * fbo.s);
        gl.uniform1f(u.uT, S.t); gl.uniform1f(u.uGlowK, 0.34); gl.uniform1f(u.uMorph, smooth(S.morph)); gl.uniform1f(u.uPlain, opt.plain ? 1 : 0);
        gl.uniform1f(u.uShade, view.w > 900 ? 1 : 0); gl.uniform3fv(u.uTint, S.tint); gl.uniform3f(u.uSun, view.sunX, view.sunY, view.sunK);
      });
    }

    /* ---------- 花の画像と、粒の行き先 ---------- */
    function loadFlower(slug) {
      if (flowers[slug]) return flowers[slug].wait;
      var f = flowers[slug] = {};
      f.wait = new Promise(function (ok, ng) { var img = new Image(); img.decoding = 'async'; img.onload = function () { ok(img); }; img.onerror = function () { delete flowers[slug]; ng(new Error('flower')); }; img.src = opt.flower(slug); })
        .then(function (img) { return (img.decode ? img.decode().catch(function () {}) : Promise.resolve()).then(function () { return img; }); })
        .then(function (img) {
          // 明るい所ほど多く選ぶための表。
          var w = 200, h = 250, c = document.createElement('canvas'); c.width = w; c.height = h;
          var g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0, w, h);
          var d = g.getImageData(0, 0, w, h).data, cdf = new Float32Array(w * h), sum = 0, col = [0, 0, 0], cs = 0;
          for (var i = 0; i < w * h; i++) {
            var r = d[i * 4], gg = d[i * 4 + 1], b = d[i * 4 + 2], l = (r * 0.4 + gg * 0.42 + b * 0.3) / 255, e = 0;
            if (i % w && i >= w) e = (Math.abs(r - d[(i - 1) * 4]) + Math.abs(gg - d[(i - w) * 4 + 1]) + Math.abs(b - d[(i - 1) * 4 + 2])) / 255;
            var k = l < 0.03 ? 0 : 0.25 * l + l * l * 0.8 + e * 0.9; sum += k; cdf[i] = sum;
            var sat = Math.max(r, gg, b) - Math.min(r, gg, b); col[0] += r * sat; col[1] += gg * sat; col[2] += b * sat; cs += sat * 255;
          }
          f.w = w; f.h = h; f.data = d; f.cdf = cdf; f.sum = sum; f.tint = cs ? [col[0] / cs, col[1] / cs, col[2] / cs] : [0.7, 0.8, 0.8];
          f.tex = texture(1, 1, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, gl.LINEAR, new Uint8Array(4));
          gl.bindTexture(gl.TEXTURE_2D, f.tex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, img);
          gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
          return f;
        });
      return f.wait;
    }
    function spot(f, r) { var lo = 0, hi = f.cdf.length - 1, v = r * f.sum; while (lo < hi) { var m = lo + hi >> 1; if (f.cdf[m] < v) lo = m + 1; else hi = m; } return lo; }
    /* 粒ごとの行き先。member があれば、そのテーマの資料は花の上、ほかの資料は花のまわりへ。 */
    function aim(f, member, seed) {
      var rnd = mulberry(seed), n = shape.points, out = new Float32Array(n * 5), bytes = new Uint8Array(out.buffer);
      for (var i = 0; i < n; i++) {
        var o = i * 5, on = i >= shape.docs || !member || member[i];
        if (on) {
          var k = spot(f, rnd()), x = k % f.w, y = (k / f.w) | 0;
          out[o] = (x + rnd()) / f.w; out[o + 1] = (y + rnd()) / f.h; out[o + 2] = (rnd() - 0.5) * 0.12; out[o + 3] = 1;
          bytes[o * 4 + 16] = f.data[k * 4]; bytes[o * 4 + 17] = f.data[k * 4 + 1]; bytes[o * 4 + 18] = f.data[k * 4 + 2]; bytes[o * 4 + 19] = 255;
        } else {
          var a = rnd() * TAU, r = 0.42 + Math.pow(rnd(), 0.7) * 0.75;
          out[o] = 0.5 + Math.cos(a) * r * (Math.cos(a) < 0 ? 0.78 : 1.35);  // 左は見出しがあるので広げない
          out[o + 1] = 0.45 + Math.sin(a) * r * 0.8; out[o + 2] = (rnd() - 0.6) * 1.6; out[o + 3] = 0;
          bytes[o * 4 + 16] = bytes[o * 4 + 17] = bytes[o * 4 + 18] = 200; bytes[o * 4 + 19] = 255;
        }
      }
      return out;
    }
    function put(buffer, data) { gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW); }

    function bloom(slug, member) {
      pending = slug || null;
      if (!slug) { S.morphTo = 0; S.revealTo = 0; S.tintTo = [0.6, 0.8, 0.8]; wake(); return Promise.resolve(true); }
      return loadFlower(slug).then(function (f) {
        if (pending !== slug || !ready || lost) return false;
        var data = aim(f, member, slug.length * 977 + slug.charCodeAt(0));
        if (S.mixing) { endMix(); }
        if (S.morph < 0.02 || !S.slug) { targets.a = data; put(bufs.ta, data); S.slug = slug; S.reveal = 0; }
        else if (S.slug === slug) { targets.a = data; put(bufs.ta, data); }
        else { targets.b = data; put(bufs.tb, data); S.next = slug; S.mix = 0; S.mixing = true; S.revealB = 0; }
        S.morphTo = 1; S.revealTo = 1; S.tintTo = f.tint; wake(); return true;
      });
    }
    function endMix() {
      if (targets.b) { targets.a = targets.b; put(bufs.ta, targets.a); targets.b = null; }
      if (S.next) S.slug = S.next; S.next = null; S.mix = 0; S.mixing = false; S.reveal = S.revealB; S.revealB = 0;
    }

    /* ---------- 時間を進める ---------- */
    function near(a, b, dt, rate) { var k = 1 - Math.exp(-dt * rate); return Math.abs(b - a) < 0.0006 ? b : a + (b - a) * k; }
    function step(dt) {
      S.t += dt; if (S.intro < 1) S.intro = Math.min(1, S.intro + dt / 1.6);
      if (!S.manual) S.spin += ((S.hold ? 0 : 1) - S.spin) * Math.min(1, dt * 7);
      if (!S.drag) { S.yaw += dt * 0.075 * S.spin * smooth((S.t - 0.9) / 2.6) * (1 + 2.2 * Math.sin(Math.PI * S.burst)) + S.vyaw * dt; S.pitch += S.vpitch * dt + (0.16 - S.pitch) * Math.min(1, dt * 0.35); S.vyaw *= Math.exp(-dt * 1.6); S.vpitch *= Math.exp(-dt * 2.2); }
      S.px = near(S.px, S.tx, dt, 2.6); S.py = near(S.py, S.ty, dt, 2.6); S.light = near(S.light, S.tx || S.ty ? 1 : 0, dt, 3);
      if (S.bursting) { S.burst += dt / 5.2; if (S.burst >= 1) { S.burst = 0; S.bursting = false; } }
      var going = S.morphTo > S.morph;
      if (S.morph !== S.morphTo) S.morph = clamp(S.morph + (going ? 1 : -1) * dt / (going ? 1.9 : 1.7), 0, 1);
      if (S.mixing) { S.mix = Math.min(1, S.mix + dt / 1.7); S.reveal = Math.max(0, S.reveal - dt / 0.55); if (S.mix > 0.62) S.revealB = Math.min(1, S.revealB + dt / 1.1); if (S.mix >= 1 && S.revealB >= 1) endMix(); }
      else if (S.revealTo > 0) { if (S.morph > 0.72) S.reveal = Math.min(1, S.reveal + dt / 1.25); }
      else S.reveal = Math.max(0, S.reveal - dt / 0.5);
      if (S.morph === 0 && S.morphTo === 0) { S.slug = ''; S.reveal = 0; }
      for (var i = 0; i < 3; i++) S.tint[i] = near(S.tint[i], S.tintTo[i], dt, 2.4);
      if (glowAlive) {
        var alive = false, k = Math.exp(-dt * 1.55);
        for (i = 0; i < 256; i++) { var v = seedGlow[i * 4 + 3]; if (v > 0) { v *= k; if (v < 0.006) v = 0; else alive = true; seedGlow[i * 4 + 3] = v; } seedBytes[i * 4 + 3] = v * 255; }
        glowAlive = alive; gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, tex.seed); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 256, 1, gl.RGBA, gl.UNSIGNED_BYTE, seedBytes);
      }
      if (docDirty) {
        var moving = false, f = 1 - Math.exp(-dt * 6);
        for (i = 0; i < nDocs; i++) { var d = docTo[i] - docNow[i]; if (Math.abs(d) > 0.004) { docNow[i] += d * f; moving = true; } else docNow[i] = docTo[i]; docBytes[i * 4] = docRgb[i * 3]; docBytes[i * 4 + 1] = docRgb[i * 3 + 1]; docBytes[i * 4 + 2] = docRgb[i * 3 + 2]; docBytes[i * 4 + 3] = docNow[i] * 255; }
        docDirty = moving; gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, tex.doc); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 64, docRows, gl.RGBA, gl.UNSIGNED_BYTE, docBytes);
      }
    }
    function render(dt) { if (!ready || lost) return; step(dt); rotation(); drawScene(); drawPost(); }

    /* ---------- 動かす・止める ---------- */
    var raf = 0, last = 0, slow = 0, seen = 0, busy = 0; q.draw = 1;
    function tick(now) {
      raf = requestAnimationFrame(tick);
      var dt = last ? Math.min((now - last) / 1000, 0.05) : 0.016, real = last ? now - last : 16; last = now;
      render(dt);
      // 重い端末では、線と粒を減らし、解像度を下げる。
      seen++; busy += real; if (seen === 45) { var avg = busy / seen; seen = busy = 0; slow = avg > 24 ? slow + 1 : avg < 18 ? Math.max(0, slow - 1) : slow; if (slow >= 2) { slow = 0; if (q.draw > 0.55) q.draw = q.draw > 0.8 ? 0.7 : 0.5; else if (q.scale > 0.8) { q.scale = Math.max(0.75, Math.min(q.scale, view.dpr) * 0.8); resize(); } else if (opt.onSlow) opt.onSlow(avg); } }
    }
    function start() { if (!raf && ready && !lost && !opt.still) { last = 0; raf = requestAnimationFrame(tick); } }
    function stop() { if (raf) cancelAnimationFrame(raf); raf = 0; }
    /* 止めている間の変化は、途中を見せずに結果だけを描く。 */
    function wake() { if (raf || !ready || S.manual) return; S.intro = 1; S.morph = S.morphTo; if (S.mixing) { S.revealB = 1; endMix(); } S.reveal = S.revealTo; S.px = S.tx = 0; S.py = S.ty = 0; S.burst = 0; S.bursting = false; for (var i = 0; i < nDocs; i++) docNow[i] = docTo[i]; docDirty = true; render(0); }

    canvas.addEventListener('webglcontextlost', function (e) { e.preventDefault(); lost = true; stop(); if (opt.onLost) opt.onLost(); });

    function place(i) {
      var p = shape.pt, o = i * 16, nx = p[o], ny = p[o + 1], nz = p[o + 2], s = nz >= 0 ? 1 : -1, a = -1 / (s + nz), b = nx * ny * a;
      var u = [1 + s * nx * nx * a, s * b, -s * nx], v = [b, s + ny * ny * a, -ny], size = 0.95 + p[o + 6] * 0.1, x, y, z;
      if (S.morph > 0.6 && targets) {
        var t = targets.a, k = i * 5, H = view.fh / view.r;
        x = (t[k] - 0.5) * 0.8 * H + (view.fx - view.x) / view.r; y = (0.5 - t[k + 1]) * H + (view.y - view.fy) / view.r; z = t[k + 2];
      } else {
        var lx = p[o + 8] * size, ly = p[o + 9] * size, lz = ROOT_R + p[o + 10] * size;
        var ox = u[0] * lx + v[0] * ly + nx * lz, oy = u[1] * lx + v[1] * ly + ny * lz, oz = u[2] * lx + v[2] * ly + nz * lz;
        x = rot[0] * ox + rot[3] * oy + rot[6] * oz; y = rot[1] * ox + rot[4] * oy + rot[7] * oz; z = rot[2] * ox + rot[5] * oy + rot[8] * oz;
      }
      var persp = DIST / (DIST - z);
      return [view.x + x * view.r * persp, view.y - y * view.r * persp, z];
    }

    return {
      prepare: prepare, start: start, stop: stop, frame: render, state: S, view: view, quality: q,
      layout: function (v) { Object.assign(view, v); resize(); if (!raf && ready) render(0); },
      bloom: bloom, preload: function (slug) { return loadFlower(slug).catch(function () {}); },
      burst: function () { if (!S.bursting) { S.bursting = true; S.burst = 0; wake(); } },
      pointer: function (x, y) { S.tx = x; S.ty = y; },
      lightAt: function (x, y) { S.lx = (x - view.fx) / (view.fh * 0.8) + 0.5; S.ly = (y - view.fy) / view.fh + 0.5; },
      grab: function (on) { S.drag = on; },
      hold: function (on) { S.hold = on; },   // 札を出している間は、指した光が逃げないように回転を止める
      turn: function (dx, dy, dt) { var a = dx / view.r * 0.9, b = dy / view.r * 0.7; S.yaw += a; S.pitch = clamp(S.pitch + b, -0.9, 0.9); if (dt > 0) { S.vyaw = clamp(a / dt, -5, 5); S.vpitch = clamp(b / dt, -3, 3); } if (!raf) render(0); },
      pulse: function (seed, power, rgb) { seed = ((seed % shape.attached) + shape.attached) % shape.attached; var o = seed * 4; rgb = rgb || [255, 225, 180]; seedGlow[o + 3] = Math.max(seedGlow[o + 3], power); seedBytes[o] = rgb[0]; seedBytes[o + 1] = rgb[1]; seedBytes[o + 2] = rgb[2]; glowAlive = true; },
      seeds: function () { return shape ? shape.attached : 0; },
      setKinds: function (rgbs) { docRgb.set(rgbs.subarray(0, nDocs * 3)); docDirty = true; if (!raf) render(0); },
      /* levels は資料ごとの明るさ（0〜1）。null で元に戻す。 */
      highlight: function (levels) { if (levels) docTo.set(levels.subarray ? levels.subarray(0, nDocs) : levels); else docTo.fill(0.4); docDirty = true; if (!raf) wake(); },
      spark: function (x, y, rgb, count) {
        var s = fbo ? fbo.s : 1, first = sparkAt;
        for (var i = 0; i < count; i++) {
          var k = sparkAt; sparkAt = (sparkAt + 1) % SPARKS; var a = Math.random() * TAU, r = Math.random() * 0.35 * view.r;
          sparkData.set([(x + (Math.random() - 0.5) * 26) * s, (y + (Math.random() - 0.5) * 14) * s, S.t + Math.random() * 0.35, Math.random(), (view.x + Math.cos(a) * r) * s, (view.y + Math.sin(a) * r) * s, 0.9 + Math.random() * 0.8, 2.2 + Math.random() * 3.4, rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, 1], k * 12);
        }
        gl.bindBuffer(gl.ARRAY_BUFFER, bufs.spark); gl.bufferSubData(gl.ARRAY_BUFFER, 0, sparkData); return first;
      },
      pick: function (x, y, reach, allow) {
        if (!ready || !shape || S.bursting || (S.morph !== S.morphTo) || S.mixing) return -1;
        var best = -1, bd = reach * reach; rotation();
        for (var i = 0; i < nDocs; i++) { if (allow && !allow[i]) continue; var p = place(i); if (S.morph < 0.5 && p[2] < -0.1) continue; var d = (p[0] - x) * (p[0] - x) + (p[1] - y) * (p[1] - y); if (d < bd) { bd = d; best = i; } }
        return best;
      },
      where: function (i) { rotation(); return place(i); },
      /* 途中の動きを終わらせ、結果の形で止める。 */
      settle: wake,
      running: function () { return !!raf; }, isReady: function () { return ready && !lost; },
      destroy: function () { stop(); var e = gl.getExtension('WEBGL_lose_context'); if (e) e.loseContext(); }
    };
  }

  window.LumenScene = { create: create };
}());
