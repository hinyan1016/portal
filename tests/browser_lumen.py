"""トップ冒頭（光る綿毛・ガラスの鍵盤・音）の操作を実Chromiumで検証。

  python tests/browser_lumen.py                 4つの組を同時に実行
  python tests/browser_lumen.py --part pc       組を1つだけ（pc / phone / fallback / flash）
  python tests/browser_lumen.py --shots <dir>   画面も保存

3Dの場面（WebGL2）が使えない環境では pc・phone・flash を検査できない。その場合は exit 2（未検査）で、合格ではない。
exit 0=合格／1=不合格／2=未検査あり。
"""
import argparse
import concurrent.futures
import functools
import http.server
import io
import json
import subprocess
import sys
import threading
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
GPU = ['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'] if sys.platform == 'win32' else ['--enable-gpu', '--ignore-gpu-blocklist']
PARTS = ('pc', 'phone', 'fallback', 'flash')
LIVE = "document.documentElement.classList.contains('lm-live')"
# 鍵盤が現れる動きの途中で押すと、Playwright が位置を合わせようとして画面を送ってしまう。開いたときも読み直したときも、灯り終わるのを待つ。
LIT = "[...document.querySelectorAll('.lm-key,#lm-boost')].every(k => k.getAnimations().every(a => a.playState === 'finished'))"
CATALOG = 'window.IchisouzoCatalog && IchisouzoCatalog.items.length > 0'
# 出口につながる音を横から測る。
TAP = """(function(){var c=AudioNode.prototype.connect;AudioNode.prototype.connect=function(t){
if(t instanceof AudioDestinationNode&&!(this instanceof AudioBufferSourceNode)){var a=this.context.createAnalyser();a.fftSize=32768;c.call(this,a);window.__tap=a;}return c.apply(this,arguments);};
window.__level=function(){if(!window.__tap)return -200;var b=new Float32Array(32768);__tap.getFloatTimeDomainData(b);var s=0;for(var i=0;i<b.length;i++)s+=b[i]*b[i];return Math.round(200*Math.log10(Math.sqrt(s/b.length)+1e-10))/10;};})();"""


class Unchecked(Exception):
    pass


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def page(browser, base, errors, size=(1440, 900), script='', ready=True, **kw):
    phone = size[0] < 700
    ctx = browser.new_context(viewport={'width': size[0], 'height': size[1]}, is_mobile=phone, has_touch=phone, **kw)
    if script:
        ctx.add_init_script(script)
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errors.append(str(e)))
    pg.goto(base, wait_until='load')
    if ready:
        pg.wait_for_function(CATALOG)
        try:
            pg.wait_for_function(LIVE, timeout=15000)
        except Exception:
            raise Unchecked('この環境では WebGL2 の場面を描けません')
        pg.wait_for_function(LIT)
    return ctx, pg


def state(pg):
    return pg.evaluate('LumenHome.state()')


def shot(pg, a, name):
    if a.shots:
        Path(a.shots).mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(Path(a.shots) / (name + '.png')))


def overflow(pg):
    return pg.evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth')


def front(pg, wide=True):
    """画面の手前に見えていて、ほかの部品に隠れていない光を1つ選ぶ。"""
    return pg.evaluate("""(wide) => { var s = LumenHome.scene(), b = document.querySelector('.lm-stage').getBoundingClientRect(), n = IchisouzoCatalog.items.length;
      for (var i = 0; i < n; i++) { var p = s.where(i), x = p[0] + b.left, y = p[1] + b.top; if (p[2] < 0.55 || x < 0 || y < 90 || x > innerWidth || y > innerHeight) continue;
        var e = document.elementFromPoint(x, y); if (e && (e.closest('.lm-stage') || e.tagName === 'CANVAS')) return { i: s.pick(p[0], p[1], 15, null), x: x, y: y }; } return null; }""", wide)


def check_pc(p, base, a, note):
    browser = p.chromium.launch(args=GPU)
    errors = []
    ctx, pg = page(browser, base, errors, script=TAP)
    # 最初は音が出ず、動いている
    first = state(pg)
    assert first['running'] and not first['sound'] and not first['still'], first
    assert pg.evaluate('LumenHome.audio()') is None, '押す前に音の準備をしている'
    assert pg.locator('#lm-mute').is_hidden()
    assert pg.evaluate("document.documentElement.classList.contains('lm-pin')"), '冒頭が固定されていない'
    assert not overflow(pg)
    # 光に触れると題名、押すと札
    at = front(pg)
    assert at and at['i'] >= 0, at
    pg.mouse.move(at['x'] - 40, at['y'] - 30)
    pg.mouse.move(at['x'], at['y'], steps=4)
    pg.wait_for_selector('.lm-tip.is-on')
    shot(pg, a, 'pc-tip')
    # 札を読んでから押しても、札と同じ資料が開く（光が回って別の資料に替わらない）。札は凡例に重ならない
    pg.wait_for_timeout(1500)
    told = pg.locator('.lm-tip').evaluate('e => e.lastChild.textContent')
    apart = pg.evaluate("() => { var a = document.querySelector('.lm-tip').getBoundingClientRect(), b = document.querySelector('.lm-guide').getBoundingClientRect(); return a.right <= b.left || a.top >= b.bottom || a.bottom <= b.top; }")
    assert apart, '光の札が凡例に重なる'
    pg.mouse.down()
    pg.mouse.up()
    pg.wait_for_selector('#lm-panel.is-doc')
    got = state(pg)['opened']
    item = pg.evaluate('(i) => { var x = IchisouzoCatalog.items[i]; return [x.t, x.u, x.k]; }', got)
    assert item[0] == told, (item[0], told)
    assert pg.locator('.lm-panel-doc').inner_text() == item[0] and pg.locator('.lm-panel-doc').get_attribute('href') == item[1]
    assert pg.locator('.lm-mark').is_visible(), '開いた資料の光に印がない'
    shot(pg, a, 'pc-doc')
    pg.locator('.lm-panel-close').click()
    assert pg.locator('#lm-panel').is_hidden() and state(pg)['opened'] == -1
    # つかんで回す
    before = pg.evaluate('LumenHome.scene().state.yaw')
    pg.mouse.move(980, 330)
    pg.mouse.down()
    pg.mouse.move(1160, 330, steps=8)
    pg.mouse.up()
    turned = pg.evaluate('LumenHome.scene().state.yaw') - before
    assert turned > 0.35, turned
    assert pg.locator('#lm-panel').is_hidden(), '回しただけで札が開いた'
    # 鍵盤：矢印で移り、Enter で花が咲き、Esc で札が閉じる
    keys = pg.locator('.lm-key')
    assert keys.count() == 9
    assert pg.evaluate("[...document.querySelectorAll('.lm-key')].filter(k => k.tabIndex === 0).length") == 1
    keys.nth(0).focus()
    for name in ('ArrowRight', 'ArrowRight', 'ArrowRight', 'ArrowRight'):
        pg.keyboard.press(name)
    assert pg.evaluate("document.activeElement.dataset.themeKey") == 'stroke'
    pg.keyboard.press('Enter')
    pg.wait_for_function("LumenHome.scene().state.reveal > 0.98", timeout=9000)
    assert keys.nth(4).get_attribute('aria-pressed') == 'true' and state(pg)['theme'] == 'stroke'
    panel = pg.locator('#lm-panel.is-theme')
    count = pg.evaluate("""() => { var d = JSON.parse(document.getElementById('lumen-data').textContent), t = d.themes[4], w = new RegExp(t.w), c = new RegExp(d.cut);
      return IchisouzoCatalog.items.filter(x => x.tags.some(g => g.indexOf(t.g) >= 0) || w.test(x.t.split(c)[0])).length; }""")
    assert (format(count, ',') + '件') in panel.inner_text().replace('\n', ''), panel.inner_text()
    assert panel.locator('li a').count() == 3 and panel.locator('a.lm-panel-more').get_attribute('href') == 'stroke.html'
    box, first_key = panel.bounding_box(), pg.evaluate("Math.min(...[...document.querySelectorAll('.lm-key')].map(k => k.getBoundingClientRect().top))")
    assert box['y'] > 76 and box['y'] + box['height'] <= first_key + 1, (box, first_key)
    shot(pg, a, 'pc-stroke')
    pg.keyboard.press('Escape')
    assert panel.is_hidden() and pg.evaluate("document.activeElement.dataset.themeKey") == 'stroke'
    keys.nth(4).click()
    assert state(pg)['theme'] is None and keys.nth(4).get_attribute('aria-pressed') == 'false'
    # 検索の入力と光・件数が連動する
    pg.fill('#hero-q', '片頭痛')
    pg.wait_for_function("!document.getElementById('lm-hits').hidden")
    found = pg.evaluate("IchisouzoCatalog.find('片頭痛').length")
    assert pg.locator('#lm-hits').inner_text() == format(found, ',') + '件' and found > 5, found
    # 候補の一覧は、冒頭の画面に全部収まる（冒頭は固定なので、はみ出すと読めない）
    pg.wait_for_selector('.tr-suggest a')
    box = pg.locator('.tr-suggest').bounding_box()
    assert box['y'] >= 64 and box['y'] + box['height'] <= 900, box
    shot(pg, a, 'pc-search')
    pg.fill('#hero-q', '')
    pg.wait_for_function("document.getElementById('lm-hits').hidden")
    # 音：押すと鳴り、止めると消える。開き直しても勝手に鳴らない
    pg.click('#lm-sound')
    pg.wait_for_function("LumenHome.state().sound && LumenHome.audio().state === 'running'", timeout=15000)
    assert pg.locator('#lm-sound').inner_text().strip() == '音を止める' and pg.locator('#lm-mute').is_visible()
    keys.nth(0).click()
    pg.wait_for_timeout(2600)
    loud = pg.evaluate('__level()')
    assert -46 < loud < -9, loud
    shot(pg, a, 'pc-sound')
    pg.click('#lm-mute')
    pg.wait_for_function("LumenHome.audio().state === 'suspended'", timeout=4000)
    assert pg.locator('#lm-sound').inner_text().strip() == '音を出す' and pg.locator('#lm-mute').is_hidden()
    # ブースト：綿毛に戻って飛び、資料が1件開く
    pg.click('#lm-boost')
    assert pg.evaluate('LumenHome.scene().state.bursting') and state(pg)['theme'] is None
    pg.wait_for_selector('#lm-panel.is-doc', timeout=9000)
    one = state(pg)['opened']
    assert one >= 0 and pg.locator('.lm-panel-doc').inner_text() == pg.evaluate('(i) => IchisouzoCatalog.items[i].t', one)
    shot(pg, a, 'pc-boost')
    pg.locator('.lm-panel-close').click()
    # 動きを止める：止まり、次に開いたときも止まっている
    pg.click('#lm-motion')
    assert state(pg)['still'] and not state(pg)['running'] and pg.locator('#lm-motion').inner_text().strip() == '動かす'
    pg.reload(wait_until='load')
    pg.wait_for_function(LIVE)
    pg.wait_for_function(LIT)
    assert state(pg)['still'] and not state(pg)['running'] and pg.evaluate('LumenHome.audio()') is None
    keys.nth(7).click()
    pg.wait_for_function("LumenHome.scene().state.reveal === 1", timeout=9000)
    pg.click('#lm-motion')
    assert not state(pg)['still'] and state(pg)['running']
    # 下まで読んだあと Ctrl+K やタブ操作で冒頭の欄へ移ると、隠れたままにならず上まで戻る
    for how in ('Control+k', 'Shift+Tab'):
        pg.evaluate("window.scrollTo({ top: 2600, behavior: 'instant' })")
        pg.wait_for_function('LumenHome.state().covered')
        if how == 'Shift+Tab':
            pg.evaluate("document.querySelector('.lm-sheet a').focus({ preventScroll: true })")
        pg.keyboard.press(how)
        pg.wait_for_function("window.scrollY < 4 && !!document.activeElement.closest('.tg-hero')", timeout=4000)
    pg.evaluate('document.activeElement.blur()')
    # 下へ送ると場面は休み、ヘッダーが紙の色になる。戻ると再開する
    pg.evaluate("window.scrollTo({ top: 1500, behavior: 'instant' })")
    pg.wait_for_function('LumenHome.state().covered && !LumenHome.state().running')
    assert pg.evaluate("document.querySelector('.site-header').classList.contains('is-on-sheet')")
    pg.evaluate("window.scrollTo({ top: 0, behavior: 'instant' })")
    pg.wait_for_function('LumenHome.state().running')
    assert not pg.evaluate("document.querySelector('.site-header').classList.contains('is-on-sheet')")
    ctx.close()
    assert not errors, errors
    note(part='pc', themeCount=count, search=found, soundLevel=loud, turned=round(turned, 2))
    browser.close()


def check_phone(p, base, a, note):
    browser = p.chromium.launch(args=GPU)
    errors, sizes = [], []
    # 鍵盤が現れる途中で触れても、すぐ花が選ばれ、画面は動かない
    ctx, pg = page(browser, base, errors, (320, 844), ready=False)
    pg.wait_for_function("document.documentElement.classList.contains('lm-lit')")
    pg.touchscreen.tap(*pg.evaluate("(function(r){return [r.left+r.width/2,r.top+r.height/2]}(document.querySelector('[data-theme-key=parkinson]').getBoundingClientRect()))"))
    pg.wait_for_function("LumenHome.state().theme === 'parkinson'", timeout=2000)
    pg.wait_for_timeout(500)
    assert pg.evaluate('scrollY') == 0
    ctx.close()
    for size in ((390, 844), (320, 844), (820, 1180), (960, 768), (1024, 768), (1180, 820)):
        ctx, pg = page(browser, base, errors, size, script=TAP)
        assert not overflow(pg), size
        # 鍵の名前が鍵からはみ出さない
        out = pg.evaluate("""() => [...document.querySelectorAll('.lm-key')].filter(k => { var n = k.querySelector('.lm-key-name'), r = document.createRange(); r.selectNodeContents(n);
          var t = r.getBoundingClientRect(), b = k.getBoundingClientRect(); return t.top < b.top + 14 || t.bottom > b.bottom + 1 || t.left < b.left || t.right > b.right; }).map(k => k.textContent)""")
        assert not out, (size, out)
        small = pg.evaluate("""() => [...document.querySelectorAll('.lm-key,#lm-boost,#lm-sound,#lm-motion')].map(b => { var r = b.getBoundingClientRect(); return [b.id || b.dataset.themeKey, Math.round(r.width), Math.round(r.height)]; }).filter(r => r[1] < 24 || r[2] < 40)""")
        assert not small, (size, small)
        # 検索の例が途中で切れない
        cut = pg.evaluate("""() => { var i = document.getElementById('hero-q'), s = getComputedStyle(i), m = document.createElement('span'); m.textContent = i.placeholder;
          ['font', 'letterSpacing', 'fontFeatureSettings', 'fontKerning'].forEach(k => { m.style[k] = s[k]; }); m.style.position = 'absolute'; m.style.whiteSpace = 'pre';
          document.body.appendChild(m); var w = m.getBoundingClientRect().width; m.remove(); return Math.round(w - i.clientWidth + parseFloat(s.paddingLeft) + parseFloat(s.paddingRight)); }""")
        assert cut <= 0, (size, cut)
        # いちばん長い札でも、鍵盤を隠さず画面に収まる
        for slug in ('parkinson', 'dementia'):
            pg.click('[data-theme-key=' + slug + ']')
            pg.wait_for_function("(function(p){return !p.hidden && p.getAnimations().every(function(x){return x.playState === 'finished';});}(document.getElementById('lm-panel')))")
            top, bottom, left, right = pg.evaluate("(function(r){return [r.top,r.bottom,r.left,r.right]}(document.getElementById('lm-panel').getBoundingClientRect()))")
            keys = pg.evaluate("Math.min(...[...document.querySelectorAll('.lm-key')].map(k => k.getBoundingClientRect().top + scrollY))") - pg.evaluate('scrollY')
            assert left >= 0 and right <= size[0] and bottom <= keys + 1 and top >= 0, (size, slug, top, bottom, keys)
            assert not overflow(pg), (size, slug)
            if size[0] > 900:
                # 札は検索欄に重ならず、札の見出しと案内も重ならない
                gap, crossed = pg.evaluate("""() => { var P = document.getElementById('lm-panel'), box = e => { var r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
                  var t = box(P.querySelector('.lm-panel-head strong')), f = [...P.querySelectorAll('.lm-panel-foot > *')].map(box);
                  return [P.getBoundingClientRect().left - document.querySelector('.tg-search-field').getBoundingClientRect().right, f.some(r => r.left < t.right && r.right > t.left && r.top < t.bottom && r.bottom > t.top)]; }""")
                assert gap >= 10 and not crossed, (size, slug, gap, crossed)
        pg.wait_for_function("LumenHome.scene().state.reveal > 0.98 && !LumenHome.scene().state.mixing", timeout=9000)
        shot(pg, a, 'panel-%d' % size[0])
        if size[0] < 900:
            # 札の下に隠れた検索欄へ移ると、札が閉じて欄が見える（花は残る）
            pg.focus('#hero-q')
            pg.wait_for_function("document.getElementById('lm-panel').hidden && LumenHome.state().theme === 'dementia'")
            pg.evaluate('document.activeElement.blur()')
            pg.click('[data-theme-key=dementia]')
            pg.click('[data-theme-key=dementia]')
            pg.wait_for_function("!document.getElementById('lm-panel').hidden")
        pg.locator('.lm-panel-close').click()
        pg.click('[data-theme-key=dementia]')
        assert state(pg)['theme'] is None
        sizes.append(size)
        if size == (390, 844):
            # 綿毛の上を指でなぞっても、ページは縦に動く
            assert pg.evaluate("getComputedStyle(document.querySelector('.lm-stage')).touchAction") == 'pan-y'
            cdp = ctx.new_cdp_session(pg)
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': 280, 'y': 300}]})
            for k in range(1, 13):
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': 280, 'y': 300 - k * 14}]})
                pg.wait_for_timeout(16)
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
            pg.wait_for_timeout(300)
            moved = pg.evaluate('scrollY')
            assert moved > 90, moved
            pg.evaluate("window.scrollTo({ top: 0, behavior: 'instant' })")
            pg.wait_for_function('LumenHome.scene().state.morph === 0', timeout=6000)
            at = front(pg, False)
            assert at, '触れられる光が見つからない'
            pg.touchscreen.tap(at['x'], at['y'])
            pg.wait_for_selector('#lm-panel.is-doc')
            shot(pg, a, 'phone-doc')
            pg.locator('.lm-panel-close').click()
            pg.click('#lm-sound')
            pg.wait_for_function("LumenHome.state().sound && LumenHome.audio().state === 'running'", timeout=15000)
            pg.wait_for_timeout(2200)
            loud = pg.evaluate('__level()')
            assert -46 < loud < -9, loud
            pg.click('#lm-sound')
            pg.click('#lm-boost')
            pg.wait_for_selector('#lm-panel.is-doc', timeout=9000)
            shot(pg, a, 'phone-boost')
        ctx.close()
    assert not errors, errors
    note(part='phone', sizes=sizes, touchScroll=round(moved), soundLevel=loud)
    browser.close()


def check_fallback(p, base, a, note):
    """場面・スクリプト・動きが使えないときも、同じ案内にたどり着ける。"""
    browser = p.chromium.launch()
    errors, done = [], []
    # WebGL なし：静止画の綿毛と、花の画像
    for size in ((1440, 900), (390, 844)):
        ctx, pg = page(browser, base, errors, size, ready=False)
        pg.wait_for_function(CATALOG)
        assert pg.locator('.lm-poster').evaluate("(i) => i.decode().then(() => i.naturalWidth > 0 && /poster-(640|1100)[.]webp/.test(i.currentSrc))")
        corner = pg.evaluate("() => { var b = document.querySelector('.lm-bloom').getBoundingClientRect(); return { x: Math.min(innerWidth - 8, Math.max(2, b.left + 5)), y: Math.max(2, b.top + b.height * 0.2), width: 4, height: 4 }; }")
        before = pg.screenshot(clip=corner)
        pg.click('[data-theme-key=sleep]')
        pg.wait_for_selector('.lm-bloom img.is-on')
        assert pg.evaluate("document.documentElement.classList.contains('lm-flowered')") and pg.locator('#lm-panel.is-theme li a').count() == 3
        assert not state(pg)['scene'], 'この組は WebGL なしで動かす'
        pg.wait_for_timeout(900)
        # 花の写真の黒い背景が、四角く見えない（隅が元より暗くならない）
        pg.wait_for_timeout(500)
        was, now = (ImageStat.Stat(Image.open(io.BytesIO(x)).convert('L')).mean[0] for x in (before, pg.screenshot(clip=corner)))
        assert now > was - 6, ('花の背景が四角く見える', was, now)
        shot(pg, a, 'fallback-%d' % size[0])
        pg.click('#lm-boost')
        pg.wait_for_selector('#lm-panel.is-doc')
        assert state(pg)['theme'] is None and not pg.evaluate("document.documentElement.classList.contains('lm-flowered')")
        assert not overflow(pg)
        ctx.close()
    done.append('no-webgl')
    # JavaScript なし：押せない部品を出さず、検索と案内のリンクは残す
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, java_script_enabled=False)
    pg = ctx.new_page()
    pg.goto(base, wait_until='load')
    for name in ('.lm-play', '.lm-controls', '#lm-panel', '#lm-mute'):
        assert pg.locator(name).is_hidden(), name
    assert pg.locator('.lm-poster').is_visible() and pg.locator('#themes a').count() == 9
    shot(pg, a, 'fallback-nojs')
    ctx.close()
    done.append('no-js')
    # 操作のスクリプトだけ届かないとき：押しても動かない部品を残さない
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    ctx.route('**/lumen-ui.js*', lambda r: r.abort())
    pg = ctx.new_page()
    pg.goto(base, wait_until='load')
    pg.wait_for_function("!document.documentElement.classList.contains('lm-js')")
    assert pg.locator('.lm-play').is_hidden() and pg.locator('.lm-controls').is_hidden()
    ctx.close()
    done.append('no-ui-script')
    # 音のスクリプトが届かないとき：元の表示に戻り、知らせる
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    ctx.route('**/lumen-sound.js*', lambda r: r.abort())
    pg = ctx.new_page()
    pg.goto(base, wait_until='load')
    pg.click('#lm-sound')
    pg.wait_for_selector('#toast.visible')
    assert pg.locator('#lm-sound').inner_text().strip() == '音を出す' and pg.locator('#lm-mute').is_hidden()
    ctx.close()
    done.append('no-sound-script')
    # 通信量を抑える設定：鍵を押すまで場面を読み込まない
    asked = []
    ctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    ctx.add_init_script("Object.defineProperty(navigator, 'connection', { value: { saveData: true } })")
    pg = ctx.new_page()
    pg.on('request', lambda r: asked.append(r.url.split('/')[-1].split('?')[0]))
    pg.goto(base, wait_until='networkidle')
    pg.wait_for_timeout(1200)
    assert 'lumen-scene.js' not in asked and 'lumen-sound.js' not in asked
    pg.click('[data-theme-key=vertigo]')
    pg.wait_for_selector('.lm-bloom img.is-on')
    assert 'lumen-scene.js' in asked
    ctx.close()
    done.append('save-data')
    browser.close()
    # 動きを減らす設定：止まった状態で始まり、花は途中を見せずに替わる
    browser = p.chromium.launch(args=GPU)
    try:
        ctx, pg = page(browser, base, errors, reduced_motion='reduce')
        assert state(pg)['still'] and not state(pg)['running']
        pg.click('[data-theme-key=numbness]')
        pg.wait_for_function('LumenHome.scene().state.reveal === 1 && LumenHome.scene().state.morph === 1')
        pg.click('#lm-boost')
        pg.wait_for_selector('#lm-panel.is-doc', timeout=2500)
        assert not state(pg)['running'] and not pg.evaluate("document.getAnimations().some(x => x.playState === 'running' && x.effect.getComputedTiming().iterations === Infinity)")
        shot(pg, a, 'still-boost')
        ctx.close()
        done.append('reduced-motion')
    finally:
        browser.close()
    assert not errors, errors
    note(part='fallback', cases=done)


# 光の点滅を WCAG 2.3.1 の「一般閃光」の基準で測る。
# 画面を約15pxのますに平均し、明るさが10%以上変わって戻る往復（暗い側が0.8未満）を、ますごとに数える。
# 1秒に3往復を超えたますが、341×256px のどこかで25%以上を占めたら不合格。離れて瞬く細かい光もまとめて数えるので、基準より厳しい。
FLASH = """async (kind) => {
  var s = LumenHome.scene(), c = document.querySelector('.lm-stage canvas'), W = Math.round(innerWidth / 15), H = Math.round(innerHeight / 15), o = document.createElement('canvas'), g; o.width = W; o.height = H;
  g = o.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high';
  var lut = new Float32Array(256), n = W * H, i, f, x, y, frames = 390; for (i = 0; i < 256; i++) lut[i] = i / 255 <= 0.04045 ? i / 255 / 12.92 : Math.pow((i / 255 + 0.055) / 1.055, 2.4);
  s.stop(); s.state.manual = true;
  if (kind === 'burst') s.burst(); else { await s.preload('sleep'); await s.preload('stroke'); await s.bloom('sleep', null); }
  var ref = new Float32Array(n).fill(-1), dir = new Int8Array(n), turns = [], mean = []; for (i = 0; i < n; i++) turns.push([]);
  for (f = 0; f < frames; f++) {
    if (kind === 'swap' && f === 200) await s.bloom('stroke', null);
    s.frame(1 / 60); g.drawImage(c, 0, 0, W, H); var d = g.getImageData(0, 0, W, H).data, sum = 0;
    for (i = 0; i < n; i++) { var l = 0.2126 * lut[d[i * 4]] + 0.7152 * lut[d[i * 4 + 1]] + 0.0722 * lut[d[i * 4 + 2]]; sum += l;
      if (ref[i] < 0 || dir[i] > 0 && l > ref[i] || dir[i] < 0 && l < ref[i]) { ref[i] = l; continue; }
      if (Math.abs(l - ref[i]) >= 0.1 && Math.min(l, ref[i]) < 0.8) { turns[i].push(f); dir[i] = l > ref[i] ? 1 : -1; ref[i] = l; } }
    mean.push(sum / n);
  }
  var bw = Math.round(341 / 15), bh = Math.round(256 / 15), worst = 0, sat = new Int32Array((W + 1) * (H + 1));
  for (f = 0; f + 60 <= frames; f += 10) {
    for (y = 0; y < H; y++) { var r = 0; for (x = 0; x < W; x++) { if (turns[y * W + x].filter(function (t) { return t >= f && t < f + 60; }).length > 6) r++; sat[(y + 1) * (W + 1) + x + 1] = sat[y * (W + 1) + x + 1] + r; } }
    for (y = bh; y <= H; y++) for (x = bw; x <= W; x++) worst = Math.max(worst, (sat[y * (W + 1) + x] - sat[(y - bh) * (W + 1) + x] - sat[y * (W + 1) + x - bw] + sat[(y - bh) * (W + 1) + x - bw]) / (bw * bh));
  }
  s.state.manual = false; s.start();
  return { area: worst, meanFrom: Math.min.apply(null, mean), meanTo: Math.max.apply(null, mean) };
}"""


def check_flash(p, base, a, note):
    browser = p.chromium.launch(args=GPU)
    errors, got = [], {}
    ctx, pg = page(browser, base, errors)
    for kind in ('burst', 'swap'):
        r = pg.evaluate(FLASH, kind)
        got[kind] = {k: round(v, 4) for k, v in r.items()}
        assert r['area'] < 0.25, (kind, r)
        pg.reload(wait_until='load')
        pg.wait_for_function(LIVE)
        pg.wait_for_function(LIT)
    ctx.close()
    browser.close()
    assert not errors, errors
    note(part='flash', **got)


def run(part, a):
    server, base = None, a.url and a.url.rstrip('/') + '/'
    if not base:
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(ROOT)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = 'http://127.0.0.1:%d/' % server.server_port
    try:
        with sync_playwright() as p:
            globals()['check_' + part](p, base, a, lambda **kw: print('PASS ' + json.dumps(kw, ensure_ascii=False), flush=True))
        return 0
    except Unchecked as e:
        print('SKIP %s 未検査：%s' % (part, e), flush=True)
        return 2
    finally:
        if server:
            server.shutdown()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url')
    ap.add_argument('--shots')
    ap.add_argument('--part', choices=PARTS)
    a = ap.parse_args()
    if a.part:
        return run(a.part, a)
    more = (['--url', a.url] if a.url else []) + (['--shots', a.shots] if a.shots else [])
    with concurrent.futures.ThreadPoolExecutor(len(PARTS)) as pool:
        codes = list(pool.map(lambda part: subprocess.run([sys.executable, '-X', 'utf8', __file__, '--part', part] + more).returncode, PARTS))
    print(json.dumps(dict(zip(PARTS, codes))))
    return 1 if 1 in codes else max(codes)


if __name__ == '__main__':
    sys.exit(main())
