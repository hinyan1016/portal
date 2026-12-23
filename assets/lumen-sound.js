/* トップ冒頭の音。ガラスの庭に合わせて、その場で奏で続ける静かな曲（録音した曲は使わない）。
   「音を出す」を押したときだけ鳴る。音色はすべてこのファイルの計算で作る。呼び出しは assets/lumen-ui.js。
   曲：66 BPM・ニ長調。4和音×2小節を2組で約58秒、旋律はそのつど変わる。鳴らす音は、いつでも和音に合う5音から選ぶ。 */
(function () {
  'use strict';
  var TAU = Math.PI * 2, BEAT = 60 / 66, STEP = BEAT / 2;           // STEP は8分音符
  // 5音（レ・ミ・ファ♯・ラ・シ）を下から順に。鍵盤の9本は、先頭の9音にあたる。
  var SCALE = [62, 64, 66, 69, 71, 74, 76, 78, 81, 83, 86, 88, 90, 93, 95];
  // 低音、和音、その上でゆっくり歌うガラスの音。
  var CHORDS = [
    { b: 38, p: [57, 61, 64, 66], g: [73, 78, 76] },   // Dmaj9
    { b: 47, p: [57, 62, 64, 66], g: [74, 76, 69] },   // Bm11
    { b: 43, p: [59, 62, 66, 69], g: [73, 71, 78] },   // Gmaj9(♯11)
    { b: 45, p: [59, 62, 64, 67], g: [76, 74, 71] },   // A9sus4
    { b: 40, p: [55, 59, 62, 66], g: [74, 71, 78] },   // Em9
    { b: 42, p: [57, 61, 64, 69], g: [73, 76, 69] },   // F♯m7
    { b: 43, p: [59, 62, 66, 71], g: [78, 74, 73] },   // Gmaj7
    { b: 45, p: [57, 62, 64, 66], g: [76, 69, 74] }    // D/A
  ];
  // テーマの花ごとの節。数字は SCALE の番号、null は休み。every は何番目の8分音符ごとに弾くか。
  var MOTIFS = {
    headache: { n: [4, 2, 1, null, 2, 0, null, null], every: 2, soft: 0.8 },
    dementia: { n: [2, 4, 5, 7, null, 5, 4, null], every: 1, soft: 0.85 },
    epilepsy: { n: [0, 2, 4, 2, 5, 2, 4, 2], every: 1, soft: 0.75 },
    parkinson: { n: [0, 3, 5, 3], every: 2, soft: 1 },
    stroke: { n: [5, 3, 5, 3, 6, 3, 5, 3], every: 2, soft: 0.9 },
    vertigo: { n: [2, 3, 4, 5, 6, 5, 4, 3], every: 1, soft: 0.8 },
    numbness: { n: [7, 6, 7, null, 4, null, 2, null], every: 1, soft: 0.85 },
    sleep: { n: [4, null, 5, null, 2, null, null, null], every: 2, soft: 0.75 },
    'medical-ai': { n: [0, 2, 4, 5, 7, 9, 7, 5], every: 1, soft: 0.95 }
  };

  function hz(midi) { return 440 * Math.pow(2, (midi - 69) / 12); }
  function random(a) {
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      var t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }

  /* ---------- 音色を計算で作る ---------- */
  function level(d, peak) { var m = 0, i; for (i = 0; i < d.length; i++) m = Math.max(m, Math.abs(d[i])); for (i = 0; i < d.length; i++) d[i] *= peak / (m || 1); }
  /* ガラスの鈴：倍音ごとに別々の速さで消える。[高さの比, 強さ, 消える速さ（秒）] */
  function bell(ctx, f0, rnd) {
    var sr = ctx.sampleRate, n = Math.floor(sr * 3.2), buffer = ctx.createBuffer(1, n, sr), d = buffer.getChannelData(0), i;
    [[1, 1, 0.92], [1.003, 0.35, 1.2], [2, 0.22, 0.7], [2.756, 0.34, 0.42], [4.07, 0.17, 0.30], [5.404, 0.20, 0.20], [8.933, 0.12, 0.09]].forEach(function (p) {
      var w = TAU * f0 * p[0] / sr; if (w > 2.6) return;
      var r = Math.exp(-1 / (sr * p[2])), c = 2 * r * Math.cos(w), rr = r * r, y1 = 0, y2 = -p[1] * Math.sin(w) / rr, y;
      for (var k = 0; k < n; k++) { y = c * y1 - rr * y2; y2 = y1; y1 = y; d[k] += y; }
    });
    var lp = 0;
    for (i = 0; i < sr * 0.02; i++) { lp += ((rnd() * 2 - 1) - lp) * 0.35; d[i] += lp * 0.22 * Math.exp(-i / (sr * 0.0035)); }   // 叩いた瞬間のかすかな音
    for (i = 0; i < n; i++) d[i] *= Math.min(1, i / (sr * 0.0018)) * Math.min(1, (n - i) / (sr * 0.4));
    level(d, 0.9); return buffer;
  }
  /* ハープ：弦を弾いた揺れを、遅れてくり返す計算で作る（Karplus–Strong）。 */
  function harp(ctx, f0, rnd) {
    var sr = ctx.sampleRate, n = Math.floor(sr * 2.8), buffer = ctx.createBuffer(1, n, sr), d = buffer.getChannelData(0);
    /* 端数の長さは全域通過で合わせる（直線補間だと、高い音ほど余韻が削られる）。高い音は、はじく音を柔らかくする。 */
    var dull = f0 > 500 ? 0.10 : 0.26, period = sr / f0 - dull, whole = Math.floor(period - 0.1), frac = period - whole, c = (1 - frac) / (1 + frac), soft = Math.min(1, Math.pow(400 / f0, 0.45));
    var size = whole + 2, line = new Float32Array(size), i, a = 0, b = 0, w = 0, prev = 0, ax = 0, ay = 0;
    for (i = 0; i < size; i++) { a += ((rnd() * 2 - 1) - a) * 0.62 * soft; b += (a - b) * 0.72 * soft; line[i] = b; }
    var pick = Math.max(1, Math.floor(whole / 5)), copy = line.slice();
    for (i = 0; i < size; i++) line[i] = copy[i] - copy[(i + pick) % size] * 0.8;                  // 弾く位置
    var keep = Math.pow(10, -3 * period / (sr * 3.4));
    for (i = 0; i < n; i++) {
      var x = line[(w - whole + size) % size], v = c * (x - ay) + ax, y = keep * (v * (1 - dull) + prev * dull); ax = x; ay = v;
      prev = v; line[w] = y; w = (w + 1) % size; d[i] = y;
    }
    for (i = 0; i < n; i++) d[i] *= Math.min(1, i / (sr * 0.002)) * Math.min(1, (n - i) / (sr * 0.5));
    level(d, 0.9); return buffer;
  }
  /* 逆フーリエ変換。広がりのある持続音を、つなぎ目のない1周分の波として作る（PADsynth の考え方）。 */
  function inverse(re, im) {
    var n = re.length, i, j, k, len, t;
    for (i = 1, j = 0; i < n; i++) { for (k = n >> 1; j & k; k >>= 1) j ^= k; j ^= k; if (i < j) { t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
    for (len = 2; len <= n; len <<= 1) {
      var half = len >> 1, ang = TAU / len, cr = Math.cos(ang), ci = Math.sin(ang);
      for (i = 0; i < n; i += len) {
        var wr = 1, wi = 0;
        for (k = 0; k < half; k++) {
          var p = i + k, q = p + half, xr = re[q] * wr - im[q] * wi, xi = re[q] * wi + im[q] * wr;
          re[q] = re[p] - xr; im[q] = im[p] - xi; re[p] += xr; im[p] += xi;
          t = wr * cr - wi * ci; wi = wr * ci + wi * cr; wr = t;
        }
      }
    }
  }
  function choir(ctx, f0, harmonics, width, rnd) {
    var sr = ctx.sampleRate, n = 1 << 16, re = new Float64Array(n), im = new Float64Array(n), i, h;
    for (h = 1; h <= harmonics.length; h++) {
      var f = f0 * h; if (f > sr * 0.42) break;
      var sigma = Math.max(1.4, (Math.pow(2, width / 1200) - 1) * f * Math.pow(h, 0.12) / 2 / sr * n), mid = f / sr * n;
      for (i = Math.max(1, Math.floor(mid - sigma * 3.2)); i <= mid + sigma * 3.2 && i < n / 2; i++) { var x = (i - mid) / sigma; re[i] += Math.exp(-x * x) / Math.sqrt(sigma) * harmonics[h - 1]; }
    }
    for (i = 1; i < n / 2; i++) { if (re[i]) { var ph = rnd() * TAU, a = re[i]; re[i] = a * Math.cos(ph); im[i] = a * Math.sin(ph); } }
    inverse(re, im);
    var buffer = ctx.createBuffer(2, n, sr), l = buffer.getChannelData(0), r = buffer.getChannelData(1), sum = 0, off = Math.floor(n * 0.37);
    for (i = 0; i < n; i++) { l[i] = re[i]; sum += re[i] * re[i]; }
    var g = 0.2 / Math.sqrt(sum / n); for (i = 0; i < n; i++) l[i] *= g;
    for (i = 0; i < n; i++) r[i] = l[(i + off) % n];                                                 // 左右で別の所を読み、横に広げる
    return buffer;
  }
  /* 広い温室の響き。 */
  function hall(ctx, rnd) {
    var sr = ctx.sampleRate, n = Math.floor(sr * 3.6), buffer = ctx.createBuffer(2, n, sr);
    for (var c = 0; c < 2; c++) {
      var d = buffer.getChannelData(c), lp = 0, hp = 0, sum = 0, i;
      for (i = 0; i < n; i++) {
        var t = i / sr, open = 0.62 * Math.exp(-t * 1.35) + 0.05;                                      // 高い音ほど早く消える
        lp += ((rnd() * 2 - 1) - lp) * open; hp += (lp - hp) * 0.012;
        d[i] = (lp - hp) * Math.exp(-t * 1.9) * Math.min(1, t / 0.03); sum += d[i] * d[i];
      }
      var g = 1 / Math.sqrt(sum); for (i = 0; i < n; i++) d[i] *= g;
    }
    return buffer;
  }
  function air(ctx, rnd) {
    var n = Math.floor(ctx.sampleRate * 4), buffer = ctx.createBuffer(1, n, ctx.sampleRate), d = buffer.getChannelData(0), i;
    for (i = 0; i < n; i++) d[i] = rnd() * 2 - 1;
    return buffer;
  }

  /* ---------- 組み立て ---------- */
  function create(ctx, opt) {
    opt = opt || {};
    var rnd = random(opt.seed || (Date.now() & 0xffffff)), tone = random(7), tell = opt.onNote || function () {};
    var kit = { bell: [], harp: [] }, made = false, playing = false, timer = 0;
    var step = 0, nextAt = 0, motif = null, cursor = 5, ends = [];

    var master = ctx.createGain(), low = ctx.createBiquadFilter(), press = ctx.createDynamicsCompressor(), out = ctx.createGain();
    master.gain.value = 0; low.type = 'highpass'; low.frequency.value = 42;
    press.threshold.value = -18; press.knee.value = 16; press.ratio.value = 2.5; press.attack.value = 0.012; press.release.value = 0.32; out.gain.value = 0.80;
    master.connect(low); low.connect(press); press.connect(out); out.connect(opt.to || ctx.destination);
    var dry = ctx.createGain(), wet = ctx.createGain(), room = ctx.createConvolver(), roomGain = ctx.createGain(), echo = ctx.createGain();
    dry.connect(master); wet.connect(room); room.connect(roomGain); roomGain.connect(master); roomGain.gain.value = 0.85;
    // 付点8分の山びこを左右に振る。
    var left = ctx.createDelay(2), right = ctx.createDelay(2), back = ctx.createGain(), dull = ctx.createBiquadFilter();
    left.delayTime.value = BEAT * 0.75; right.delayTime.value = BEAT * 0.75; back.gain.value = 0.36; dull.type = 'lowpass'; dull.frequency.value = 2600;
    echo.connect(left); left.connect(side(-0.55)); left.connect(right); right.connect(side(0.55)); right.connect(dull); dull.connect(back); back.connect(left);
    function side(x) { var p = pan(x), g = ctx.createGain(); g.gain.value = 0.3; p.connect(g); g.connect(dry); g.connect(wet); return p; }
    function pan(x) {
      if (ctx.createStereoPanner) { var p = ctx.createStereoPanner(); p.pan.value = x; return p; }
      return ctx.createGain();
    }

    var parts = [
      function () { [62, 74, 86].forEach(function (m) { kit.bell.push({ m: m, b: bell(ctx, hz(m), tone) }); }); },
      function () { [62, 69, 76, 83].forEach(function (m) { kit.harp.push({ m: m, b: harp(ctx, hz(m), tone) }); }); },
      function () { room.normalize = false; room.buffer = hall(ctx, tone); },
      function () { kit.pad = choir(ctx, hz(57), [1, 0.72, 0.46, 0.33, 0.20, 0.16, 0.10, 0.07, 0.05, 0.04, 0.03, 0.02], 26, tone); },
      function () { kit.glass = choir(ctx, hz(74), [1, 0.10, 0.24, 0.03, 0.07, 0.01, 0.02], 13, tone); kit.air = air(ctx, tone); made = true; }
    ];
    /* 音色づくりは段ごとに区切り、画面の動きを止めない。 */
    function prepare(now) {
      if (now) { while (parts.length) parts.shift()(); return Promise.resolve(); }
      return new Promise(function (ok) { (function next() { if (!parts.length) { ok(); return; } parts.shift()(); setTimeout(next, 12); }()); });
    }

    function sample(set, midi) { var best = set[0]; set.forEach(function (x) { if (Math.abs(x.m - midi) < Math.abs(best.m - midi)) best = x; }); return best; }
    /* 弾く音ひとつ。 */
    function pluck(set, midi, at, vol, x, send) {
      ends = ends.filter(function (t) { return t > at; });                                             // 重なりすぎたら、新しい音を足さない
      if (!kit[set].length || ends.length > 26) return;
      var s = sample(kit[set], midi), src = ctx.createBufferSource(), g = ctx.createGain(), p = pan(x), e = ctx.createGain();
      src.buffer = s.b; src.playbackRate.value = Math.pow(2, (midi - s.m) / 12); g.gain.value = vol; e.gain.value = send;
      src.connect(g); g.connect(p); p.connect(dry); p.connect(e); e.connect(wet); e.connect(echo);
      ends.push(at + s.b.duration / src.playbackRate.value); src.onended = function () { p.disconnect(); e.disconnect(); }; src.start(at);
    }
    /* のびる音ひとつ（和音・ガラス）。 */
    /* ゆっくり動くだけの値は、1標本ごとに計算し直さない（スマホの負荷を下げる）。 */
    function calm(param) { try { param.automationRate = 'k-rate'; } catch (e) {} }
    function swell(buffer, base, midi, at, up, hold, down, vol, cut, x) {
      var src = ctx.createBufferSource(), g = ctx.createGain(), f = ctx.createBiquadFilter(), p = pan(x || 0), e = ctx.createGain();
      src.buffer = buffer; src.loop = true; src.playbackRate.value = Math.pow(2, (midi - base) / 12);
      f.type = 'lowpass'; f.Q.value = 0.4; calm(f.frequency); f.frequency.setValueAtTime(cut * 0.55, at); f.frequency.linearRampToValueAtTime(cut, at + up + hold * 0.5); f.frequency.linearRampToValueAtTime(cut * 0.6, at + up + hold + down);
      g.gain.setValueAtTime(0, at); g.gain.linearRampToValueAtTime(vol, at + up); g.gain.setValueAtTime(vol, at + up + hold); g.gain.linearRampToValueAtTime(0, at + up + hold + down);
      e.gain.value = 0.5; src.connect(f); f.connect(g); g.connect(p); p.connect(dry); p.connect(e); e.connect(wet);
      src.onended = function () { p.disconnect(); e.disconnect(); };
      src.start(at, rnd() * buffer.duration); src.stop(at + up + hold + down + 0.05);
    }
    function bass(midi, at, len) {
      [[1, 0.040], [2, 0.022], [3, 0.010], [4, 0.004]].forEach(function (h) {                                      // 倍音を足し、小さなスピーカーでも低音の動きが分かるようにする
        var o = ctx.createOscillator(), g = ctx.createGain(); o.frequency.value = hz(midi) * h[0];
        g.gain.setValueAtTime(0, at); g.gain.linearRampToValueAtTime(h[1], at + 0.7); g.gain.setValueAtTime(h[1], at + len - 1.2); g.gain.linearRampToValueAtTime(0, at + len + 0.6);
        o.connect(g); g.connect(dry); o.start(at); o.stop(at + len + 0.7);
      });
    }
    function wind() {
      var src = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain(), l = ctx.createOscillator(), lg = ctx.createGain(), l2 = ctx.createOscillator(), lg2 = ctx.createGain();
      src.buffer = kit.air; src.loop = true; f.type = 'bandpass'; calm(f.frequency); f.frequency.value = 900; f.Q.value = 0.7; g.gain.value = 0.009;
      l.frequency.value = 0.07; lg.gain.value = 420; l.connect(lg); lg.connect(f.frequency); l2.frequency.value = 0.11; lg2.gain.value = 0.0035; l2.connect(lg2); lg2.connect(g.gain);
      src.connect(f); f.connect(g); g.connect(dry); g.connect(wet); src.start(); l.start(); l2.start();
    }
    function sing(i, at, vol, set) {
      i = Math.max(0, Math.min(SCALE.length - 1, i));
      pluck(set || 'bell', SCALE[i], at, vol, (i / (SCALE.length - 1) - 0.5) * 0.9, 0.55);
      tell({ at: at, note: i, level: vol });
    }

    /* 8分音符ひとつぶんを予約する。 */
    function play(i, at) {
      var bar = Math.floor(i / 8), beat = i % 8, chord = CHORDS[Math.floor(i / 16) % CHORDS.length], len = 16 * STEP, k;
      if (i % 16 === 0) {
        for (k = 0; k < chord.p.length; k++) swell(kit.pad, 57, chord.p[k], at + k * 0.09, 2.1, len - 2.4, 2.9, 0.082 - k * 0.004, motif ? 2600 : 2100, (k - 1.5) * 0.24);
        bass(chord.b, at, len);
      }
      if (i % 16 === 4 || i % 16 === 12 && rnd() < 0.6) {
        var g = chord.g[Math.floor(rnd() * chord.g.length)];
        swell(kit.glass, 74, g, at, 0.55, 1.0 + rnd() * 1.1, 2.2, 0.060, 7000, rnd() * 0.8 - 0.4); tell({ at: at + 0.2, note: SCALE.indexOf(g), level: 0.3, long: true });
      }
      if (motif) {
        // 選ばれた花の節。和音が変わるごとに少しずらし、くり返しが単調にならないようにする。
        if (i % motif.every === 0) {
          var at2 = Math.floor(i / motif.every), n = motif.n[at2 % motif.n.length], lift = [0, 0, 1, -1, 1, 0, 0, 2][Math.floor(i / 16) % 8];
          if (n !== null && rnd() > 0.10) sing(n + lift, at + rnd() * 0.012, (beat === 0 ? 0.30 : beat === 4 ? 0.26 : 0.20) * motif.soft, i % 4 === 0 ? 'harp' : 'bell');
        }
        if (beat === 6 && rnd() < 0.35) sing(9 + Math.floor(rnd() * 3), at, 0.08);
        return;
      }
      // ふだん：5音の上を散歩する。4小節に1度は休み、息をつく。
      var rest = bar % 4 === 3 ? 0.25 : 0.60, strong = beat % 4 === 0;
      if (rnd() < (strong ? rest + 0.25 : rest * (beat % 2 ? 0.55 : 0.85))) {
        cursor += Math.floor(rnd() * 5) - 2; if (cursor < 1) cursor = 3; if (cursor > 9) cursor = 7;
        sing(cursor, at + rnd() * 0.014, (strong ? 0.24 : 0.15) * (0.8 + rnd() * 0.4));
        if (strong && rnd() < 0.28) sing(cursor + 2, at + 0.03 + rnd() * 0.02, 0.11);
      }
    }
    function advance(until) { while (nextAt < until) { play(step, nextAt); step++; nextAt += STEP; } }

    function pump() { if (ctx.currentTime > nextAt + 0.6) nextAt = ctx.currentTime + 0.05; advance(ctx.currentTime + 0.32); }
    function fade(to, sec) { var t = ctx.currentTime, g = master.gain; if (g.cancelAndHoldAtTime) g.cancelAndHoldAtTime(t); else { var v = g.value; g.cancelScheduledValues(t); g.setValueAtTime(v, t); } g.linearRampToValueAtTime(to, t + sec); }

    return {
      prepare: prepare, advance: advance,
      /* 鳴らし始める。先に鈴をひとつ鳴らし、音が出たことをすぐ分かるようにする。 */
      start: function (now) {
        if (playing) return Promise.resolve();
        playing = true; fade(1, 0.05);
        if (now) { prepare(true); wind(); nextAt = ctx.currentTime + 0.1; return Promise.resolve(); }
        var first = kit.bell.length ? Promise.resolve() : new Promise(function (ok) { parts.shift()(); setTimeout(ok, 0); });
        return first.then(function () {
          sing(2, ctx.currentTime + 0.02, 0.26); sing(5, ctx.currentTime + 0.16, 0.22);
          return made ? null : prepare();
        }).then(function () {
          if (!playing) return;
          if (!kit.wind) { kit.wind = true; wind(); }
          nextAt = ctx.currentTime + 0.12; step = Math.ceil(step / 16) * 16; clearInterval(timer); timer = setInterval(pump, 60); pump();
        });
      },
      stop: function () { playing = false; clearInterval(timer); fade(0, 0.5); return new Promise(function (ok) { setTimeout(ok, 560); }); },
      running: function () { return playing; },
      /* 鍵を押したとき：最初の音はすぐ、続きは曲の拍に合わせる。slug が空なら、ふだんの曲へ戻す。 */
      theme: function (slug) {
        motif = MOTIFS[slug] || null; if (!playing || !motif) return;
        var t = ctx.currentTime + 0.01, notes = motif.n.filter(function (n) { return n !== null; }).slice(0, 5);
        notes.forEach(function (n, i) { sing(n, t + i * STEP * 0.5, 0.30 - i * 0.025, 'harp'); });
        sing(notes[0] + 5, t, 0.12);
      },
      /* 光に触れたとき。x は画面の左右（0〜1）。 */
      chime: function (x, strength) { if (playing) sing(Math.round(2 + x * 10), ctx.currentTime + 0.005, 0.07 + 0.10 * (strength || 0), 'harp'); },
      /* 綿毛が飛び、戻ってくるまで。 */
      boost: function () {
        if (!playing || !made) return;
        var t = ctx.currentTime + 0.01, i;
        for (i = 0; i < 15; i++) sing(i, t + 1.5 * Math.pow(i / 14, 0.82), 0.10 + 0.012 * i, i % 2 ? 'bell' : 'harp');
        var src = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain(); src.buffer = kit.air; src.loop = true; f.type = 'bandpass'; f.Q.value = 1.1;
        calm(f.frequency); f.frequency.setValueAtTime(380, t); f.frequency.exponentialRampToValueAtTime(3400, t + 1.5); f.frequency.exponentialRampToValueAtTime(700, t + 4.2);
        g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.075, t + 1.3); g.gain.linearRampToValueAtTime(0, t + 4.2);
        src.connect(f); f.connect(g); g.connect(dry); g.connect(wet); src.start(t); src.stop(t + 4.3);
        [66, 73, 76, 81].forEach(function (m, k) { swell(kit.glass, 74, m, t + 1.35 + k * 0.05, 0.4, 1.0, 2.6, 0.075, 6000, (k - 1.5) * 0.4); });
      },
      card: function () { if (playing) { var t = ctx.currentTime + 0.01; sing(7, t, 0.20); sing(9, t + STEP * 0.5, 0.17); } }
    };
  }

  window.LumenSound = { create: create, scale: SCALE.length };
}());
