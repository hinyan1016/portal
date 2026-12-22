"""テーマ別の案内ページ（てんかん・脳卒中など7枚）を、topics.json の選定から組み立てる。

載せる記事・動画・ツールと文言は、人が topics.json に書く。ここではカタログに残っているものだけを出し、
並びは「119番の案内 → 受診の目安 → まず読む記事 → 動画・図解 → ツール → 新しい記事」にそろえる。
"""
from html import escape
from pathlib import Path
from urllib.parse import quote
import json
import re

SITE = 'https://ichisouzo-lab.com/'
BLOG = 'https://blog.ichisouzo-lab.com/entry/'
HANDOUTS = 'https://tools.ichisouzo-lab.com/handouts/'
TOPICS_FILE = Path(__file__).resolve().parent / 'topics.json'
ENTRY = re.compile(r'\d{4}/\d{2}/\d{2}/\d{6}|[a-z0-9-]+')
TOOL = re.compile(r'https://tools\.ichisouzo-lab\.com/[a-z0-9_-]+\.html')
CHECK = re.compile(r'https://check\.ichisouzo-lab\.com/[a-z0-9-]+\.html')
VIDEO = re.compile(r'[\w-]{11}')
READERS = {'general': '一般の方・ご家族', 'professional': '医療者・研修医'}
SHELVES = (('general', 'family'), ('clinical', 'clinical'))
LEVELS = {'now': 'すぐに', 'soon': '早めに', 'ask': '相談先'}
MEDIA_LABELS = {'動画': '動画を見る', '図解': '図解', 'スライド': 'スライド'}
# 新しい記事を探す言葉。題名の前半（｜：？—より前）だけを見て、話のついでに出てくるものを除く。
LATEST = {
    'epilepsy': 'てんかん|脳波', 'parkinson': 'パーキンソン', 'stroke': '脳卒中|脳梗塞|脳出血|くも膜下',
    'vertigo': 'めまい|立ちくらみ|BPPV', 'numbness': 'しびれ|ニューロパチー|手根管|坐骨', 'sleep': '睡眠|不眠|眠気|眠く|眠れ',
    'medical-ai': r'(?<![A-Za-z])AI(?![A-Za-z])',
}
TITLE_HEAD = re.compile('[｜：？—―]')
MEDICAL_AI = re.compile('医療|診療|医学|検査|紹介状|診断|病院|医師|研修医')


def _text(row, *keys):
    for key in keys:
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise ValueError(f'topics.json の {key} がありません: {row!r}')


def entry_url(value):
    return value if value.startswith('https://') else BLOG + value


def validate_topic(slug, topic):
    _text(topic, 'intro')
    for row in topic.get('care', []):
        _text(row, 'level', 'when', 'go')
        if row['level'] not in LEVELS:
            raise ValueError(f'{slug}: 受診の目安の level は {"・".join(LEVELS)} のどれかにしてください')
    for row in topic.get('care_links', []):
        _text(row, 'u', 't')
        if not (ENTRY.fullmatch(row['u']) or CHECK.fullmatch(row['u'])):
            raise ValueError(f'{slug}: 受診の目安のリンクが想定外です: {row["u"]}')
    for name, _ in SHELVES:
        for row in topic.get(name, []):
            _text(row, 'u', 't', 'n')
            if not ENTRY.fullmatch(row['u']):
                raise ValueError(f'{slug}: 記事は「年/月/日/時刻」で書いてください: {row["u"]}')
    for row in topic.get('media', []):
        _text(row, 'u', 'a', 't')
        if not ENTRY.fullmatch(row['u']) or row['a'] not in READERS or ('v' in row and not VIDEO.fullmatch(row['v'])):
            raise ValueError(f'{slug}: 動画・図解の行が想定外です: {row!r}')
    for row in topic.get('tools', []):
        _text(row, 'u', 'a', 't', 'n')
        if row['a'] not in READERS or not (TOOL.fullmatch(row['u']) or CHECK.fullmatch(row['u'])):
            raise ValueError(f'{slug}: ツールの行が想定外です: {row!r}')


def load_topics(path=TOPICS_FILE):
    topics = json.loads(Path(path).read_text(encoding='utf-8'))
    for slug, topic in topics.items():
        validate_topic(slug, topic)
    return topics


def video_id(item):
    return item['u'].split('v=', 1)[1]


class Catalog:
    """search-index.json のうち、案内に使ってよいものだけを引く。"""

    def __init__(self, items, hidden_videos=()):
        self.items, self.by_url, self.groups = items, {}, {}
        hidden = set(hidden_videos)
        for item in items:
            if item['k'] == '動画' and video_id(item) in hidden:
                continue
            self.by_url.setdefault(item['u'], item)
            if item.get('group') and item['k'] != '記事':
                self.groups.setdefault(item['group'], []).append(item)

    def has(self, url):
        # セルフチェック（check.）はカタログに無いので、カタログの更新では外れない。リンク先は公開のときに確かめる。
        return bool(CHECK.fullmatch(url)) or url in self.by_url

    def media(self, row):
        """記事に付いた動画・図解・スライドを1つずつ。一般向けの欄に、医療者向けの資料は出さない。"""
        found = {}
        for item in self.groups.get(entry_url(row['u']), []):
            if row['a'] == 'general' and item.get('a') == 'professional':
                continue
            if item['k'] == '動画' and row.get('v') and video_id(item) != row['v']:
                continue
            found.setdefault(item['k'], item)
        return found if '動画' in found or '図解' in found else {}


def topic_video_ids(topics, items):
    """テーマページに出る動画のID。公開状態を確かめるときに使う。"""
    catalog = Catalog(items)
    found = (catalog.media(row).get('動画') for topic in topics.values() for row in topic.get('media', []))
    return list(dict.fromkeys(video_id(item) for item in found if item))


def anchor(url, label, attrs=''):
    return f'<a data-track href="{escape(url)}"{attrs}>{label}</a>'


def emergency_notice(notice):
    """救急車を呼ぶ症状の案内。読者を問わず、ページの先頭に置く。"""
    if not notice:
        return ''
    signs = ''.join(f'<li>{escape(sign)}</li>' for sign in notice['signs'])
    url, label = notice['link']
    return ('<aside class="hub-emergency" aria-labelledby="emergency-title"><h2 id="emergency-title">すぐに119番へ</h2>'
            f'<p>{escape(notice["lead"])}</p><ul>{signs}</ul>'
            f'<p>{anchor(url, escape(label) + " →")}</p>'
            '<p class="hub-emergency-note">ほかの症状で救急車を呼ぶか迷うときは、救急相談窓口（#7119など）に相談できます。</p></aside>')


def care_section(topic, has_notice, catalog):
    rows = ''.join(f'<li class="tp-{row["level"]}"><span class="tp-level">{LEVELS[row["level"]]}</span>'
                   f'<span class="tp-when">{escape(row["when"])}</span><strong class="tp-go">{escape(row["go"])}</strong></li>'
                   for row in topic.get('care', []))
    if not rows:
        return ''
    notes = [topic['care_note']] if topic.get('care_note') else []
    if not has_notice:
        notes.append('救急車を呼ぶか迷うときは、救急相談窓口（#7119など）に相談できます。')
    note = f'<p class="tp-note">{escape("".join(notes))}</p>' if notes else ''
    links = ''.join(f'<li>{anchor(entry_url(row["u"]), escape(row["t"]))}</li>' for row in topic.get('care_links', [])
                    if catalog.has(entry_url(row['u'])))
    lead = ('上の症状に当てはまらないときも' if has_notice else '症状に合わせて') + '、次の行き先を目安にしてください。'
    return (f'<section id="care" class="tp-block" aria-labelledby="care-heading"><h2 id="care-heading">受診の目安</h2>'
            f'<p class="tp-lead">{lead}</p><ul class="tp-care">{rows}</ul>{note}<ul class="tp-links">{links}</ul></section>')


def reading_section(topic, catalog):
    shelves = ''
    for name, ident in SHELVES:
        rows = [row for row in topic.get(name, []) if catalog.has(entry_url(row['u']))]
        if not rows:
            continue
        label = READERS['general' if name == 'general' else 'professional']
        items = ''.join('<li>' + anchor(entry_url(row['u']), f'<h4>{escape(row["t"])}</h4><p>{escape(row["n"])}</p>') + '</li>' for row in rows)
        shelves += (f'<section id="{ident}" class="tg-shelf tg-{ident}" aria-labelledby="{ident}-heading"><div class="tg-shelf-cap">'
                    f'<h3 id="{ident}-heading">{label}</h3></div><ul class="tg-resources">{items}</ul></section>')
    return f'<div class="tp-block"><h2>まず読む記事</h2><div class="tg-shelves">{shelves}</div></div>' if shelves else ''


def media_section(topic, catalog):
    cards = ''
    for row in topic.get('media', []):
        found = catalog.media(row)
        if not found:
            continue
        lead = found.get('動画') or found['図解']
        if '動画' in found:
            image = f'https://i.ytimg.com/vi/{video_id(lead)}/mqdefault.jpg'
        else:
            image = lead.get('img') or ''
        picture = f'<img src="{escape(image)}" alt="" width="320" height="180" loading="lazy" decoding="async">' if image else ''
        kinds = ''.join(anchor(found[kind]['u'], label) for kind, label in MEDIA_LABELS.items() if kind in found)
        # 画像は下の「動画を見る」と同じ行き先なので、読み上げとキーボード操作では1回だけ通る。
        thumb = anchor(lead['u'], picture, ' class="tp-thumb" tabindex="-1" aria-hidden="true"')
        cards += (f'<li>{thumb}<div><span class="tg-kind">{READERS[row["a"]]}</span>'
                  f'<h3>{escape(row["t"])}</h3><p class="tp-kinds">{kinds}</p></div></li>')
    return (f'<section id="media" class="tp-block" aria-labelledby="media-heading"><h2 id="media-heading">動画・図解</h2><ul class="tp-media">{cards}</ul></section>'
            if cards else '')


def tools_section(slug, topic, catalog):
    rows = [row for row in topic.get('tools', []) if catalog.has(row['u'])]
    if not rows:
        return ''
    kind = lambda row: 'セルフチェック' if CHECK.fullmatch(row['u']) else '医療者向けツール'
    cards = ''.join('<li>' + anchor(row['u'], f'<span class="tg-kind">{kind(row)}</span><h3>{escape(row["t"])}</h3><p>{escape(row["n"])}</p>') + '</li>'
                    for row in rows)
    more = '' if slug == 'medical-ai' else f'<p class="tp-more"><a href="{HANDOUTS}">患者さん向けの配布資料を探す</a></p>'
    title = escape(topic.get('tools_title', 'ツール'))
    return (f'<section id="tools" class="tp-block" aria-labelledby="tools-heading"><h2 id="tools-heading">{title}</h2>'
            f'<ul class="tp-tools">{cards}</ul>{more}</section>')


def latest_articles(slug, topic, items, count=3):
    """題名の前半にテーマの言葉がある記事を新しい順に。上の欄に載せた記事は除く。"""
    shown = {entry_url(row['u']) for key in ('general', 'clinical', 'media') for row in topic.get(key, [])}
    pattern = re.compile(LATEST[slug])
    rows = [x for x in items if x['k'] == '記事' and x.get('d') and x['u'] not in shown and pattern.search(TITLE_HEAD.split(x['t'])[0])]
    if slug == 'medical-ai':
        rows = [x for x in rows if MEDICAL_AI.search(x['t'])]
    return sorted(rows, key=lambda x: (x['d'], x['u']), reverse=True)[:count]


def latest_section(slug, topic, items):
    labels = {'general': '一般向け', 'professional': '医療者向け', 'both': '一般・医療者向け'}
    rows = ''
    for x in latest_articles(slug, topic, items):
        reader = f'<span>{labels[x["a"]]}</span>' if x.get('a') in labels else ''
        title = re.sub('【[^】]*】$', '', x['t'].split('｜')[0].strip())  # 読者の別は下の行に出す
        rows += (f'<li>{anchor(x["u"], escape(title))}<p class="tg-kind"><time datetime="{escape(x["d"])}">'
                 f'{escape(x["d"].replace("-", "/"))} 公開</time>{reader}</p></li>')
    return (f'<section id="latest" class="tp-block" aria-labelledby="latest-heading"><h2 id="latest-heading">新しい記事</h2><ul class="tp-latest">{rows}</ul></section>'
            if rows else '')


def topic_page(slug, name, term, topic, notice, items, catalog, themes):
    url = f'{SITE}{slug}.html'
    title = f'{name}の案内｜医知創造ラボ'
    intro = escape(topic['intro'])
    parts = [('care', '受診の目安', care_section(topic, bool(notice), catalog))]
    reading = reading_section(topic, catalog)
    parts += [('family', READERS['general'], reading if 'id="family"' in reading else ''),
              ('clinical', READERS['professional'], reading if 'id="clinical"' in reading else ''),
              ('media', '動画・図解', media_section(topic, catalog)),
              ('tools', 'ツール', tools_section(slug, topic, catalog))]
    jump = ''.join(f'<a href="#{ident}">{label}</a>' for ident, label, body in parts if body)
    by_id = {ident: body for ident, _, body in parts}
    body = by_id['care'] + reading + by_id['media'] + by_id['tools'] + latest_section(slug, topic, items)
    others = ''.join(f'<a href="{other}.html">{escape(label)}</a>' for other, label in themes.items() if other != slug)
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><meta name="description" content="{intro}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website"><meta property="og:locale" content="ja_JP"><meta property="og:site_name" content="医知創造ラボ"><meta property="og:url" content="{url}"><meta property="og:title" content="{title}"><meta property="og:description" content="{intro}"><meta property="og:image" content="{SITE}assets/topics/{slug}.jpg"><meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#17483c">
<link rel="icon" href="assets/mark.svg" type="image/svg+xml"><link rel="stylesheet" href="assets/topic-guides.css?v=20261125"><link rel="stylesheet" href="assets/topic-page.css?v=20261222">
<script>try{{var t=localStorage.getItem('ichisouzo-theme');if(t==='dark')document.documentElement.dataset.theme=t;}}catch(e){{}}</script>
</head><body class="tg-page tp-page"><a class="tg-skip" href="#content">本文へ移動</a>
<header class="tg-mast"><div class="tg-wrap tg-mast-inner">
<a class="tg-brand" href="./" aria-label="医知創造ラボ トップ"><img src="assets/mark.svg" width="42" height="42" alt=""><span>医知創造ラボ<small lang="en">Ichisouzo Lab</small></span></a>
<nav aria-label="主なページ"><a href="./">トップ</a><a href="./#themes">テーマ一覧</a></nav>
</div></header><main id="content" tabindex="-1"><div class="tg-wrap">
<nav class="tg-crumbs" aria-label="パンくず"><a href="./">トップ</a><span aria-hidden="true">/</span><span aria-current="page">{name}</span></nav>
<div class="tp-intro"><p class="tg-section-tag">テーマの案内</p><h1>{name}</h1><p class="tg-intro-line">{intro}</p></div>
{emergency_notice(notice)}
<nav class="tg-jump tp-jump" aria-label="このページの内容">{jump}</nav>
{body}
<section id="more" class="tp-end" aria-labelledby="more-heading"><h2 id="more-heading">{name}をもっと調べる</h2><p><a class="tg-text-link" href="./?q={quote(term)}#library">記事・図解・動画・ツールを探す</a></p>
<h3>ほかのテーマ</h3><nav aria-label="ほかのテーマ">{others}</nav></section>
</div></main><footer class="tg-end"><div class="tg-wrap tg-end-inner"><div><strong>医知創造ラボ</strong></div><nav aria-label="関連ページ"><a href="https://blog.ichisouzo-lab.com/entry/2026/05/22/074937">監修者・編集方針</a><a href="./#library">資料一覧を検索する</a><a href="guide.html#analytics">アクセス計測について</a></nav></div></footer></body></html>
"""
