"""生成した原画（リポジトリの外）から、トップページ用の軽い画像を作る。

python -X utf8 docs/home-lumen-20261223/convert_images.py <原画のフォルダ>
- plate-<theme>.webp    : 花の棚（#themes）用。原画のまま縮小。
- flower-<theme>.webp   : 冒頭の場面用。背景の暗い青緑を引いて黒にし、光として重ねられるようにする。
- route-*, garden       : 写真の面。route-*-s はスマホ用で、上端がカードの色に溶ける濃淡を焼き込む（CSS で重ねると描く準備が重くなる）。
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'assets' / 'lumen'
FLOWERS = ['headache', 'dementia', 'epilepsy', 'parkinson', 'stroke', 'vertigo', 'numbness', 'sleep', 'medical-ai']
PHOTOS = {'route-general': (1280, 760), 'route-pro': (1280, 760), 'about-garden': (1536, 900)}
CARDS = {'route-general': ((243, 226, 203), 0.2), 'route-pro': ((11, 42, 49), 0.1)}   # スマホの入口カードの色と、下端に残す濃さ（assets/lumen.css と同じ色）


def light_only(img):
    """背景色を引いて「光だけ」の絵にする。縁の暗い部分が四角く残らないようにする。"""
    a = np.asarray(img.convert('RGB'), dtype=np.float32)
    edge = np.concatenate([a[:24].reshape(-1, 3), a[-24:].reshape(-1, 3), a[:, :24].reshape(-1, 3), a[:, -24:].reshape(-1, 3)])
    base = np.median(edge, axis=0)
    # 花の範囲（少しぼかした明るさの差）だけを残し、背景のむらは0にする。
    diff = np.clip(a - base, 0, None)
    lum = diff.max(axis=2)
    mask = Image.fromarray(np.clip(lum * 6, 0, 255).astype('uint8')).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(2.2))
    m = np.clip((np.asarray(mask, dtype=np.float32) - 40) / 120, 0, 1)[..., None]
    out = np.clip((a - base * 0.9) * 255 / (255 - base * 0.9), 0, 255) * m
    return Image.fromarray(out.astype('uint8'))


def flower(name, src):
    img = Image.open(src / (name + '.png')).convert('RGB')
    img.resize((576, 720), Image.LANCZOS).save(OUT / f'plate-{name}.webp', quality=80, method=6)
    img.resize((288, 360), Image.LANCZOS).save(OUT / f'plate-{name}-s.webp', quality=74, method=6)
    lit = light_only(img)
    lit.save(OUT / f'flower-{name}.webp', quality=82, method=6)
    lit.resize((560, 700), Image.LANCZOS).save(OUT / f'flower-{name}-s.webp', quality=80, method=6)


def photo(name, src):
    img = Image.open(src / (name + '.png')).convert('RGB')
    for width in PHOTOS[name]:
        height = round(img.height * width / img.width)
        img.resize((width, height), Image.LANCZOS).save(OUT / f'{name}-{width}.webp', quality=78, method=6)


def card(name, src):
    colour, rest = CARDS[name]
    img = np.asarray(Image.open(src / (name + '.png')).convert('RGB').resize((480, 320), Image.LANCZOS), dtype=np.float32)
    t = np.clip(np.linspace(0, 1, 320) / 0.95, 0, 1)
    cover = (rest + (1 - rest) * (1 - t * t * (3 - 2 * t)))[:, None, None]
    Image.fromarray(np.round(img * (1 - cover) + np.array(colour, dtype=np.float32) * cover).astype('uint8')).save(OUT / f'{name}-s.webp', quality=80, method=6)


def main():
    src = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(8) as pool:
        jobs = [pool.submit(flower, n, src) for n in FLOWERS] + [pool.submit(photo, n, src) for n in PHOTOS] + [pool.submit(card, n, src) for n in CARDS]
        for job in jobs:
            job.result()
    for f in sorted(OUT.glob('*.webp')):
        print(f'{f.name:32} {f.stat().st_size // 1024:5} KB')


if __name__ == '__main__':
    main()
