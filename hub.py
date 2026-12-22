"""読者別の新着とテーマ案内。公開済みのカタログからビルドする。"""
import json
import re
from html import escape
from urllib.parse import quote, urlsplit
from home_sections import render_latest_videos

SITE = 'https://ichisouzo-lab.com/'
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


def emergency_notice(slug):
    """救急車を呼ぶ症状の案内。読者を問わず、ページの先頭に置く。"""
    notice = EMERGENCY.get(slug)
    if not notice:
        return ''
    signs = ''.join(f'<li>{escape(sign)}</li>' for sign in notice['signs'])
    url, label = notice['link']
    return ('<aside class="hub-emergency" aria-labelledby="emergency-title"><h2 id="emergency-title">すぐに119番へ</h2>'
            f'<p>{escape(notice["lead"])}</p><ul>{signs}</ul>'
            f'<p><a data-track href="{escape(url)}">{escape(label)} →</a></p>'
            '<p class="hub-emergency-note">ほかの症状で救急車を呼ぶか迷うときは、救急相談窓口（#7119など）に相談できます。</p></aside>')


def popular_articles(ranking, by_url, medical):
    """アクセス順のまま、医学記事だけを5件選ぶ。暮らしの話題（「生活」）は載せない。"""
    rows = []
    for url in ranking.get('urls', []):
        tags = set(by_url.get(url, {}).get('tags', []))
        if tags & medical and '生活' not in tags:
            rows.append(by_url[url])
    return rows[:5]


def topic_page(slug, spec, items, media):
    name, term = spec
    pattern = re.compile(r'(?<![a-z])AI(?![a-z])' if term == 'AI' else term, re.I)
    matches = [x for x in items if pattern.search(x['t'])]
    if slug == 'medical-ai':
        matches = [x for x in matches if re.search('医療|診療|医学|検査|紹介状|診断|病院', x['t'])]
    url = SITE + slug + '.html'
    title = name + 'の案内｜医知創造ラボ'
    body = ''
    for audience, label in READERS.items():
        rows = [x for x in matches if x['k'] == '記事' and x.get('a') in (audience, 'both')]
        subset = [x for x in rows if pattern.match(x['t'])] + [x for x in rows if not pattern.match(x['t'])]
        if audience == 'general':
            # 入門・受診・運転の記事を先に。題名が別のテーマで始まる記事は後ろへ回す。
            others = tuple(n for n, _ in TOPICS.values() if not pattern.search(n))
            subset.sort(key=lambda x: (x['t'].startswith(others), not re.match('(?:' + term + ')[^、｜？]{0,2}とは？', x['t']),
                                       not any(word in x['t'] for word in ('とは？','基礎知識','発作を見たら','何科','受診の目安','運転')), x.get('a') == 'both'))
        entries = ''.join('<li><h3>' + anchor(x, x['t']) + '</h3>' + links(x, media, audience) + '</li>' for x in subset[:3])
        if entries:
            section = 'family' if audience == 'general' else 'clinical'
            body += f'<section id="{section}"><h2>{label}</h2><ul>{entries}</ul></section>'
    if slug == 'medical-ai':
        more = [x for x in matches if x['k'] == '記事' and x.get('a') == 'unspecified']
        if more:
            body += '<section><h2>医療現場での活用例</h2><ul>' + ''.join('<li>'+anchor(x,x['t'])+'</li>' for x in more[:3]) + '</ul></section>'
    tools = [x for x in matches if x['k'] == 'ツール']
    if tools:
        body += '<section><h2>関連ツール</h2><ul>' + ''.join('<li>' + anchor(x,x['t']) + '</li>' for x in tools[:5]) + '</ul></section>'
    if slug == 'epilepsy':
        body += '<p><a href="https://tools.ichisouzo-lab.com/handouts/">患者さん向けの配布資料を探す ↗</a></p>'
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><link rel="canonical" href="{url}">
<meta property="og:title" content="{title}"><meta property="og:url" content="{url}">
<meta property="og:type" content="website"><meta property="og:image" content="{SITE}assets/topics/{slug}.jpg">
<meta name="twitter:card" content="summary_large_image">
<meta name="description" content="{name}に関する医知創造ラボの解説記事と関連資料を探せます。">
<link rel="stylesheet" href="styles.css"><link rel="stylesheet" href="assets/hub.css?v=20261222"></head>
<body class="hub-page"><main><a href="./">← 医知創造ラボ</a><h1>{name}</h1>
{emergency_notice(slug)}
<a href="./?q={quote(term)}#library">すべての関連資料を探す →</a>
{body}<p><a href="./#themes">ほかのテーマを見る →</a></p><p class="hub-foot"><a href="guide.html#analytics">アクセス計測について</a></p></main></body></html>
"""


def build(root, html, feed):
    def read(name):
        return json.loads((root / name).read_text(encoding='utf-8'))

    order = read('scripts/home_state.json')['public_videos']
    public = set(order)
    items = [x for x in read('search-index.json') if approved(x, public)]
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
    themes = {'headache':'頭痛','dementia':'認知症'}
    for slug, spec in TOPICS.items():
        themes[slug] = spec[0]
        (root / (slug+'.html')).write_text(topic_page(slug, spec, items, media), encoding='utf8', newline='\n')
    menu = ''.join(f'<a href="{slug}.html">{name} →</a>' for slug,name in themes.items())
    rank = feed.get('ranking', {})
    by_url = {x['u']:x for x in items if x['k']=='記事'}
    popular = popular_articles(rank, by_url, set(read('home-config.json')['medical_categories']))
    if len(popular) >= 3:
        rows = ''.join('<li>' + anchor(x, x['t'].split('｜')[0]) + '</li>' for x in popular)
        ranking = ('<h2>よく読まれている医学記事</h2><p>ブログのアクセス順・' + escape(rank['date']) + ' 取得</p><ol>' + rows + '</ol>')
    else:
        ranking = '<a href="https://blog.ichisouzo-lab.com/#ich-popular">ブログで人気記事を見る ↗</a>'
    return html.replace('<!-- HUB_DATA -->', templates).replace('<!-- TOPICS -->',menu).replace('<!-- RANKING -->',ranking)
