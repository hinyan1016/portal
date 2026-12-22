from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from home_sections import WEEKLY_FEATURE_MARKER
from weekly_feature import (load_features, oembed_url, render_feature, select_feature, update_feature_history,
                            validate_entry, watch_url)
from weekly_picks import week_start

ROOT = Path(__file__).resolve().parents[1]
MONDAY = date(2026, 12, 21)


def entry(i, **extra):
    return {'id': f'topic-{i}', 'title': ['主題', f'その{i}'], 'lead': '説明です。', 'duration': '3分05秒',
            'article': f'https://blog.ichisouzo-lab.com/entry/2026/09/{i + 1:02d}/000000', 'video': f'video{i:06d}',
            'figure': f'https://tools.ichisouzo-lab.com/infographics/topic-{i}/', **extra}


def catalog(rows):
    out = []
    for r in rows:
        out += [{'k': '記事', 'u': r['article']}, {'k': '動画', 'u': watch_url(r['video']), 'group': r['article']},
                {'k': '図解', 'u': r['figure'], 'group': r['article']}]
    return out


def choose(rows, previous=None, history=None, today=MONDAY, available=lambda _u: True, cat=None):
    return select_feature(rows, catalog(rows) if cat is None else cat, previous, history, today, available)


def test_stays_within_the_week_and_goes_round_every_topic_before_repeating():
    rows = [entry(i) for i in range(4)]
    previous, history, seen = None, [], []
    for week in range(9):
        monday = MONDAY + timedelta(weeks=week)
        first = choose(rows, previous, history, monday)
        history = update_feature_history(history, first)
        assert choose(rows, first, history, monday + timedelta(days=6)) == first
        previous = first
        seen.append(first['id'])
    assert seen[:4] == ['topic-0', 'topic-1', 'topic-2', 'topic-3'] and seen[4:8] == seen[:4]
    assert all(a != b for a, b in zip(seen, seen[1:]))


def test_changes_at_midnight_on_monday_in_japan():
    rows = [entry(0), entry(1)]
    first = choose(rows)
    history = update_feature_history([], first)
    jst = timezone(timedelta(hours=9))
    assert choose(rows, first, history, datetime(2026, 12, 27, 23, 59, tzinfo=jst))['id'] == 'topic-0'
    assert choose(rows, first, history, datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc))['id'] == 'topic-1'


def test_new_topic_comes_first_and_text_fix_applies_within_the_week():
    rows = [entry(0), entry(1)]
    history = [{'week': '2026-12-14', 'id': 'topic-0'}, {'week': '2026-12-07', 'id': 'topic-1'}]
    assert choose(rows, {'week': '2026-12-14', 'id': 'topic-0'}, history)['id'] == 'topic-1'
    rows.append(entry(2))
    picked = choose(rows, {'week': '2026-12-14', 'id': 'topic-0'}, history)
    assert picked['id'] == 'topic-2'
    rows[2]['lead'] = '直した説明です。'
    assert choose(rows, picked, history)['lead'] == '直した説明です。'


def test_skips_missing_or_private_material_even_in_the_same_week():
    rows = [entry(0), entry(1), entry(2)]
    for lost in (rows[0]['article'], watch_url(rows[0]['video']), rows[0]['figure']):
        cat = [x for x in catalog(rows) if x['u'] != lost]
        assert choose(rows, {'week': '2026-12-21', 'id': 'topic-0'}, cat=cat)['id'] == 'topic-1'
    blocked = {oembed_url(rows[0]['video']), rows[1]['article']}
    assert choose(rows, available=lambda u: u not in blocked)['id'] == 'topic-2'
    with pytest.raises(ValueError):
        choose(rows, available=lambda _u: False)  # 前回の特集を残すため、選ばずに失敗させる
    with pytest.raises(ValueError):
        choose(rows, cat=[])


@pytest.mark.parametrize('change', [
    {'article': 'https://example.com/'}, {'figure': 'http://tools.ichisouzo-lab.com/infographics/a/'},
    {'video': 'x'}, {'duration': '3:05'}, {'title': []}, {'title': 'ひと続き'}, {'lead': ' '}, {'image': '../a.webp'}, {'id': 'A b'}])
def test_rejects_unexpected_values(change):
    with pytest.raises(ValueError):
        validate_entry(entry(0, **change))


def test_render_escapes_text_and_falls_back_to_the_video_image():
    html = render_feature({'week': '2026-12-21', **entry(0, title=['<b>', 'A&B'], image='assets/not-found-x.webp')})
    assert '<b>' not in html and '&lt;b&gt;<br class="tg-wide-only">A&amp;B' in html
    assert 'src="https://i.ytimg.com/vi_webp/video000000/maxresdefault.webp"' in html
    assert html.count('data-track') == 4 and 'id="feature-title"' in html


def test_published_list_matches_the_catalog_and_the_page():
    rows = load_features(ROOT / 'features.json')
    cat = json.loads((ROOT / 'search-index.json').read_text(encoding='utf-8'))
    feed = json.loads((ROOT / 'home-feed.json').read_text(encoding='utf-8'))
    assert len(rows) >= 6
    for row in rows:
        assert choose([row], cat=cat)['id'] == row['id']
        assert not row.get('image') or (ROOT / row['image']).is_file()
    current = feed['weekly_feature']
    assert current['id'] in {row['id'] for row in rows} and current['week'] == week_start(date.fromisoformat(current['week']))
    assert (ROOT / 'src/index.html').read_text(encoding='utf-8').count(WEEKLY_FEATURE_MARKER) == 1
    page = (ROOT / 'index.html').read_text(encoding='utf-8')
    assert WEEKLY_FEATURE_MARKER not in page and f'data-feature="{current["id"]}"' in page


def test_order_of_the_home_page():
    page = (ROOT / 'index.html').read_text(encoding='utf-8')
    order = [page.index(f'id="{name}"') for name in
             ('routes', 'themes', 'feature', 'medical-news', 'videos', 'popular', 'library', 'columns', 'kyoto-sky', 'about')]
    assert order == sorted(order)
    assert '<iframe' not in page  # 3D地図は別タブで開き、トップでは読み込まない
