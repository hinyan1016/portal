"""トップの特集を、features.json の一覧から日本時間の週ごとに1件選ぶ。

一覧の文言は人が書く。ここでは、記事・動画・図解がカタログに残っているものだけを候補にし、
しばらく出していない順に選ぶ。週の途中では変えない。
"""
from datetime import datetime
from html import escape
from pathlib import Path
import json
import re

from weekly_picks import JST, week_start

BLOG_ENTRY = re.compile(r'https://blog\.ichisouzo-lab\.com/entry/\d{4}/\d{2}/\d{2}/\d{6}')
FIGURE = re.compile(r'https://tools\.ichisouzo-lab\.com/infographics/[a-z0-9-]+/')
VIDEO = re.compile(r'[\w-]{11}')
IMAGE = re.compile(r'assets/[\w-]+\.webp')
IDENT = re.compile(r'[a-z0-9-]+')
DURATION = re.compile(r'\d{1,2}分\d{2}秒')
HISTORY_WEEKS = 52
ROOT = Path(__file__).resolve().parent


def watch_url(video):
    return 'https://www.youtube.com/watch?v=' + video


def oembed_url(video):
    """非公開・削除された動画は 200 を返さないので、公開の確認に使う。"""
    return 'https://www.youtube.com/oembed?format=json&url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3D' + video


def validate_entry(row):
    if not isinstance(row, dict):
        raise ValueError('特集の1件は辞書で書いてください')
    for key, pattern in (('id', IDENT), ('article', BLOG_ENTRY), ('video', VIDEO), ('figure', FIGURE), ('duration', DURATION)):
        if not isinstance(row.get(key), str) or not pattern.fullmatch(row[key]):
            raise ValueError(f'特集の {key} が想定外です: {row.get(key)!r}')
    title, lead = row.get('title'), row.get('lead')
    if not (isinstance(title, list) and len(title) in (1, 2) and all(isinstance(t, str) and t.strip() for t in title)):
        raise ValueError('特集の title は1つか2つの文字列にしてください')
    if not isinstance(lead, str) or not lead.strip():
        raise ValueError('特集の lead が必要です')
    out = {key: row[key] for key in ('id', 'title', 'lead', 'article', 'video', 'duration', 'figure')}
    if row.get('image'):
        if not IMAGE.fullmatch(row['image']):
            raise ValueError('特集の image は assets/ の webp にしてください')
        out['image'] = row['image']
    return out


def load_features(path):
    rows = [validate_entry(row) for row in json.loads(Path(path).read_text(encoding='utf-8'))]
    if len({row['id'] for row in rows}) != len(rows):
        raise ValueError('特集の id が重複しています')
    if not rows:
        raise ValueError('特集の候補がありません')
    return rows


def _listed(row, catalog):
    """記事・動画・図解の3つが、同じ記事のまとまりとしてカタログにあるか。"""
    want = {('記事', row['article']), ('動画', watch_url(row['video'])), ('図解', row['figure'])}
    found = {(x.get('k'), x.get('u')) for x in catalog if isinstance(x, dict) and
             (x.get('u') == row['article'] or x.get('group') == row['article'])}
    return want <= found


def select_feature(entries, catalog, previous, history, today, available):
    if isinstance(today, datetime):
        today = today.astimezone(JST).date()
    week = week_start(today)
    usable = [row for row in entries if _listed(row, catalog)]
    if not usable:
        raise ValueError('カタログに残っている特集の候補がありません')
    current = previous.get('id') if isinstance(previous, dict) else None
    if current and previous.get('week') == week:
        for row in usable:
            if row['id'] == current:
                return {'week': week, **row}  # 文言の直しは、その週のうちに反映する
    last = {}
    for entry in history or []:
        if isinstance(entry, dict) and isinstance(entry.get('week'), str) and entry['week'] <= week:
            last[entry.get('id')] = max(entry['week'], last.get(entry.get('id'), ''))
    order = sorted(range(len(usable)), key=lambda i: (usable[i]['id'] == current, last.get(usable[i]['id'], ''), i))
    for i in order:
        row = usable[i]
        if available(row['article']) and available(oembed_url(row['video'])):
            return {'week': week, **row}
    raise ValueError('公開を確認できた特集の候補がありません')


def update_feature_history(history, selection):
    weeks = {e['week']: {'week': e['week'], 'id': e['id']} for e in history or []
             if isinstance(e, dict) and isinstance(e.get('week'), str) and isinstance(e.get('id'), str)}
    weeks[selection['week']] = {'week': selection['week'], 'id': selection['id']}
    return [weeks[key] for key in sorted(weeks, reverse=True)[:HISTORY_WEEKS]]


def render_feature(selection):
    row = validate_entry(selection)
    title = [escape(t.strip()) for t in row['title']]
    video, name = escape(watch_url(row['video']), quote=True), ''.join(title)
    heading = '<br class="tg-wide-only">'.join(title)
    image = row.get('image', '')
    if image and not (ROOT / image).is_file():
        image = ''
    src = image or f'https://i.ytimg.com/vi_webp/{row["video"]}/maxresdefault.webp'
    return (f'<div class="tg-feature-copy" data-feature="{row["id"]}"><p class="tg-section-tag">今週の特集</p>'
            f'<h2 id="feature-title">{heading}</h2><p>{escape(row["lead"].strip())}</p>'
            f'<div class="tg-feature-links"><a class="tg-solid" data-track href="{row["article"]}">記事を読む</a>'
            f'<a class="tg-outlined" data-track href="{video}">動画を見る（{row["duration"]}）</a>'
            f'<a class="tg-text-link" data-track href="{row["figure"]}">図解を開く</a></div></div>\n'
            f'<a data-track href="{video}" class="tg-feature-image" aria-label="{name}の動画を見る">'
            f'<img src="{src}" alt="「{name}」を扱う公開動画のサムネイル" width="1280" height="720" loading="lazy" decoding="async"></a>')
