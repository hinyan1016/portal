"""トップの冒頭（光る綿毛とガラスの鍵盤）へ渡すテーマのデータを、公開カタログから作る。

資料がどのテーマに入るかは RULES の1か所で決める。画面側（assets/lumen-ui.js）も、
ここで書き出した同じ規則で光を選ぶので、件数と光の数が食い違わない。
"""
from html import escape
import json
import re

from topic_pages import LATEST, MEDICAL_AI

# 題名の前半だけを見る区切り（話のついでに出てくる言葉を除く）。
HEAD_BREAK = '[｜：？—―]'
AI = '(?:^|[^A-Za-z])AI(?![A-Za-z])'
RULES = {  # slug: (題名の前半に出る言葉, 分類名に含まれる言葉)
    'headache': ('頭痛', '頭痛'),
    'dementia': ('認知症|もの忘れ|物忘れ|アルツハイマー|レビー小体', '認知症'),
    'epilepsy': (LATEST['epilepsy'], 'てんかん'),
    'parkinson': (LATEST['parkinson'], 'パーキンソン'),
    'stroke': (LATEST['stroke'], '脳卒中'),
    'vertigo': (LATEST['vertigo'], 'めまい'),
    'numbness': (LATEST['numbness'], 'しびれ'),
    'sleep': (LATEST['sleep'], '睡眠'),
    'medical-ai': (AI, 'AI'),
}
# 鍵の高さ（いちばん高い鍵を1とする）。長い名前ほど高くして、並びに波をつける。
HEIGHTS = {'headache': .80, 'dementia': .88, 'epilepsy': .83, 'parkinson': 1, 'stroke': .86,
           'vertigo': .78, 'numbness': .97, 'sleep': .84, 'medical-ai': .92}


def matches(slug, item):
    """資料がテーマに入るか。assets/lumen-ui.js の belongs() と同じ判定にそろえる。"""
    word, tag = RULES[slug]
    if any(tag in name for name in item.get('tags', [])):
        return True
    if not re.search(word, re.split(HEAD_BREAK, item['t'])[0]):
        return False
    return slug != 'medical-ai' or bool(MEDICAL_AI.search(item['t']))


def theme_rows(themes, index, articles):
    """articles は公開を確かめた記事だけ。件数はカタログ全体から数える。"""
    rows = []
    for slug, name in themes.items():
        latest = sorted((x for x in articles if x['k'] == '記事' and x.get('d') and matches(slug, x)),
                        key=lambda x: (x['d'], x['u']), reverse=True)[:3]
        rows.append({'s': slug, 'n': name, 'c': sum(matches(slug, x) for x in index), 'w': RULES[slug][0], 'g': RULES[slug][1],
                     'l': [[x['t'].split('｜')[0], x['u'], x['d']] for x in latest]})
    return rows


def upright(name):
    """縦書きの中の英字は、横に組んで1文字分に収める。"""
    return re.sub(r'[A-Za-z]+', lambda m: f'<span class="lm-tcy">{m[0]}</span>', escape(name))


def render_keys(rows):
    return ''.join(f'<button type="button" class="lm-key" data-theme-key="{row["s"]}" aria-pressed="false" style="--len:{HEIGHTS[row["s"]]:g};--n:{i}">'
                   f'<span class="lm-key-name">{upright(row["n"])}</span></button>' for i, row in enumerate(rows))


def render_plates(themes):
    """「テーマから探す」の花の棚。"""
    return ''.join(f'<a href="{slug}.html"><img src="assets/lumen/plate-{slug}-s.webp" srcset="assets/lumen/plate-{slug}-s.webp 288w, assets/lumen/plate-{slug}.webp 576w" '
                   f'sizes="(max-width:680px) 32vw, 300px" width="576" height="720" alt="" loading="lazy" decoding="async"><span>{upright(name)}</span></a>'
                   for slug, name in themes.items())


def render_data(rows, total):
    data = {'n': total, 'ai': MEDICAL_AI.pattern, 'cut': HEAD_BREAK, 'themes': rows}
    # </script> と読まれないよう、< だけ書き換える。
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    return f'<script type="application/json" id="lumen-data">{text}</script>'


def fill(html, themes, index, articles):
    rows = theme_rows(themes, index, articles)
    for marker, value in (('<!-- LUMEN_KEYS -->', render_keys(rows)), ('<!-- LUMEN_DATA -->', render_data(rows, len(index)))):
        if html.count(marker) > 1:
            raise ValueError(f'{marker} は1か所だけに置いてください')
        html = html.replace(marker, value)
    return html
