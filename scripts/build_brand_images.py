"""SNS共有画像（OGP）とアイコンを書き出す。デザインを変えたときだけ手元で実行する。

- assets/share/home.jpg と assets/share/<テーマ>.jpg  1200×630（og:image・twitter:card）。トップと9テーマの分
- assets/apple-touch-icon.png 180×180（iPhoneのホーム画面）
- assets/icon-512.png         512×512（構造化データのロゴ）
- --sister tools=<パス> / check=<パス> / infographics=<パス> / slides=<パス> で、姉妹サイトと一覧ページの共有画像も書き出す。

使い方: python scripts/build_brand_images.py [--sister tools=../medical-ddx-tools/assets/og-tools.png]
（Playwright と Chromium が必要）
"""
import argparse
import base64
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lumen_pages import THEMES, width
FONTS = '<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@500;700&family=Noto+Serif+JP:wght@500&display=block" rel="stylesheet">'
MARK = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect width="48" height="48" rx="{rx}" fill="#173e3b"/><path d="M24 10v28M10 24h28" stroke="#f5f4ed" stroke-width="3.5"/><circle cx="34" cy="14" r="4" fill="#b8cf8e"/></svg>'

# 総合トップと9テーマ。サイトの冒頭と同じ、夜の温室に花がひとつ。色は assets/lumen-base.css の --tint と同じにする。
TINT = {'home': '246 189 141', 'headache': '240 208 216', 'dementia': '122 176 255', 'epilepsy': '188 152 255', 'parkinson': '255 104 92',
        'stroke': '146 138 255', 'vertigo': '158 220 124', 'numbness': '255 142 200', 'sleep': '132 230 222', 'medical-ai': '255 200 82'}
CARD = """<!doctype html><html lang="ja"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Shippori+Mincho+B1:wght@800&family=BIZ+UDPGothic:wght@700&display=block" rel="stylesheet"><style>
*{{box-sizing:border-box;margin:0}}
body{{--tint:{tint};position:relative;width:1200px;height:630px;overflow:hidden;color:#f5f1e6;font:700 27px/1.5 'BIZ UDPGothic',sans-serif;
background:radial-gradient(48% 74% at 76% 40%,rgb(var(--tint)/.32),transparent),radial-gradient(60% 80% at 106% 114%,rgb(176 92 72/.55),transparent),radial-gradient(60% 90% at 10% 0,rgb(16 78 84/.6),transparent),#06191e}}
.art{{position:absolute;right:{right}px;top:{top}px;height:{height}px;mix-blend-mode:screen}}
canvas{{position:absolute;inset:0;mix-blend-mode:screen}}
main{{position:absolute;inset:0;padding:54px 0 56px 66px;display:flex;flex-direction:column;align-items:flex-start}}
.brand{{display:flex;align-items:center;gap:18px;font:800 34px/1.15 'Shippori Mincho B1',serif;letter-spacing:.04em}}
.brand svg{{width:64px;height:64px;border-radius:18px;box-shadow:0 0 0 1.5px rgb(255 255 255/.24)}}
.brand small{{display:block;margin-top:6px;font-size:15px;letter-spacing:.2em;opacity:.86}}
.label{{display:flex;align-items:center;gap:20px;margin-top:{gap}px;font-size:30px}}
.label::before{{content:"";width:13px;height:13px;border-radius:50%;background:#fff;box-shadow:0 0 10px 4px rgb(var(--tint)/.95),0 0 34px 14px rgb(var(--tint)/.5)}}
h1{{margin-top:{top_gap}px;font:800 {size}px/{line} 'Shippori Mincho B1',serif;letter-spacing:-.005em;white-space:nowrap;text-shadow:0 0 34px rgb(4 18 23/.8),0 2px 60px rgb(4 18 23/.7)}}
.lead{{margin-top:auto;text-shadow:0 1px 18px rgb(4 18 23/.9)}}
.lead span{{display:block;margin-top:6px;font-size:22px;color:#cbd8d5;letter-spacing:.06em}}
</style></head><body><img class="art" src="{art}" alt=""><canvas width="1200" height="630"></canvas><main>
<div class="brand">{mark}<span>医知創造ラボ<small>ICHISOUZO LAB</small></span></div>{label}
<h1>{title}</h1><p class="lead">{lead}</p></main>
<script>var x=document.querySelector('canvas').getContext('2d'),seed=7;function r(){{seed=(seed*16807)%2147483647;return seed/2147483647}}
for(var i=0;i<90;i++){{var a=r()*6.283,d=120+Math.pow(r(),.6)*420,cx=880+Math.cos(a)*d*1.05,cy=270+Math.sin(a)*d*.8,s=(i%8?3+r()*4:9+r()*7)*(cx<620?.6:1),g=x.createRadialGradient(cx,cy,0,cx,cy,s);
g.addColorStop(0,'rgba(255,255,255,'+(.5+r()*.5)+')');g.addColorStop(.22,'rgb({tint}/.55)');g.addColorStop(1,'rgb({tint}/0)');x.fillStyle=g;x.fillRect(cx-s,cy-s,s*2,s*2)}}</script></body></html>"""

# 姉妹サイトは、それぞれのサイトの配色（紺・青）で、見出しと対象読者を示す。文言は各サイトの一覧ページの既存の表記。
SISTER = {
    'tools': {'panel': '#15324E', 'accent': '#1B3A5C', 'title': '臨床鑑別診断ツール集',
              'lead': '臨床所見・検査所見から系統的に<br>鑑別診断を行うインタラクティブツール',
              'tag': '医療従事者・研修医向け ・ tools.ichisouzo-lab.com'},
    'check': {'panel': '#2C5AA0', 'accent': '#2C5AA0', 'title': 'その症状、大丈夫？',
              'lead': '脳神経内科医監修<br>セルフチェックツール',
              'tag': '一般の方・ご家族向け ・ 診断ではありません'},
    'infographics': {'panel': '#10324a', 'accent': '#1A5276', 'title': 'インフォグラフィック一覧', 'size': 58,
                     'lead': '診断・治療・生活のポイントを<br>1枚にまとめた図解集',
                     'tag': 'tools.ichisouzo-lab.com/infographics'},
    'slides': {'panel': '#1B3A5C', 'accent': '#1B3A5C', 'title': 'スライド資料一覧',
               'lead': 'YouTube動画で使用したスライドを<br>PDF・Webで閲覧できます',
               'tag': 'tools.ichisouzo-lab.com/slides'},
}
SISTER_OG = """<!doctype html><html lang="ja"><head><meta charset="utf-8">{fonts}<style>
*{{box-sizing:border-box;margin:0}}
body{{width:1200px;height:630px;display:grid;grid-template-columns:1fr 330px;background:#f6f8fb;color:#1b2b3a;font-family:'Noto Sans JP',sans-serif}}
main{{padding:62px 0 56px 76px;display:flex;flex-direction:column}}
.brand{{display:flex;align-items:center;gap:18px;font-size:34px;font-weight:700;letter-spacing:.04em}}
.brand svg{{width:64px;height:64px}}
.brand small{{display:block;font-size:13px;font-weight:500;letter-spacing:.26em;margin-top:4px;color:#5d6b78}}
h1{{font-weight:700;font-size:{size}px;line-height:1.35;letter-spacing:.02em;margin-top:52px;color:{accent};white-space:nowrap}}
.lead{{margin-top:22px;font-size:30px;font-weight:500;line-height:1.6;color:#33475b}}
.tag{{margin-top:auto;font-size:21px;font-weight:500;letter-spacing:.06em;color:{accent}}}
aside{{background:{panel};position:relative;overflow:hidden}}
aside i{{position:absolute;border:1.5px solid #ffffff40;border-radius:50%}}
aside b{{position:absolute;width:46px;height:46px;border-radius:50%;background:#b8cf8e;right:72px;top:118px}}
</style></head><body><main>
<div class="brand">{mark}<span>医知創造ラボ<small>ICHISOUZO LAB</small></span></div>
<h1>{title}</h1>
<div class="lead">{lead}</div>
<div class="tag">{tag}</div>
</main><aside><i style="width:420px;height:420px;left:-40px;top:150px"></i><i style="width:300px;height:300px;left:60px;top:40px"></i><i style="width:200px;height:200px;left:150px;top:330px"></i><b></b></aside></body></html>"""


def data_uri(path):
    return 'data:image/webp;base64,' + base64.b64encode(path.read_bytes()).decode()


def cards():
    """{ファイル名: HTML}。文言は、これまでの共有画像と同じ。"""
    mark, art = MARK.format(rx=14), ROOT / 'assets/lumen'
    out = {'home': CARD.format(tint=TINT['home'], mark=mark, art=data_uri(art / 'poster-1100.webp'), right=10, top=-30, height=780, label='', gap=0, top_gap=58, size=98, line=1.32,
                               title='AIで、知識を<br>ブーストする。', lead='脳神経内科医 × 最新AIのラボ<span>記事 ・ 図解 ・ 動画 ・ スライド ・ ツール</span>')}
    for slug, name in THEMES.items():
        out[slug] = CARD.format(tint=TINT[slug], mark=mark, art=data_uri(art / f'flower-{slug}.webp'), right=-26, top=-22, height=790, gap=62, top_gap=4, size=min(176, int(690 / width(name))), line=1.24,
                                label='<p class="label">テーマ別ガイド</p>', title=name, lead='関連する記事と資料を探す')
    return out


def shoot(browser, html, path, width=1200, height=630, transparent=False):
    page = browser.new_page(viewport={'width': width, 'height': height})
    page.set_content(html, wait_until='networkidle')
    page.evaluate('document.fonts.ready')
    options = {'type': 'jpeg', 'quality': 86} if Path(path).suffix == '.jpg' else {'omit_background': transparent}
    page.screenshot(path=str(path), **options)
    page.close()
    print(Path(path).name, Path(path).stat().st_size // 1024, 'KB')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sister', action='append', default=[], metavar='SITE=PATH', help='tools・check・infographics・slides のいずれか=出力先')
    parser.add_argument('--skip-portal', action='store_true', help='ポータル自身の画像は書き出さない')
    parser.add_argument('--only', default='', metavar='名前,…', help='共有画像のうち、挙げた分だけを書き出す（home・stroke など）。アイコンは書き出さない')
    args = parser.parse_args()
    assets = ROOT / 'assets'
    with sync_playwright() as p:
        browser = p.chromium.launch()
        if not args.skip_portal:
            (assets / 'share').mkdir(exist_ok=True)
            only = set(filter(None, args.only.split(',')))
            for name, html in cards().items():
                if not only or name in only:
                    shoot(browser, html, assets / 'share' / f'{name}.jpg')
        if not args.skip_portal and not args.only:
            for name, size, rx, transparent in [('apple-touch-icon.png', 180, 0, False), ('icon-512.png', 512, 14, True)]:
                mark = MARK.format(rx=rx).replace('<svg ', f'<svg width={size} height={size} ')
                shoot(browser, f'<html><body style="margin:0;background:transparent">{mark}</body></html>', assets / name, size, size, transparent)
        for item in args.sister:
            site, _, out = item.partition('=')
            options = {'size': 66, **SISTER[site]}  # 長い題名は size で1行に収める
            shoot(browser, SISTER_OG.format(fonts=FONTS, mark=MARK.format(rx=14), **options), Path(out))
        browser.close()


if __name__ == '__main__':
    main()
