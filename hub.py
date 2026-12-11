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
            subset.sort(key=lambda x: (not any(word in x['t'] for word in ('とは？','基礎知識','発作を見たら','何科','受診の目安')), x.get('a') == 'both'))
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
<link rel="stylesheet" href="styles.css"><link rel="stylesheet" href="assets/hub.css"></head>
<body class="hub-page"><main><a href="./">← 医知創造ラボ</a><h1>{name}</h1>
<a href="./?q={quote(term)}#library">すべての関連資料を探す →</a>
{body}<p><a href="./#themes">ほかのテーマを見る →</a></p></main></body></html>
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
    urls = rank.get('urls', [])
    rows = ''.join('<li>'+anchor(by_url[u], by_url[u]['t'].split('｜')[0])+'</li>' for u in urls) if all(u in by_url for u in urls) else ''
    ranking = ('<h2>ブログの人気記事</h2><p>アクセス順・'+escape(rank['date'])+' 取得</p><ol>'+rows+'</ol>') if rows else '<a href="https://blog.ichisouzo-lab.com/#ich-popular">ブログで人気記事を見る ↗</a>'
    return html.replace('<!-- HUB_DATA -->', templates).replace('<!-- TOPICS -->',menu).replace('<!-- RANKING -->',ranking)
