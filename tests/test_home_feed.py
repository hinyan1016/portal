"""トップの自動更新枠（医学の新着・最近更新した記事・ツールの近道・オフライン版）を検証する。"""
from datetime import date
import json

import pytest

from home_sections import (LATEST_VIDEOS_MARKER, MARKERS, apply, render_home_updates, render_latest_videos,
                           render_medical_news, render_tool_shortcuts)
from scripts.refresh_home import (channel_video_ids, general_tools, latest_videos, lead_summary, medical_news, merge_updates,
                                  newest_first, offline_release, pro_tools, revision_notice, scan_revisions,
                                  split_title, tool_label)

CONFIG = {'medical_news_count': 2, 'medical_categories': ['脳神経内科', '医学情報'], 'new_tool_count': 1,
          'pro_tool_staples': [{'url': 'https://tools.ichisouzo-lab.com/headache.html', 'label': '頭痛鑑別'}],
          'new_handout_count': 1, 'handout_audience_words': ['患者', '一般'],
          'revision_fetch_limit': 2, 'revision_lookback_days': 30, 'revision_notice_window_days': 7}
REL = 'https://github.com/hinyan1016/medical-ddx-tools/releases/'


def feed():
    return {'medical_news': [{'title': '記事 <A>', 'url': 'https://blog.ichisouzo-lab.com/entry/2026/10/21/084039',
                              'date': '2026-10-21', 'audience_label': '医師向け', 'summary': '整理 & 解説。', 'video': 'Qas2OdVQczU'}],
            'pro_tools': [{'url': 'https://tools.ichisouzo-lab.com/headache.html', 'label': '頭痛鑑別'}],
            'general_tools': [{'url': 'https://tools.ichisouzo-lab.com/handouts/x/', 'label': '資料'}],
            'offline': {'version': 'v1.4', 'date': '2026-10-19', 'release_url': REL + 'tag/offline-v1.4',
                        'full': {'url': REL + 'download/offline-v1.4/a.zip', 'size_mb': 100.4, 'text': '332件'},
                        'lite': {'url': REL + 'download/offline-v1.4/b.zip', 'size_mb': 11.8, 'text': '162件'}}}


# ---- 描画 ----------------------------------------------------------------------

def test_render_escapes_and_links_video_only_when_given():
    html = render_medical_news(feed()['medical_news'])
    assert '記事 &lt;A&gt;' in html and '整理 &amp; 解説。' in html
    assert '2026/10/21</time> 公開' in html and '> · 医師向け</span>' in html
    assert 'youtube.com/watch?v=Qas2OdVQczU' in html
    no_video = dict(feed()['medical_news'][0], video='')
    assert 'youtube' not in render_medical_news([no_video])


def test_home_updates_preserve_verified_chronology_and_full_archive():
    rows = [dict(id=str(i), date=f'2026-10-0{i}', title='更新 <確認>', summary='図解 & 説明',
                 url=f'https://blog.ichisouzo-lab.com/entry/2026/09/01/00000{i}',
                 evidence='テスト用の照合記録', public_verified=True) for i in range(1, 7)]
    before = json.dumps(rows, ensure_ascii=False)
    html = render_home_updates(rows)
    assert html.count('<li ') == 3
    assert html.index('2026-10-06') < html.index('2026-10-05') < html.index('2026-10-04')
    assert '2026-10-03' not in html
    assert '&lt;確認&gt;' in html and '&amp;' in html
    assert 'href="article-updates.html"' in html
    assert json.dumps(rows, ensure_ascii=False) == before
    with pytest.raises(ValueError):
        render_home_updates([dict(rows[0], public_verified=False)])


@pytest.mark.parametrize('kw', [dict(url='https://evil.example/entry/1'), dict(url='javascript:alert(1)'),
                                dict(video='"><script>'), dict(date='2026-02-30'), dict(summary='')])
def test_news_rejects_unsafe_or_broken_values(kw):
    with pytest.raises(ValueError):
        render_medical_news([dict(feed()['medical_news'][0], **kw)])


def test_tools_and_offline_reject_foreign_hosts():
    with pytest.raises(ValueError):
        render_tool_shortcuts([{'url': 'https://tools.ichisouzo-lab.com.evil.test/a.html', 'label': 'x'}])
    bad = feed()
    bad['offline']['full']['url'] = 'https://example.com/a.zip'
    with pytest.raises(ValueError):
        apply('\n'.join(MARKERS), bad)


def test_apply_fills_every_marker_once_and_keeps_old_templates():
    out = apply('\n'.join(MARKERS), feed())
    assert '<!--' not in out
    assert '最新版 v1.4（2026年10月19日）' in out and 'ZIP・100.4 MB' in out and 'ZIP・11.8 MB' in out
    assert apply('<p>旧テンプレート</p>', feed()) == '<p>旧テンプレート</p>'
    with pytest.raises(ValueError):
        apply('\n'.join(MARKERS + MARKERS[:1]), feed())


# ---- 医学の新着 ----------------------------------------------------------------

def rss_item(title, path, day, cats, desc):
    cats = ''.join(f'<category>{c}</category>' for c in cats)
    return (f'<item><title>{title}</title><link>https://blog.ichisouzo-lab.com/entry/{path}</link>'
            f'<pubDate>{day}</pubDate>{cats}<description><![CDATA[{desc}]]></description></item>')


def test_medical_news_filters_categories_and_links_only_public_videos():
    lead = '<p class="lead-text">導入の文です。この記事では、検査の考え方を整理します。</p><iframe src="https://www.youtube-nocookie.com/embed/Jyu9wJyQjgI"></iframe>'
    xml = '<rss><channel>' + ''.join([
        rss_item('新しい医学記事【医師向け】', '2026/10/21/090000', 'Wed, 21 Oct 2026 09:00:00 +0900', ['脳神経内科'], lead),
        rss_item('生活の話', '2026/10/21/100000', 'Wed, 21 Oct 2026 10:00:00 +0900', ['生活'], lead),
        rss_item('限定動画の記事', '2026/10/20/090000', 'Tue, 20 Oct 2026 09:00:00 +0900', ['医学情報'],
                 '<p>本文です。</p><iframe src="https://www.youtube.com/embed/-ZNOUEYXVNI"></iframe>'),
        rss_item('古い記事', '2026/10/19/090000', 'Mon, 19 Oct 2026 09:00:00 +0900', ['医学情報'], '<p>古い。</p>'),
    ]) + '</channel></rss>'
    rows = medical_news(xml, CONFIG, {'Jyu9wJyQjgI'})
    assert [r['title'] for r in rows] == ['新しい医学記事', '限定動画の記事']
    assert rows[0]['audience_label'] == '医師向け' and rows[0]['summary'] == 'この記事では、検査の考え方を整理します。'
    assert rows[0]['video'] == 'Jyu9wJyQjgI' and rows[1]['video'] == ''


def test_title_and_summary_helpers():
    assert split_title('A｜B【一般向け】') == ('A｜B', '一般向け')
    assert split_title('A【完全解説】') == ('A', '')
    assert lead_summary('<p>最初の文。次の文。</p>') == '最初の文。'
    long = lead_summary('<p>' + 'あ' * 60 + '、' + 'い' * 60 + '。</p>')
    assert long.endswith('…') and len(long) <= 90
    assert channel_video_ids('<yt:videoId>Qas2OdVQczU</yt:videoId>') == ['Qas2OdVQczU']


# ---- ツールの近道 --------------------------------------------------------------

def test_new_tools_first_then_staples():
    html = ('<a class="tool-card" href="new.html"><div class="tool-name">新しい計算ツール（試用）</div></a>'
            '<a class="tool-card" href="old.html"><div class="tool-name">古いツール</div></a>'
            '<a class="tool-card" href="headache.html"><div class="tool-name">頭痛</div></a>')
    state = {'tools_first_seen': {'https://tools.ichisouzo-lab.com/old.html': '2026-01-01'}}
    rows = pro_tools(html, CONFIG, state, '2026-10-21')
    assert rows == [{'url': 'https://tools.ichisouzo-lab.com/new.html', 'label': '新しい計算'},
                    {'url': 'https://tools.ichisouzo-lab.com/headache.html', 'label': '頭痛鑑別'}]
    assert state['tools_first_seen']['https://tools.ichisouzo-lab.com/new.html'] == '2026-10-21'
    assert tool_label('日常生活自立度 判定支援ツール') == '日常生活自立度 判定支援'


def test_newest_first_keeps_list_order_for_same_day():
    seen = {'a': '2026-10-01', 'b': '2026-10-01', 'c': '2026-10-05'}
    assert newest_first(['a', 'b', 'c'], seen, '2026-10-21') == ['c', 'a', 'b']


def test_general_handouts_only_for_patients_or_public():
    manifest = {'items': [{'slug': 'pro-only', 'title': '医師向け資料', 'audience': '医師向け'},
                          {'slug': 'sleep', 'title': '眠れないとき', 'audience': '患者さん向け'},
                          {'slug': '../evil', 'title': '不正', 'audience': '患者さん向け'}]}
    rows = general_tools(manifest, CONFIG, {}, '2026-10-21')
    assert rows == [{'url': 'https://tools.ichisouzo-lab.com/handouts/sleep/', 'label': '眠れないとき（配布資料）'}]


# ---- オフライン版 --------------------------------------------------------------

def release(tag, body, name='', assets=('ichisouzo-offline-v1.4-20261019.zip', 'ichisouzo-offline-lite-v1.4-20261019.zip')):
    return {'tag_name': tag, 'name': name, 'body': body, 'draft': False, 'prerelease': False,
            'published_at': '2026-10-18T22:37:34Z', 'html_url': REL + 'tag/' + tag,
            'assets': [{'name': a, 'size': 105270281 if 'lite' not in a else 12366374,
                        'browser_download_url': REL + f'download/{tag}/{a}'} for a in assets]}


def test_offline_release_reads_counts_sizes_and_stated_date():
    body = '# オフライン版 v1.4 — 2026-10-19（日本時間）\n通常版332件（ツール57・症状チェッカー29・ハンドアウト76・図解170）、軽量版162件。'
    data = json.dumps([release('v2-tools', 'x'), release('offline-v1.4', body)])
    off = offline_release(data)
    assert off['version'] == 'v1.4' and off['date'] == '2026-10-19'
    assert off['full']['size_mb'] == 100.4 and off['lite']['size_mb'] == 11.8
    assert off['full']['text'] == '332件：ツール57・症状チェッカー29・ハンドアウト76（HTMLと印刷用PDF）・図解170'
    assert off['lite']['text'] == '162件：ツール57・症状チェッカー29・ハンドアウト76（HTML）。容量の制限が厳しい環境向け'


def test_offline_release_table_format_and_unknown_counts():
    table = '| **通常版** | 84 MB | 322件（ツール55・症状チェッカー29・ハンドアウトHTML74＋PDF74・図解164） |\n| **軽量版** | 6 MB | 158件（ツール55・症状チェッカー29・ハンドアウトHTML74） |'
    off = offline_release(json.dumps([release('offline-v1.3', table)]))
    assert off['date'] == '2026-10-19'  # 本文に日付が無ければ公開日時（日本時間）
    assert off['full']['text'].startswith('322件：ツール55') and off['lite']['text'].startswith('158件：ツール55')
    plain = offline_release(json.dumps([release('offline-v1.5', '説明のみ')]))
    assert '件' not in plain['full']['text']
    with pytest.raises(RuntimeError):
        offline_release(json.dumps([release('offline-v1.6', 'x', assets=('other.zip',))]))


def test_offline_release_picks_highest_version_not_api_order():
    # API が v1.9 を v1.10 より先に返しても、v1.10 を選ぶ（2026-12-11 の事例）
    data = json.dumps([release('offline-v1.9', 'x'), release('offline-v1.10', 'y'), release('offline-v1.8', 'z')])
    assert offline_release(data)['version'] == 'v1.10'


# ---- 最近更新した記事 ----------------------------------------------------------

def page(body, title='記事の題名'):
    return (f'<h1 class="entry-title"><a href="#" class="entry-title-link bookmark">{title}</a></h1>'
            f'<div class="entry-content hatenablog-entry">{body}</div><footer class="entry-footer">'
            '<p>2026年10月20日更新：フッターは見ない</p></footer>')


def test_revision_notice_formats():
    pub, mod = date(2025, 10, 8), date(2026, 10, 15)
    hit = revision_notice(page('<p><strong>2026年10月15日更新：</strong></p><p>挿絵を更新しました。次の文。</p>'), pub, mod, 7)
    assert hit[0] == date(2026, 10, 15) and hit[1] == '挿絵を更新しました。次の文。'
    poems = revision_notice(page('<p>最終確認・改訂日：2026年10月14日（一次文献18件に基づく全面監修を実施）</p>'), pub, mod, 7)
    assert poems[:2] == (date(2026, 10, 14), '一次文献18件に基づく全面監修を実施')
    latest = revision_notice(page('<p>2026年10月9日追記：古い</p><p>【2026年10月12日更新】新しい</p>'), pub, mod, 7)
    assert latest[:2] == (date(2026, 10, 12), '新しい')
    heading_plus_body = revision_notice(
        page('<p><strong>2026年10月14日追記：国内発売・薬価収載</strong></p><p>薬価収載に伴い価格一覧を追記しました。</p>'),
        pub, mod, 7)
    assert heading_plus_body[:2] == (date(2026, 10, 14), '国内発売・薬価収載：薬価収載に伴い価格一覧を追記しました。')


BODY = 'アバコパンの新規投与は差し控えます。'


@pytest.mark.parametrize('opener, closer', ['【】', '［］', '[]', '（）', '()'])
@pytest.mark.parametrize('separator', ['・', '：', ':', '、', ' ', '　', ''])
def test_revision_notice_keeps_bracket_around_label_after_date(opener, closer, separator):
    line = f'{opener}2026年10月14日更新{separator}重要安全情報{closer}{BODY}'
    hit = revision_notice(page(f'<p>{line}</p>'), date(2025, 10, 8), date(2026, 10, 15), 7)
    assert hit[:2] == (date(2026, 10, 14), f'{opener}重要安全情報{closer}{BODY}')


@pytest.mark.parametrize('line, summary', [
    # 日付だけを囲むかっこは、今までどおり日付と一緒に外す
    (f'【2026年10月12日追記】{BODY}', BODY),
    (f'（2026年10月12日更新）：{BODY}', BODY),
    (f'2026年10月12日更新：{BODY}', BODY),
    ('改訂日：2026年10月12日（文献18件を見直しました。）', '文献18件を見直しました。'),
    # 本文の側にある別のかっこは変えない
    (f'【2026年10月12日追記】【重要】{BODY}', f'【重要】{BODY}'),
    (f'【2026年10月12日追記】警告【重要】{BODY}', f'警告【重要】{BODY}'),
    (f'2026年10月12日更新：【重要】{BODY}', f'【重要】{BODY}'),
    (f'2026年10月12日更新：警告【重要】{BODY}', f'警告【重要】{BODY}'),
    (f'【2026年10月12日更新・重要】警告【注意】{BODY}', f'【重要】警告【注意】{BODY}'),
    ('（2026年10月12日更新・重要）投与は差し控えます（新規のみ）', '（重要）投与は差し控えます（新規のみ）'),
    (f'【2026年10月12日更新・警告【重要】あり】{BODY}', f'【警告【重要】あり】{BODY}'),
    # 見出しの外にある記号と、改訂日の形
    (f'■【2026年10月12日更新・重要】{BODY}', f'【重要】{BODY}'),
    (f'【改訂日：2026年10月12日・重要】{BODY}', f'【重要】{BODY}'),
    (f'【改訂日：2026年10月12日】{BODY}', BODY),
    (f'【2026年10月12日更新・重要】：{BODY}', f'【重要】{BODY}'),
    # 告知の全体を囲むかっこは、両方とも外す
    ('（2026年10月12日更新：挿絵（図2）を直しました。）', '挿絵（図2）を直しました。'),
    ('【2026年10月12日更新：挿絵を直しました。】', '挿絵を直しました。'),
])
def test_revision_notice_bracket_edges(line, summary):
    hit = revision_notice(page(f'<p>{line}</p>'), date(2025, 10, 8), date(2026, 10, 15), 7)
    assert hit[:2] == (date(2026, 10, 12), summary)


def test_revision_notice_bracket_heading_joins_next_paragraph():
    hit = revision_notice(page(f'<p>【2026年10月12日更新・重要安全情報】</p><p>{BODY}</p>'),
                          date(2025, 10, 8), date(2026, 10, 15), 7)
    assert hit[1] == f'重要安全情報：{BODY}'


@pytest.mark.parametrize('line, summary', [
    # 日付の直後の「。」は区切りとして外し、本文中の「。」は残す
    (f'2026年10月12日更新。{BODY}次の文。', f'{BODY}次の文。'),
    (f'2026年10月12日改訂しました。{BODY}', BODY),
    (f'（2026年10月12日更新）。{BODY}', BODY),
    (f'【2026年10月12日更新。重要】{BODY}', f'【重要】{BODY}'),
    # 「改訂指示」「更新情報」など、ひと続きの語は途中で切らない
    (f'2026年10月12日改訂指示（配合剤も含む）：{BODY}', f'改訂指示（配合剤も含む）：{BODY}'),
    (f'2026年10月12日更新情報：{BODY}', f'更新情報：{BODY}'),
    (f'2026年10月12日に改訂版を公開しました。{BODY}', f'改訂版を公開しました。{BODY}'),
    (f'2026年10月12日改訂案／{BODY}', f'改訂案／{BODY}'),
    (f'2026年10月12日追記事項：{BODY}', f'追記事項：{BODY}'),
    (f'2026年10月12日更新内容：{BODY}', f'更新内容：{BODY}'),
    (f'【2026年10月12日改訂指示】{BODY}', f'【改訂指示】{BODY}'),
    # 今までどおり
    (f'2026年10月12日改訂：{BODY}', BODY),
    (f'2026年10月12日更新：{BODY}', BODY),
    (f'2026年10月12日更新しました：{BODY}', BODY),
    ('2026年10月12日更新：情報を追加しました。', '情報を追加しました。'),
    ('2026年10月12日更新 情報を追加しました。', '情報を追加しました。'),
    ('【2026年10月12日改訂】指示の要点を直しました。', '指示の要点を直しました。'),
])
def test_revision_notice_period_and_compound_words(line, summary):
    hit = revision_notice(page(f'<p>{line}</p>'), date(2025, 10, 8), date(2026, 10, 15), 7)
    assert hit[:2] == (date(2026, 10, 12), summary)


def test_revision_notice_period_or_compound_heading_uses_next_paragraph():
    pub, mod = date(2025, 10, 8), date(2026, 10, 15)
    only_date = revision_notice(page(f'<p>2026年10月12日更新。</p><p>{BODY}</p>'), pub, mod, 7)
    assert only_date[1] == BODY
    heading = revision_notice(page(f'<p>2026年10月12日改訂指示（配合剤も含む）</p><p>{BODY}</p>'), pub, mod, 7)
    assert heading[1] == f'改訂指示（配合剤も含む）：{BODY}'


def ref(text, n=1):
    return f'<a href="#ref{n}">{text}</a>'


def notice_text(body):
    return revision_notice(page(f'<p>2026年10月12日更新：{body}</p>'), date(2025, 10, 8), date(2026, 10, 15), 7)[1]


@pytest.mark.parametrize('body, summary', [
    # 文献欄へのリンクが付いた上付きの番号（前の文字を問わない）
    (f'薬を見直しました。<sup>{ref("[1]")}</sup>', '薬を見直しました。'),
    (f'薬を見直しました<sup>{ref("1")}</sup>。次の文。', '薬を見直しました。次の文。'),
    (f'薬を見直しました<sup>{ref("5")},{ref("6", 6)}</sup>。', '薬を見直しました。'),
    (f'薬を見直しました。<sup>{ref("[1]")} {ref("[4]", 4)} {ref("[6]", 6)}</sup>次の文。', '薬を見直しました。次の文。'),
    (f'薬を見直しました<sup>[{ref("2")}, {ref("4")}]</sup>。', '薬を見直しました。'),
    (f'薬を見直しました<sup>{ref("[26]")}–{ref("[29]")}</sup>。', '薬を見直しました。'),
    (f'薬を見直しました<sup>{ref("［1］")}{ref("［2］")}</sup>。', '薬を見直しました。'),
    (f'負担は決まりません。<sup>{ref("〔1、2、3〕")}</sup>', '負担は決まりません。'),
    (f'低下がみられた<sup>{ref("1)")}</sup>（外国人データ）。', '低下がみられた（外国人データ）。'),
    (f'薬を見直しました<a href="#ref1"><sup>1</sup></a>。', '薬を見直しました。'),
    (f'薬を見直しました<sup>{ref("1")}</sup>,<sup>{ref("3")}</sup>。', '薬を見直しました。'),
    (f'Rome IV<sup>{ref("1")}</sup>の基準と10<sup>9</sup>/Lを直しました。', 'Rome IVの基準と109/Lを直しました。'),
    # リンクのない上付きの番号
    ('基準を直しました<sup>1,2</sup>。', '基準を直しました。'),
    ('基準を直しました<sup>1</sup>。', '基準を直しました。'),
    ('基準を直しました。<sup>3</sup>次の文。', '基準を直しました。次の文。'),
    ('SPICE 2018<sup>[8]</sup>、添付文書<sup>[11]</sup>を直しました。', 'SPICE 2018、添付文書を直しました。'),
    ('段階的に強化されています<sup>3)</sup>。', '段階的に強化されています。'),
    # 上付きでない角かっこの番号
    ('薬が変わります。[1][2]', '薬が変わります。'),
    ('薬が変わります [1] [2]。次の文。', '薬が変わります。次の文。'),
    ('薬が変わります[1,2]。', '薬が変わります。'),
    ('薬が変わります。[1-3]', '薬が変わります。'),
    ('薬が変わります。[1,2,6–8]次の文。', '薬が変わります。次の文。'),
    ('薬が変わります［1］。［2、3］', '薬が変わります。'),
    ('CHANCE試験[1]の記載を直しました。', 'CHANCE試験の記載を直しました。'),
])
def test_revision_notice_drops_reference_numbers(body, summary):
    assert notice_text(body) == summary


@pytest.mark.parametrize('body, summary', [
    # 単位・指数・同位体・化学式
    ('血小板10<sup>9</sup>/Lと体表面積1.73 m<sup>2</sup>を直しました。', '血小板109/Lと体表面積1.73 m2を直しました。'),
    ('ABCD<sup>2</sup>スコアとCa<sup>2+</sup>、10<sup>-3</sup>を直しました。', 'ABCD2スコアとCa2+、10-3を直しました。'),
    ('体重÷身長（m）<sup>2</sup>と身長<sup>2</sup>を直しました。', '体重÷身長（m）2と身長2を直しました。'),
    ('全身CTおよび<sup>18</sup>F-FDG PETの<sup>123</sup>ヨウ素、の<sup>14</sup>炭素を直しました。',
     '全身CTおよび18F-FDG PETの123ヨウ素、の14炭素を直しました。'),
    ('100 cm²とI²=68%、Lecanemab<sup>®</sup>、用量<sup>注1)</sup>を直しました。',
     '100 cm²とI²=68%、Lecanemab®、用量注1)を直しました。'),
    ('benzo[1,4]diazepineと[18]F-FDGを直しました。', 'benzo[1,4]diazepineと[18]F-FDGを直しました。'),
    # 統計の値・範囲・年・人数
    ('平均［SD］は71［26］（39人）でした。', '平均［SD］は71［26］（39人）でした。'),
    ('中央値3［2–4］、年齢72歳 [65–80]、25 kg/m² [23–27]でした。', '中央値3［2–4］、年齢72歳 [65–80]、25 kg/m² [23–27]でした。'),
    ('中央値[2-4]、mRS [0-2]、20例中15例［75%］でした。', '中央値[2-4]、mRS [0-2]、20例中15例［75%］でした。'),
    ('ガイドライン[2021]と対象は[20]例でした。', 'ガイドライン[2021]と対象は[20]例でした。'),
    # かっこの注記と、番号そのものを話題にした文
    ('添付文書［2026年7月改訂］と指針［改訂2025］を反映しました。', '添付文書［2026年7月改訂］と指針［改訂2025］を反映しました。'),
    ('【重要安全情報】投与は差し控えます。', '【重要安全情報】投与は差し控えます。'),
    ('文献[3]と参考文献の[12]を差し替えました。', '文献[3]と参考文献の[12]を差し替えました。'),
    ('[1]発熱、[2]頭痛を足しました。', '[1]発熱、[2]頭痛を足しました。'),
    ('対照が違います（[10]と[11]は別の試験）。', '対照が違います（[10]と[11]は別の試験）。'),
    ('見直しました。[6]は小児の資料です。本文中の[1]～[39]は通し番号です。',
     '見直しました。[6]は小児の資料です。本文中の[1]～[39]は通し番号です。'),
    ('新たに[12]を追加しました。', '新たに[12]を追加しました。'),
])
def test_revision_notice_keeps_numbers_that_are_not_references(body, summary):
    assert notice_text(body) == summary


def test_revision_notice_reference_numbers_do_not_change_the_rest():
    pub, mod = date(2025, 10, 8), date(2026, 10, 15)
    # 記録用の行は原文のまま。要約は、番号が初めから無い記事と同じになる
    day, summary, line = revision_notice(page(f'<p>2026年10月12日更新。{BODY}<sup>{ref("[1]")}</sup></p>'), pub, mod, 7)
    assert (day, summary, line) == (date(2026, 10, 12), BODY, f'2026年10月12日更新。{BODY}[1]')
    sentence = '治療の流れと注意点を、' * 20
    cited = revision_notice(page(f'<p>2026年10月12日更新：薬です。[1]{sentence}</p>'), pub, mod, 7)
    plain = revision_notice(page(f'<p>2026年10月12日更新：薬です。{sentence}</p>'), pub, mod, 7)
    assert cited[1] == plain[1] and plain[1].endswith('…')
    # 見出しの次の段落にも効き、番号だけの段落は要約にしない
    heading = revision_notice(page(f'<p>2026年10月12日更新[2]</p><p><sup>{ref("[1]")}</sup></p><p>{BODY}[3]</p>'), pub, mod, 7)
    assert heading[1] == BODY


@pytest.mark.parametrize('body', [
    '<p>2026年10月1日改訂の電子添文では用量が変わりました。</p>',  # 行頭でない・「〜の」は告知ではない
    '<p>本文の中で 2026年10月15日更新：と書いただけ</p>',
    '<p>2025年10月9日更新：公開直後の修正</p>',  # 公開日から2日未満
    '<p>2026年9月1日更新：今回の更新から遠い古い告知</p>',  # lastmod から7日より前
    '<p>最終確認日：2026年10月15日</p>',  # 確認日は改訂ではない
])
def test_revision_notice_rejects_non_revisions(body):
    assert revision_notice(page(body), date(2025, 10, 8), date(2026, 10, 15), 7) is None


def sitemap_index(mod):
    return ('<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap>'
            f'<loc>https://blog.ichisouzo-lab.com/sitemap_periodical.xml?year=2025&amp;month=10</loc><lastmod>{mod}</lastmod>'
            '</sitemap></sitemapindex>')


def urlset(rows):
    return ('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + ''.join(f'<url><loc>{u}</loc><lastmod>{m}</lastmod></url>' for u, m in rows) + '</urlset>')


def test_scan_revisions_uses_watermark_limit_and_pending():
    e = 'https://blog.ichisouzo-lab.com/entry/2025/10/0{}/000000'
    rows = [(e.format(1), '2026-10-15T10:00:00+09:00'), (e.format(2), '2026-10-16T10:00:00+09:00'),
            (e.format(3), '2026-10-17T10:00:00+09:00'), (e.format(4), '2026-10-01T10:00:00+09:00'),
            ('https://blog.ichisouzo-lab.com/entry/2026/10/16/000000', '2026-10-16T12:00:00+09:00')]  # 新着は対象外
    fetched = []

    def fetcher(url):
        if 'sitemap' in url:
            return urlset(rows)
        fetched.append(url)
        return page('<p>2026年10月16日更新：内容を見直しました。</p>') if url == e.format(2) else page('<p>本文</p>')

    state = {'revisions': {'watermark': '2026-10-10T00:00:00+09:00'}}
    found = scan_revisions(sitemap_index('2026-10-17T10:00:00+09:00'), state, CONFIG, fetcher, date(2026, 10, 21), sleep=0)
    assert fetched == [e.format(3), e.format(2)]  # 新しい順に上限2件
    assert [f['url'] for f in found] == [e.format(2)] and found[0]['source'] == 'auto' and found[0]['public_verified']
    assert list(state['revisions']['pending']) == [e.format(1)]
    assert state['revisions']['watermark'] == '2026-10-17T10:00:00+09:00'
    # サイトマップが変わらなければ読み直さず、残りだけを取得する。
    fetched.clear()
    scan_revisions(sitemap_index('2026-10-17T10:00:00+09:00'), state, CONFIG, fetcher, date(2026, 10, 21), sleep=0)
    assert fetched == [e.format(1)] and state['revisions']['pending'] == {}


def test_merge_updates_keeps_manual_rows_and_skips_older_or_same_revisions():
    manual = {'id': 'm', 'date': '2026-10-15', 'url': 'https://blog.ichisouzo-lab.com/entry/a', 'title': '手', 'summary': 's',
              'public_verified': True, 'evidence': '手で確認'}
    rows = [manual]
    same = dict(manual, id='auto-1', source='auto')
    newer = dict(manual, id='auto-2', date='2026-10-20', source='auto')
    assert merge_updates(rows, [same, newer]) == [newer]
    assert rows[0] is manual and len(rows) == 2
    assert merge_updates(rows, [newer]) == []


# ---- 最新の解説動画 --------------------------------------------------------------

def channel_feed(*entries):
    body = ''.join(f'<entry><yt:videoId>{vid}</yt:videoId><title>{title}</title><published>{when}</published></entry>'
                   for vid, title, when in entries)
    return ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" '
            'xmlns="http://www.w3.org/2005/Atom"><title>チャンネル</title>' + body + '</feed>')


def test_latest_videos_reads_newest_three_and_uses_japan_date():
    xml = channel_feed(('aaaaaaaaaa1', '古い動画', '2026-11-01T03:00:00+00:00'),
                       ('bbbbbbbbbb2', '題名 &amp;amp; 記号', '2026-11-09T06:55:59+00:00'),
                       ('cccccccccc3', '夜の公開', '2026-11-08T15:30:00+00:00'),  # 日本時間では翌9日
                       ('dddddddddd4', 'さらに古い動画', '2026-10-20T00:00:00+00:00'),
                       ('short', 'IDが短い', '2026-11-10T00:00:00+00:00'),
                       ('eeeeeeeeee5', '日付なし', ''))
    rows = latest_videos(xml)
    assert [row['id'] for row in rows] == ['bbbbbbbbbb2', 'cccccccccc3', 'aaaaaaaaaa1']
    assert rows[0] == {'id': 'bbbbbbbbbb2', 'title': '題名 & 記号', 'date': '2026-11-09'}
    assert rows[1]['date'] == '2026-11-09'
    assert len(latest_videos(xml, count=2)) == 2 and latest_videos(channel_feed()) == []


def test_latest_videos_shelf_links_to_youtube_and_escapes_titles():
    rows = [{'id': 'QaEDRXhejGo', 'title': '鑑別 <b> & "評価"', 'date': '2026-11-09'},
            {'id': 'Gc7XyzuuBcg', 'title': '二本目', 'date': '2026-11-09'},
            {'id': 'vWNujlWhtzA', 'title': '三本目', 'date': '2026-11-08'},
            {'id': 'aaaaaaaaaa1', 'title': '四本目は出さない', 'date': '2026-11-01'}]
    html = render_latest_videos(rows)
    assert html.count('class="home-video"') == 3 and '四本目' not in html
    assert 'href="https://www.youtube.com/watch?v=QaEDRXhejGo"' in html
    assert 'src="https://i.ytimg.com/vi/QaEDRXhejGo/mqdefault.jpg"' in html and 'loading="lazy"' in html
    assert '鑑別 &lt;b&gt; &amp; &quot;評価&quot;をYouTubeで見る' in html and '<b>' not in html
    assert '<time datetime="2026-11-09">2026/11/09 公開</time>' in html
    assert 'target=' not in html and 'onclick' not in html
    assert render_latest_videos(None) == '' and render_latest_videos([]) == ''
    for bad in ({'id': 'x" onload="y', 'title': '題', 'date': '2026-11-09'}, {'id': 'QaEDRXhejGo', 'title': '', 'date': '2026-11-09'},
                {'id': 'QaEDRXhejGo', 'title': '題', 'date': '11/09'}, 'QaEDRXhejGo'):
        with pytest.raises(ValueError):
            render_latest_videos([bad])


def test_latest_videos_marker_is_optional_and_must_be_single():
    page = '\n'.join(MARKERS + (LATEST_VIDEOS_MARKER,))
    rows = [{'id': 'QaEDRXhejGo', 'title': '一本目', 'date': '2026-11-09'}]
    out = apply(page, dict(feed(), latest_videos=rows))
    assert LATEST_VIDEOS_MARKER not in out and out.count('class="home-video"') == 1
    # データがまだ無くても、目印だけを消してビルドを止めない。
    assert LATEST_VIDEOS_MARKER not in apply(page, feed()) and 'home-video' not in apply(page, feed())
    # 目印が無い旧テンプレートには何も足さない。
    assert 'home-video' not in apply('\n'.join(MARKERS), dict(feed(), latest_videos=rows))
    with pytest.raises(ValueError):
        apply(page + LATEST_VIDEOS_MARKER, dict(feed(), latest_videos=rows))
