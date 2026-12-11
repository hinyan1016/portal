"""トップの新着・公開動画・案内ページの回帰テスト。"""
from pathlib import Path
import re

from hub import TOPICS, approved
from scripts import refresh_home

ROOT = Path(__file__).resolve().parents[1]


def test_ranking_uses_only_ordered_blog_links(monkeypatch):
    good = '<a href="https://blog.ichisouzo-lab.com/entry/2" class="entries-access-ranking-title-link">'
    wrong = good.replace("blog.ichisouzo-lab.com", "example.org")
    monkeypatch.setattr(refresh_home, "fetch", lambda url: wrong + good + good + good.replace("/2", "/1"))
    urls = refresh_home.blog_ranking("2026-12-12")["urls"]
    assert [url[-1] for url in urls] == ["2", "1"]


def test_video_publication_filter():
    video = {"k": "動画", "u": "https://www.youtube.com/watch?v=abcdefghijk"}
    assert not approved(video, set())
    assert approved(video, {"abcdefghijk"})


def test_reader_shelves():
    home = (ROOT / "index.html").read_text(encoding="utf8")
    for reader in ("general", "professional"):
        cards = home.split(f'<template id="news-{reader}">')[1].split("</template>")[0]
        videos = home.split(f'<template id="videos-{reader}">')[1].split("</template>")[0]
        assert cards.count("<article ") == 3
        assert videos.count('class="home-video"') == 3
        if reader == "general":
            assert "【医師向け】" not in videos + cards


def test_guide_images():
    images = set()
    for slug in [*TOPICS, "headache", "dementia"]:
        html = (ROOT / (slug + ".html")).read_text(encoding="utf8")
        img = re.search(r'property="og:image" content="https://ichisouzo-lab.com/([^"]+)"', html)[1]
        assert (ROOT / img).is_file() and img not in images
        images.add(img)
