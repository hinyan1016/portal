/* トップ冒頭の操作。鍵盤・ブースト・光への触れ方・検索との連動・音・動きの切り替えをまとめる。
   場面（lumen-scene.js）はページが落ち着いてから、音（lumen-sound.js）は「音を出す」を押したときに読み込む。
   どちらも使えない環境では、静止画の綿毛と花で同じ案内ができる。古い iOS Safari でも動くよう var と function で書く。 */
(function () {
  'use strict';
  var VERSION = '20261223';
  var doc = document, win = window, root = doc.documentElement;
  function $(id) { return doc.getElementById(id); }
  var hero = doc.querySelector('.tg-hero'), stage = doc.querySelector('.lm-stage'), orb = doc.querySelector('.lm-orb'), frame = doc.querySelector('.lm-bloom');
  var keyBox = $('lm-keys'), panel = $('lm-panel'), sheet = doc.querySelector('.lm-sheet'), header = doc.querySelector('.site-header'), data = null;
  try { data = JSON.parse($('lumen-data').textContent); } catch (e) { data = null; }
  if (!hero || !stage || !keyBox || !panel || !sheet || !header || !data) { root.classList.remove('lm-js'); return; }

  var KIND_RGB = { '記事': [255, 244, 226], 'ツール': [126, 230, 200], '動画': [255, 138, 112], 'スライド': [150, 200, 255], '図解': [255, 206, 110] };
  var KIND_OPEN = { '記事': '記事を読む', 'ツール': 'ツールを開く', '動画': '動画を見る', 'スライド': 'スライドを見る', '図解': '図解を見る' };
  var docs = data.n, items = [], find = null, readable = null, themes = {}, members = {};
  var scene = null, sceneWait = null, noScene = false, still = false, covered = false, theme = null, opened = -1, busy = 0;
  var keys = Array.prototype.slice.call(keyBox.querySelectorAll('.lm-key'));
  data.themes.forEach(function (t) { themes[t.s] = t; });

  function make(tag, cls, text) { var e = doc.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function load(src) {
    return new Promise(function (ok, ng) { var s = doc.createElement('script'); s.src = src + '?v=' + VERSION; s.async = true; s.onload = ok; s.onerror = function () { s.remove(); ng(new Error(src)); }; doc.head.appendChild(s); });
  }
  function tint(el) { var m = win.getComputedStyle(el).getPropertyValue('--tint').trim().split(/\s+/).map(Number); return m.length === 3 && !isNaN(m[0]) ? m : [255, 225, 180]; }
  function wide() { return win.innerWidth > 900; }

  /* ───────── 光と資料の対応 ───────── */
  function belongs(t) {
    if (members[t.s]) return members[t.s];
    var word = new RegExp(t.w), cut = new RegExp(data.cut), ai = new RegExp(data.ai), on = new Uint8Array(docs), count = 0;
    for (var i = 0; i < items.length && i < docs; i++) {   // 判定は lumen_home.py の matches() と同じ
      var x = items[i], hit = (x.tags || []).some(function (tag) { return tag.indexOf(t.g) >= 0; }) || word.test(x.t.split(cut)[0]) && (t.s !== 'medical-ai' || ai.test(x.t));
      if (hit) { on[i] = 1; count++; }
    }
    on.count = count;
    return (members[t.s] = on);
  }
  function levels(test, high, low) {
    var out = new Float32Array(docs);
    for (var i = 0; i < docs; i++) out[i] = i >= items.length && items.length ? 0 : test(i) ? high : low;
    return out;
  }
  function colours() {
    var c = new Uint8Array(docs * 3);
    for (var i = 0; i < docs; i++) c.set(KIND_RGB[items[i] ? items[i].k : '記事'] || KIND_RGB['記事'], i * 3);
    scene.setKinds(c);
  }
  /* いまの状態（花・検索・開いている資料）に合わせて、光の強さを決め直す。 */
  var hits = null, kindOver = '';
  function relight() {
    if (!scene) return;
    if (kindOver && items.length) scene.highlight(levels(function (i) { return items[i] && items[i].k === kindOver; }, 0.85, 0.10));
    else if (theme && items.length) { var m = belongs(theme); scene.highlight(levels(function (i) { return m[i]; }, 1, 0.17)); }
    else if (hits) scene.highlight(levels(function (i) { return hits[i]; }, 0.95, 0.12));
    else if (opened >= 0) scene.highlight(levels(function (i) { return i === opened; }, 1, 0.34));
    else if (items.length) scene.highlight(levels(function () { return true; }, 0.4, 0.4));
    else scene.highlight(null);
  }

  /* ───────── 場面を読み込む ───────── */
  function place() {
    if (!scene) return;
    var s = stage.getBoundingClientRect(), o = orb.getBoundingClientRect(), f = frame.getBoundingClientRect(), w = wide();
    scene.layout({ w: s.width, h: s.height, dpr: win.devicePixelRatio || 1, x: o.left - s.left + o.width / 2, y: o.top - s.top + o.height / 2, r: o.width / 2,
      fx: f.left - s.left + f.width / 2, fy: f.top - s.top + f.height / 2, fh: f.height, sunX: w ? 1 : 1.2, sunY: w ? 1.55 : 2.6, sunK: w ? 1 : 0.8 });
  }
  function run() {
    if (!scene || !scene.isReady()) return;
    if (!still && !covered && !doc.hidden) scene.start(); else scene.stop();
  }
  function quality() {
    var cores = navigator.hardwareConcurrency || 4, memory = navigator.deviceMemory || 8;
    if (wide()) return cores <= 4 || memory <= 4 ? 'mid' : 'high';
    return cores < 4 || memory <= 2 ? 'low' : 'mid';
  }
  function needScene() {
    if (sceneWait) return sceneWait;
    sceneWait = load('assets/lumen-scene.js').then(function () {
      var canvas = make('canvas'), small = !wide(), made;
      canvas.setAttribute('aria-hidden', 'true');
      made = win.LumenScene.create(canvas, { docs: docs, quality: quality(), scale: small ? 2 : 0, intro: false, flower: function (slug) { return 'assets/lumen/flower-' + slug + (small ? '-s' : '') + '.webp'; },
        onSlow: function () { setStill(true); }, onLost: dropScene });
      if (!made) throw new Error('webgl');
      return made.prepare().then(function () {
        scene = made; stage.insertBefore(canvas, stage.querySelector('.lm-orb').nextSibling); place(); colours(); relight(); run();
        win.requestAnimationFrame(function () { root.classList.add('lm-live'); });
        return scene;
      });
    }).catch(function () { noScene = true; scene = null; return null; });
    return sceneWait;
  }
  function dropScene() {
    var c = stage.querySelector('canvas'); if (c) c.remove();
    scene = null; noScene = true; sceneWait = Promise.resolve(null); root.classList.remove('lm-live'); if (theme) photo();
  }
  /* 場面が使えないときの花。同じ場所に画像を重ねる。 */
  function photo() {
    var slug = theme ? theme.s : '', shown = false;
    Array.prototype.forEach.call(frame.children, function (img) { var on = img.dataset.flower === slug; img.classList.toggle('is-on', on); shown = shown || on; });
    if (slug && !shown) {
      var img = new Image(); img.alt = ''; img.dataset.flower = slug; img.src = 'assets/lumen/flower-' + slug + (wide() ? '' : '-s') + '.webp';
      img.onload = function () { if (theme && theme.s === slug) img.classList.add('is-on'); }; frame.appendChild(img);
    }
    root.classList.toggle('lm-flowered', !!slug);
  }

  /* ───────── 鍵盤 ───────── */
  function paint(from) {
    if (noScene) { photo(); return; }
    needScene().then(function (s) {
      if (!s) { photo(); return; }
      if (from && !still) { var k = from.getBoundingClientRect(), b = stage.getBoundingClientRect(); s.spark(k.left - b.left + k.width / 2, k.top - b.top + 14, tint(from), 26); }
      relight();
      s.bloom(theme ? theme.s : null, theme && items.length ? belongs(theme) : null).catch(function () {});
    });
  }
  function choose(slug, from) {
    theme = slug && !(theme && theme.s === slug) ? themes[slug] : null; opened = -1; hits = null; setHits(-1);
    keys.forEach(function (k) { k.setAttribute('aria-pressed', String(!!theme && k.dataset.themeKey === theme.s)); });
    if (theme) showTheme(); else closePanel();
    if (sound) sound.theme(theme ? theme.s : '');
    paint(theme ? from : null);
  }
  function focusKey(i) { i = (i + keys.length) % keys.length; keys.forEach(function (k, n) { k.tabIndex = n === i ? 0 : -1; }); keys[i].focus(); }
  keys.forEach(function (k, i) {
    k.tabIndex = i ? -1 : 0;
    k.addEventListener('click', function () { keys.forEach(function (x) { x.tabIndex = x === k ? 0 : -1; }); choose(k.dataset.themeKey, k); });
    k.addEventListener('pointerenter', function () { if (scene && !still) scene.preload(k.dataset.themeKey); });
  });
  keyBox.addEventListener('keydown', function (event) {
    var i = keys.indexOf(doc.activeElement), to = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: keys.length - 1 }[event.key];
    if (i >= 0 && to !== undefined) { event.preventDefault(); focusKey(to); }
  });
  function glow(k, power) {
    if (!k.animate || still) return;
    var g = k.querySelector('.lm-key-glow'); if (!g) { g = make('span', 'lm-key-glow'); k.appendChild(g); }
    g.animate([{ opacity: Math.min(0.62, power) }, { opacity: 0 }], { duration: 1100, easing: 'cubic-bezier(.2,.7,.3,1)' });
  }

  /* ───────── 札 ───────── */
  function dotted(d) { return d.replace(/-/g, '.'); }
  function openPanel(kind, nodes) {
    var close = make('button', 'lm-panel-close'); close.type = 'button'; close.setAttribute('aria-label', '札を閉じる');
    close.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19"/></svg>';
    close.addEventListener('click', shut);
    panel.className = 'lm-panel ' + kind; panel.textContent = ''; nodes.concat(close).forEach(function (n) { panel.appendChild(n); });
    panel.hidden = false; panel.scrollTop = 0;
    if (!still && panel.getAnimations) panel.getAnimations().forEach(function (a) { a.cancel(); a.play(); });
    root.classList.add('lm-open');
  }
  function closePanel() { panel.hidden = true; panel.textContent = ''; root.classList.remove('lm-open'); if (opened >= 0) { opened = -1; relight(); } mark(); }
  function shut() {
    var inside = panel.contains(doc.activeElement), was = opened;
    closePanel();
    if (inside) (was >= 0 ? $('lm-boost') : keys.filter(function (k) { return k.getAttribute('aria-pressed') === 'true'; })[0] || keys[0]).focus({ preventScroll: true });
  }
  function head(name, note) { var h = make('div', 'lm-panel-head'); h.appendChild(make('strong', '', name)); if (note) h.appendChild(note); return h; }
  function showTheme() {
    var t = theme, note = make('span', '', '集まった資料 '), list = make('ul'), more = make('a', 'lm-panel-more', t.n + 'の案内を開く →'), foot = make('div', 'lm-panel-foot'), back = make('button', 'lm-panel-more', '綿毛に戻す');
    note.appendChild(make('b', '', (items.length ? belongs(t).count : t.c).toLocaleString('ja-JP'))); note.appendChild(doc.createTextNode('件'));
    t.l.forEach(function (x) {
      var li = make('li'), a = make('a'), time = make('time', '', dotted(x[2]));
      time.dateTime = x[2]; a.href = x[1]; a.appendChild(time); a.appendChild(make('span', '', x[0])); li.appendChild(a); list.appendChild(li);
    });
    more.href = t.s + '.html'; back.type = 'button';
    back.addEventListener('click', function () { var k = keys.filter(function (x) { return x.dataset.themeKey === t.s; })[0]; choose(null); if (k) k.focus({ preventScroll: true }); });
    foot.appendChild(more); foot.appendChild(back);
    openPanel('is-theme', [head(t.n, note), foot, list]);
  }
  function showDoc(i, again) {
    var x = items[i], a = make('a', 'lm-panel-doc', x.t), foot = make('div', 'lm-panel-foot'), open = make('a', 'lm-panel-more', (KIND_OPEN[x.k] || '開く') + ' ↗'), next;
    opened = i; a.href = open.href = x.u; foot.appendChild(open);
    if (again) { next = make('button', 'lm-panel-more', 'もうひとつ開く'); next.type = 'button'; next.addEventListener('click', function () { $('lm-boost').focus({ preventScroll: true }); boost(); }); foot.appendChild(next); }
    openPanel('is-doc', [head(x.k, x.d ? make('span', '', dotted(x.d)) : null), a, foot]);
    relight(); mark();
  }
  doc.addEventListener('keydown', function (event) { if (event.key === 'Escape' && !panel.hidden && (panel.contains(doc.activeElement) || keyBox.contains(doc.activeElement) || doc.activeElement === $('lm-boost'))) shut(); });

  /* 開いている資料の光に、輪で印をつける。 */
  var ring = make('i', 'lm-mark'), ringAt = 0; ring.setAttribute('aria-hidden', 'true'); ring.hidden = true; stage.appendChild(ring);
  function mark() {
    win.cancelAnimationFrame(ringAt); ringAt = 0;
    if (opened < 0 || !scene || !scene.isReady()) { ring.hidden = true; return; }
    var p = scene.where(opened), show = opened < docs && !scene.state.bursting;
    ring.hidden = !show; if (show) { ring.style.transform = 'translate(' + p[0].toFixed(1) + 'px,' + p[1].toFixed(1) + 'px)'; ring.style.opacity = p[2] < -0.2 ? 0.35 : 1; }
    if (scene.running()) ringAt = win.requestAnimationFrame(mark);
  }

  /* ───────── ブースト：綿毛を飛ばし、資料をひとつ開く ───────── */
  function lucky() {
    var pool = readable ? readable() : items, best = null, depth = -9;
    if (!pool.length) return -1;
    for (var n = 0; n < 24; n++) {   // 手前に見えている光から選ぶ
      var i = items.indexOf(pool[Math.floor(Math.random() * pool.length)]); if (i < 0 || i >= docs || i === last) continue;
      var z = scene && scene.isReady() ? scene.where(i)[2] : 0; if (best === null || z > depth) { best = i; depth = z; } if (depth > 0.55) break;
    }
    last = best; return best === null ? -1 : best;
  }
  var last = -1;
  function boost() {
    if (busy) return;
    var button = $('lm-boost'), moving; busy = 1; button.setAttribute('aria-busy', 'true');
    function done() { busy = 0; button.removeAttribute('aria-busy'); }
    if (theme) choose(null); closePanel(); hits = null; setHits(-1);
    (noScene ? Promise.resolve(null) : needScene()).then(function (s) {
      moving = !!s && !still; relight();
      if (moving) { s.burst(); if (sound) sound.boost(); }
      setTimeout(function () {
        done(); if (theme) return;               // 待つ間に鍵が押されたら、花のほうを優先する
        var i = lucky(); if (i < 0) { $('toast').textContent = '資料の一覧を読み込んでいます。少し待ってから押してください。'; flash(); return; }
        showDoc(i, true); if (sound) sound.card();
      }, moving ? 3300 : 0);
    });
  }
  function flash() { var t = $('toast'); t.classList.add('visible'); setTimeout(function () { t.classList.remove('visible'); }, 3200); }
  $('lm-boost').addEventListener('click', boost);

  /* ───────── 光に触れる・回す ───────── */
  var tip = make('div', 'lm-tip'), over = -1, seenAt = 0, drag = null, chimeAt = 0; tip.setAttribute('aria-hidden', 'true'); stage.appendChild(tip);
  function local(event) { var b = stage.getBoundingClientRect(); return [event.clientX - b.left, event.clientY - b.top, b.width, b.height]; }
  function pick(p, reach) {
    if (!scene || !items.length) return -1;
    var m = theme ? belongs(theme) : hits, i = scene.pick(p[0], p[1], reach, m || null);
    return i < items.length ? i : -1;
  }
  var legend = doc.querySelector('.lm-guide');
  function untip() { over = -1; tip.classList.remove('is-on'); stage.style.cursor = ''; if (scene) scene.hold(false); }
  function hover(event) {
    var now = event.timeStamp; if (now - seenAt < 34) return; seenAt = now;
    var p = local(event), i = pick(p, theme ? 13 : 15); if (scene) scene.lightAt(p[0], p[1]);
    if (i < 0) { untip(); return; }
    if (i !== over) {
      over = i; tip.textContent = ''; tip.appendChild(make('b', '', items[i].k)); tip.appendChild(doc.createTextNode(items[i].t));
      if (!still) scene.pulse(i, 0.75, KIND_RGB[items[i].k]);
      if (sound && now - chimeAt > 95) { chimeAt = now; sound.chime(p[0] / p[2], 0.5); }
    }
    scene.hold(true);
    var w = tip.offsetWidth, h = tip.offsetHeight, top = p[1] - h - 16, right = p[2] - 14; if (top < 70) top = p[1] + 22;
    if (legend && legend.offsetWidth) { var g = legend.getBoundingClientRect(), s = stage.getBoundingClientRect(); if (top < g.bottom - s.top + 8) right = g.left - s.left - 14; }   // 凡例に重ねない
    tip.style.transform = 'translate(' + Math.round(Math.max(12, Math.min(p[0] + 14, right - w))) + 'px,' + Math.round(top) + 'px)';
    tip.classList.add('is-on'); stage.style.cursor = 'pointer';
  }
  stage.addEventListener('pointerdown', function (event) { if (event.button) return; drag = { id: event.pointerId, x: event.clientX, y: event.clientY, at: event.timeStamp, moved: false, touch: event.pointerType === 'touch' }; });
  stage.addEventListener('pointermove', function (event) {
    if (drag && drag.id === event.pointerId) {
      var dx = event.clientX - drag.x, dy = event.clientY - drag.y;
      if (!drag.moved && Math.abs(dx) + Math.abs(dy) > 6) { drag.moved = true; untip(); if (scene) scene.grab(true); try { stage.setPointerCapture(event.pointerId); } catch (e) {} }
      if (drag.moved) {
        if (scene && !theme) scene.turn(dx, drag.touch ? 0 : dy, (event.timeStamp - drag.at) / 1000);
        drag.x = event.clientX; drag.y = event.clientY; drag.at = event.timeStamp;
        if (sound && event.timeStamp - chimeAt > 130 && Math.abs(dx) > 2) { chimeAt = event.timeStamp; sound.chime(local(event)[0] / stage.clientWidth, 0.2); }
        return;
      }
    }
    if (event.pointerType !== 'touch') hover(event);
  });
  function release(event) {
    if (!drag || drag.id !== event.pointerId) return;
    var was = drag; drag = null; if (scene) scene.grab(false);
    if (was.moved || event.type === 'pointercancel') return;
    var i = !was.touch && over >= 0 ? over : pick(local(event), was.touch ? 30 : 16); if (i < 0) { if (!panel.hidden) closePanel(); return; }   // 何もない所なら札を閉じる
    untip(); if (sound) sound.card();
    showDoc(i, false);
  }
  stage.addEventListener('pointerup', release); stage.addEventListener('pointercancel', release);
  stage.addEventListener('pointerleave', untip);
  hero.addEventListener('pointermove', function (event) {
    if (!scene || still || event.pointerType === 'touch') return;
    var b = stage.getBoundingClientRect(); scene.pointer((event.clientX - b.left) / b.width * 2 - 1, (event.clientY - b.top) / b.height * 2 - 1);
  });
  hero.addEventListener('pointerleave', function () { if (scene) scene.pointer(0, 0); });

  /* ───────── 検索と連動 ───────── */
  var query = $('hero-q'), hitBox = $('lm-hits'), typing = 0;
  function setHits(n) { hitBox.hidden = n < 0; hitBox.textContent = n < 0 ? '' : n.toLocaleString('ja-JP') + '件'; }
  function look() {
    var q = query.value.trim();
    if (!q || !find) { setHits(-1); if (hits) { hits = null; relight(); } return; }
    if (theme) choose(null); if (opened >= 0) closePanel();
    var found = find(q), index = new Map(), on = new Uint8Array(docs);
    items.forEach(function (x, i) { index.set(x, i); }); found.forEach(function (x) { var i = index.get(x); if (i < docs) on[i] = 1; });
    hits = found.length ? on : null; setHits(found.length); relight();
  }
  query.addEventListener('input', function () { clearTimeout(typing); typing = setTimeout(look, 170); });
  Array.prototype.forEach.call(doc.querySelectorAll('[data-kind-link]'), function (a) {
    function on() { kindOver = a.dataset.kindLink; relight(); }
    function off() { kindOver = ''; relight(); }
    a.addEventListener('pointerenter', on); a.addEventListener('pointerleave', off); a.addEventListener('focus', on); a.addEventListener('blur', off);
  });
  function receive() {
    var c = win.IchisouzoCatalog; if (!c || !c.items || !c.items.length) return;
    items = c.items; find = c.find; readable = c.readable; members = {};
    if (scene) { colours(); relight(); if (theme) paint(null); }
    if (theme && opened < 0 && !panel.hidden) showTheme();
    if (query.value.trim()) look();
  }
  doc.addEventListener('ichisouzo:catalog', receive); receive();

  /* ───────── 音 ───────── */
  var audio = null, sound = null, asked = false, soundButton = $('lm-sound'), mute = $('lm-mute'), Context = win.AudioContext || win.webkitAudioContext;
  function sounding(on) {
    root.classList.toggle('lm-sounding', on); mute.hidden = !on;
    soundButton.querySelector('span').textContent = on ? '音を止める' : '音を出す';
  }
  function noted(n) {
    setTimeout(function () {
      if (still || covered || doc.hidden || !asked) return;
      var i = n.note < 0 ? 0 : n.note > 8 ? n.note - 5 : n.note; if (i > 8) i -= 5;
      glow(keys[i], 0.18 + n.level * 1.5);
      if (scene && scene.running()) for (var k = 0; k < (n.long ? 5 : 3); k++) scene.pulse(Math.floor(Math.random() * 997), 0.28 + n.level * 1.9, theme ? tint(keys[i]) : [255, 226, 184]);
    }, Math.max(0, (n.at - audio.currentTime) * 1000));
  }
  function soundOn() {
    asked = true; sounding(true); soundButton.setAttribute('aria-busy', 'true');
    // 音を出す許可は、押した瞬間のうちに取る（iOS Safari）。
    if (!audio) audio = new Context();
    try { if (navigator.audioSession) navigator.audioSession.type = 'playback'; } catch (e) {}
    audio.resume(); var tick = audio.createBufferSource(); tick.buffer = audio.createBuffer(1, 1, 22050); tick.connect(audio.destination); tick.start(0);
    (win.LumenSound ? Promise.resolve() : load('assets/lumen-sound.js')).then(function () {
      if (!asked) return;
      if (!sound) sound = win.LumenSound.create(audio, { onNote: noted });
      return sound.start().then(function () { if (theme && asked) sound.theme(theme.s); });
    }).catch(function () { asked = false; sounding(false); $('toast').textContent = '音を読み込めませんでした。通信状態を確かめて、もう一度押してください。'; flash(); })
      .then(function () { soundButton.removeAttribute('aria-busy'); });
  }
  function soundOff() {
    asked = false; sounding(false); if (!sound) return;
    sound.stop().then(function () { if (!asked && audio) { audio.suspend(); try { if (navigator.audioSession) navigator.audioSession.type = 'auto'; } catch (e) {} } });
  }
  if (Context) soundButton.addEventListener('click', function () { if (asked) soundOff(); else soundOn(); }); else soundButton.hidden = true;
  mute.addEventListener('click', function () { soundOff(); (covered ? $('theme-toggle') : soundButton).focus({ preventScroll: true }); });

  /* ───────── 動きを止める ───────── */
  var motionButton = $('lm-motion'), reduce = win.matchMedia('(prefers-reduced-motion: reduce)'), KEY = 'ichisouzo-motion';
  function kept() { try { return win.localStorage.getItem(KEY); } catch (e) { return null; } }
  function setStill(on, keep) {
    var was = still; still = on; root.classList.toggle('lm-still', on);
    motionButton.querySelector('span').textContent = on ? '動かす' : '動きを止める';
    if (keep) try { win.localStorage.setItem(KEY, on ? 'off' : 'on'); } catch (e) {}
    run(); if (scene && on && !was) scene.settle(); if (opened >= 0) mark();
  }
  motionButton.addEventListener('click', function () { setStill(!still, true); });
  function followSetting() { var k = kept(); setStill(k ? k === 'off' : reduce.matches); }
  if (reduce.addEventListener) reduce.addEventListener('change', followSetting);
  followSetting();

  /* ───────── 画面の外では休む。ヘッダーの色は、本文の紙面が届いたら替える。 ───────── */
  var line = make('i', 'lm-line'), colour = doc.querySelector('meta[name="theme-color"]'); line.setAttribute('aria-hidden', 'true'); sheet.insertBefore(line, sheet.firstChild);
  function onSheet(on) {
    header.classList.toggle('is-on-sheet', on);
    if (colour) colour.content = on ? win.getComputedStyle(root).getPropertyValue('--paper').trim() || '#f4f7f6' : '#06191e';
  }
  function watch(top, then) { new IntersectionObserver(function (list) { then(!list[list.length - 1].isIntersecting); }, { rootMargin: -top + 'px 0px 200000px 0px' }).observe(line); }
  function follow() {
    if (!('IntersectionObserver' in win)) return;
    watch(Math.round(header.offsetHeight * 0.6), onSheet);
    watch(0, function (on) { covered = on; run(); if (!on && opened >= 0) mark(); });
    $('theme-toggle').addEventListener('click', function () { setTimeout(function () { onSheet(header.classList.contains('is-on-sheet')); }, 0); });
  }
  doc.addEventListener('visibilitychange', function () { run(); if (audio && asked) { if (doc.hidden) audio.suspend(); else audio.resume(); } if (!doc.hidden && opened >= 0) mark(); });

  /* 冒頭が画面に収まるときだけ固定し、その上に本文の紙面を重ねる。 */
  function fit() { root.classList.toggle('lm-pin', wide() && hero.offsetHeight <= win.innerHeight + 2); place(); if (opened >= 0) mark(); }
  /* 下まで読んだあと、Ctrl+K やタブ操作で冒頭へ戻ったとき。欄が紙面の下に隠れたままにならないよう、上まで戻す。 */
  hero.addEventListener('focusin', function (event) {
    var at = event.target.getBoundingClientRect(), card = panel.getBoundingClientRect();
    // 札の下に隠れた欄やリンクへ移ったら、札を閉じて見えるようにする（花はそのまま）
    if (!panel.hidden && !panel.contains(event.target) && at.left < card.right && at.right > card.left && at.top < card.bottom && at.bottom > card.top) closePanel();
    if (at.bottom < line.getBoundingClientRect().top - 6) return;
    win.scrollTo({ top: 0, behavior: still || win.scrollY > win.innerHeight * 1.5 ? 'instant' : 'smooth' });
  });
  var fitting = 0; function refit() { win.cancelAnimationFrame(fitting); fitting = win.requestAnimationFrame(fit); }
  if ('ResizeObserver' in win) new ResizeObserver(refit).observe(stage); else refit(); win.addEventListener('resize', refit);

  /* 花の棚：指した所をほのかに照らす。 */
  var shelf = doc.querySelector('.tr-themes nav');
  if (shelf && win.matchMedia('(hover: hover)').matches) shelf.addEventListener('pointermove', function (event) {
    var a = event.target.closest('a'); if (!a || still) return; var b = a.getBoundingClientRect();
    a.style.setProperty('--mx', ((event.clientX - b.left) / b.width * 100).toFixed(1) + '%'); a.style.setProperty('--my', ((event.clientY - b.top) / b.height * 100).toFixed(1) + '%');
  });

  /* 「ラボについて」の庭の絵（スマホの背景）は、近づいてから読み込む。 */
  var about = $('about');
  if (about && 'IntersectionObserver' in win) new IntersectionObserver(function (list, self) {
    if (list.some(function (x) { return x.isIntersecting; })) { about.classList.add('lm-garden'); self.disconnect(); }
  }, { rootMargin: '900px 0px' }).observe(about);

  /* 最初の表示が終わったら鍵盤を灯し、手が空いてから場面を用意する。先に始めると、描く準備が重なって最初の表示が遅れる。
     通信量を抑える設定のときは、場面は鍵を押すまで読み込まない。 */
  var saving = navigator.connection && navigator.connection.saveData, painted = false;
  /* 大きさを測るのも最初の表示のあと（先に測ると、画面全体の割り付けが二度走る）。途中の位置から開く再読み込み・「戻る」では、すぐに合わせる。 */
  var visit = win.performance && performance.getEntriesByType && performance.getEntriesByType('navigation')[0], fresh = !win.location.hash && !!visit && visit.type === 'navigate';
  if (!fresh) follow();
  function idle(f) { (win.requestIdleCallback || function (g) { return setTimeout(g, 300); })(f, { timeout: 2500 }); }
  /* 画面の更新が滞りなく続くまで待つ（長くても3秒）。描く準備で忙しいうちに場面を始めると、操作が一瞬止まる。 */
  function steady(f) {
    var last = 0, good = 0, from = performance.now();
    win.requestAnimationFrame(function look(now) {
      good = last && now - last < 34 ? good + 1 : 0; last = now;
      if (good >= 8 || performance.now() - from > 3000) f(); else win.requestAnimationFrame(look);
    });
  }
  function afterPaint() {
    if (painted) return; painted = true; if (fresh) follow();
    win.requestAnimationFrame(function () { root.classList.add('lm-lit'); });
    if (saving) return;
    var ready = function () { steady(function () { idle(function () { needScene(); }); }); };
    if (doc.readyState === 'complete') ready(); else win.addEventListener('load', ready);
  }
  try {
    if ((win.PerformanceObserver.supportedEntryTypes || []).indexOf('paint') < 0) throw new Error('paint');
    new PerformanceObserver(function (list, self) { if (list.getEntriesByName('first-contentful-paint').length) { self.disconnect(); afterPaint(); } }).observe({ type: 'paint', buffered: true });
  } catch (e) { win.addEventListener('load', function () { setTimeout(afterPaint, 400); }); }
  win.addEventListener('load', function () { setTimeout(function () { if (!doc.hidden) afterPaint(); }, 4000); });   // 表示の知らせが来ない環境のための控え

  win.LumenHome = { choose: choose, boost: boost, state: function () { return { theme: theme && theme.s, opened: opened, still: still, covered: covered, scene: !!scene, running: !!scene && scene.running(), sound: !!sound && sound.running() }; }, scene: function () { return scene; }, audio: function () { return audio; } };
}());
