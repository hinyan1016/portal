"""表示速度のための読み込み順と、ページ内の移動の位置を確かめる（2026-12-22）。

python -X utf8 tests/browser_speed.py [--browser chromium|firefox|webkit]
手元のサーバーでトップを開き、次を確かめる。
1. 検索データは、最初の内容が画面に出てから読み始める。検索のURL・ページ内リンク・操作があれば待たない。
2. 画面の外の欄の後回しは必ず終わり、ページ内リンク・再読み込みでは行わない。
3. 検索データが遅れて届いても、ページ内リンクの飛び先がずれない。
4. 古いブラウザ（PerformanceObserver なし）と JavaScript なしでも、内容を読める。
"""
import argparse
import functools
import http.server
import json
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
LOADED = "document.getElementById('content-grid').getAttribute('aria-busy') === 'false'"
PLACE = """(id) => { const s = parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0, e = document.getElementById(id);
  return Math.round(e.getBoundingClientRect().top - s - (parseFloat(getComputedStyle(e).scrollMarginTop) || 0)); }"""


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def open_page(browser, width, errors, delay=0, **options):
    ctx = browser.new_context(viewport={'width': width, 'height': 850}, **options)
    ctx.route('**/*', lambda route: route.continue_() if '127.0.0.1' in route.request.url else route.abort())
    seen = []

    def index(route):
        seen.append(time.monotonic())
        if delay:
            time.sleep(delay)
        route.continue_()
    ctx.route('**/search-index.json', index)
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errors.append(str(e)))
    return ctx, pg, seen


def steady(pg, name):
    """位置が動かなくなるまで待って、本来の位置からのずれを返す。"""
    last, same = None, 0
    for _ in range(60):
        now = pg.evaluate(PLACE, name)
        same = same + 1 if now == last else 0
        last = now
        if same >= 4:
            break
        pg.wait_for_timeout(100)
    return last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--browser', default='chromium', choices=['chromium', 'firefox', 'webkit'])
    a = ap.parse_args()
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = 'http://127.0.0.1:' + str(server.server_port) + '/'
    errors, checks = [], []
    try:
        with sync_playwright() as p:
            browser = getattr(p, a.browser).launch()

            # 1. ふつうに開くと、最初の内容が出たあとに検索データを読む。
            ctx, pg, seen = open_page(browser, 390, errors)
            pg.goto(base, wait_until='load')
            pg.wait_for_function(LOADED)
            times = pg.evaluate("""() => { const f = performance.getEntriesByName('first-contentful-paint')[0], r = performance.getEntriesByType('resource').find((e) => /search-index/.test(e.name));
              return [f ? f.startTime : 0, r.startTime]; }""")
            assert len(seen) == 1 and times[1] >= times[0], times
            pg.wait_for_function("!document.documentElement.classList.contains('tr-late')")
            assert pg.evaluate("[...document.querySelectorAll('main > section, main > aside, .site-footer')].every((e) => getComputedStyle(e).contentVisibility !== 'auto')")
            ctx.close()
            # 検索のURLで来たときと、開いてすぐ検索したときは結果が出る。
            ctx, pg, seen = open_page(browser, 390, errors)
            pg.goto(base + '?q=%E9%A0%AD%E7%97%9B#library', wait_until='load')
            pg.wait_for_function(LOADED)
            assert '頭痛' in pg.locator('#result-status').inner_text()
            assert not pg.evaluate("document.documentElement.classList.contains('tr-late')")
            pg.goto(base, wait_until='commit')
            pg.wait_for_selector('#toast', state='attached')
            pg.locator('#hero-q').fill('めまい')
            pg.keyboard.press('Enter')
            pg.wait_for_function(LOADED)
            assert 'めまい' in pg.locator('#result-status').inner_text()
            ctx.close()
            checks += ['画面が出てから検索データを読む', '検索のURLとすぐの検索', '後回しの欄が残らない']

            # 2・3. 検索データが1.2秒遅れて届いても、飛び先がずれない。
            for width in (390, 1280):
                for name in ('videos', 'tools', 'series', 'about'):
                    for direct in (True, False):
                        ctx, pg, _ = open_page(browser, width, errors, delay=1.2)
                        if direct:
                            pg.goto(base + '#' + name, wait_until='load')
                        else:
                            pg.goto(base, wait_until='load')
                            pg.evaluate("(id) => { const a = document.createElement('a'); a.href = '#' + id; document.body.append(a); a.click(); a.remove(); }", name)
                        pg.wait_for_function(LOADED)
                        gap = steady(pg, name)
                        assert abs(gap) <= 2, (width, name, direct, gap)
                        ctx.close()
            checks.append('遅れて届いても飛び先がずれない')

            # 自分で動かしたあとは、飛び先へ引き戻さない。
            ctx, pg, _ = open_page(browser, 1280, errors, delay=1.5)
            pg.goto(base + '#about', wait_until='load')
            pg.mouse.move(600, 400)
            pg.wait_for_timeout(500)
            for _ in range(6):
                pg.mouse.wheel(0, -900)
                pg.wait_for_timeout(60)
            pg.wait_for_function(LOADED)
            assert steady(pg, 'about') > 300
            ctx.close()
            checks.append('自分で動かしたら引き戻さない')

            # 4. 古いブラウザとJavaScriptなし。
            ctx, pg, _ = open_page(browser, 390, errors)
            pg.add_init_script('delete window.PerformanceObserver; delete window.requestIdleCallback;')
            pg.goto(base, wait_until='load')
            pg.wait_for_function(LOADED, timeout=8000)
            pg.wait_for_function("!document.documentElement.classList.contains('tr-late')", timeout=8000)
            ctx.close()
            ctx, pg, _ = open_page(browser, 390, errors, java_script_enabled=False)
            pg.goto(base, wait_until='load')
            assert pg.locator('#about-title').is_visible() and pg.locator('#library-title').is_visible()
            assert pg.locator('#content-grid').bounding_box() is None or pg.locator('#content-grid').bounding_box()['height'] < 50
            ctx.close()
            checks.append('古いブラウザとJavaScriptなし')
            browser.close()
        assert not errors, errors
        print(json.dumps({'status': 'PASS', 'browser': a.browser, 'checks': checks}, ensure_ascii=False))
    finally:
        server.shutdown()


if __name__ == '__main__':
    main()
