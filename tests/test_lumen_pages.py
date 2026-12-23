"""トップ以外の12ページに共通する枠（lumen_pages.py）の検査。画面での確認は tests/browser_subpages.py。"""
import importlib.util
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

import pytest
from PIL import Image

import lumen_pages as lp

ROOT = Path(__file__).resolve().parents[1]
PAGES = [*lp.THEMES, 'guide', 'article-updates', 'comment']


def read(name):
    return (ROOT / f'{name}.html').read_bytes().decode('utf-8').replace('\r\n', '\n')


class Tags(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.found = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.found.append((tag, dict(attrs)))


def metas(html):
    return {a.get('property') or a.get('name'): a.get('content') for tag, a in Tags(html).found if tag == 'meta'}


@pytest.mark.parametrize('name', PAGES)
def test_page_uses_the_shared_look(name):
    html = read(name)
    sheets = [a['href'] for tag, a in Tags(html).found if tag == 'link' and a.get('rel') == 'stylesheet' and a['href'].startswith('assets/')]
    assert sheets == [f'assets/lumen-base.css?v={lp.SHARED}', f'assets/lumen-pages.css?v={lp.VERSION}']
    assert f'<script src="assets/lumen-pages.js?v={lp.VERSION}" defer></script>' in html
    # 以前の見た目の部品が残っていない
    assert not re.search(r'styles\.css|topic-guides\.css|topic-page\.css|og-image\.png|assets/topics/', html)
    assert html.count('<h1') == 1
    skip, = re.findall(r'class="skip-link" href="#([\w-]+)"', html)
    assert re.search(rf'<main id="{skip}" tabindex="-1">', html)
    assert lp.header(name) in html


@pytest.mark.parametrize('name', [*PAGES, 'index'])
def test_headings_step_down_one_level_at_a_time(name):
    steps = [int(tag[1]) for tag, _ in Tags(read(name)).found if re.fullmatch('h[1-6]', tag)]
    assert steps[0] == 1 and steps.count(1) == 1
    assert all(after <= before + 1 for before, after in zip(steps, steps[1:])), steps


def test_home_and_the_other_pages_load_the_same_version_of_the_shared_css():
    assert set(re.findall(r'lumen-base\.css\?v=(\d+)', read('src/index'))) == {lp.SHARED}


@pytest.mark.parametrize('name', PAGES)
def test_heading_font_has_every_character(name):
    html = read(name)
    subsets = {unquote(x) for x in re.findall(re.escape(lp.FONT) + r'([^"]*)', html)}
    assert subsets == {lp.mincho_text(html)}      # 通常の読み込みと noscript の両方
    assert set(re.sub(r'<[^>]+>|\s', '', re.search(r'<h1.*?</h1>', html, re.S)[0])) <= set(subsets.pop())


@pytest.mark.parametrize('name', [*PAGES, 'index'])
def test_share_image(name):
    meta = metas(read(name))
    if name == 'comment':                          # 検索にもSNSにも出さないページ
        assert 'noindex' in meta['robots'] and 'og:image' not in meta
        return
    own = name if name in lp.THEMES else 'home'
    assert meta['og:image'] == f'https://ichisouzo-lab.com/{lp.SHARE}{own}.jpg'
    path = ROOT / lp.SHARE / f'{own}.jpg'
    with Image.open(path) as image:
        assert image.size == (1200, 630) and image.format == 'JPEG'
    assert path.stat().st_size < 300_000
    assert meta['twitter:card'] == 'summary_large_image' and meta['description']


@pytest.mark.parametrize('slug', lp.THEMES)
def test_flower_and_shelf(slug):
    html = read(slug)
    for small, large in ((f'flower-{slug}-s', f'flower-{slug}'), (f'plate-{slug}-s', f'plate-{slug}')):
        for name in (small, large):
            assert (ROOT / f'assets/lumen/{name}.webp').is_file()
    with Image.open(ROOT / f'assets/lumen/flower-{slug}.webp') as image:
        assert image.size == (1024, 1280)          # 冒頭の img に書いた大きさと同じ
    shelf = re.search(r'<nav aria-label="ほかのテーマ">(.*?)</nav>', html, re.S)[1]
    assert re.findall(r'<a href="([\w-]+)\.html">', shelf) == [key for key in lp.THEMES if key != slug]


def test_night_images_match_the_colours_in_the_css():
    """スマホの「夜の光」と2枚の札の濃淡は、CSSの濃淡を写した画像。色か濃淡を変えたら scripts/build_night_images.py で作り直す。"""
    spec = importlib.util.spec_from_file_location('build_night_images', ROOT / 'scripts/build_night_images.py')
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    css = (ROOT / 'assets/lumen-pages.css').read_text(encoding='utf-8')
    pictures = tool.pictures()
    assert set(pictures) == {*(f'night-{name}' for name in (*lp.THEMES, 'none')), 'card-family', 'card-clinical'} == set(re.findall(r'url\(lumen/([\w-]+)\.webp\)', css))
    for name, picture in pictures.items():
        with Image.open(ROOT / f'assets/lumen/{name}.webp') as image:
            assert image.convert('RGB').tobytes() == picture.tobytes(), name

    # 元の濃淡（PC用）と、道具に書いた数字がそろっている
    def rgb(text):
        return tuple(bytes.fromhex(text[1:])) if text.startswith('#') else tuple(map(int, text.split()))

    def circles(rule):
        found = re.findall(r'radial-gradient\((\d+)% (\d+)% at (\d+)%? (\d+)%?,(?:rgb\((var\(--tint\)|[\d ]+)/(\.\d+)\)|(#[0-9a-f]{6})),transparent\)', rule)
        assert len(found) == rule.count('radial-gradient')
        return [pytest.approx((int(rx) / 100, int(ry) / 100, int(cx) / 100, int(cy) / 100, float(a or 1))) for rx, ry, cx, cy, _, a, _ in found], \
            [None if 'tint' in c else rgb(c or code) for _, _, _, _, c, _, code in found]

    for selector, rows in ((r'\.lp-hero::before', tool.GLOW), (r'\.tg-clinical', tool.CLINICAL)):
        sizes, colours = circles(re.search(selector + r'\{[^}]*?background:(radial-gradient.*?)[;}]', css)[1])
        assert sizes == [(*row[:4], row[5]) for row in reversed(rows)] and colours == [row[4] for row in reversed(rows)]
    first, last = re.search(r'\.tg-family\{background:linear-gradient\(160deg,(#\w{6}),(#\w{6})\)', css).groups()
    assert (rgb(first), rgb(last)) == tool.FAMILY[:2]


@pytest.mark.parametrize('name', lp.STATIC)
def test_handwritten_page_does_not_change_when_built_again(name):
    html = read(name)
    assert lp.fill(name, html) == html


def test_only_the_marked_parts_are_rewritten():
    """コメントのページは、先生が札の中を直接書き換える。書き足した文章を残し、見出しの新しい文字は書体に加える。"""
    page = read('comment')
    edited = page.replace('</div>\n<!-- ▲▲▲', '<h3>鯨の話</h3><p>書き足した段落</p></div>\n<!-- ▲▲▲', 1)
    built = lp.fill('comment', edited)
    assert edited != page and '<h3>鯨の話</h3><p>書き足した段落</p></div>' in built
    assert '%E9%AF%A8' in built and '%E9%AF%A8' not in page
    broken = page.replace('<!-- /lp:header -->', '', 1)
    with pytest.raises(ValueError, match='lp:header'):
        lp.fill('comment', broken)
    with pytest.raises(ValueError, match='lp:head'):
        lp.fill('comment', '<html></html>')


def test_missing_pages_are_skipped(tmp_path):
    lp.build_static(tmp_path)
    assert not list(tmp_path.iterdir())


def test_emergency_hero_is_marked_so_that_the_title_stays_high():
    card = '<aside class="hub-emergency"></aside>'
    assert 'class="lp-hero is-urgent"' in lp.topic_hero('stroke', '脳卒中', '紹介', card)
    assert 'class="lp-hero"' in lp.topic_hero('sleep', '睡眠障害', '紹介', '')


def test_latin_letters_stay_upright_and_names_are_escaped():
    assert lp.upright('医療とAI') == '医療と<span class="lm-tcy">AI</span>'
    assert lp.width('医療とAI') == pytest.approx(4.44)
    assert '&lt;b&gt;' in lp.share_meta('x', '<b>', '説明', 'https://ichisouzo-lab.com/x.html', '画像')
