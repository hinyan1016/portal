"""テーマ整理・表記ゆれ・シリーズ順・URL単位の保存を実ブラウザーで検証する。"""
import functools
import http.server
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import threading
from urllib.parse import quote

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
FEEDS = [
    'https://blog.ichisouzo-lab.com/rss',
    'https://tools.ichisouzo-lab.com/infographics/manifest.json',
    'https://tools.ichisouzo-lab.com/slides/manifest.json',
]


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def article(slug, title, **kwargs):
    return {'t': title, 'u': f'https://blog.ichisouzo-lab.com/entry/{slug}',
            'k': '記事', 'a': 'general', 'd': '2026-10-01', **kwargs}


def run():
    memory = article('memory', '物忘れの受診相談', aliases=['名前が出ない'], summary='受診について考えるための記事です。')
    fixtures = [memory,
        {'t': '記憶の動画', 'u': 'https://www.youtube.com/watch?v=memory00001', 'k': '動画', 'a': 'unspecified', 'group': memory['u'], 'img': 'https://i.ytimg.com/vi/memory00001/hqdefault.jpg'},
        {'t': '記憶の図解', 'u': 'https://tools.ichisouzo-lab.com/infographics/memory/', 'k': '図解', 'a': 'unspecified', 'group': memory['u']},
        {'t': '記憶の専門資料', 'u': 'https://tools.ichisouzo-lab.com/slides/memory-pro/', 'k': 'スライド', 'a': 'professional', 'group': memory['u']},
        article('numbness', '痺れを整理する'), article('dizziness', '眩暈を整理する'), article('seizure', '痙攣を整理する'),
        article('lev', 'レベチラセタムの解説'), article('levodopa', 'levodopaの解説'),
        article('ssri', '選択的セロトニン再取り込み阻害薬について'),
        article('ssri-boundary', 'ssrifyという別の単語について'),
        article('nsaid', '非ステロイド性抗炎症薬について'),
        article('distinct-1', '同じ見出しの解説'), article('distinct-2', '同じ見出しの解説'),
        # テーマの英字略語は単語の一部に一致させない。
        article('brain-af', 'BRAIN-AF試験の読み方'), article('caide', 'CAIDEスコアで考える'), article('chatgpt', 'ChatGPTと診療'),
        article('ai-summary', 'AIで要約する'), article('rct', 'RCTの読み方'), article('head-ct', '頭部CTの見方'),
        article('entities', 'A &amp;amp; B &quot;引用&quot; &lt;img src=x onerror=alert(1)&gt;'),
        {'t': 'Unsafe', 'u': 'javascript:alert(1)', 'k': '記事'},
    ]
    for number in [3, 1, 2]:
        episode = article(f'anti-{number}', f'テーマ{number}（医師が採点するアンチエイジング 第{number}回）')
        fixtures.append(episode)
        fixtures.append({'t': f'動画{number}', 'u': f'https://www.youtube.com/watch?v=antiaging0{number}', 'k': '動画', 'a': 'general', 'group': episode['u']})
    fixtures.append(article('anti-overview', 'アンチエイジングの全体像'))
    fixtures.append({'t': '医師が採点するアンチエイジング 第1回', 'u': 'https://tools.ichisouzo-lab.com/slides/unlinked-series/', 'k': 'スライド', 'a': 'general'})
    for number in [17, 2, 1]:
        fixtures.append(article(f'body-{number}', f'からだのテーマ{number}' if number == 1 else f'からだのテーマ{number}【からだの不思議 #{number}】', **({'series': {'id': 'body-mysteries', 'number': 1}} if number == 1 else {})))

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}/'
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context()
            context.route('https://**', lambda route: route.abort())
            for url in FEEDS:
                context.route(url, lambda route: route.abort())
            # 新着RSSに任意メタデータが無くても、確認済みの別名・説明・回番号を失わない。
            rss = '<rss><channel><item><title>物忘れの受診相談</title><link>' + memory['u'] + '</link><pubDate>Thu, 01 Oct 2026 00:00:00 +0900</pubDate></item><item><title>からだのテーマ1</title><link>https://blog.ichisouzo-lab.com/entry/body-1</link><pubDate>Thu, 01 Oct 2026 00:00:00 +0900</pubDate></item></channel></rss>'
            context.route(FEEDS[0], lambda route: route.fulfill(content_type='application/rss+xml', body=rss))
            context.route('**/search-index.json', lambda route: route.fulfill(json=fixtures))
            # 表示時の新着反映（RSS）を検証するため、カタログを古い扱いにする。
            context.route('**/catalog-meta.json', lambda route: route.fulfill(json={'updated': '2000-01-01T00:00:00+00:00'}))
            context.route('https://i.ytimg.com/vi/memory00001/hqdefault.jpg', lambda route: route.fulfill(content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="120" height="90"><rect width="120" height="90" fill="gray"/></svg>'))
            page = context.new_page()
            errors = []
            rss_requests = []
            context.on('request', lambda request: rss_requests.append(request.url) if request.url == FEEDS[0] else None)
            page.on('pageerror', lambda error: errors.append(str(error)))

            def search(query):
                page.goto(base + '?q=' + quote(query), wait_until='networkidle')
                # カタログが古い扱いなので、表示後にRSSと資料一覧を取りに行く。その反映を待ってから確かめる。
                expect(page.locator('#catalog-status')).to_contain_text('保存済みのカタログ')
                expect(page.locator('#result-status')).to_contain_text('テーマ')

            search('物忘れ')
            assert rss_requests, 'RSS was not requested while the catalog was stale'
            for japanese, variant in [('物忘れ', 'もの忘れ'), ('痺れ', 'しびれ'), ('眩暈', 'めまい'), ('痙攣', 'けいれん')]:
                search(japanese)
                canonical = page.locator('#content-grid .card-link').evaluate_all('links => links.map(link => link.href)')
                search(variant)
                assert canonical == page.locator('#content-grid .card-link').evaluate_all('links => links.map(link => link.href)'), variant
                assert len(canonical) == 1
            for query, expected in [('LEV', '/entry/lev'), ('SSRI', '/entry/ssri'), ('NSAID', '/entry/nsaid')]:
                search(query)
                expect(page.locator('.content-card')).to_have_count(1)
                assert page.locator('.card-link').get_attribute('href').endswith(expected)
                if query == 'SSRI':
                    page.locator('#show-routes').click()  # 検索中はテーマの選択肢をたたんでいる
                    page.locator('[data-topic="薬・治療"]').click()
                    expect(page.locator('.content-card')).to_have_count(1)
            search('levodopa')
            expect(page.locator('.content-card')).to_have_count(1)
            assert page.locator('.card-link').get_attribute('href').endswith('/entry/levodopa')

            # タイトルが異なる関連形式も、検証済みの元記事URLによって一つにまとめる。
            search('名前が出ない')
            expect(page.locator('.content-card')).to_have_count(1)
            expect(page.locator('.format-option')).to_have_count(4)
            expect(page.locator('#result-status')).to_contain_text('1テーマ（4コンテンツ）')
            expect(page.locator('.card-summary')).to_contain_text('受診について')
            page.locator('.card-media').scroll_into_view_if_needed()  # 画像は近づいてから読むので、失敗して図柄に替わるのもそのあと
            expect(page.locator('.card-media .media-art')).to_have_count(1)
            expect(page.locator('.card-media img')).to_have_count(0)
            video = 'https://www.youtube.com/watch?v=memory00001'
            page.locator(f'[data-save="{video}"]').click()
            expect(page.locator('#saved-count')).to_have_text('1')
            page.reload(wait_until='networkidle')
            expect(page.locator(f'[data-save="{video}"]')).to_have_attribute('aria-pressed', 'true')
            page.locator('[data-audience="general"]').click()
            expect(page.locator('.format-option')).to_have_count(3)
            assert page.locator('.format-link[href$="/slides/memory-pro/"]').count() == 0
            page.locator('[data-kind="動画"]').click()
            expect(page.locator('.content-card')).to_have_count(1)
            expect(page.locator('#result-status')).to_contain_text('1件')
            page.route(video, lambda route: route.fulfill(body='<html>動画の移動先</html>'))
            page.locator('.card-link').click()
            page.wait_for_url(video)
            page.go_back(wait_until='networkidle')
            page.locator('#open-collection').click()
            page.locator('[data-collection="recent"]').click()
            expect(page.locator('.collection-item a')).to_have_attribute('href', video)
            page.keyboard.press('Escape')

            search('同じ見出し')
            expect(page.locator('.content-card')).to_have_count(2)
            search('A & B')
            expect(page.locator('.content-card')).to_have_count(1)
            expect(page.locator('.content-card h3')).to_have_text('A & B "引用" <img src=x onerror=alert(1)>')
            assert page.locator('[onerror]').count() == 0
            assert page.locator('a[href^="javascript:"]').count() == 0

            for series, numbers in [('anti-aging', [1, 2, 3]), ('body-mysteries', [1, 2, 17])]:
                page.goto(base + '?series=' + series, wait_until='networkidle')
                expect(page.locator('#series-navigation')).to_be_visible()
                expect(page.locator('.content-card')).to_have_count(3)
                actual = page.locator('.series-episode').all_text_contents()
                assert all(f'第{number}回' in text for number, text in zip(numbers, actual)), actual
                expect(page.locator('.series-start')).to_have_attribute('href', fixtures[next(i for i, item in enumerate(fixtures) if item.get('k') == '記事' and item['u'].endswith('anti-1' if series == 'anti-aging' else 'body-1'))]['u'])
                next_links = page.locator('.series-next').all_text_contents()
                assert len(next_links) == (2 if series == 'anti-aging' else 1), next_links
                page.evaluate('navigator.clipboard.writeText = async text => { window.copiedURL = text; }')
                page.locator('#share-search').click()
                page.wait_for_function('Boolean(window.copiedURL)')
                assert 'series=' + series in page.evaluate('window.copiedURL')
                page.locator('[data-clear-series]').click()
                expect(page.locator('#series-navigation')).to_be_hidden()
                page.go_back(wait_until='networkidle')
                expect(page.locator('#series-navigation')).to_be_visible()
                expect(page.locator('.content-card')).to_have_count(3)
            page.goto(base + '?topic=' + quote('医療とAI'), wait_until='networkidle')
            titles = page.locator('.content-card h3').all_text_contents()
            assert {'ChatGPTと診療', 'AIで要約する'} <= set(titles) and not {'BRAIN-AF試験の読み方', 'CAIDEスコアで考える'} & set(titles), titles
            page.goto(base + '?topic=' + quote('検査・診断'), wait_until='networkidle')
            titles = page.locator('.content-card h3').all_text_contents()
            assert '頭部CTの見方' in titles and 'RCTの読み方' not in titles, titles

            # カタログが新しいうちは、ブログRSS等を表示のたびに取得しない。
            fresh = browser.new_context()
            fresh.route('https://**', lambda route: route.abort())
            fresh.route('**/search-index.json', lambda route: route.fulfill(json=fixtures))
            fresh.route('**/catalog-meta.json', lambda route: route.fulfill(json={'updated': datetime.now(timezone.utc).isoformat()}))
            feeds_requested = []
            fresh.on('request', lambda request: feeds_requested.append(request.url) if request.url in FEEDS else None)
            fresh_page = fresh.new_page()
            fresh_page.goto(base, wait_until='networkidle')
            expect(fresh_page.locator('#catalog-status')).to_contain_text('に反映したカタログです')
            fresh_page.wait_for_timeout(2000)
            assert not feeds_requested, feeds_requested
            # 切替用template内の6枚を除外し、初期画面にある3枚だけを使う。
            news_urls = fresh_page.locator('#home-panel-new article:visible').evaluate_all(
                'cards => cards.map(card => card.dataset.homeUrl)')
            assert len(news_urls) == 3
            for reader in ('general','professional','all'):
                fresh_page.locator(f'#audience-filters [data-audience="{reader}"]').click()
                expect(fresh_page.locator('#home-panel-new article:visible')).to_have_count(3)
                expect(fresh_page.locator('#video-shelf .home-video:visible')).to_have_count(3)
            fresh.close()

            # 絞り込みのない初期表示では、新着記事と同じ記事を一覧で繰り返さない。
            assert news_urls, 'index.html に新着記事のカードがない'
            news = [{'t': f'新着の重複確認{number}', 'u': url, 'k': '記事', 'a': 'general', 'd': '2026-11-09'} for number, url in enumerate(news_urls, 1)]
            dedupe = browser.new_context()
            dedupe.route('https://**', lambda route: route.abort())
            dedupe.route('**/search-index.json', lambda route: route.fulfill(json=fixtures + news))
            dedupe.route('**/catalog-meta.json', lambda route: route.fulfill(json={'updated': datetime.now(timezone.utc).isoformat()}))
            dedupe_page = dedupe.new_page()
            dedupe_page.on('pageerror', lambda error: errors.append(str(error)))
            note = f'（新着の{len(news)}件は上に掲載）'

            def listed():
                # 「さらに表示」を押し切って、一覧に出ている記事のURLをすべて集める。
                more = dedupe_page.locator('#load-more')
                while more.is_visible():
                    more.click()
                return set(dedupe_page.locator('#content-grid .card-link').evaluate_all('links => links.map(link => link.href)'))

            dedupe_page.goto(base, wait_until='networkidle')
            expect(dedupe_page.locator('#result-status')).to_contain_text(note)
            total = dedupe_page.locator('#result-status').text_content().split(' / ')[0]
            assert not set(news_urls) & listed(), '新着記事が初期表示の一覧にも出ている'
            dedupe_page.locator('#sort-order').select_option('title')
            expect(dedupe_page.locator('#result-status')).not_to_contain_text('上に掲載')
            # 件数は、新着に回した分も含めた全体のまま変わらない。
            assert dedupe_page.locator('#result-status').text_content().split(' / ')[0] == total
            assert set(news_urls) <= listed(), '並べ替えると新着記事が一覧に戻るはず'
            dedupe_page.goto(base + '?q=' + quote('新着の重複確認'), wait_until='networkidle')
            expect(dedupe_page.locator('.content-card')).to_have_count(len(news))
            expect(dedupe_page.locator('#result-status')).not_to_contain_text('上に掲載')
            # 一覧が新着記事だけのときは省かない（一覧を空にしない）。
            only = browser.new_context()
            only.route('https://**', lambda route: route.abort())
            only.route('**/search-index.json', lambda route: route.fulfill(json=news))
            only.route('**/catalog-meta.json', lambda route: route.fulfill(json={'updated': datetime.now(timezone.utc).isoformat()}))
            only_page = only.new_page()
            only_page.on('pageerror', lambda error: errors.append(str(error)))
            only_page.goto(base, wait_until='networkidle')
            expect(only_page.locator('.content-card')).to_have_count(len(news))
            expect(only_page.locator('#result-status')).not_to_contain_text('上に掲載')
            only.close()
            dedupe.close()
            assert not errors, errors
            browser.close()
        print(json.dumps({'status': 'PASS', 'checks': ['Japanese variants', 'bounded medicine abbreviations', 'group-by-article only', 'format links and saves', 'audience inheritance', 'known professional asset excluded under general filter', 'kind filtering', 'original URL history', 'safe entity decoding', 'YouTube HTTP200 placeholder fallback', 'numbered series order from title and verified metadata', 'metadata retained across RSS refresh', 'no skipped episode next', 'series URL sharing and Back', 'bounded topic abbreviations', 'no feed fetch while catalog is fresh', 'new articles not repeated in the default list', 'new articles kept when sorting or searching', 'list never emptied by the omission'],'runtime_errors': errors}, ensure_ascii=False))
    finally:
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    run()
