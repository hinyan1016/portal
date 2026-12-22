"""公開するファイルだけを配置する。制作記録やテストは配信しない。"""
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FILES = ['article-updates.html', 'article-updates.css', 'article-updates-widget.js', 'blog-home-stage5.css', 'blog-home-stage5.js', 'index.html', 'styles.css', 'app.js', 'comment.html', 'guide.html', 'headache.html', 'dementia.html', 'epilepsy.html', 'parkinson.html', 'stroke.html', 'vertigo.html', 'numbness.html', 'sleep.html', 'medical-ai.html', 'search-index.json', 'catalog-meta.json', 'stats.json', 'CNAME',
         # 検索エンジン向けの案内と、SVGアイコンを読めないブラウザ用のアイコン。
         'robots.txt', 'sitemap.xml', 'favicon.ico', 'blog-topic-search.js']

# アクセス計測の読み込みタグ。公開用の _site/ にだけ入れ、手元のHTMLには書き込まない。
ANALYTICS_TAG = '<script defer src="/assets/analytics.js?v=20261222b"></script>'

def add_analytics(html):
    """ページの題名の直後に計測タグを1回だけ入れる（更新履歴のページは </head> を省いている）。"""
    if ANALYTICS_TAG in html:
        return html
    if '</title>' not in html:
        raise ValueError('計測タグを入れる場所がありません')
    return html.replace('</title>', '</title>\n' + ANALYTICS_TAG, 1)

def main():
    subprocess.run([sys.executable, str(ROOT / 'build_portal.py')], check=True)
    out = ROOT / '_site'
    out.mkdir(exist_ok=True)
    for name in FILES:
        shutil.copyfile(ROOT / name, out / name)
        if name.endswith('.html'):
            page = (out / name).read_bytes().decode('utf-8')
            (out / name).write_bytes(add_analytics(page).encode('utf-8'))
    shutil.copytree(ROOT / 'assets', out / 'assets', dirs_exist_ok=True)
    # カード用の軽量サムネイル。元画像の照合記録（sources.json）は配信しない。
    shutil.copytree(ROOT / 'thumbs', out / 'thumbs', dirs_exist_ok=True, ignore=shutil.ignore_patterns('*.json'))
    # ブログトップの記事カード用。カタログから毎回作るので、リポジトリには置かない。
    sys.path.insert(0, str(ROOT / 'scripts'))
    import blog_topic_index
    blog_topic_index.write(out / 'blog-topic-index.json', ROOT)
    try:
        import blog_thumbs
        count = blog_thumbs.write(out / 'blog-thumbs.json')
        print('blog-thumbs.json:', count, 'entries')
        if count < 100:  # カタログの形が変わった疑い。ブログは、はてなの画像で表示される
            print('WARNING: blog-thumbs.json has only', count, 'entries')
    except Exception as exc:  # 対応表が作れなくてもポータルの公開は止めない（ブログは、はてなの画像で表示する）
        print('WARNING: blog-thumbs.json was not built:', exc)
    try:
        import blog_home_feed
        feed_media = blog_home_feed.write(out / 'blog-home-feed.json')
        print('blog-home-feed.json:', feed_media, 'media entries')
    except Exception as exc:  # 第5段フィード失敗でもポータル公開自体は止めない
        print('WARNING: blog-home-feed.json was not built:', exc)
    (out / '.nojekyll').touch()
    print('Staged public site in', out)

if __name__ == '__main__':
    main()
