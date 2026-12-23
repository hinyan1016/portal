/* トップ以外のページの動き。明暗の切り替え・ヘッダーの色・花に集まる光をまとめる。
   光は最初の表示のあとに花へ集まり、5秒以内に止まる。マウスで触れるとよけ、押すと散って、また戻る。
   動きを減らす設定のときと、トップで「動きを止める」を選んだときは、止まった光だけを置く。
   古い iOS Safari でも動くよう var と function で書く。 */
(function () {
  'use strict';
  var doc = document, win = window, root = doc.documentElement;
  var header = doc.querySelector('.site-header'), hero = doc.querySelector('.lp-hero'), sheet = doc.querySelector('.lp-sheet');
  if (!header || !hero || !sheet) { root.classList.remove('lm-js'); return; }
  function kept(key) { try { return win.localStorage.getItem(key); } catch (e) { return null; } }

  /* ───────── 明暗 ───────── */
  var toggle = doc.querySelector('.lp-theme'), colour = doc.querySelector('meta[name="theme-color"]'), onSheet = false;
  function tone() {
    var dark = root.dataset.theme === 'dark';
    if (toggle) { toggle.setAttribute('aria-pressed', String(dark)); toggle.setAttribute('aria-label', dark ? 'ライトモードに切り替える' : 'ダークモードに切り替える'); }
    if (colour) colour.content = onSheet ? win.getComputedStyle(root).getPropertyValue('--paper').trim() || '#f4f7f6' : '#06191e';
  }
  if (toggle) toggle.addEventListener('click', function () {
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    try { win.localStorage.setItem('ichisouzo-theme', root.dataset.theme); } catch (e) {}
    tone();
  });
  tone();

  /* ───────── ヘッダー：本文の紙面が届いたら、紙の色に替える ───────── */
  var line = doc.createElement('i'), covered = false, wake = function () {};
  line.className = 'lp-line'; line.setAttribute('aria-hidden', 'true'); sheet.insertBefore(line, sheet.firstChild);
  function watch(top, then) { new IntersectionObserver(function (list) { then(!list[list.length - 1].isIntersecting); }, { rootMargin: -top + 'px 0px 200000px 0px' }).observe(line); }
  if ('IntersectionObserver' in win) {
    watch(Math.round(header.offsetHeight * 0.6), function (on) { onSheet = on; header.classList.toggle('is-on-sheet', on); tone(); });
    watch(0, function (on) { covered = on; if (!on) wake(); });
  }

  /* ───────── 花の棚：指した所をほのかに照らす ───────── */
  var shelf = doc.querySelector('.tr-themes nav');
  if (shelf && win.matchMedia('(hover: hover)').matches) shelf.addEventListener('pointermove', function (event) {
    var a = event.target.closest('a'); if (!a) return; var b = a.getBoundingClientRect();
    a.style.setProperty('--mx', ((event.clientX - b.left) / b.width * 100).toFixed(1) + '%'); a.style.setProperty('--my', ((event.clientY - b.top) / b.height * 100).toFixed(1) + '%');
  });

  /* ───────── 花に集まる光 ───────── */
  var stage = doc.querySelector('.lp-stage'), flower = doc.querySelector('.lp-flower');
  var reduce = win.matchMedia('(prefers-reduced-motion: reduce)'), EDGE = 0.22, lights = [], sprites = [];
  var canvas, pen, W = 0, H = 0, ratio = 1, frame = 0, last = 0, born = 0, busyUntil = 0, pointer = null, lean = [0, 0, 0, 0];
  function still() { var k = kept('ichisouzo-motion'); return k ? k === 'off' : reduce.matches; }

  function sprite(rgb) {
    var c = doc.createElement('canvas'), g, x; c.width = c.height = 48; x = c.getContext('2d'); g = x.createRadialGradient(24, 24, 0, 24, 24, 24);
    g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.12, 'rgba(255,255,255,.92)'); g.addColorStop(0.24, 'rgba(' + rgb + ',.5)'); g.addColorStop(1, 'rgba(' + rgb + ',0)');
    x.fillStyle = g; x.fillRect(0, 0, 48, 48); return c;
  }
  /* 花の明るい所ほど選ばれやすいように、光の行き先を選ぶ。 */
  function targets(count) {
    var w = 72, h = 90, c = doc.createElement('canvas'), x, data, sum = 0, table = [], out = [], i, l;
    c.width = w; c.height = h; x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(flower, 0, 0, w, h); data = x.getImageData(0, 0, w, h).data;
    for (i = 0; i < w * h; i++) { l = data[i * 4] * 0.3 + data[i * 4 + 1] * 0.59 + data[i * 4 + 2] * 0.11; sum += Math.pow(Math.max(0, l - 38) / 200, 1.25); table.push(sum); }
    for (i = 0; i < count; i++) {
      var pick = Math.random() * sum, a = 0, b = table.length - 1, m; while (a < b) { m = a + b >> 1; if (table[m] < pick) a = m + 1; else b = m; }
      out.push([(a % w + Math.random()) / w, (Math.floor(a / w) + Math.random()) / h]);
    }
    return out;
  }
  function fit() {
    var w = stage.clientWidth, h = stage.clientHeight; if (!w || !h) return;
    ratio = Math.min(win.devicePixelRatio || 1, 2); W = w * (1 + 2 * EDGE); H = h * (1 + 2 * EDGE);
    canvas.width = Math.round(W * ratio); canvas.height = Math.round(H * ratio);
    canvas.style.cssText = 'left:' + -EDGE * w + 'px;top:' + -EDGE * h + 'px;width:' + W + 'px;height:' + H + 'px';
    lights.forEach(function (p) { var x = (p.u + EDGE) * w, y = (p.v + EDGE) * h; if (p.tx) { p.x += x - p.tx; p.y += y - p.ty; } p.tx = x; p.ty = y; });
  }
  function draw(now) {
    var t = (now - born) / 1000, calm = Math.max(0, 1 - Math.max(0, (now - busyUntil) / 900)), i, p, glow, size;
    pen.setTransform(ratio, 0, 0, ratio, 0, 0); pen.clearRect(0, 0, W, H); pen.globalCompositeOperation = 'lighter';
    for (i = 0; i < lights.length; i++) {
      p = lights[i]; glow = p.a * (1 + 0.5 * calm * Math.sin(t * p.f + p.s)) * Math.min(1, Math.max(0, (t - p.d) * 2.4)); if (glow < 0.02) continue;
      size = p.r * (1 + 0.45 * Math.min(1, (Math.abs(p.vx) + Math.abs(p.vy)) / 420)); pen.globalAlpha = Math.min(1, glow); pen.drawImage(sprites[p.c], p.x - size, p.y - size, size * 2, size * 2);
    }
  }
  function step(now) {
    frame = 0; if (covered || doc.hidden) { last = 0; return; }
    // 描くのが遅い端末でも同じ速さで進むように、間が空いたぶんは細かく分けて計算する（5秒以内に止めるため）
    var gap = last ? Math.min(0.2, (now - last) / 1000) : 0.016, turns = Math.ceil(gap / 0.034), dt = gap / turns, t = (now - born) / 1000, moving = now < busyUntil + 900, i, n, p, k, dx, dy, d, far; last = now;
    for (n = 0; n < turns; n++) for (i = 0; i < lights.length; i++) {
      p = lights[i]; if (t < p.d) { moving = true; continue; }
      k = Math.min(1, (t - p.d) / 1.1) * p.k; p.vx += ((p.tx - p.x) * k - p.vx * p.q) * dt; p.vy += ((p.ty - p.y) * k - p.vy * p.q) * dt;
      if (pointer) { dx = p.x - pointer[0]; dy = p.y - pointer[1]; d = Math.sqrt(dx * dx + dy * dy) + 0.01; far = pointer[2]; if (d < far) { d = 2600 * Math.pow(1 - d / far, 2) / d * dt; p.vx += dx * d; p.vy += dy * d; } }
      p.x += p.vx * dt; p.y += p.vy * dt; if (Math.abs(p.vx) + Math.abs(p.vy) > 3) moving = true;
    }
    lean[0] += (lean[2] - lean[0]) * Math.min(1, gap * 3.2); lean[1] += (lean[3] - lean[1]) * Math.min(1, gap * 3.2);
    stage.style.transform = 'translate3d(' + (lean[0] * -12).toFixed(2) + 'px,' + (lean[1] * -8).toFixed(2) + 'px,0)';
    if (Math.abs(lean[2] - lean[0]) + Math.abs(lean[3] - lean[1]) > 0.004) moving = true;
    draw(now); if (moving) frame = win.requestAnimationFrame(step); else last = 0;
  }
  function run() { if (!frame && lights.length && !covered && !doc.hidden) frame = win.requestAnimationFrame(step); }
  function place(event) { var b = canvas.getBoundingClientRect(); return [event.clientX - b.left, event.clientY - b.top]; }

  function begin() {
    if (!stage || !flower || !flower.naturalWidth || canvas) return;
    var small = win.innerWidth <= 900, tint = win.getComputedStyle(hero).getPropertyValue('--tint').trim().split(/\s+/), quiet = still();
    canvas = doc.createElement('canvas'); pen = canvas.getContext('2d'); if (!pen || tint.length !== 3) return;
    try { lights = targets(small ? 170 : 340); } catch (e) { return; }
    sprites = [sprite('255,236,208'), sprite(tint.join(',')), sprite(tint.map(function (v) { return Math.round(+v * 0.5 + 127); }).join(','))];
    lights = lights.map(function (q, i) {
      var big = i % 9 === 0; return { u: q[0], v: q[1], vx: 0, vy: 0, c: i % 3, s: Math.random() * 6.3, f: 1.6 + Math.random() * 2.6, r: (big ? 5.2 + Math.random() * 3.2 : 1.9 + Math.random() * 2.1) * (small ? 0.8 : 1), a: big ? 0.95 : 0.5 + Math.random() * 0.4,
        k: 13 + Math.random() * 12, q: 5.4 + Math.random() * 1.6, d: Math.random() * 1.1 };
    });
    fit(); stage.appendChild(canvas); born = performance.now();
    lights.forEach(function (p) {   // はじめは花のまわりに散っていて、左下から風に乗って集まる
      if (quiet) { p.x = p.tx; p.y = p.ty; p.d = -9; return; }
      var turn = Math.random() * 6.283, away = (0.34 + Math.random() * 0.5) * W; p.x = p.tx + Math.cos(turn) * away - W * 0.12; p.y = p.ty + Math.sin(turn) * away * 0.7 + H * 0.12; p.vx = 60 + Math.random() * 150; p.vy = -40 - Math.random() * 130;
    });
    if (quiet) { draw(born + 9000); return; }
    busyUntil = born + 2600; wake = run; run();
    doc.addEventListener('visibilitychange', run);
    hero.addEventListener('pointermove', function (event) {
      if (event.pointerType === 'touch') return; var b = hero.getBoundingClientRect(), at = place(event);
      lean[2] = (event.clientX - b.left) / b.width * 2 - 1; lean[3] = (event.clientY - b.top) / b.height * 2 - 1; pointer = [at[0], at[1], 105]; run();
    });
    hero.addEventListener('pointerleave', function () { pointer = null; lean[2] = lean[3] = 0; run(); });
    hero.addEventListener('pointerdown', function (event) {
      if (event.button || event.target.closest('a,button,aside')) return; var at = place(event); if (at[0] < 0 || at[1] < 0 || at[0] > W || at[1] > H) return;
      lights.forEach(function (p) { var dx = p.x - at[0], dy = p.y - at[1], d = Math.sqrt(dx * dx + dy * dy) + 14, push = 90000 / (d + 90) * (0.6 + Math.random() * 0.8); p.vx += dx / d * push; p.vy += dy / d * push - 60; });
      busyUntil = performance.now() + 1300; run();
    });
  }
  if ('ResizeObserver' in win && stage) new ResizeObserver(function () { if (!canvas || !lights.length) return; fit(); if (still()) { lights.forEach(function (p) { p.x = p.tx; p.y = p.ty; }); draw(born + 9000); } else run(); }).observe(stage);

  function idle(f, wait) { (win.requestIdleCallback || function (g) { return setTimeout(g, 100); })(f, { timeout: wait }); }
  /* 画面の更新が滞りなく続くまで待つ（長くても3秒）。描く準備で忙しいうちに次を始めると、操作が一瞬止まる。 */
  function steady(f) {
    var last = 0, good = 0, from = performance.now();
    win.requestAnimationFrame(function look(now) { good = last && now - last < 34 ? good + 1 : 0; last = now; if (good >= 8 || performance.now() - from > 3000) f(); else win.requestAnimationFrame(look); });
  }

  /* ───────── 冒頭より下の欄：開いた直後は後回しにし（lm-late）、手が空いたら上から1つずつ済ませる ─────────
     1つ目の欄は文字と地の色を先に出してあり、ここで写真・濃淡・影を足す。描く準備が重いので、少し間を置いてから次へ進む。
     2つ目からは割り付けを済ませる。欄の高さが決まる前にページ内を移動すると位置がずれるので、何か操作があれば残りを先に全部済ませる。 */
  var late = root.classList.contains('lm-late') ? Array.prototype.slice.call(doc.querySelectorAll('.tp-block,.tp-block~*,.site-footer')) : [], count = late.length;
  function settleAll() { late = []; root.classList.remove('lm-late'); ['click', 'keydown'].forEach(function (name) { doc.removeEventListener(name, settleAll, true); }); }
  function settle(then) {
    if (!late.length) { settleAll(); then(); return; }
    var next = function () { idle(function () { settle(then); }, 500); };
    late.shift().classList.add('lp-near'); if (late.length === count - 1) win.setTimeout(next, 400); else win.requestAnimationFrame(next);   // 画面の更新1回につき、欄を1つ
  }
  ['click', 'keydown'].forEach(function (name) { doc.addEventListener(name, settleAll, true); });

  /* 花が画面に出てから（lmAfter は lumen_pages.py の SCRIPT）、欄、光の順に始める。光は、通信量を抑える設定のときは出さない。 */
  function ready() {
    steady(function () { settle(function () {
      if (navigator.connection && navigator.connection.saveData || !flower) return;
      var go = function () { idle(begin, 1800); }; if (flower.complete) go(); else flower.addEventListener('load', go);
    }); });
  }
  (win.lmAfter || function (then) { then(); })(function () { if (doc.readyState === 'complete') ready(); else win.addEventListener('load', ready); });

  win.LumenPage = { state: function () { return { lights: lights.length, running: !!frame, still: still(), onSheet: onSheet, covered: covered }; } };
}());
