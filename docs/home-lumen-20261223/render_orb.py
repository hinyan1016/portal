"""ブーストの球と、まわりの輪を1枚の画像にする（左＝球、右＝輪）。

使い方: python -X utf8 docs/home-lumen-20261223/render_orb.py
CSS の放射・回転グラデーションとマスクで毎回描くと、初めて開いた端末では準備に0.6秒ほどかかり、
最初の表示が遅れる（2026-12-23 に実測）。見た目はそのままで、画像1枚に置き換える。
"""
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[2] / 'assets' / 'lumen' / 'orb.webp'
SIDE, EDGE = 110, 7   # 球の直径96pxに、輪のはみ出し7pxを足した大きさ
PAGE = f"""<!doctype html><meta charset=utf-8><style>
html,body{{margin:0;background:transparent}}
.box{{position:relative;width:{SIDE}px;height:{SIDE}px;float:left}}
.ball{{position:absolute;inset:{EDGE}px;border-radius:50%;
  background:radial-gradient(circle at 32% 24%,rgb(255 255 255/.5),transparent 26%),radial-gradient(circle at 70% 82%,rgb(246 189 141/.62),transparent 46%),radial-gradient(circle,rgb(12 44 50/.72) 40%,rgb(255 255 255/.12) 72%,rgb(255 255 255/.3));
  box-shadow:inset 0 0 0 1px rgb(255 255 255/.42),inset 0 -8px 22px rgb(246 189 141/.28)}}
.ring{{position:absolute;inset:0;border-radius:50%;background:conic-gradient(from 0deg,transparent 0 40%,rgb(246 189 141/.9) 52%,transparent 64%,transparent 82%,rgb(150 226 214/.75) 92%,transparent);
  -webkit-mask:radial-gradient(closest-side,transparent calc(100% - 2px),#000 calc(100% - 1.5px));mask:radial-gradient(closest-side,transparent calc(100% - 2px),#000 calc(100% - 1.5px))}}
</style><div class=box><i class=ball></i></div><div class=box><i class=ring></i></div>"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={'width': SIDE * 2, 'height': SIDE}, device_scale_factor=2)   # スマホ（68px・3倍）でも足りる
    page.set_content(PAGE)
    shot = Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert('RGBA')
    browser.close()
shot.save(OUT, 'WEBP', quality=80, alpha_quality=72, method=6)
print(OUT.name, shot.size, OUT.stat().st_size, 'bytes')
