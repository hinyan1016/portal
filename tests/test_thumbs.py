"""図解カード用サムネイルの切り出しを検証する。"""
import io

from PIL import Image

from scripts.build_thumbs import card_image, is_strip, og_image


def png(width, height, mode='RGB', color='white'):
    buffer = io.BytesIO()
    Image.new(mode, (width, height), color).save(buffer, 'PNG')
    return buffer.getvalue()


def test_tall_infographic_keeps_the_top_as_16_9_webp():
    source = Image.new('RGB', (1080, 1920), 'white')
    source.paste((200, 30, 30), (0, 0, 1080, 300))
    buffer = io.BytesIO()
    source.save(buffer, 'PNG')
    with Image.open(io.BytesIO(card_image(buffer.getvalue()))) as out:
        assert out.format == 'WEBP' and out.size == (800, 450)
        assert out.convert('RGB').getpixel((400, 40))[0] > 150
        assert out.convert('RGB').getpixel((400, 420))[1] > 230


def test_wide_image_is_center_cropped_and_small_image_is_not_enlarged():
    with Image.open(io.BytesIO(card_image(png(2000, 450)))) as out:
        assert out.size == (800, 450)
    with Image.open(io.BytesIO(card_image(png(640, 640)))) as out:
        assert out.size == (640, 360)


def test_title_strip_is_skipped_and_transparency_becomes_white():
    assert is_strip(png(1080, 194)) and not is_strip(png(768, 756))
    with Image.open(io.BytesIO(card_image(png(800, 900, 'RGBA', (0, 0, 0, 0))))) as out:
        assert min(out.convert('RGB').getpixel((10, 10))) >= 245


class FakeResponse:
    def __init__(self, headers):
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_html_fallback_page_is_treated_as_missing_image(monkeypatch):
    """存在しない thumb.png にHTMLを200で返すサイトでも、infographic.png からサムネイルを作る。"""
    import scripts.build_thumbs as bt

    def fake_urlopen(request, timeout=0):
        if request.full_url.endswith('/thumb.png'):
            return FakeResponse({'Content-Type': 'text/html; charset=utf-8'})
        return FakeResponse({'Content-Type': 'image/png', 'Content-Length': '1234'})

    monkeypatch.setattr(bt, 'urlopen', fake_urlopen)
    assert bt.remote_size(bt.TOOLS + '/infographics/x/thumb.png') is None
    assert bt.remote_size(bt.TOOLS + '/infographics/x/infographic.png') == 1234


def test_build_falls_through_to_infographic_png(tmp_path, monkeypatch):
    import scripts.build_thumbs as bt
    out, og = tmp_path / 'thumbs', tmp_path / 'thumbs' / 'og'
    og.mkdir(parents=True)
    monkeypatch.setattr(bt, 'OUT', out)
    monkeypatch.setattr(bt, 'OG', og)
    monkeypatch.setattr(bt, 'remote_size', lambda url: None if url.endswith('/thumb.png') else 99)
    monkeypatch.setattr(bt, 'download', lambda url: png(1080, 1920))
    slug, record, state = bt.build('x', None, None)
    assert state == 'made' and record == {'source': 'infographic.png', 'bytes': 99}
    assert (out / 'x.webp').is_file() and (og / 'x.jpg').is_file()


def test_share_image_is_a_top_crop_jpeg_never_enlarged():
    source = Image.new('RGB', (1080, 1920), 'white')
    source.paste((200, 30, 30), (0, 0, 1080, 200))
    buffer = io.BytesIO()
    source.save(buffer, 'PNG')
    with Image.open(io.BytesIO(og_image(buffer.getvalue()))) as out:
        assert out.format == 'JPEG' and out.size == (1080, 567)
        assert out.getpixel((540, 30))[0] > 150
    with Image.open(io.BytesIO(og_image(png(2400, 4000)))) as out:
        assert out.size == (1200, 630)

