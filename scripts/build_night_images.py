"""スマホ用の小さな濃淡の画像（assets/lumen/ の night-*・card-*）を書き出す。

起動直後のスマホでは、濃淡の描き方を1種類用意するたびに0.1〜0.3秒かかり、花の表示や操作の受け付けが遅れる。そこで900px以下では、
CSSの濃淡（assets/lumen-pages.css）と同じ計算で描いた小さな画像を引き伸ばして使う。
  night-*  冒頭の「夜の光」（.lp-hero::before）。テーマごとに1枚
  card-*   頭痛・認知症のページの2枚の札（.tg-family・.tg-clinical）
濃淡の数字か色を変えたら、下の数字もそろえて実行する。 python -X utf8 scripts/build_night_images.py
"""
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'assets/lumen'
SIZE = (48, 96)
# 奥から順に：横の半径・縦の半径・中心の横・中心の縦・色（None はテーマの色）・濃さ
GLOW = ((.60, .90, .12, 0, (16, 78, 84), .5), (.56, .74, 1.04, 1.12, (176, 92, 72), .44), (.46, .62, .76, .40, None, .27))
CLINICAL = ((.60, .80, 0, 0, (0x12, 0x52, 0x5a), 1), (.70, .90, 1, 1, (178, 98, 80), .55))
# 「ご家族・一般の方へ」の札：始まりの色・終わりの色・横へ進む割合（160度の傾きを、スマホの札の縦横比で見た値）
FAMILY = ((0xfd, 0xf1, 0xe2), (0xf3, 0xdc, 0xc3), .174)


def grid():
    w, h = SIZE
    return np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / h)


def scene(night, tint=None, glow=GLOW):
    """地の色に、円い濃淡を奥から順に重ねる。"""
    (x, y), out = grid(), np.ones((SIZE[1], SIZE[0], 3)) * night
    for rx, ry, cx, cy, colour, strength in glow:
        cover = (strength * (1 - np.clip(np.hypot((x - cx) / rx, (y - cy) / ry), 0, 1)))[..., None]
        out = out * (1 - cover) + np.array(colour or tint) * cover
    return Image.fromarray(np.round(out).astype('uint8'))


def slope():
    """斜めの濃淡。"""
    (x, y), (first, last, across) = grid(), FAMILY
    along = (across * x + (1 - across) * y)[..., None]
    return Image.fromarray(np.round(np.array(first) * (1 - along) + np.array(last) * along).astype('uint8'))


def colours():
    """夜の地の色と、テーマごとの色を、見た目の指定（CSS）から読む。none はテーマのないページ。"""
    base = (ROOT / 'assets/lumen-base.css').read_text(encoding='utf-8')
    pages = (ROOT / 'assets/lumen-pages.css').read_text(encoding='utf-8')
    code = re.search(r'--night:#([0-9a-f]{6})', base)[1]
    night = [int(code[i:i + 2], 16) for i in (0, 2, 4)]
    tints = {name: colour for name, colour in re.findall(r'\[data-theme-key=([\w-]+)\][^{]*\{--tint:([\d ]+)\}', base)}
    tints['none'] = re.search(r'body\{[^}]*--tint:([\d ]+)\}', pages)[1]
    return night, {name: [int(v) for v in colour.split()] for name, colour in tints.items()}


def pictures():
    night, tints = colours()
    return {**{f'night-{name}': scene(night, tint) for name, tint in tints.items()}, 'card-family': slope(), 'card-clinical': scene(night, glow=CLINICAL)}


def main():
    for name, image in pictures().items():
        path = OUT / f'{name}.webp'
        image.save(path, lossless=True, method=6)
        print(f'{path.relative_to(ROOT).as_posix()}: {path.stat().st_size} bytes')


if __name__ == '__main__':
    main()
