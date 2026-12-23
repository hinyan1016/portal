"""冒頭の静止画（JavaScriptやWebGLが使えないとき・読み込み中に出す綿毛）と、背景の濃淡を作る。

使い方: python -X utf8 docs/home-lumen-20261223/render_posters.py
場面（assets/lumen-scene.js）そのものを描いて書き出すので、場面を直したら作り直す。GPUのある端末で動かす。
"""
import asyncio
import base64
import functools
import http.server
import io
from pathlib import Path
import threading

from PIL import Image
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'assets' / 'lumen'
PAGE = '<!doctype html><meta charset=utf-8><style>html,body{margin:0;background:#000;overflow:hidden}canvas{position:fixed;inset:0;width:100vw;height:100vh;display:block}</style><canvas id=c></canvas><script src="/assets/lumen-scene.js"></script>'
DRAW = """async ([lay, plain, show, level]) => {
  const s = LumenScene.create(document.getElementById('c'), {sync: true, keep: true, docs: 2420, quality: level, scale: level === 'mid' ? 2 : 0, plain, intro: false, flower: n => ''});
  s.quality.free = 0;  // 漂う種は画面側で動かすので、静止画には入れない
  await s.prepare(); s.state.manual = true; s.state.intro = show; s.layout(lay);
  const c = new Uint8Array(2420 * 3), kinds = [[255,244,226],[126,230,200],[255,138,112],[150,200,255],[255,206,110]];
  for (let i = 0; i < 2420; i++) c.set(kinds[i % 10 < 6 ? 0 : i % 10 - 5], i * 3);
  s.setKinds(c); s.frame(0); s.frame(0);
}"""
# 背景の濃淡だけを撮る画面の形。中心と半径は assets/lumen.css の配置と同じ割合にする。
FIELDS = {'wide': dict(w=1440, h=900, x=1000, y=405, r=290), 'tall': dict(w=390, h=700, x=262, y=200, r=140, sunX=1.2, sunY=2.6, sunK=.8)}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        if self.path != '/':
            return super().do_GET()
        body = PAGE.encode()
        self.send_response(200); self.send_header('Content-Type', 'text/html'); self.send_header('Content-Length', str(len(body))); self.end_headers()
        self.wfile.write(body)


async def shoot(browser, base, w, h, dpr, layout, plain, show, level='high'):
    page = await browser.new_page(viewport={'width': w, 'height': h}, device_scale_factor=dpr)
    await page.goto(base)
    await page.evaluate(DRAW, [{'w': w, 'h': h, 'dpr': dpr, 'fx': 0, 'fy': 0, 'fh': 100, **layout}, plain, show, level])
    shot = Image.open(io.BytesIO(await page.screenshot())).convert('RGB')
    await page.close()
    return shot


async def main():
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}/'
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=['--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist'])
        # 綿毛の半径 r に対して、横2.5・縦3.1の範囲。中心は左上から (1.25, 1.25)。
        # PC用とスマホ用は、動く綿毛と同じ大きさ・同じ細かさで描く（動き出すときに絵柄が変わらない）。
        def plant(r, dpr, level):
            return shoot(browser, base, round(r * 2.5), round(r * 3.1), dpr, dict(x=r * 1.25, y=r * 1.25, r=r), True, 1, level)
        pc, phone, *fields = await asyncio.gather(
            plant(293.33, 1.5, 'high'), plant(140, 2, 'mid'),
            *(shoot(browser, base, f['w'], f['h'], 1, {k: v for k, v in f.items() if k not in 'wh'}, False, 0) for f in FIELDS.values()))
        await browser.close()
    server.shutdown()
    for poster, width, quality in ((pc, 1100, 74), (phone, 640, 70)):
        # 茎の下端は、切り口が見えないように消していく。
        w, h = poster.size
        fade = Image.new('L', (1, h))
        fade.putdata([255 if y < h * .80 else round(255 * max(0, 1 - (y / h - .80) / .18)) for y in range(h)])
        poster = Image.composite(poster, Image.new('RGB', poster.size), fade.resize(poster.size))
        path = OUT / f'poster-{width}.webp'
        poster.resize((width, round(width * h / w)), Image.LANCZOS).save(path, 'WEBP', quality=quality, method=6)
        print(path.name, path.stat().st_size, Image.open(path).size)
    for name, field in zip(FIELDS, fields):
        small = field.resize((64, 40) if name == 'wide' else (32, 56), Image.BOX)
        data = io.BytesIO(); small.save(data, 'WEBP', quality=88, method=6)
        print(name, 'data:image/webp;base64,' + base64.b64encode(data.getvalue()).decode())


asyncio.run(main())
