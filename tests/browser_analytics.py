"""計測で送る内容に検索語・読者区分が混ざらないことを確かめる。先に python scripts/stage_site.py を実行する。

本番のURLを _site/ の中身で置き換え、Googleへの送信は途中で受け止める（Googleには届かない）。gtag.js の取得にネット接続が要る。
"""
import asyncio,sys,mimetypes,urllib.parse as up
from pathlib import Path
from playwright.async_api import async_playwright
S=Path(__file__).resolve().parents[1]/'_site'; hits=[]
async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch(); c=await b.new_context(viewport={'width':1280,'height':800})
        async def site(r):
            p=up.urlparse(r.request.url).path; f=S/(p.lstrip('/') or 'index.html')
            if not f.is_file(): return await r.fulfill(status=404,body='')
            await r.fulfill(status=200,body=f.read_bytes(),content_type=mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
        async def ga(r):
            hits.append((r.request.url,r.request.post_data or '')); await r.fulfill(status=204)   # ここで応答し、Googleへは届けない
        await c.route('https://ichisouzo-lab.com/**',site)
        await c.route(lambda u:'/collect' in u or 'doubleclick' in u or 'google.com/ccm' in u,ga)
        for h in('blog','tools','check'): await c.route(f'https://{h}.ichisouzo-lab.com/**',lambda r:r.fulfill(status=200,body='x'))
        p=await c.new_page()
        async def wait(ms): await p.wait_for_timeout(ms)
        await p.goto('https://ichisouzo-lab.com/?q=%E9%A0%AD%E7%97%9B&audience=general#library'); await wait(2500)
        await p.fill('#site-search','てんかん'); await p.press('#site-search','Enter'); await wait(2500)
        await p.evaluate("document.querySelector('#themes a[href=\"stroke.html\"]').click()"); await wait(2500)
        await p.evaluate("document.querySelector('.hub-emergency a')&&document.querySelector('.hub-emergency a').click()"); await wait(2500)
        await b.close()
asyncio.run(main())
bad=0
for u,d in hits:
    q=up.parse_qs(up.urlparse(u).query)
    for line in (d.split('\r\n') if d else ['']):
        e={**q,**up.parse_qs(line)}; txt=up.unquote(up.unquote(u+' '+line)); leak=any(w in txt for w in('頭痛','てんかん','q=','audience='))
        bad+=leak; print('LEAK' if leak else 'ok  ',e.get('en'),e.get('dl'),e.get('dr'),{k:v for k,v in e.items() if k.startswith('ep.')})
print('hits',len(hits),'leaks',bad)
names=[n for u,_ in hits for n in up.parse_qs(up.urlparse(u).query).get('en',[])]
sys.exit(0 if hits and not bad and names.count('page_view')==2 and 'click_themes' in names and 'click_hub_emergency' in names else 1)
