"""トップの自動更新枠のデータを公開情報だけから作る。制作こぼれ話は手で選ぶ。

- 医学の新着: ブログRSSのうち医学カテゴリーの最新記事。動画はチャンネルの公開フィードで
  公開を確かめた ID だけリンクする（限定公開の動画をトップから広めない）。
- 最近更新した記事: サイトマップの lastmod で候補を絞り、公開本文に日付付きの改訂告知
  （「2026年10月15日更新：」「改訂日：2026年10月20日」など）がある記事だけを台帳に足す。
  lastmod だけでは登録しない（カテゴリー変更や再保存を改訂として扱わない）。
- 実用ツールの近道: ツール一覧と配布資料マニフェストで初めて見た日を記録し、新しい順に出す。
- オフライン版: GitHub の最新リリース（offline-v*）の版・日付・ZIP・収録件数。
- テーマページの動画: 削除・非公開になったものを記録し、テーマページから外す。
- おすすめ3件: 公開カタログから記事・図解・ツールを1件ずつ。日本時間の週内は固定する。

枠ごとに取得・検証し、失敗した枠は前回のデータを残す。書き込みは全枠の処理後に1回だけ行う。
"""
import argparse
from datetime import date, datetime, timedelta, timezone
from html import unescape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from article_updates import validate as validate_updates  # noqa: E402
from home_sections import LATEST_VIDEOS_MARKER, MARKERS, WEEKLY_FEATURE_MARKER, WEEKLY_PICKS_MARKER, apply as apply_sections, render_weekly_picks  # noqa: E402
from scripts.refresh_catalog import ToolParser, clean_text  # noqa: E402
from topic_pages import load_topics, topic_video_ids  # noqa: E402
from weekly_feature import load_features, render_feature, select_feature, update_feature_history  # noqa: E402
from weekly_picks import select_weekly, update_history  # noqa: E402

JST = timezone(timedelta(hours=9))
BLOG = 'https://blog.ichisouzo-lab.com'
TOOLS = 'https://tools.ichisouzo-lab.com'
CHANNEL_FEED = 'https://www.youtube.com/feeds/videos.xml?channel_id=UCmZ9m9j2T9isCuJpsoiY9qQ'
RELEASES_API = 'https://api.github.com/repos/hinyan1016/medical-ddx-tools/releases?per_page=20'
FEED_PATH, STATE_PATH, CONFIG_PATH = ROOT / 'home-feed.json', ROOT / 'scripts' / 'home_state.json', ROOT / 'home-config.json'
UPDATES_PATH = ROOT / 'article-updates.json'
CATALOG_PATH = ROOT / 'search-index.json'
FEATURES_PATH = ROOT / 'features.json'
ENTRY_RE = re.compile(re.escape(BLOG) + r'/entry/(\d{4})/(\d{2})/(\d{2})/\d{6}')
EMBED_RE = re.compile(r'youtube(?:-nocookie)?\.com/embed/([\w-]{11})')
BLOCK_TAGS = {'p', 'div', 'li', 'ul', 'ol', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'br', 'tr', 'td', 'th',
              'section', 'article', 'details', 'summary', 'figcaption', 'blockquote', 'aside', 'dt', 'dd', 'table'}


def today_jst():
    return datetime.now(JST).date()


def fetch(url, accept=''):
    headers = {'User-Agent': 'IchisouzoHome/1.0'}
    if accept:
        headers['Accept'] = accept
    token = os.environ.get('GITHUB_TOKEN', '')
    if token and url.startswith('https://api.github.com/'):
        headers['Authorization'] = 'Bearer ' + token
    with urlopen(Request(url, headers=headers), timeout=30) as response:
        return response.read().decode('utf-8')


def public_link_available(url):
    """新たに選ぶ候補だけを確認し、HEAD非対応なら小さいGETで確認する。"""
    headers = {'User-Agent': 'IchisouzoHome/1.0'}
    try:
        try:
            with urlopen(Request(url, headers=headers, method='HEAD'), timeout=12) as response:
                return response.status == 200 and urlsplit(response.url).netloc == urlsplit(url).netloc
        except HTTPError as exc:
            if exc.code != 405:
                return False
        with urlopen(Request(url, headers=headers), timeout=12) as response:
            response.read(1024)
            return response.status == 200 and urlsplit(response.url).netloc == urlsplit(url).netloc
    except (HTTPError, URLError, TimeoutError, OSError):
        return False


def video_unavailable(video_id):
    """削除・非公開なら True。通信の失敗や混雑は判断せず、例外のまま返す（限定公開は区別できない）。"""
    url = 'https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=' + video_id
    try:
        fetch(url)
    except HTTPError as exc:
        if exc.code in (400, 401, 403, 404):
            return True
        raise
    return False


def hidden_videos(ids, known, unavailable=video_unavailable):
    """確かめられた動画だけ状態を更新し、確かめられなかった動画は前回のままにする。"""
    hidden, unknown = [], 0
    for video_id in ids:
        try:
            gone = unavailable(video_id)
        except (HTTPError, URLError, TimeoutError, OSError):
            unknown += 1
            gone = video_id in known
        if gone:
            hidden.append(video_id)
    if ids and unknown == len(ids):
        raise RuntimeError('動画の状態を1本も確かめられませんでした')
    return hidden


# 上付き文字の範囲を示す目印。本文には現れない文字（Unicode の非文字）を使い、最後に必ず外す。
REF, SUP, END = '\ufdd0', '\ufdd1', '\ufdd2'  # 文献欄へのリンクが付いた上付き／ほかの上付き／終わり
CITE_LIST = r'\d{1,3}(?:\s*[,，、;–‐‑~〜～-]\s*\d{1,3})*'
CITE_BRACKETS = rf'[\[［]\s*{CITE_LIST}\s*[\]］](?:\s*[,，、–-]?\s*[\[［]\s*{CITE_LIST}\s*[\]］])*'
LINKED_CITE = rf'{REF}[\s\d\[\]［］〔〕()（）,，、;–‐‑~〜～-]*{END}'
LINKED_CITES = re.compile(rf'\s*{LINKED_CITE}(?:\s*[,，、–-]?\s*{LINKED_CITE})*')
SUP_BRACKETS = re.compile(rf'\s*{SUP}\s*{CITE_BRACKETS}\s*{END}(?![A-Za-z])')  # <sup>[18]</sup>F は残す
# 番号の直後が英数字・元素名・助数詞なら、同位体・化合物名・数量とみて残す。
CITE_NEXT = r'(?!\s*(?:[0-9０-９%％‰]|[例人件名歳回倍点個錠]))(?![A-Za-zァ-ヶ-]|[炭酸窒水臭]素)'
SUP_NUMBERS = re.compile(rf'\s*{SUP}\s*(?P<num>{CITE_LIST})(?P<paren>[)）]?)\s*{END}{CITE_NEXT}')
PLAIN_BRACKETS = re.compile(rf'\s*(?P<num>{CITE_BRACKETS}){CITE_NEXT}')
AFTER_SENTENCE = re.compile(r'[ぁ-ゖ。！？」』]$')  # 指数や統計の値が続かない位置
AFTER_WORD = re.compile(r'[ァ-ヶー一-龠々）)]$')
NOT_A_CITE = re.compile(r'(?:文献|引用|番号|[図表注]|中央値|範囲|平均値?|偏差|誤差|区間|スコア'
                        r'|[0-9０-９]\s*(?:歳|人|例|名|点|件|回|倍|錠|度|[かカヶヵ]月|週間?|日間?|年間?|時間|分|秒|[^\s。、ぁ-ゖ]{0,8}[）)]))$')
# 「文献の[3]」「[10]と[11]は」「新たに[12]を」のように、番号そのものを話題にした文は残す。
CITE_AS_NOUN_BEFORE = re.compile(r'(?:(?:文献|以下|下記|上記|本文中?)[のはを]?|[\]］]\s*(?:と|や|・|および|または|[〜～]))$')
CITE_AS_NOUN_AFTER = re.compile(r'\s*(?:[をはの]|(?:と|や|・|および|または|[〜～])\s*[\[［])')


def strip_citations(line):
    """目印付きの1行から文献番号を外す。単位・指数・統計の値などと見分けられない番号は残す。"""
    line = re.sub(rf'{END}(\s*){SUP}', r'\1', line)  # <sup>4</sup><sup>,</sup><sup>5</sup> をひと続きにする
    line = SUP_BRACKETS.sub('', LINKED_CITES.sub('', line))

    def sup_numbers(match):
        before = match.string[:match.start()]
        several = len(re.findall(r'\d+', match['num'])) > 1 or match['paren']
        known = AFTER_SENTENCE.search(before) or several and AFTER_WORD.search(before) and not NOT_A_CITE.search(before)
        return '' if known else match[0]

    def plain_brackets(match):
        before, after = match.string[:match.start()], match.string[match.end():]
        if CITE_AS_NOUN_BEFORE.search(before) or CITE_AS_NOUN_AFTER.match(after) and AFTER_SENTENCE.search(before):
            return match[0]
        spread = re.search(r'\d\s*[–‐‑~〜～-]\s*\d', match['num'])  # 中央値[2–4] のような範囲と見分けられない
        known = AFTER_SENTENCE.search(before) or not spread and AFTER_WORD.search(before) and not NOT_A_CITE.search(before)
        return '' if known else match[0]

    line = re.sub(f'[{REF}{SUP}{END}]', '', SUP_NUMBERS.sub(sup_numbers, line))
    return PLAIN_BRACKETS.sub(plain_brackets, line)


class BlockText(HTMLParser):
    """本文をブロック単位の行に分けた文字列にする。script/style は読まない。"""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0
        self.in_ref_link, self.sup_at, self.sup_digits = False, None, []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'):
            self.skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append('\n')
        elif tag == 'a':
            self.in_ref_link = (dict(attrs).get('href') or '').startswith('#')
        elif tag == 'sup':
            self.sup_at, self.sup_digits = len(self.parts), []
            self.parts.append(SUP)

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript'):
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append('\n')
        elif tag == 'a':
            self.in_ref_link = False
        elif tag == 'sup' and self.sup_at is not None:
            if self.sup_digits and all(self.sup_digits):  # 数字がすべてページ内リンクの中にある
                self.parts[self.sup_at] = REF
            self.parts.append(END)
            self.sup_at = None

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)
            if re.search(r'\d', data):
                self.sup_digits.append(self.in_ref_link)

    def lines(self):
        """（原文の行, 文献番号を外した行）の一覧。番号だけの行は含めない。"""
        rows = []
        for line in ''.join(self.parts).split('\n'):
            texts = re.sub(f'[{REF}{SUP}{END}]', '', line), strip_citations(line)
            raw, text = (re.sub(r'\s+', ' ', value).strip() for value in texts)
            if text:
                rows.append((raw, text))
        return rows


def block_lines(html):
    parser = BlockText()
    parser.feed(html)
    parser.close()
    return parser.lines()


# ---- 医学の新着 --------------------------------------------------------------

def split_title(title):
    """末尾の【医師向け】などを外し、「〜向け」なら読者表示として返す。"""
    title = clean_text(title)
    label = ''
    match = re.search(r'\s*【([^】]{1,12})】\s*$', title)
    if match:
        title = title[:match.start()].strip()
        if match.group(1).endswith('向け'):
            label = match.group(1)
    return title, label


def shorten(text, limit=90):
    text = re.sub(r'\s+', ' ', text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    comma = cut.rfind('、')
    return (cut[:comma] if comma >= limit // 2 else cut) + '…'


def lead_summary(description_html):
    """リード文から「この記事では〜」の文を選ぶ。無ければ最初の文。"""
    match = re.search(r'<p\b[^>]*>(.*?)</p>', description_html, re.S)
    lead = re.sub(r'<[^>]+>', '', match.group(1) if match else description_html)
    lead = re.sub(r'\s+', ' ', unescape(lead)).strip()
    sentences = [s for s in re.findall(r'[^。]+。?', lead) if s.strip()]
    if not sentences:
        return ''
    chosen = next((s for s in sentences if re.match(r'\s*(この記事|本記事|本稿)では', s)), sentences[0])
    return shorten(chosen)


def blog_ranking(today):
    html = fetch(BLOG + '/entries_access_ranking_module?count=30&source=access&enable_customize_format=0')
    urls = []
    for tag in re.findall(r'<a\b[^>]*>', html):
        if 'entries-access-ranking-title-link' not in tag:
            continue
        target = re.search(r'href="([^"]+)"', tag)
        if target and target[1].startswith(BLOG + '/entry/') and target[1] not in urls:
            urls.append(target[1])
    if not urls:
        raise ValueError('アクセス順位が未取得です')
    # 医学記事だけを5件選ぶ処理は hub.popular_articles。候補を残すため多めに保存する。
    return {'date': today, 'urls': urls[:30]}


def medical_news(rss_xml, config, public_videos):
    wanted = set(config['medical_categories'])
    out = []
    for item in ET.fromstring(rss_xml).findall('./channel/item'):
        url = (item.findtext('link') or '').strip()
        if not ENTRY_RE.fullmatch(url):
            continue
        categories = {clean_text(c.text or '') for c in item.findall('category')}
        if not categories & wanted:
            continue
        try:
            published = datetime.strptime(item.findtext('pubDate') or '', '%a, %d %b %Y %H:%M:%S %z').astimezone(JST)
        except ValueError:
            continue
        description = item.findtext('description') or ''
        title, label = split_title(item.findtext('title') or '')
        summary = lead_summary(description)
        if not title or not summary:
            continue
        video = next((v for v in EMBED_RE.findall(description) if v in public_videos), '')
        out.append({'title': title, 'url': url, 'date': published.date().isoformat(), 'audience_label': label,
                    'summary': summary, 'video': video, '_ts': published.isoformat()})
    out.sort(key=lambda r: r['_ts'], reverse=True)
    for row in out:
        row.pop('_ts')
    return out[:config['medical_news_count']]


def channel_video_ids(feed_xml):
    return re.findall(r'<yt:videoId>([\w-]{11})</yt:videoId>', feed_xml)


ATOM = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}


def latest_videos(feed_xml, count=3):
    """チャンネルの公開フィードから、新しい順に動画の ID・題名・公開日（日本時間）を取り出す。"""
    rows = []
    for entry in ET.fromstring(feed_xml).findall('a:entry', ATOM):
        video = (entry.findtext('yt:videoId', '', ATOM) or '').strip()
        title = clean_text(entry.findtext('a:title', '', ATOM))
        try:
            published = datetime.fromisoformat((entry.findtext('a:published', '', ATOM) or '').strip()).astimezone(JST)
        except ValueError:
            continue
        if not re.fullmatch(r'[\w-]{11}', video) or not title:
            continue
        rows.append((published, {'id': video, 'title': title, 'date': published.date().isoformat()}))
    rows.sort(key=lambda row: row[0], reverse=True)
    return [row for _, row in rows[:count]]


# ---- 実用ツールの近道 ----------------------------------------------------------

def tool_label(name):
    name = clean_text(name)
    name = re.sub(r'[（(][^）)]*[）)]\s*$', '', name).strip()
    return re.sub(r'\s*ツール$', '', name).strip()


def newest_first(urls, first_seen, today):
    """初めて見た日を記録し、新しい順（同じ日は一覧の並び順）に返す。"""
    for url in urls:
        first_seen.setdefault(url, today)
    order = {url: i for i, url in enumerate(urls)}
    return sorted(urls, key=lambda u: (first_seen[u], -order[u]), reverse=True)


def pro_tools(tool_html, config, state, today):
    parser = ToolParser()
    parser.feed(tool_html)
    tools = {item['u']: item['t'] for item in parser.items}
    if not tools:
        raise RuntimeError('ツール一覧が空です')
    staples = config['pro_tool_staples']
    staple_urls = {s['url'] for s in staples}
    ranked = [u for u in newest_first(list(tools), state.setdefault('tools_first_seen', {}), today) if u not in staple_urls]
    picked = [{'url': u, 'label': tool_label(tools[u])} for u in ranked[:config['new_tool_count']]]
    return picked + [s for s in staples if s['url'] in tools]


def general_tools(manifest, config, state, today):
    words = config['handout_audience_words']
    items = [i for i in manifest.get('items', []) if re.fullmatch(r'[a-z0-9-]+', i.get('slug', ''))
             and i.get('title') and any(w in i.get('audience', '') for w in words)]
    if not items:
        raise RuntimeError('一般向けの配布資料が見つかりません')
    titles = {f"{TOOLS}/handouts/{i['slug']}/": clean_text(i['title']) for i in items}
    ranked = newest_first(list(titles), state.setdefault('handouts_first_seen', {}), today)
    return [{'url': u, 'label': titles[u] + '（配布資料）'} for u in ranked[:config['new_handout_count']]]


# ---- オフライン版 -------------------------------------------------------------

def _counts_text(body, full):
    match = re.search(r'(\d+)件（ツール(\d+)・症状チェッカー(\d+)・ハンドアウト(?:HTML)?(\d+)(?:＋PDF\d+)?・図解(\d+)）', body)
    if not match:
        return ('ツール・症状チェッカー・ハンドアウト（HTMLと印刷用PDF）・図解' if full
                else 'ツール・症状チェッカー・ハンドアウト（HTML）。容量の制限が厳しい環境向け')
    total, tools, checker, handouts, figures = (int(x) for x in match.groups())
    if full:
        return f'{total}件：ツール{tools}・症状チェッカー{checker}・ハンドアウト{handouts}（HTMLと印刷用PDF）・図解{figures}'
    lite = re.search(r'軽量版\s*\**\s*(\d+)件', body) or re.search(r'(\d+)件（ツール\d+・症状チェッカー\d+・ハンドアウト(?:HTML)?\d+）', body)
    lite_total = int(lite.group(1)) if lite else tools + checker + handouts
    detail = f'：ツール{tools}・症状チェッカー{checker}・ハンドアウト{handouts}（HTML）' if lite_total == tools + checker + handouts else ''
    return f'{lite_total}件{detail}。容量の制限が厳しい環境向け'


def _offline_version_key(rel):
    tag = rel.get('tag_name', '')
    if rel.get('draft') or rel.get('prerelease') or not re.fullmatch(r'offline-v\d+(?:\.\d+)*', tag):
        return None
    return tuple(int(x) for x in tag[len('offline-v'):].split('.'))


def offline_release(releases_json):
    # API の並びは版の順ではない（2026-12-11 に v1.9 が v1.10 より先に返り、トップが v1.9 のままになった）。
    # 版番号を数として比べ、大きい順に見る。
    rels = [r for r in json.loads(releases_json) if _offline_version_key(r) is not None]
    for rel in sorted(rels, key=_offline_version_key, reverse=True):
        tag = rel.get('tag_name', '')
        assets = {a.get('name', ''): a for a in rel.get('assets', [])}
        full = next((a for n, a in assets.items() if re.fullmatch(r'ichisouzo-offline-v[\w.-]*\.zip', n)), None)
        lite = next((a for n, a in assets.items() if re.fullmatch(r'ichisouzo-offline-lite-[\w.-]*\.zip', n)), None)
        if not full or not lite:
            continue
        stated = re.search(r'(20\d\d)-(\d{2})-(\d{2})', rel.get('name', '') + ' ' + (rel.get('body') or '')[:200])
        day = (date(*map(int, stated.groups())) if stated
               else datetime.fromisoformat(rel['published_at'].replace('Z', '+00:00')).astimezone(JST).date())
        body = rel.get('body') or ''
        edition = lambda a, is_full: {'url': a['browser_download_url'], 'size_mb': round(a['size'] / 1048576, 1),
                                      'text': _counts_text(body, is_full)}
        return {'version': tag[len('offline-'):], 'date': day.isoformat(), 'release_url': rel['html_url'],
                'full': edition(full, True), 'lite': edition(lite, False)}
    raise RuntimeError('offline-v* のリリースが見つかりません')


# ---- 最近更新した記事 ---------------------------------------------------------

NOTICE_DATE = r'(20\d\d)年(\d{1,2})月(\d{1,2})日'
# 「改訂指示」「更新情報」のようにひと続きの語は、途中で切らずに要約へ残す。
NOTICE_COMPOUND = r'(?:更新|改訂|追記|加筆)(?:指示|情報|内容|事項|箇所|履歴|記録|確認|評価|版|案|点|済み)'
NOTICE_PATTERNS = [
    # 2026年10月15日更新：〜 / 【2026年10月12日追記】〜（行頭の告知だけ。「〜日改訂の電子添文」は除く）
    re.compile(r'^[【\[［(（※■●◆・\s]*' + NOTICE_DATE + r'\s*(?:に)?(?:(?=' + NOTICE_COMPOUND + r')|(?:更新|改訂|追記|加筆)(?!の)(?:しました)?[】\]］)）]?\s*[：:。]?\s*)(.*)$'),
    # 最終確認・改訂日：2026年10月20日（〜）
    re.compile(r'^[【\[［(（※■●◆・\s]*(?:最終確認・)?(?:改訂日|更新日|最終改訂日|最終更新日)\s*[：:]\s*' + NOTICE_DATE + r'\s*(.*)$'),
]


BRACKET_PAIRS = {'【': '】', '[': ']', '［': '］', '（': '）', '(': ')'}


def rest_with_bracket(line, match):
    """日付の前の開きかっこが告知の途中で閉じるとき、かっこを補った本文を返す。該当しなければ None。

    【2026年12月31日更新・重要安全情報】本文 → 【重要安全情報】本文
    """
    date_closer = line[match.end(3):match.start(4)]  # 【2026年10月12日追記】のように、日付だけを囲むかっこは対象外
    for opener in reversed(line[:match.start(1)]):
        closer = BRACKET_PAIRS.get(opener)
        if not closer or closer in date_closer:
            continue
        o, c = re.escape(opener), re.escape(closer)
        label = re.match(rf'[・：:、，,\s]*((?:[^{o}{c}]|{o}[^{o}{c}]*{c})*){c}\s*[：:]?\s*(.*)$', match.group(4))
        if not label:
            return None
        inner, tail = label.group(1).strip(), label.group(2).strip()
        return f'{opener}{inner}{closer}{tail}' if inner and tail else inner or tail
    return None


def revision_notice(html, published, lastmod_day, window):
    """本文の改訂告知のうち、公開日より後で今回の lastmod に近い最新のものを返す。要約に文献番号は残さない。"""
    start = html.find('<div class="entry-content')
    end = html.find('<footer class="entry-footer', start)
    body = html[start:end] if start >= 0 and end > start else html
    rows = block_lines(body)
    lines = [text for _, text in rows]
    best = None
    for i, line in enumerate(lines):
        for pattern in NOTICE_PATTERNS:
            match = pattern.match(line)
            if not match:
                continue
            try:
                day = date(*(int(x) for x in match.groups()[:3]))
            except ValueError:
                continue
            if not (published + timedelta(days=2) <= day <= lastmod_day and (lastmod_day - day).days <= window):
                continue
            rest = rest_with_bracket(line, match)
            if rest is None:
                rest = re.sub(r'^[（(](.*)[）)]$', r'\1', match.group(4).strip())
            if not rest and i + 1 < len(lines):
                rest = lines[i + 1]
            elif (rest and len(rest) <= 25
                  and not rest.endswith(('。', '！', '？', '!', '?', 'ました', 'います', 'です', 'した'))
                  and i + 1 < len(lines)):
                nxt = lines[i + 1]
                if not any(p.match(nxt) for p in NOTICE_PATTERNS):
                    rest = nxt if nxt.startswith(rest) else f'{rest}：{nxt}'
            summary = shorten(rest, 140) if rest else '記事の内容を更新しました。'
            if not best or day > best[0]:
                best = (day, summary, rows[i][0])  # 記録用には原文の行を残す
    return best


def entry_title(html):
    match = re.search(r'class="entry-title-link[^"]*"[^>]*>(.*?)</a>', html, re.S)
    return clean_text(re.sub(r'<[^>]+>', '', match.group(1))) if match else ''


def sitemap_entries(index_xml, state, fetcher):
    """前回から lastmod が変わった月別サイトマップだけを読み、記事URLと lastmod を返す。"""
    seen = state.setdefault('sitemaps', {})
    entries, changed = {}, {}
    root = ET.fromstring(index_xml)
    for node in root:
        loc = next((c.text for c in node if c.tag.endswith('loc')), '')
        mod = next((c.text for c in node if c.tag.endswith('lastmod')), '')
        if not loc or not loc.startswith(BLOG + '/sitemap') or seen.get(loc) == mod:
            continue
        for url_node in ET.fromstring(fetcher(loc)):
            u = next((c.text for c in url_node if c.tag.endswith('loc')), '')
            m = next((c.text for c in url_node if c.tag.endswith('lastmod')), '')
            if u and m and ENTRY_RE.fullmatch(u):
                entries[u] = m
        changed[loc] = mod
    return entries, changed


def scan_revisions(index_xml, state, config, fetcher, today, sleep=1.5, log=print):
    """改訂告知の付いた記事を返す。取得は1回あたり revision_fetch_limit 件まで。"""
    rev = state.setdefault('revisions', {})
    watermark = rev.get('watermark', '')
    floor = (datetime.combine(today, datetime.min.time(), JST) - timedelta(days=config['revision_lookback_days'])).isoformat()
    entries, changed = sitemap_entries(index_xml, state, fetcher)
    pending = rev.setdefault('pending', {})
    for url, mod in entries.items():
        y, mo, d = (int(x) for x in ENTRY_RE.fullmatch(url).groups())
        mod_day = datetime.fromisoformat(mod).astimezone(JST).date()
        if mod > max(watermark, floor) and (mod_day - date(y, mo, d)).days >= 2:
            pending[url] = mod
    for url, mod in list(pending.items()):
        if mod <= floor:
            pending.pop(url)
    found = []
    for url, mod in sorted(pending.items(), key=lambda kv: kv[1], reverse=True)[:config['revision_fetch_limit']]:
        y, mo, d = (int(x) for x in ENTRY_RE.fullmatch(url).groups())
        try:
            html = fetcher(url)
        except Exception as exc:  # 1記事の失敗で全体を止めない。次回に再試行する。
            log(f'  skip {url}: {exc}')
            continue
        finally:
            if sleep:
                time.sleep(sleep)
        pending.pop(url)
        notice = revision_notice(html, date(y, mo, d), datetime.fromisoformat(mod).astimezone(JST).date(),
                                 config['revision_notice_window_days'])
        title = entry_title(html)
        if notice and title:
            day, summary, line = notice
            found.append({'id': f'auto-{y}{mo:02d}{d:02d}-{url[-6:]}-{day:%Y%m%d}', 'date': day.isoformat(),
                          'title': title, 'summary': summary, 'url': url, 'public_verified': True, 'source': 'auto',
                          'evidence': f'自動登録：公開URLの本文にある改訂告知「{shorten(line, 80)}」'
                                      f'（取得 {datetime.now(JST):%Y-%m-%d %H:%M} JST・サイトマップ lastmod {mod}）'})
    if entries:
        newest = max(entries.values())
        if newest > watermark:
            rev['watermark'] = newest
    state['sitemaps'].update(changed)
    return found


def merge_updates(rows, found):
    """同じ記事のより新しい改訂だけを足す。手で登録した行は変更しない。"""
    latest = {}
    for row in rows:
        latest[row['url']] = max(latest.get(row['url'], ''), row['date'])
    added = []
    for row in found:
        if row['date'] > latest.get(row['url'], '') and all(r['id'] != row['id'] for r in rows):
            rows.append(row)
            latest[row['url']] = row['date']
            added.append(row)
    return added


# ---- 実行 --------------------------------------------------------------------

def load_json(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed-revisions', action='store_true',
                        help='初回導入用。今のサイトマップを既読にし、本文は取得しない')
    parser.add_argument('--dry-run', action='store_true', help='書き込まずに結果を表示する')
    args = parser.parse_args()
    config = load_json(CONFIG_PATH, None)
    feed = load_json(FEED_PATH, {})
    state = load_json(STATE_PATH, {})
    today = today_jst().isoformat()
    failures = []

    def section(name, fn):
        try:
            fn()
            print(f'ok   {name}')
        except Exception as exc:  # 枠ごとに前回のデータを残す
            failures.append(name)
            print(f'WARN {name}: 前回のデータを維持します（{type(exc).__name__}: {exc}）')

    def videos():
        feed_xml = fetch(CHANNEL_FEED)
        ids = channel_video_ids(feed_xml)
        if not ids:
            raise RuntimeError('公開フィードに動画がありません')
        known = state.get('public_videos', [])
        state['public_videos'] = (ids + [v for v in known if v not in ids])[:400]
        latest = latest_videos(feed_xml)
        if latest:  # 取り出せなかったときは前回の棚を残す
            feed['latest_videos'] = latest

    def news():
        feed['medical_news'] = medical_news(fetch(BLOG + '/rss'), config, set(state.get('public_videos', [])))
        if not feed['medical_news']:
            raise RuntimeError('医学カテゴリーの記事がRSSにありません')

    def tools():
        feed['pro_tools'] = pro_tools(fetch(TOOLS + '/'), config, state, today)
        feed['general_tools'] = general_tools(json.loads(fetch(TOOLS + '/handouts/manifest.json')), config, state, today)

    def offline():
        feed['offline'] = offline_release(fetch(RELEASES_API, 'application/vnd.github+json'))

    def weekly():
        selection = select_weekly(load_json(CATALOG_PATH, []), feed.get('weekly_picks'),
                                  state.get('weekly_picks_history', []), today_jst(), public_link_available)
        render_weekly_picks(selection)  # 正本・履歴を更新する前に表示できることを確かめる。
        history = update_history(state.get('weekly_picks_history', []), selection)
        feed['weekly_picks'] = selection
        state['weekly_picks_history'] = history

    def feature():
        selection = select_feature(load_features(FEATURES_PATH), load_json(CATALOG_PATH, []), feed.get('weekly_feature'),
                                   state.get('weekly_feature_history', []), today_jst(), public_link_available)
        render_feature(selection)
        state['weekly_feature_history'] = update_feature_history(state.get('weekly_feature_history', []), selection)
        feed['weekly_feature'] = selection

    def topic_videos():
        ids = topic_video_ids(load_topics(), load_json(CATALOG_PATH, []))
        state['hidden_videos'] = hidden_videos(ids, state.get('hidden_videos', []))
        if state['hidden_videos']:
            print('  見られない動画: ' + ', '.join(state['hidden_videos']))

    updates = load_json(UPDATES_PATH, [])
    added = []

    def revisions():
        index_xml = fetch(BLOG + '/sitemap.xml')
        if args.seed_revisions:
            entries, changed = sitemap_entries(index_xml, state, fetch)
            state['sitemaps'].update(changed)
            state['revisions'] = {'watermark': max(entries.values()), 'pending': {}}
            print(f'  seeded watermark {state["revisions"]["watermark"]} ({len(entries)} entries)')
            return
        found = scan_revisions(index_xml, state, config, fetch, today_jst())
        candidate = list(updates)
        new = merge_updates(candidate, found)
        validate_updates(candidate)  # 不正な行があれば台帳を書き換えない
        updates[:] = candidate
        added.extend(new)
        print(f'  pending {len(state["revisions"]["pending"])}, added {len(added)}')

    section('動画の公開確認', videos)
    section('医学の新着', news)
    section('人気記事', lambda: feed.update(ranking=blog_ranking(today)))
    section('実用ツールの近道', tools)
    section('オフライン版', offline)
    section('最近更新した記事', revisions)
    section('今週のおすすめ', weekly)
    section('今週の特集', feature)
    section('テーマページの動画', topic_videos)
    for row in added:
        print(f'  + {row["date"]} {row["title"]} — {row["summary"]}')
    # 書き込む前に、トップへ埋め込めるかを確かめる（不正な値で index.html を壊さない）。
    probe = '\n'.join(MARKERS + (WEEKLY_PICKS_MARKER, LATEST_VIDEOS_MARKER, WEEKLY_FEATURE_MARKER))
    apply_sections(probe, feed)
    if args.dry_run:
        print(json.dumps(feed, ensure_ascii=False, indent=2))
        return
    previous = load_json(FEED_PATH, {})
    previous.pop('updated', None)
    if {k: v for k, v in feed.items() if k != 'updated'} != previous:  # 中身が同じなら時刻だけのコミットを作らない
        feed['updated'] = datetime.now(timezone.utc).isoformat()
        write_json(FEED_PATH, feed)
    write_json(STATE_PATH, state)
    if added:
        write_json(UPDATES_PATH, updates)
    if failures:
        print('取得できなかった枠: ' + '・'.join(failures))


if __name__ == '__main__':
    main()
