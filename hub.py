"""読者別の新着とテーマ案内。公開済みのカタログからビルドする。"""
import json
import re
from html import escape
from urllib.parse import urlsplit
from home_sections import render_latest_videos
from topic_pages import Catalog, load_topics, topic_page
import lumen_home

BLOG = 'https://blog.ichisouzo-lab.com/entry/'
TOPICS = {
    'epilepsy': ('てんかん', 'てんかん'),
    'parkinson': ('パーキンソン病', 'パーキンソン'),
    'stroke': ('脳卒中', '脳卒中'),
    'vertigo': ('めまい', 'めまい'),
    'numbness': ('手足のしびれ', 'しびれ'),
    'sleep': ('睡眠障害', '睡眠'),
    'medical-ai': ('医療とAI', 'AI'),
}
# 救急の案内。文言の根拠は docs/home-stage1-20261222/DELIVERY.md（消防庁の救急車利用マニュアルなど）。
# 症状を足し引きするときは、原典と照合して DELIVERY.md の対応表も直す。
EMERGENCY = {
    'stroke': {
        'lead': '次の症状が突然ひとつでも現れたら、軽く見えても119番へ連絡してください。数分で治まったときも同じです。',
        'signs': ('顔の片側が動きにくい、ゆがむ', '片方の腕や足に力が入らない、しびれる', 'ろれつが回らない、うまく話せない',
                  '見える範囲が狭くなる、ものが二重に見える', '支えなしでは立てないほどふらつく', '激しい頭痛がする'),
        'link': (BLOG + '2026/02/01/161420', '119番で伝えることと、待つ間の対応を読む'),
    },
    'epilepsy': {
        'lead': 'けいれんを見かけたら、始まった時刻を確かめてください。次のどれかに当てはまるときは、119番へ連絡してください。',
        'signs': ('けいれんが5分以上続く', 'けいれんが止まっても、意識が戻らない', '意識が戻らないうちに、次のけいれんが起きる'),
        'link': (BLOG + '2026/02/13/024135', 'そのほかの119番の目安と、発作中の対応を読む'),
    },
    'vertigo': {
        'lead': 'めまいと一緒に、次の症状が突然ひとつでも現れたら、119番へ連絡してください。',
        'signs': ('支えなしでは立てないほどふらつく', 'ものが二重に見える', 'ろれつが回らない、うまく話せない',
                  '顔の片側が動きにくい、しびれる', '片方の腕や足に力が入らない', '激しい頭痛がする'),
        'link': (BLOG + '2026/02/01/175844', 'めまいで受診する目安を読む'),
    },
    'numbness': {
        'lead': '顔や手足の片側が突然しびれたら、119番へ連絡してください。次の症状が突然現れたときも同じです。',
        'signs': ('顔の片側が動きにくい、ゆがむ', '片方の腕や足に力が入らない', 'ろれつが回らない、うまく話せない',
                  '急に立てない、息が苦しい'),
        'link': (BLOG + '2026/04/14/200622', 'しびれで受診する科の選び方を読む'),
    },
}
READERS = {'general': '一般の方・ご家族', 'professional': '医療者・研修医'}


def approved(item, public):
    url = item.get('u', '')
    if item['k'] == '動画':
        return url.startswith('https://www.youtube.com/watch?v=') and url.split("v=", 1)[1] in public
    if item['k'] == '記事':
        return url.startswith(BLOG)
    return urlsplit(url).netloc in ('tools.ichisouzo-lab.com', 'check.ichisouzo-lab.com') and url.startswith('https://')


def anchor(item, label):
    return f'<a data-track href="{escape(item["u"])}">{escape(label)}</a>'


def links(article, media, reader):
    links = [anchor(article, '記事を読む')]
    for kind in ('動画', '図解', 'スライド'):
        match = next((x for x in media.get(article['u'], []) if x['k'] == kind and
                      (reader == 'all' or x.get('a') in (reader, 'both', 'unspecified'))), None)
        if match:
            links.append(anchor(match, '動画を見る' if kind == '動画' else kind))
    return '<div class="medical-news-links">' + ''.join(links) + '</div>'


def news_card(item, media, reader):
    title = item['t'].split('｜')[0]
    return (f'<article class="medical-news-card" data-home-url="{escape(item["u"])}">'
            f'<p class="medical-news-date" data-audience-label="対象別">{escape(item["d"])} 公開</p>'
            f'<h3>{anchor(item, title)}</h3>{links(item, media, reader)}</article>')


def popular_articles(ranking, by_url, medical):
    """アクセス順のまま、医学記事だけを5件選ぶ。暮らしの話題（「生活」）は載せない。"""
    rows = []
    for url in ranking.get('urls', []):
        tags = set(by_url.get(url, {}).get('tags', []))
        if tags & medical and '生活' not in tags:
            rows.append(by_url[url])
    return rows[:5]


def build(root, html, feed):
    def read(name):
        return json.loads((root / name).read_text(encoding='utf-8'))

    state = read('scripts/home_state.json')
    order = state['public_videos']
    public = set(order)
    index = read('search-index.json')
    items = [x for x in index if approved(x, public)]
    items.sort(key=lambda x: x.get('d') or '', reverse=True)
    categories = set(read('home-config.json')['medical_categories']) | {'医療制度'}
    media = {}
    for x in items:
        if x.get('group') and x['k'] != '記事' and x['k'] not in {m['k'] for m in media.get(x['group'], [])}:
            media.setdefault(x['group'], []).append(x)
    for row in feed['medical_news']:
        url = row['url']
        for x in media.get(url, []):
            if x['k'] not in ('図解','スライド'):
                continue
            start = html.index('data-home-url="' + escape(url) + '"')
            end = html.index('</div>', html.index('class="medical-news-links"', start))
            html = html[:end] + anchor(x, x['k']) + html[end:]
    templates = ''
    for key, label in READERS.items():
        pool = [x for x in items if x.get('a') in (key,'both') and x.get('d')]
        # 同日の公開順は、はてなの時刻入りURLを使う。
        pool.sort(key=lambda x: (x['d'], x['u']), reverse=True)
        articles = [x for x in pool if x['k']=='記事' and categories.intersection(x.get('tags',[]))]
        videos = [dict(id=x['u'].split('v=')[1], title=x['t'], date=x['d']) for x in pool if x['k']=='動画']
        cards = ''.join(news_card(x, media, key) for x in articles[:3])
        videos.sort(key=lambda v: order.index(v['id']))
        shelf = re.sub(r'<time .*?</time>', '', render_latest_videos(videos))
        if videos:
            shelf += f'<a class="hub-video-more" href="./?audience={key}&amp;kind=動画#library">{label}向けの動画一覧 →</a>'
        templates += f'<template id="news-{key}">{cards}</template><template id="videos-{key}">{shelf}</template>'
    themes = {'headache':'頭痛','dementia':'認知症', **{slug: name for slug, (name, _) in TOPICS.items()}}
    topics = load_topics()
    catalog = Catalog(index, state.get('hidden_videos', []))
    for slug, (name, term) in TOPICS.items():
        page = topic_page(slug, name, term, topics[slug], EMERGENCY.get(slug), items, catalog, themes)
        (root / (slug+'.html')).write_text(page, encoding='utf8', newline='\n')
    menu = lumen_home.render_plates(themes)
    html = lumen_home.fill(html, themes, index, items)
    rank = feed.get('ranking', {})
    by_url = {x['u']:x for x in items if x['k']=='記事'}
    popular = popular_articles(rank, by_url, set(read('home-config.json')['medical_categories']))
    if len(popular) >= 3:
        rows = ''.join('<li>' + anchor(x, x['t'].split('｜')[0]) + '</li>' for x in popular)
        ranking = ('<h2>よく読まれている医学記事</h2><p>ブログのアクセス順・' + escape(rank['date']) + ' 取得</p><ol>' + rows + '</ol>')
    else:
        ranking = '<a href="https://blog.ichisouzo-lab.com/#ich-popular">ブログで人気記事を見る ↗</a>'
    return html.replace('<!-- HUB_DATA -->', templates).replace('<!-- TOPICS -->',menu).replace('<!-- RANKING -->',ranking)
