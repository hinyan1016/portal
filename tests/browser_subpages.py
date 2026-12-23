"""トップ以外の12ページ（テーマ別9枚・使い方・更新一覧・コメント）の見た目と操作を、実際のブラウザで確かめる。

  python tests/browser_subpages.py                4つの組を同時に実行
  python tests/browser_subpages.py --part layout  組を1つだけ（layout / contrast / modes / engines）

layout    幅320〜2560pxの横はみ出し、切れた文字、押せない所、届かないファイル、書体に無い文字、119番の案内の位置
contrast  文字と、その後ろに実際に描かれた色の差（明・暗、スマホ・PC）。花や写真の上の文字も画素で測る
modes     最初の1枚（花を灯す前）、開いた直後の移動、JavaScriptなし、動きを減らす設定、データ節約、印刷、キーボード、明暗の切り替え、光が止まるまで、ヘッダーの色
engines   Firefox と WebKit（Safari系）
exit 0=合格／1=不合格。Google Fonts が届かないときは、文字の幅が本番と違うので 2（未検査）。
"""
import argparse
import asyncio
import functools
import http.server
import io
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote

import numpy as np
from PIL import Image
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import lumen_pages  # noqa: E402

THEMES = tuple(lumen_pages.THEMES)
PAGES = THEMES + ('guide', 'article-updates', 'comment')
PARTS = ('layout', 'contrast', 'modes', 'engines')
WIDTHS = ((1440, 900), (320, 568), (390, 844), (768, 1024), (901, 700), (1024, 768), (1240, 800), (1920, 1080), (2560, 1440))
problems, notes = {}, {}


def bad(kind, *where):
    problems.setdefault(kind, []).append(' '.join(str(x) for x in where))


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle(self):
        try:
            super().handle()
        except ConnectionError:   # ブラウザが先に閉じた通信
            pass


async def open_page(browser, base, name, size, *, block=r'googletagmanager|google-analytics', dark_stage=False, at='', before='', **kw):
    """ページを開く。dark_stage は「花と濃淡を灯す前」で止める。at は # の後ろ、before はページより先に動かすスクリプト。"""
    phone = size[0] < 700 and browser.browser_type.name != 'firefox'
    ctx = await browser.new_context(viewport={'width': size[0], 'height': size[1]}, **({'is_mobile': True, 'has_touch': True} if phone else {}), **kw)
    await ctx.route(re.compile(block), lambda route: route.abort())
    page = await ctx.new_page()
    page.on('pageerror', lambda e: bad('スクリプトのエラー', name, size[0], e))
    page.on('response', lambda r: r.status >= 400 and r.url.startswith(base) and bad('届かないファイル', name, r.url))
    if dark_stage:
        html = (ROOT / f'{name}.html').read_text(encoding='utf-8')
        assert html.count("on.add('lm-lit')") == 2
        await ctx.route(re.compile(rf'/{name}\.html'), lambda route: route.fulfill(body=html.replace("on.add('lm-lit')", '0'), content_type='text/html; charset=utf-8'))
    if before:
        await page.add_init_script(before)
    await page.goto(base + name + '.html' + at, wait_until='load')
    if kw.get('java_script_enabled', True):   # 画面の外の欄の割り付けが済むまで待つ
        await page.wait_for_function("!document.documentElement.classList.contains('lm-late')")
    return ctx, page


async def pool(jobs, limit=6):
    gate = asyncio.Semaphore(limit)

    async def one(job):
        async with gate:
            await job
    await asyncio.gather(*map(one, jobs))


# ───────── layout ─────────
LAYOUT = """() => {
  const out = [], W = innerWidth, name = e => e.tagName.toLowerCase() + (e.className && e.className.baseVal === undefined ? '.' + [...e.classList].join('.') : '');
  if (document.documentElement.scrollWidth > W) out.push(['横はみ出し', document.documentElement.scrollWidth - W + 'px']);
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while (n = walk.nextNode()) {
    const e = n.parentElement; if (!n.data.trim() || e.closest('script,style,noscript,.skip-link,.tp-media') || !e.checkVisibility()) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    let clip = e; while (clip && !/hidden|clip/.test(getComputedStyle(clip).overflowX)) clip = clip.parentElement;
    const c = clip ? clip.getBoundingClientRect() : {left: 0, right: W};
    for (const b of r.getClientRects()) if (b.width > 1 && (b.left < Math.max(0, c.left) - 1 || b.right > Math.min(W, c.right) + 1)) { out.push(['切れた文字', name(e) + ' ' + n.data.trim().slice(0, 14)]); break; }
  }
  return out;
}"""
# 行の折れ目が、漢字どうし・カタカナどうしの間に来た所（合否には使わない。気になる語は lumen_pages.KEEP に足す）
BREAKS = r"""() => {
  const out = [], pairs = [/^[一-龠々]{2}$/, /^[ァ-ヶー]{2}$/], r = document.createRange(), walk = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT); let n;
  while (n = walk.nextNode()) {
    if (!n.data.trim() || !n.parentElement.checkVisibility()) continue;
    r.selectNodeContents(n); if (r.getClientRects().length < 2) continue;
    let y = null; for (let i = 0; i < n.data.length; i++) { r.setStart(n, i); r.setEnd(n, i + 1); const b = r.getBoundingClientRect(); if (!b.width) continue; const now = b.top + b.height / 2;
      if (y !== null && now > y + 4 && pairs.some(p => p.test(n.data.slice(i - 1, i + 1)))) out.push(n.data.slice(Math.max(0, i - 6), i) + '｜' + n.data.slice(i, i + 5)); y = now; }
  }
  return out;
}"""
HITS = """() => {
  const out = []; let count = 0;
  for (const e of document.querySelectorAll('a[href],button,summary')) {
    if (!e.checkVisibility() || e.matches('.skip-link')) continue; count++;
    e.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
    const b = e.getClientRects()[0], hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2), label = e.textContent.trim().slice(0, 16) || e.getAttribute('aria-label');
    if (!e.contains(hit)) out.push(['押せない', label + ' ← ' + (hit ? hit.className || hit.tagName : 'なし')]);
    const inline = getComputedStyle(e).display === 'inline'; if (!inline && (b.height < 24 || b.width < 24)) out.push(['押す所が小さい', label + ' ' + Math.round(b.width) + '×' + Math.round(b.height)]);
  }
  scrollTo({top: 0, behavior: 'instant'}); return [out, count];
}"""
GLYPHS = """() => { const out = {}, walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while (n = walk.nextNode()) { const e = n.parentElement; if (e.closest('script,style,noscript') || !/^["']?Shippori/.test(getComputedStyle(e).fontFamily)) continue; for (const ch of n.data) if (ch.trim()) out[ch] = e.className || e.tagName; }
  return out; }"""


async def layout(browser, base):
    async def one(name):
        ctx, page = await open_page(browser, base, name, WIDTHS[0])
        await page.evaluate('document.fonts.ready')
        if not await page.evaluate("document.fonts.check('800 20px \"Shippori Mincho B1\"')"):
            notes['unchecked'] = 'Google Fonts が届きません'
        subset = set(unquote(re.search(r'text=([^"]*)', (ROOT / f'{name}.html').read_text(encoding='utf-8'))[1]))
        missing = {ch: where for ch, where in (await page.evaluate(GLYPHS)).items() if ch not in subset}
        if missing:
            bad('見出しの書体に無い文字', name, missing)
        for theme in ('light', 'dark'):
            await page.evaluate('t => { document.documentElement.dataset.theme = t; }', theme)
            for w, h in WIDTHS if theme == 'light' else WIDTHS[:3]:
                await page.set_viewport_size({'width': w, 'height': h})
                await page.evaluate('() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))')
                for kind, what in await page.evaluate(LAYOUT):
                    bad(kind, name, w, theme, what)
                if theme == 'light' and name != 'comment':
                    for cut in await page.evaluate(BREAKS):
                        notes.setdefault('語の途中の折れ', {}).setdefault(f'{name} {cut}', []).append(w)
                if theme == 'light' and await page.locator('.hub-emergency').count():
                    top, first, end = await page.evaluate("() => { const c = document.querySelector('.hub-emergency'), b = e => e.getBoundingClientRect(); return [b(c).top, b(c.querySelector('p')).bottom, b(c).bottom]; }")
                    whole = (w, h) in ((390, 844), (1440, 900), (1920, 1080), (768, 1024))
                    if top < 0 or first > h or whole and end > h:
                        bad('119番の案内が最初の画面に入らない', name, f'{w}×{h}', round(top), round(first), round(end))
        for w, h in ((390, 844), (1440, 900)):
            await page.set_viewport_size({'width': w, 'height': h})
            found, count = await page.evaluate(HITS)
            notes[f'links-{w}'] = notes.get(f'links-{w}', 0) + count
            for kind, what in found:
                bad(kind, name, w, what)
        await ctx.close()
    await pool([one(name) for name in PAGES])
    notes['views'] = len(PAGES) * (len(WIDTHS) + 3)


# ───────── contrast ─────────
TEXTS = """() => { const out = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while (n = walk.nextNode()) { const e = n.parentElement; if (!n.data.trim() || e.closest('script,style,noscript,.skip-link') || !e.checkVisibility()) continue;
    const s = getComputedStyle(e); let op = 1; for (let p = e; p; p = p.parentElement) op *= +getComputedStyle(p).opacity;
    const r = document.createRange(); r.selectNodeContents(n);
    for (const b of r.getClientRects()) if (b.width > 1 && b.height > 1 && b.left >= 0 && b.right <= innerWidth) out.push([n.data.trim().slice(0, 16), e.className || e.tagName, b.left + scrollX, b.top + scrollY, b.right + scrollX, b.bottom + scrollY, s.color, parseFloat(s.fontSize), +s.fontWeight, op]); }
  return out; }"""
HIDE = '*,*::before,*::after{transition:none!important;animation:none!important}*{color:transparent!important;text-decoration-color:transparent!important}'


def light(rgb):
    v = rgb / 255.0
    return np.where(v <= .03928, v / 12.92, ((v + .055) / 1.055) ** 2.4) @ np.array([.2126, .7152, .0722])


async def contrast(browser, base):
    lowest = []

    async def one(name, size, theme):
        ctx, page = await open_page(browser, base, name, size, block=r'googletagmanager|google-analytics|ytimg', reduced_motion='reduce')
        await page.evaluate("t => { document.documentElement.dataset.theme = t; document.querySelectorAll('img[loading=lazy]').forEach(i => { i.loading = 'eager'; }); }", theme)
        await page.wait_for_function("[...document.images].every(i => i.complete)")
        await page.wait_for_function('LumenPage.state().lights > 0')
        await page.evaluate('document.fonts.ready')
        texts = await page.evaluate(TEXTS)
        colours = {row[6]: None for row in texts}
        for c in colours:   # color-mix などの書き方も、描いて数値にする
            colours[c] = await page.evaluate("c => { const x = Object.assign(document.createElement('canvas'), {width: 1, height: 1}).getContext('2d'); x.fillStyle = c; x.fillRect(0, 0, 1, 1); return [...x.getImageData(0, 0, 1, 1).data]; }", c)
        await page.add_style_tag(content=HIDE)
        shot = np.asarray(Image.open(io.BytesIO(await page.screenshot(full_page=True, scale='css'))).convert('RGB')).astype(float)
        await ctx.close()
        for text, where, x0, y0, x1, y1, colour, px, weight, op in texts:
            pad = (y1 - y0) * .18
            box = shot[int(y0 + pad):max(int(y0 + pad) + 1, int(y1 - pad)), int(x0):int(x1) + 1].reshape(-1, 3)
            if not len(box):
                continue
            back = light(box)
            r, g, b, a = colours[colour]
            fore = float(light(np.array([[r, g, b]]))[0]) * op * a / 255 + float(np.median(back)) * (1 - op * a / 255)
            worst = float(np.quantile(back, .98 if fore > np.median(back) else .02))   # いちばん読みにくい所で測る
            ratio = (max(fore, worst) + .05) / (min(fore, worst) + .05)
            need = 3 if px >= 24 or px >= 18.66 and weight >= 700 else 4.5
            lowest.append((round(ratio / need, 2), round(ratio, 2), name, size[0], theme, where, text))
            if ratio < need:
                bad('文字が読みにくい', name, size[0], theme, f'{ratio:.2f}（必要 {need}）', where, text)
    await pool([one(n, s, t) for n in PAGES for s in ((390, 844), (1440, 900)) for t in ('light', 'dark')])
    notes['texts'], notes['lowest'] = len(lowest), [list(x[1:]) for x in sorted(lowest)[:3]]


# ───────── modes ─────────
async def modes(browser, base):
    async def first_frame(name, size):
        """花と濃淡を灯す前の1枚だけでも、題名・119番の案内・行き先がそろっている。"""
        ctx, page = await open_page(browser, base, name, size, dark_stage=True)
        lost = await page.evaluate("""() => [...document.querySelectorAll('.brand,.global-nav a,.lp-hero :is(h1,p,a,li,h2)')]
          .filter(e => { const b = e.getBoundingClientRect(); return !e.checkVisibility({visibilityProperty: true, opacityProperty: true}) || !b.width || !b.height; }).map(e => e.textContent.trim().slice(0, 14))""")
        for item in lost:
            bad('最初の1枚で見えない', name, size[0], item)
        if not await page.evaluate("getComputedStyle(document.querySelector('.lp-stage')).visibility === 'hidden'"):
            bad('最初の1枚に花まで描いている', name, size[0])
        await ctx.close()

    async def lights_up(name, size):
        """花が灯り、画面の外の欄の割り付けが済み、見出しの書体が当たる。"""
        ctx, page = await open_page(browser, base, name, size)
        for what, ready in (('花が灯らない', "document.documentElement.classList.contains('lm-lit') && getComputedStyle(document.querySelector('.lp-stage')).visibility === 'visible'"),
                            ('見出しの書体が当たらない', "[...document.querySelectorAll('link[rel=stylesheet][href*=\"fonts.googleapis\"]')].every(l => l.media === 'all')")):
            try:
                await page.wait_for_function(ready, timeout=4000)
            except Exception:
                bad(what, name, size[0])
        await ctx.close()

    async def early(name, size):
        """開いた直後、画面の外の欄の割り付けが済む前に行き先を押しても、見出しの所に着く。"""
        ctx, page = await open_page(browser, base, name, size, before="""addEventListener('DOMContentLoaded', () => setTimeout(() => {
          const link = [...document.querySelectorAll('.lp-jump a')].pop(); window.early = {late: document.documentElement.classList.contains('lm-late'), id: link.hash.slice(1)};
          document.addEventListener('scrollend', () => { window.early.top = document.getElementById(window.early.id).getBoundingClientRect().top; }, {once: true}); link.click(); }, 60));""")
        await page.wait_for_function('window.early && early.top !== undefined', timeout=9000)
        seen = await page.evaluate("({...early, bar: document.querySelector('.site-header').getBoundingClientRect().bottom, end: scrollY + innerHeight >= document.documentElement.scrollHeight - 2})")
        if not seen['late']:
            bad('後回しにする前に押せていない（検査のやり直しが必要）', name, size[0])
        if not (seen['bar'] - 2 <= seen['top'] <= seen['bar'] + 70 or seen['end'] and seen['top'] >= seen['bar'] - 2):
            bad('開いた直後に押すと、移動先がずれる', name, size[0], '#' + seen['id'], round(seen['top']))
        await ctx.close()

    async def midway(name, size, part):
        """#付きのURLで開いたときと、途中で読み込み直したときに、位置がずれない。"""
        ctx, page = await open_page(browser, base, name, size, at='#' + part)
        await page.wait_for_timeout(900)
        top, bar = await page.evaluate("id => [document.getElementById(id).getBoundingClientRect().top, document.querySelector('.site-header').getBoundingClientRect().bottom]", part)
        if not bar - 2 <= top <= bar + 70:
            bad('#付きのURLで、移動先がずれる', name, size[0], '#' + part, round(top))
        await page.goto(base + name + '.html', wait_until='load')
        await page.wait_for_function("!document.documentElement.classList.contains('lm-late')")
        await page.evaluate("scrollTo({top: 1900, behavior: 'instant'})")
        await page.wait_for_timeout(300)
        was = await page.evaluate('scrollY')
        await page.reload(wait_until='load')
        await page.wait_for_timeout(700)
        now = await page.evaluate('scrollY')
        if abs(now - was) > 3:
            bad('読み込み直すと位置がずれる', name, size[0], round(was), round(now))
        await ctx.close()

    async def without_script(name):
        ctx, page = await open_page(browser, base, name, (390, 844), java_script_enabled=False)
        for selector in ('h1', '.site-header', '.lp-flower', 'footer'):
            if not await page.locator(selector).first.is_visible():
                bad('JavaScriptなしで見えない', name, selector)
        if await page.locator('.lp-theme').is_visible():
            bad('JavaScriptなしで、効かない切り替えボタンが残る', name)
        if await page.locator('.site-header').evaluate("e => getComputedStyle(e).position") == 'fixed':
            bad('JavaScriptなしで、ヘッダーが本文に重なる', name)
        await ctx.close()

    async def without_part(name):
        """部品のスクリプトだけが届かないとき。"""
        ctx, page = await open_page(browser, base, name, (1280, 800), block=r'lumen-pages\.js|googletagmanager')
        if await page.evaluate("document.documentElement.classList.contains('lm-js')") or await page.locator('.lp-theme').is_visible():
            bad('部品が届かないときの表示に戻らない', name)
        await ctx.close()

    async def quiet(name, store, **kw):
        ctx, page = await open_page(browser, base, 'comment', (1280, 800), **kw)
        if store:
            await page.evaluate("v => localStorage.setItem('ichisouzo-motion', v)", store)
        await page.goto(base + name + '.html', wait_until='load')
        await page.wait_for_function('LumenPage.state().lights > 0')
        seen = []
        for _ in range(6):
            seen.append(await page.evaluate('LumenPage.state().running'))
            await page.wait_for_timeout(80)
        if any(seen):
            bad('止める設定なのに光が動く', name, store or '動きを減らす設定')
        await page.mouse.move(900, 300)
        await page.mouse.click(900, 300)
        if await page.evaluate('LumenPage.state().running'):
            bad('止める設定なのに、押すと光が動く', name, store or '動きを減らす設定')
        await ctx.close()

    async def sparing(name, size):
        """データ節約の設定：光（追加の描画）は始めず、花と文章はそのまま見える。"""
        ctx, page = await open_page(browser, base, name, size, before="Object.defineProperty(navigator, 'connection', {configurable: true, get: () => ({saveData: true, effectiveType: '4g', addEventListener() {}})})")
        await page.wait_for_timeout(2500)
        lights, flower, late = await page.evaluate("[LumenPage.state().lights, document.querySelector('.lp-flower').complete && document.querySelector('.lp-flower').naturalWidth > 0 && getComputedStyle(document.querySelector('.lp-stage')).visibility === 'visible', document.documentElement.classList.contains('lm-late')]")
        if lights or not flower or late:
            bad('データ節約の設定で、光を始めるか、花や欄が出ない', name, size[0], lights, flower, late)
        await ctx.close()

    async def settles(name, size):
        """勝手に動くものは5秒以内に止まる。画面の外でも動き続けない。"""
        ctx, page = await open_page(browser, base, name, size)
        await page.wait_for_function('LumenPage.state().running')
        start = time.monotonic()
        await page.wait_for_function('!LumenPage.state().running', timeout=9000)
        took = time.monotonic() - start
        notes['lights_stop_s'] = max(notes.get('lights_stop_s', 0), round(took, 1))
        if took > 5:
            bad('光が5秒を超えて動き続ける', name, size[0], f'{took:.1f}秒')
        ink = "() => { const c = document.querySelector('.lp-stage canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) n += d[i] > 40; return n; }"
        if await page.evaluate(ink) < 200:
            bad('光が残っていない', name, size[0])
        if size[0] > 700:
            box = await page.locator('.lp-stage').bounding_box()
            await page.mouse.click(box['x'] + box['width'] * .75, 400)
            await page.wait_for_function('LumenPage.state().running')
            await page.evaluate("scrollTo({top: 3000, behavior: 'instant'})")
            await page.wait_for_function('!LumenPage.state().running', timeout=1500)
        await ctx.close()

    async def header(name):
        ctx, page = await open_page(browser, base, name, (1280, 800))
        colour = "document.querySelector('meta[name=theme-color]').content"
        await page.wait_for_function("!document.querySelector('.site-header').classList.contains('is-on-sheet')")
        night = await page.evaluate(colour)
        await page.evaluate("scrollTo({top: document.querySelector('.lp-sheet').offsetTop + 200, behavior: 'instant'})")
        await page.wait_for_function("document.querySelector('.site-header').classList.contains('is-on-sheet')")
        paper = await page.evaluate(colour)
        await page.locator('.lp-theme').click()
        dark = await page.evaluate(colour)
        if len({night, paper, dark}) != 3:
            bad('スマホの枠の色が、場所と明暗に合わない', name, night, paper, dark)
        if await page.locator('.lp-theme').get_attribute('aria-pressed') != 'true' or await page.evaluate('document.documentElement.dataset.theme') != 'dark':
            bad('暗い配色に切り替わらない', name)
        await page.goto(base + 'guide.html', wait_until='load')
        if await page.evaluate('document.documentElement.dataset.theme') != 'dark' or await page.locator('.lp-theme').get_attribute('aria-label') != 'ライトモードに切り替える':
            bad('選んだ配色が、次のページに引き継がれない', name)
        await ctx.close()

    async def keyboard(name, size):
        ctx, page = await open_page(browser, base, name, size)
        await page.add_style_tag(content='html{scroll-behavior:auto!important}')   # なめらかに送る途中ではなく、止まった所で測る
        await page.keyboard.press('Tab')
        if not await page.evaluate("document.activeElement.matches('.skip-link') && document.activeElement.getBoundingClientRect().top >= 0"):
            bad('最初のTabで「本文へ移動」が出ない', name, size[0])
        order = 0
        for _ in range(140):
            await page.keyboard.press('Tab')
            seen = await page.evaluate("""() => new Promise(done => setTimeout(() => { const e = document.activeElement; if (!e || e === document.body) return done(null);
              const s = getComputedStyle(e), b = e.getBoundingClientRect(), bar = document.querySelector('.site-header'), h = getComputedStyle(bar).position === 'fixed' && !bar.contains(e) ? bar.getBoundingClientRect().bottom : 0;
              done({label: e.textContent.trim().slice(0, 16) || e.getAttribute('aria-label'), ring: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2, top: b.top, bottom: b.bottom, bar: h, view: innerHeight}); }, 12))""")
            if not seen:
                break
            order += 1
            if not seen['ring']:
                bad('選んだ所の枠が見えない', name, size[0], seen['label'])
            if seen['bottom'] <= seen['bar'] + 4 or seen['top'] >= seen['view']:
                bad('選んだ所が画面の外かヘッダーの裏', name, size[0], seen['label'], round(seen['top']), round(seen['bottom']))
        # 動画のサムネイルは、すぐ下の「動画を見る」と同じ行き先なので、Tabでは飛ばす（tabindex=-1）
        total = await page.evaluate("[...document.querySelectorAll('a[href],button,summary')].filter(e => e.checkVisibility() && e.tabIndex >= 0).length")
        if order < total - 1:
            bad('Tabで選べない所がある', name, size[0], f'{total} か所のうち {order} か所')
        await ctx.close()

    async def jumps(name, size):
        """ページ内の行き先を押すと、見出しがヘッダーのすぐ下に来る。"""
        ctx, page = await open_page(browser, base, name, size)
        for i in range(await page.locator('.lp-jump a').count()):
            await page.evaluate("scrollTo({top: 0, behavior: 'instant'})")
            await page.wait_for_timeout(200)
            target, now, bar, at_end = await page.evaluate("""i => new Promise(done => {
              const link = document.querySelectorAll('.lp-jump a')[i], id = link.hash.slice(1);
              const end = () => done([id, document.getElementById(id).getBoundingClientRect().top, document.querySelector('.site-header').getBoundingClientRect().bottom, scrollY + innerHeight >= document.documentElement.scrollHeight - 2]);
              document.addEventListener('scrollend', end, {once: true}); setTimeout(end, 5000); link.click(); })""", i)
            if not (bar - 2 <= now <= bar + 70 or at_end and now >= bar - 2):
                bad('ページ内の移動先がずれる', name, size[0], '#' + target, round(now), round(bar))
        await ctx.close()

    async def printed(name):
        ctx, page = await open_page(browser, base, name, (794, 1123))
        await page.evaluate("t => { document.documentElement.dataset.theme = t; }", 'dark' if PAGES.index(name) % 2 else 'light')
        await page.emulate_media(media='print')
        dark = await page.evaluate("""() => { const out = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), x = Object.assign(document.createElement('canvas'), {width: 1, height: 1}).getContext('2d', {willReadFrequently: true}); let n;
          while (n = walk.nextNode()) { const e = n.parentElement; if (!n.data.trim() || !e.checkVisibility() || e.closest('script,style,noscript,.skip-link')) continue;
            x.fillStyle = '#fff'; x.fillRect(0, 0, 1, 1); x.fillStyle = getComputedStyle(e).color; x.fillRect(0, 0, 1, 1); const d = x.getImageData(0, 0, 1, 1).data; if (d[0] * .3 + d[1] * .59 + d[2] * .11 > 150) out.push((e.className || e.tagName) + ' ' + n.data.trim().slice(0, 12)); }
          return out; }""")
        # 印刷では背景の色が出ないので、明るい文字は消える
        for item in dark:
            bad('印刷で読めない文字', name, item)
        await ctx.close()

    phone, desk = (390, 844), (1280, 800)
    await pool([first_frame(n, s) for n in PAGES for s in (phone, desk)] + [lights_up(n, s) for n in PAGES for s in (phone, desk)], 6)
    await pool([early('stroke', phone), early('vertigo', desk), early('medical-ai', phone), midway('stroke', phone, 'tools'), midway('vertigo', desk, 'latest'), midway('guide', phone, 'analytics')], 3)
    await pool([without_script(n) for n in PAGES] + [without_part('stroke'), without_part('guide')]
               + [quiet('stroke', 'off'), quiet('guide', '', reduced_motion='reduce'), quiet('headache', '', reduced_motion='reduce')] + [sparing('stroke', phone), sparing('guide', desk)]
               + [header(n) for n in ('vertigo', 'comment', 'article-updates')] + [printed(n) for n in PAGES]
               + [keyboard('stroke', (1280, 800)), keyboard('headache', (390, 844)), keyboard('guide', (1280, 800)), keyboard('guide', (390, 844)), keyboard('comment', (1280, 800))]
               + [jumps('vertigo', (1280, 800)), jumps('stroke', (390, 844)), jumps('dementia', (390, 844))], 6)
    await pool([settles('stroke', (1440, 900)), settles('headache', (390, 844)), settles('guide', (1440, 900))], 3)   # 時間を測るものは、ほかの負荷と重ねない


# ───────── engines ─────────
async def engines(browser, base):
    async def one(name, size):
        ctx, page = await open_page(browser, base, name, size)
        kind = browser.browser_type.name
        try:
            await page.wait_for_function('window.LumenPage && LumenPage.state().lights > 0', timeout=9000)
        except Exception:
            bad('花の光が出ない', kind, name, size[0])
        for what, where in await page.evaluate(LAYOUT):
            bad(what, kind, name, size[0], where)
        await page.evaluate("scrollTo({top: 1e6, behavior: 'instant'})")
        await page.wait_for_function("document.querySelector('.site-header').classList.contains('is-on-sheet')")
        await ctx.close()
    await pool([one(n, s) for n in PAGES for s in ((390, 844), (1440, 900))], 4)


def cache(path):
    """Playwright がブラウザを置くフォルダ（…/ms-playwright）。"""
    return next(folder for folder in path.parents if folder.name == 'ms-playwright' or not folder.name)


async def run(part):
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}/'
    async with async_playwright() as p:
        kinds = ('firefox', 'webkit') if part == 'engines' else ('chromium',)
        browsers = []
        for kind in kinds:
            engine = getattr(p, kind)
            here = Path(engine.executable_path)
            found = [here] if here.exists() else sorted(cache(here).glob(f'{kind}-*/**/{here.name}'))
            if not found:
                notes['unchecked'] = f'{kind} がこの端末にありません'
                continue
            browsers.append(await engine.launch(**({} if here.exists() else {'executable_path': str(found[-1])})))
            notes[kind] = browsers[-1].version
        await asyncio.gather(*[globals()[part](b, base) for b in browsers])
        for b in browsers:
            await b.close()
    server.shutdown()
    code = 1 if problems else 2 if 'unchecked' in notes else 0
    print({0: 'PASS', 1: 'FAIL', 2: '未検査'}[code], json.dumps({'part': part, **notes}, ensure_ascii=False))
    for kind, where in problems.items():
        print(f'  {kind}（{len(where)}件）', *where[:6], sep='\n    - ')
    return code


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--part', choices=PARTS)
    args = ap.parse_args()
    if args.part:
        return asyncio.run(run(args.part))
    jobs = {part: subprocess.Popen([sys.executable, '-X', 'utf8', __file__, '--part', part], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8') for part in PARTS}
    codes = []
    for job in jobs.values():
        print(job.communicate()[0].strip())
        codes.append(job.returncode)
    return 1 if any(c not in (0, 2) for c in codes) else max(codes)


if __name__ == '__main__':
    sys.exit(main())
