"""トップ以外のページ（テーマ別9枚・使い方・更新一覧・コメント）に共通する枠を作る。

色・書体・ヘッダー・花の棚・フッターは assets/lumen-base.css（トップと共通）、ページの中身は assets/lumen-pages.css、動きは assets/lumen-pages.js。
手書きのページ（guide.html・headache.html・dementia.html・comment.html）は、`<!-- lp:名前 -->` から `<!-- /lp:名前 -->` の間だけを
ここで書き直す。間の外にある文章は触らない。頭痛・認知症の冒頭の紹介文と共有画像の説明は、各ページの <title> と description から作る。
"""
from html import escape, unescape
from html.parser import HTMLParser
import re
from urllib.parse import quote

VERSION = '20261224'          # assets/lumen-pages.css・lumen-pages.js を変えたら上げる
SHARED = '20261224'           # assets/lumen-base.css の版。src/index.html の ?v= とそろえる（テストで照合）
SHARE = 'assets/share/'       # SNS共有画像（scripts/build_brand_images.py が作る）
FONT = 'https://fonts.googleapis.com/css2?family=Shippori+Mincho+B1:wght@800&amp;display=swap&amp;text='
BLOG = 'https://blog.ichisouzo-lab.com/'
EDITOR = BLOG + 'entry/2026/05/22/074937'

THEMES = {'headache': '頭痛', 'dementia': '認知症', 'epilepsy': 'てんかん', 'parkinson': 'パーキンソン病', 'stroke': '脳卒中',
          'vertigo': 'めまい', 'numbness': '手足のしびれ', 'sleep': '睡眠障害', 'medical-ai': '医療とAI'}
PAIR = (('./', 'トップ'), ('headache.html', '頭痛'), ('dementia.html', '認知症'))
NAV = {
    'headache': PAIR, 'dementia': PAIR,
    'guide': (('./#library', 'コンテンツを探す'), ('./#tools', 'ツールを使う'), ('./#series', 'シリーズで学ぶ')),
    'article-updates': (('./', 'トップ'), (BLOG, 'ブログ ↗')),
    'comment': (('./', 'トップ'),),
}
TOPIC_NAV = (('./', 'トップ'), ('./#themes', 'テーマ一覧'))
FOOT = ((EDITOR, '監修者・編集方針'), ('./#library', '資料一覧を検索する'), ('guide.html#analytics', 'アクセス計測について'))

# 見出しの明朝（--mincho・--numeral）で表示する所。文字をここから集め、使う分だけを読み込む。
MINCHO_TAGS = {'h1', 'h2'}                # ただし、記事の題名のように本文と同じ書体で出す見出しには lp-plain を付ける
MINCHO_CLASSES = {'brand', 'lp-tagline', 'lp-mincho', 'lp-num', 'tr-themes', 'footer-main'}
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}

MOON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 14A9 9 0 0 1 10 3.5 9 9 0 1 0 20.5 14Z"/></svg>'
# 表示の前にすませること。保存済みの明暗を当て、最初の表示を軽くするための合図（<html> のクラス）を付ける。
#   lm-js   動きのある表示にする。部品のスクリプトが届かなかったら外す。
#   lm-late 冒頭のすぐ下の欄の写真・濃淡・影と、画面の外の欄の割り付けを後回しにする。続きは assets/lumen-pages.js。
#   lm-lit  花・濃淡・影を灯す。最初の表示（文字と地の色だけ）が出た直後に付ける。起動直後の端末で全部を1枚目に描くと、表示が1秒ほど遅れるため。
# 見出しの書体（lmFont）は、保存分があればすぐ、初めてのときは花が画面に出てから（長くても灯して0.7秒後に）当てる。
# 花を描いている最中に当てると、画面が一瞬止まる。同じ時を待つ仕事は lmAfter に渡す。
# 途中の位置から始まるとき（#付きのURL・再読み込み・戻る）と、表示の知らせを使えないブラウザでは、はじめから全部を出す。
SCRIPT = """<script>try{var savedTheme=localStorage.getItem('ichisouzo-theme');if(savedTheme==='light'||savedTheme==='dark')document.documentElement.dataset.theme=savedTheme;}catch(e){}
(function(root){var on=root.classList,wait=[],dressed=false,types=(window.PerformanceObserver||{}).supportedEntryTypes||[];
function dress(){dressed=true;wait.splice(0).forEach(function(then){then();});}
function lit(){requestAnimationFrame(function(){on.add('lm-lit');});setTimeout(dress,700);}
function watch(type,found){new PerformanceObserver(function(list,me){if(list.getEntries().some(found))me.disconnect();}).observe({type:type,buffered:true});}
window.lmAfter=function(then){if(dressed)then();else wait.push(then);};
window.lmFont=function(link){var e=performance.getEntriesByName(link.href)[0];function put(){link.media='all';}if(e&&!e.transferSize&&e.decodedBodySize)put();else lmAfter(put);};
on.add('lm-js');
if(location.hash||types.indexOf('paint')<0||(performance.getEntriesByType('navigation')[0]||{}).type!=='navigate'){on.add('lm-lit');dress();}
else{on.add('lm-late');watch('paint',function(e){if(e.name!=='first-contentful-paint')return false;lit();return true;});
if(types.indexOf('largest-contentful-paint')>=0)watch('largest-contentful-paint',function(e){if(!e.element||e.element.className!=='lp-flower')return false;dress();return true;});}
addEventListener('load',function(){setTimeout(lit,1500);if(!window.LumenPage){on.remove('lm-js');on.remove('lm-late');}});}(document.documentElement));</script>"""


def head_common():
    """アイコン・書体・見た目・明暗の復元。題名と説明は、各ページに書く。"""
    font = f'<link href="{FONT}" rel="stylesheet"'
    return ('<meta name="theme-color" content="#06191e"><link rel="icon" type="image/svg+xml" href="assets/mark.svg">'
            '<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            f'{SCRIPT}\n<link rel="stylesheet" href="assets/lumen-base.css?v={SHARED}"><link rel="stylesheet" href="assets/lumen-pages.css?v={VERSION}">'
            f'{font} media="print" onload="window.lmFont?lmFont(this):(this.media=\'all\')"><noscript>{font}></noscript>'
            f'<script src="assets/lumen-pages.js?v={VERSION}" defer></script>')


def share_meta(name, title, description, url, alt):
    """SNSに貼ったときの題名と画像。"""
    image = f'https://ichisouzo-lab.com/{SHARE}{name}.jpg'
    return (f'<meta property="og:type" content="website"><meta property="og:locale" content="ja_JP"><meta property="og:site_name" content="医知創造ラボ">'
            f'<meta property="og:url" content="{url}"><meta property="og:title" content="{escape(title)}"><meta property="og:description" content="{escape(description)}">'
            f'<meta property="og:image" content="{image}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
            f'<meta property="og:image:alt" content="{escape(alt)}"><meta name="twitter:card" content="summary_large_image">')


def brand(label=' aria-label="医知創造ラボ トップ"'):
    return (f'<a class="brand" href="./"{label}><img src="assets/mark.svg" width="38" height="38" alt="">'
            '<span>医知創造ラボ<small>ICHISOUZO LAB</small></span></a>')


def header(name):
    links = ''.join(f'<a href="{url}"' + (' aria-current="page"' if url == name + '.html' else '') + f'>{label}</a>' for url, label in NAV.get(name, TOPIC_NAV))
    ident = ' id="guide-theme-toggle"' if name == 'guide' else ''
    wide = ' lp-nav-long' if name == 'guide' else ''
    label = 'メインナビゲーション' if name == 'guide' else '主なページ'
    # 先頭のクラス名は、アクセス計測の「どの欄のリンクか」に使われる（assets/analytics.js）。名前を変えると件数がつながらない。
    area = 'tg-mast ' if name in THEMES else ''
    return (f'<header class="{area}site-header"><div class="header-inner wrap">{brand()}'
            f'<nav class="global-nav lp-nav{wide}" aria-label="{label}">{links}</nav>'
            f'<button class="icon-button lp-theme"{ident} type="button" aria-label="ダークモードに切り替える" aria-pressed="false">{MOON}</button></div></header>')


def footer(name='', links=FOOT):
    items = ''.join(f'<a href="{url}">{label}</a>' for url, label in links)
    area = 'tg-end ' if name in THEMES else ''
    return (f'<footer class="{area}site-footer lp-foot"><div class="wrap"><div>{brand("")}<p class="lp-tagline">AIで、知識をブーストする。</p></div>'
            f'<nav aria-label="関連ページ">{items}</nav></div></footer>')


def flower(slug):
    """冒頭の花。画像の黒い所は、重ね方（screen）で背景に溶ける。"""
    return (f'<div class="lp-stage" aria-hidden="true"><img class="lp-flower" src="assets/lumen/flower-{slug}-s.webp" '
            f'srcset="assets/lumen/flower-{slug}-s.webp 560w, assets/lumen/flower-{slug}.webp 1024w" sizes="(max-width:900px) 280px, 760px" '
            'width="1024" height="1280" alt="" decoding="async" fetchpriority="high"></div>')


def width(name):
    """見出しの幅（全角で何文字分か）。長い名前でも1行に収まる大きさを、CSS側で決めるために使う。"""
    return sum(.72 if ch.isascii() else 1 for ch in name)


def dandelion():
    """テーマを持たないページの冒頭の絵。トップの綿毛と同じもの。"""
    return ('<div class="lp-stage" aria-hidden="true"><img class="lp-flower" src="assets/lumen/poster-640.webp" srcset="assets/lumen/poster-640.webp 640w, assets/lumen/poster-1100.webp 1100w" '
            'sizes="(max-width:900px) 320px, 700px" width="1100" height="1364" alt="" decoding="async" fetchpriority="high"></div>')


def topic_hero(slug, name, intro, inner):
    """テーマの名前・紹介文・花。inner には、119番の案内とページ内の行き先が入る。"""
    urgent = ' is-urgent' if 'hub-emergency' in inner else ''
    return (f'<div class="lp-hero{urgent}">{flower(slug)}<div class="wrap lp-front">'
            f'<nav class="lp-crumbs" aria-label="パンくず"><a href="./">トップ</a><span aria-hidden="true">/</span><span aria-current="page">{name}</span></nav>'
            f'<div class="lp-title" style="--n:{width(name):g}"><p class="lp-tag">テーマの案内</p><h1>{name}</h1><p class="lp-lead">{intro}</p></div>{inner}</div></div>')


def upright(name):
    """縦書きの中の英字は、横に組んで1文字分に収める。"""
    return re.sub(r'[A-Za-z]+', lambda m: f'<span class="lm-tcy">{m[0]}</span>', escape(name))


def render_plates(themes):
    """花の棚。トップの「テーマから探す」と、各テーマのページの「ほかのテーマ」で使う。"""
    return ''.join(f'<a href="{slug}.html"><img src="assets/lumen/plate-{slug}-s.webp" srcset="assets/lumen/plate-{slug}-s.webp 288w, assets/lumen/plate-{slug}.webp 576w" '
                   f'sizes="(max-width:680px) 32vw, 300px" width="576" height="720" alt="" loading="lazy" decoding="async"><span>{upright(name)}</span></a>'
                   for slug, name in themes.items())


def other_themes(slug):
    """「ほかのテーマ」の花の棚。トップの棚と同じ部品を使う。"""
    plates = render_plates({key: name for key, name in THEMES.items() if key != slug})
    return f'<div class="tr-themes lp-shelf"><h3>ほかのテーマ</h3><nav aria-label="ほかのテーマ">{plates}</nav></div>'


class MinchoText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.chars = [], set()

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        classes = set((dict(attrs).get('class') or '').split())
        letter = tag == 'h3' and any('card' in names for _, _, names in self.stack)     # コメントのページの見出し
        self.stack.append((tag, bool(tag in MINCHO_TAGS and 'lp-plain' not in classes or classes & MINCHO_CLASSES or letter), classes))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if any(on for _, on, _ in self.stack):
            self.chars.update(ch for ch in data if not ch.isspace())


def mincho_text(html):
    parser = MinchoText()
    parser.feed(html)
    parser.close()
    # 数字は、日付が毎日変わり、手順の番号はCSSが付ける。HTMLに無くても10個とも入れておく。
    return ''.join(sorted(parser.chars | set('0123456789/')))


# 文節で折る指定（word-break:auto-phrase）でも、Chrome が途中で折ることのある語。tests/browser_subpages.py の layout で見つける。
KEEP = ('神経変性疾患', '中枢性めまい', '診療支援ツール', '後遺症', '発作対応', '全体像', '方法', '今日')


def keep_words(html):
    """<main> の文章にある KEEP の語を、途中で折れないようにする。属性の中は触らない。"""
    before, main, after = re.split(r'(<main\b.*?</main>)', html, maxsplit=1, flags=re.S)
    parts = re.split(r'(<[^>]*>)', main)
    parts[::2] = [re.sub('|'.join(KEEP), lambda m: f'<span class="lp-keep">{m[0]}</span>', text) for text in parts[::2]]
    return before + ''.join(parts) + after


def with_font(html):
    """見出しの書体の読み込みを、そのページで使う文字だけにする。"""
    return re.sub(re.escape(FONT) + r'[^"]*', lambda _: FONT + quote(mincho_text(html), safe=''), html)


JUMP = '<nav class="tg-jump lp-jump" aria-label="資料の対象"><a href="#family">一般の方・ご家族</a><a href="#clinical">医療者・研修医</a></nav>'
STATIC = ('guide', 'headache', 'dementia', 'comment')


def _found(name, html, pattern):
    match = re.search(pattern, html, re.S)
    if not match:
        raise ValueError(f'{name}.html に {pattern} がありません')
    return unescape(match[1])


def static_share(name, html):
    title, text = _found(name, html, '<title>(.*?)</title>'), _found(name, html, '<meta name="description" content="(.*?)"')
    return share_meta(name, title, text, _found(name, html, '<link rel="canonical" href="(.*?)"'), f'医知創造ラボ　テーマ別ガイド　{THEMES[name]}')


def static_hero(name, html):
    return topic_hero(name, THEMES[name], escape(_found(name, html, '<meta name="description" content="(.*?)"')), JUMP)


PARTS = {'share': static_share, 'head': lambda name, html: head_common(), 'header': lambda name, html: header(name), 'hero': static_hero,
         'dandelion': lambda name, html: dandelion(), 'themes': lambda name, html: other_themes(name), 'footer': lambda name, html: footer(name)}


def fill(name, html):
    """手書きのページの、共通部分だけを書き直す。"""
    for part, make in PARTS.items():
        begin, end = f'<!-- lp:{part} -->', f'<!-- /lp:{part} -->'
        if html.count(begin) != html.count(end) or html.count(begin) > 1:
            raise ValueError(f'{name}.html の {begin} と {end} は、組で1か所だけに置いてください')
        if begin in html:
            before, rest = html.split(begin)
            html = before + begin + make(name, html) + end + rest.split(end, 1)[1]
        elif part in ('head', 'header'):
            raise ValueError(f'{name}.html に {begin} がありません')
    return with_font(html)


def build_static(root):
    for name in STATIC:
        path = root / f'{name}.html'
        if not path.is_file():
            continue
        raw = path.read_bytes().decode('utf-8')
        html = fill(name, raw.replace('\r\n', '\n'))
        if html != raw:
            path.write_text(html, encoding='utf-8', newline='\n')
