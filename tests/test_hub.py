"""トップの新着・公開動画・案内ページの回帰テスト。"""
from pathlib import Path
import re

from hub import EMERGENCY, TOPICS, approved, popular_articles
from scripts import refresh_home, stage_site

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


def test_popular_articles_keep_order_and_skip_non_medical():
    tags = {"religion": ["日常の疑問"], "drug": ["薬", "内科"], "moving": ["医学情報", "生活"], "none": [], "head": ["頭痛"]}
    by_url = {key: {"u": key, "tags": value} for key, value in tags.items()}
    ranking = {"urls": ["religion", "head", "moving", "unknown", "none", "drug"]}
    assert [x["u"] for x in popular_articles(ranking, by_url, {"薬", "内科", "医学情報", "頭痛"})] == ["head", "drug"]


def test_emergency_notice_comes_first():
    assert set(EMERGENCY) == {"stroke", "epilepsy", "vertigo", "numbness"}
    for slug in TOPICS:
        html = (ROOT / (slug + ".html")).read_text(encoding="utf8")
        assert ("すぐに119番へ" in html) == (slug in EMERGENCY)
        if slug in EMERGENCY:
            assert html.index("すぐに119番へ") < html.index("<section")
            assert all(sign in html for sign in EMERGENCY[slug]["signs"])


def test_analytics_tag_is_added_once_to_every_public_page():
    for name in (x for x in stage_site.FILES if x.endswith(".html")):
        page = stage_site.add_analytics((ROOT / name).read_text(encoding="utf8"))
        assert stage_site.add_analytics(page).count(stage_site.ANALYTICS_TAG) == 1
        assert stage_site.ANALYTICS_TAG not in (ROOT / name).read_text(encoding="utf8")


def test_analytics_is_disclosed():
    guide = (ROOT / "guide.html").read_text(encoding="utf8")
    assert 'id="analytics"' in guide and "policies.google.com/technologies/partner-sites" in guide
    for name in ("index", "headache", "dementia", *TOPICS):
        assert 'href="guide.html#analytics"' in (ROOT / (name + ".html")).read_text(encoding="utf8")
