"""話し言葉の検索・関連する案内・119番の表示・結果の位置を、組み立てた _site で確かめる。

使い方: python scripts/stage_site.py && python tests/browser_search.py
外部へは通信しない（preview.test への要求だけを _site で返す）。
"""
import asyncio
import mimetypes
import urllib.parse as up
from pathlib import Path

from playwright.async_api import async_playwright

SITE = Path(__file__).resolve().parents[1] / '_site'
HOST = 'http://preview.test/'
# 資料がまだ無い言い方。記事を作ったらここから外す。
NO_ARTICLE = {'まぶたが下がる', '声が出ない'}
PHRASES = '''顔が動かない 顔がゆがむ 口がゆがむ 顔の片側が動かない かおがうごかない ろれつが回らない 呂律が回らない 言葉が出ない うまく話せない しゃべりにくい
手に力が入らない 力が入らない 足に力が入らない 半身が動かない 片方の手足が動かない 急に見えなくなった 物が二重に見える ものが二重に見える 目が回る ふらつく
ふらふらする くらくらする 立ちくらみ 手がしびれる 足がしびれる 手足がしびれる 手のしびれ 足のしびれ ピリピリする 手が震える 手の震え ふるえ 体が震える
歩きにくい つまずく 転びやすい 動作が遅い 眠れない 寝つけない 夜中に目が覚める 昼間眠い いびき 足がむずむずする 頭が痛い 頭が重い 頭痛がひどい ズキズキする
突然の激しい頭痛 物忘れ 忘れっぽい 同じことを何度も聞く 名前が出てこない 認知症かも けいれん ひきつけ 意識がなくなる 気を失う 失神 ぼーっとする むせる
飲み込みにくい まぶたがぴくぴくする まぶたが下がる 肩こり 首が痛い 腰が痛い 耳鳴り 疲れやすい だるい 便秘 トイレが近い 足がつる こむら返り 匂いがしない 声が出ない'''.split()
# 検索語 → (案内ページ, 119番の文に入る言葉)。空文字は「出ない」を表す。
GUIDES = {
    '顔が動かない': ('stroke', '突然現れたとき'), '脳梗塞': ('stroke', '顔の片側が動かない'), 'くも膜下出血': ('stroke', '突然の激しい頭痛'),
    'めまい': ('vertigo', '支えなしでは'), '左手がしびれる': ('numbness', '片側が突然しびれた'), '頭が痛い': ('headache', '突然の激しい頭痛'),
    'けいれん': ('epilepsy', '5分以上'), '気を失う': ('epilepsy', '意識がない'), '胸が苦しい': ('', '胸が締めつけられる'),
    '手が震える': ('parkinson', ''), '眠れない': ('sleep', ''), '物忘れ': ('dementia', ''), '医療AI': ('medical-ai', ''),
    'まぶたがぴくぴくする': ('', ''), '頭をぶつけた': ('', ''),
}
# 話し言葉の規則が、病名・薬・検査・暮らしの言葉に当たらないこと。
UNRELATED = '''片頭痛|片頭痛 予防薬|抗てんかん発作薬|発作性心房細動|発作間欠期|けいれん性発声障害|胸腺腫|胸やけ|胸部CT|失語症|意味|味の素|息子|消息|言葉の発達|顔のしわ|歩行速度|腰椎穿刺
頭部外傷|耳石|意識調査|意識レベル JCS|脳波|レム睡眠行動障害|手術|手袋|体力|視力|視野検査|力価|糖尿病|高血圧|ダイエット|チョコレート|生成AI'''.replace('\n', '|').split('|')
STATE = '''() => { const seen = s => { const e = document.querySelector(s); return !!e && e.offsetParent !== null; };
  const box = document.querySelector('.content-card')?.getBoundingClientRect();
  return { cards: document.querySelectorAll('#content-grid .content-card').length, top: box ? Math.round(box.top) : null,
    guide: seen('#guide-results') ? document.querySelector('#guide-results a:not([hidden])').dataset.guide : '',
    urgent: seen('#search-emergency') ? document.querySelector('#search-emergency span').textContent : '', library: Math.round(document.querySelector('#library').getBoundingClientRect().top),
    urls: [...document.querySelectorAll('#content-grid .content-card h3 a')].map(a => a.href), status: document.querySelector('#result-status').textContent,
    wide: document.documentElement.scrollWidth - document.documentElement.clientWidth, compact: document.querySelector('#library').classList.contains('is-searching') }; }'''
ASK = '''q => { const b = document.querySelector('#site-search'); b.value = q; b.dispatchEvent(new Event('input', { bubbles: true })); }'''


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        errors = []

        async def open_page(width, height, path=''):
            context = await browser.new_context(viewport={'width': width, 'height': height}, reduced_motion='reduce')

            async def serve(route):
                file = SITE / (up.unquote(up.urlparse(route.request.url).path).lstrip('/') or 'index.html')
                if route.request.url.startswith(HOST) and file.is_file():
                    await route.fulfill(status=200, body=file.read_bytes(), content_type=mimetypes.guess_type(file.name)[0] or 'text/plain')
                else:
                    await route.abort()
            await context.route('**/*', serve)
            page = await context.new_page()
            page.on('pageerror', lambda e: errors.append(str(e)))
            await page.goto(HOST + path)
            await page.wait_for_selector('#content-grid[aria-busy="false"]')
            return page

        def link(q, **extra):
            return '?' + up.urlencode({'q': q, **extra}) + '#library'

        async def ask(page, q):
            await page.evaluate(ASK, q)
            await page.wait_for_function('q => new URLSearchParams(location.search).get("q") === q', arg=q)
            return await page.evaluate(STATE)

        async def phrases():
            page = await open_page(390, 844)
            empty = {q for q in PHRASES if not (await ask(page, q))['cards']}
            assert empty == NO_ARTICLE, f'0件の話し言葉: {empty ^ NO_ARTICLE}'
            state = await ask(page, '顔がゆがむ')
            assert len(state['urls']) == len(set(state['urls'])), '一致と関連で同じ資料が重複'
            await page.context.close()

        async def guides():
            page = await open_page(1280, 800)
            for q, (guide, words) in GUIDES.items():
                state = await ask(page, q)
                assert state['guide'] == guide, (q, state['guide'])
                assert words in state['urgent'] if words else not state['urgent'], (q, state['urgent'])
            for q in UNRELATED:
                found = await page.evaluate('q => window.IchisouzoGuides.find(q)', q)
                assert found is None, (q, found)
            # 案内先は公開するページだけ。題名に無い言葉を関連語にしない。
            hrefs = await page.eval_on_selector_all('#guide-results a', 'a => a.map(x => new URL(x.href)).filter(x => x.origin === location.origin).map(x => x.pathname.slice(1))')
            assert all((SITE / h).is_file() for h in hrefs), hrefs
            await page.context.close()

        async def filters():
            page = await open_page(390, 844, link('顔が動かない', audience='professional'))
            state = await page.evaluate(STATE)
            assert not state['urgent'] and state['cards'], state
            await page.goto(HOST + link('ニホンイシガメ', audience='general'))
            await page.wait_for_selector('#all-readers:visible')
            await page.click('#all-readers')
            state = await page.evaluate(STATE)
            assert state['cards'] and 'audience' not in page.url, state
            state = await ask(page, '頭痛の薬')
            assert '「頭痛」「薬」を含む資料' in state['status'] and state['cards'], state
            await page.context.close()

        async def position(width, height, plain, guided):
            """検索語つきのリンクを開いたとき、1件目が最初の画面に入る。"""
            for q, limit in (('脳波', plain), ('頭痛', guided)):
                page = await open_page(width, height, link(q))
                await page.wait_for_timeout(900)
                state = await page.evaluate(STATE)
                assert state['compact'] and state['top'] <= limit and state['wide'] <= 0, (width, q, state['top'], state['wide'])
                await page.click('#show-routes')
                assert await page.locator('#topic-filters').is_visible() and not (await page.evaluate(STATE))['compact']
                await page.context.close()

        async def hero():
            page = await open_page(390, 844)
            assert not (await page.evaluate(STATE))['compact'], '検索前に選択肢を隠さない'
            await page.fill('#hero-q', 'ろれつが回らない')
            await page.wait_for_selector('.tr-sg-urgent')
            assert '119番' in await page.locator('.tr-sg-urgent').inner_text()
            await page.press('#hero-q', 'Enter')
            await page.wait_for_timeout(500)
            state = await page.evaluate(STATE)
            assert state['compact'] and state['guide'] == 'stroke' and 0 <= state['library'] <= 120, state
            assert await page.evaluate('document.activeElement.dataset.guide') == 'stroke'
            await page.click('#reset-filters')
            assert not (await page.evaluate(STATE))['compact']
            await page.go_back()
            await page.wait_for_timeout(300)
            assert (await page.evaluate(STATE))['compact'], '戻るで検索結果へ戻る'
            await page.context.close()

        await asyncio.gather(phrases(), guides(), filters(), hero(), position(390, 844, 460, 680))
        await asyncio.gather(position(320, 700, 460, 740), position(1280, 800, 470, 660))
        await browser.close()
        assert not errors, errors
        print(f'PASS 話し言葉 {len(PHRASES)}語（資料なし {len(NO_ARTICLE)}語）、案内 {len(GUIDES)}語、無関係 {len(UNRELATED)}語、位置 320/390/1280px')


if __name__ == '__main__':
    asyncio.run(main())
