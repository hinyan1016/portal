"""テーマ別の案内ページ（topics.json と topic_pages.py）の回帰テスト。"""
from pathlib import Path
from urllib.error import HTTPError, URLError
import copy
import json
import re

import pytest

from hub import EMERGENCY, TOPICS
from scripts.refresh_home import hidden_videos
from topic_pages import CHECK, Catalog, LEVELS, entry_url, latest_articles, load_topics, media_section, reading_section, tools_section, topic_video_ids, validate_topic

ROOT = Path(__file__).resolve().parents[1]
INDEX = json.loads((ROOT / 'search-index.json').read_text(encoding='utf-8'))
TOPIC_ROWS = load_topics()


def page(slug):
    return (ROOT / f'{slug}.html').read_text(encoding='utf-8')


def test_every_topic_has_a_selection():
    assert set(TOPIC_ROWS) == set(TOPICS)
    assert all('care' in topic for slug, topic in TOPIC_ROWS.items() if slug != 'medical-ai')


@pytest.mark.parametrize('slug', TOPICS)
def test_selection_is_in_the_catalog(slug):
    topic, catalog = TOPIC_ROWS[slug], Catalog(INDEX)
    by_url = {x['u']: x for x in INDEX}
    for name, readers in (('general', {'general', 'both', 'unspecified'}), ('clinical', {'professional', 'both', 'unspecified'})):
        urls = [entry_url(row['u']) for row in topic[name]]
        assert len(urls) == len(set(urls))
        assert all(by_url[url]['k'] == '記事' and by_url[url]['a'] in readers for url in urls), urls
    assert all(catalog.media(row) for row in topic['media'])
    assert all(catalog.has(row['u']) for row in topic['tools'] + topic.get('care_links', []) if not CHECK.fullmatch(entry_url(row['u'])) for row in [dict(row, u=entry_url(row['u']))])


@pytest.mark.parametrize('slug', TOPICS)
def test_page_order(slug):
    html = page(slug)
    ids = re.findall(r'<section id="([^"]+)"', html)
    expected = ['care', 'family', 'clinical', 'media', 'tools', 'latest', 'more']
    assert ids == (expected[1:] if slug == 'medical-ai' else expected)
    assert re.findall(r'<a href="#([^"]+)">', html.split('class="tg-jump')[1].split('</nav>')[0]) == ids[:-2]
    assert html.count('<h1>') == 1 and html.count('id="') == len(set(re.findall(r'id="([^"]+)"', html)))


@pytest.mark.parametrize('slug', TOPICS)
def test_care_rows_show_urgency_in_words(slug):
    rows = TOPIC_ROWS[slug].get('care', [])
    order = [list(LEVELS).index(row['level']) for row in rows]
    assert order == sorted(order)  # 急ぐものから並べる
    html = page(slug)
    for row in rows:
        assert f'<li class="tp-{row["level"]}"><span class="tp-level">{LEVELS[row["level"]]}</span>' in html
    if rows and slug not in EMERGENCY:
        assert '#7119' in html


def test_general_media_never_link_to_professional_material():
    for topic in TOPIC_ROWS.values():
        for row in topic['media']:
            if row['a'] == 'general':
                assert all(x['a'] != 'professional' for x in Catalog(INDEX).media(row).values()), row


def test_removed_items_disappear():
    topic = TOPIC_ROWS['stroke']
    gone = {entry_url(topic['general'][0]['u']), topic['tools'][0]['u']}
    catalog = Catalog([x for x in INDEX if x['u'] not in gone])
    html = reading_section(topic, catalog) + tools_section('stroke', topic, catalog)
    assert not any(url in html for url in gone)
    assert entry_url(topic['general'][1]['u']) in html and topic['tools'][1]['u'] in html
    assert reading_section(topic, Catalog([])) == media_section(topic, Catalog([])) == ''


def test_hidden_video_is_removed_but_slides_remain():
    topic = {'media': [{'u': '2026/05/29/013635', 'a': 'general', 't': '顔のゆがみ'}]}
    ids = topic_video_ids({'stroke': topic}, INDEX)
    assert len(ids) == 1
    assert ids[0] in media_section(topic, Catalog(INDEX))
    assert ids[0] not in media_section(topic, Catalog(INDEX, ids))


def test_latest_articles_are_new_and_not_repeated():
    for slug, topic in TOPIC_ROWS.items():
        rows = latest_articles(slug, topic, INDEX)
        assert len(rows) == 3 and [x['d'] for x in rows] == sorted((x['d'] for x in rows), reverse=True)
        shown = {entry_url(row['u']) for key in ('general', 'clinical', 'media') for row in topic[key]}
        assert not shown & {x['u'] for x in rows}


def test_hidden_videos_keep_the_last_answer_when_unknown():
    def answer(video_id):
        if video_id == 'busy':
            raise URLError('timeout')
        return video_id == 'gone'
    assert hidden_videos(['ok', 'gone', 'busy'], ['busy', 'ok'], answer) == ['gone', 'busy']
    assert hidden_videos(['ok', 'busy'], [], answer) == []
    with pytest.raises(RuntimeError):
        hidden_videos(['busy'], [], answer)


def test_video_unavailable_reads_status(monkeypatch):
    from scripts import refresh_home
    def reply(code):
        def fetch(url):
            if code != 200:
                raise HTTPError(url, code, '', {}, None)
            return '{}'
        return fetch
    for code, expected in ((200, False), (403, True), (404, True)):
        monkeypatch.setattr(refresh_home, 'fetch', reply(code))
        assert refresh_home.video_unavailable('abcdefghijk') is expected
    monkeypatch.setattr(refresh_home, 'fetch', reply(429))
    with pytest.raises(HTTPError):
        refresh_home.video_unavailable('abcdefghijk')


@pytest.mark.parametrize('path, value', [
    (('care', 0, 'level'), 'urgent'), (('care', 0, 'go'), ''), (('general', 0, 'u'), 'https://example.org/'),
    (('media', 0, 'v'), 'short'), (('tools', 0, 'u'), 'https://example.org/a.html'), (('tools', 0, 'n'), None),
])
def test_bad_rows_are_rejected(path, value):
    topic = copy.deepcopy(TOPIC_ROWS['stroke'])
    topic[path[0]][path[1]][path[2]] = value
    with pytest.raises(ValueError):
        validate_topic('stroke', topic)
