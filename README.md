# 医知創造ラボ ポータル

公開サイト: https://ichisouzo-lab.com/ （GitHub Pages）

## 構成

- `src/index.html`：トップページの正本。`build_portal.py` で `index.html` に反映。
- `assets/lumen-base.css`：全ページに共通する色・書体・ヘッダー・花の棚・フッター・ダークモード。`assets/lumen.css`：トップだけの見た目。`assets/lumen-pages.css`・`assets/lumen-pages.js`：トップ以外の12ページの見た目と動き。
- `lumen_pages.py`：トップ以外の12ページに共通する枠（ヘッダー・冒頭の花・ほかのテーマの棚・フッター・SNS共有の設定）。詳しくは下の「2026-12-24　ほかのページの見た目をトップにそろえる」。
- `assets/lumen-ui.js`・`assets/lumen-scene.js`・`assets/lumen-sound.js`：トップの冒頭の操作・光の場面（WebGL2）・音（WebAudio）。詳しくは下の「2026-12-23　トップの見た目を全面刷新」。
- `guide.html`：目的別の使い方と保存機能の案内。
- `app.js`：横断検索、読者・形式・テーマ絞り込み、並べ替え、保存、閲覧履歴、検索条件共有。
- `search-index.json`：公開コンテンツのカタログ。記事・図解・動画・スライド・ツール。
- `scripts/refresh_catalog.py`：公開RSS・サイトマップ・図解/スライドマニフェスト・公開ツール一覧から更新。
- `scripts/build_thumbs.py`：図解カード用の軽量サムネイル `thumbs/<slug>.webp`（16:9・幅800px以下）を作る。元画像の大きさを `thumbs/sources.json` に記録し、変わった図解だけ作り直す。
- `scripts/article_images.py`：記事カードの画像。ブログのアーカイブ一覧に載るアイキャッチ（本文の先頭画像。多くはインフォグラフィック）の上部を16:9で切り出し、`thumbs/articles/<記事の日時>.webp`（幅640px）にする。アイキャッチが診断支援ツールの図解なら `thumbs/<slug>.webp` を流用する。対応表は `scripts/article_images.json`。定期実行では一覧の1ページ目と巡回中の1ページだけを読み、全ページを約2週間で1周する。全件を読み直すときは `--all`。
- `scripts/build_brand_images.py`：SNS共有画像 `assets/share/*.jpg`（トップ用1枚とテーマ別9枚）とアイコンを書き出す。デザインを変えたときだけ手元で実行。1枚だけなら `--only stroke`。
- `scripts/series_metadata.json`：公開本文などで確認したシリーズの回番号。日次更新でも保持する。
- `scripts/stage_site.py`：公開用ファイルだけを `_site/` に配置。あわせて `scripts/blog_thumbs.py` で `blog-thumbs.json`（ブログトップの記事カード用。記事の日時→軽量サムネイルの対応表）をカタログから作る。リポジトリには置かず、公開のたびに作り直す（2026-11-14〜。ブログ側の使い方は `medical-content/blog/hatena-homepage-20261114/README.md`）。

## 制作・確認

PowerShellでは最初に `$env:PYTHONIOENCODING='utf-8'` を設定。

```powershell
python scripts/build_thumbs.py --tools-dir ../medical-ddx-tools
python scripts/refresh_catalog.py
python build_portal.py
python -m http.server 4189 --bind 127.0.0.1
```

`--tools-dir` は省略可。公開版と同じ大きさのローカル画像だけを流用し、ほかは公開URLから取得する。
`build_portal.py` は明朝見出しに使う文字をページごとに集め、Webフォントの読み込みURL（`text=`）を書き換える。

ブラウザーで http://127.0.0.1:4189/ を開く。

ローカルに記事メタデータがある場合は `refresh_catalog.py --corpus <corpus_cache.json>` で補完できる。
**公開サイトマップに含まれ、draftでない記事だけ**を取り込む。本文・編集URL・Entry IDは出力しない。
通常のHTMLビルドは検索カタログを保持する。旧フォルダ走査による形式への書き戻しを行わない。

## 機能・データの扱い

- 対象読者は公開記事のカテゴリー・明示的な対象者表記、資料の対象者・タグで判定。資料に表示がない場合は、同じ公開記事の読者区分を継承する。未分類は「読者区分なし」とし、一般向け/医療従事者向けの絞り込みに混ぜない。
- `refresh_catalog.py --complete-audience` は未分類記事の公開ヘッダーを追加確認する任意の補完処理。通常の日次更新は補完済みの区分と根拠を保持する。明示されていない読者区分を自動で推測しない。明記のない記事は、仕分けの一覧 `scripts/audience_reviewed.json` で決める（2026-12-22）。
- 検索はタイトル・タグのAND検索。全角/半角・英字大小文字に加え、「もの忘れ／物忘れ」などの表記ゆれと一部の薬剤略語を対応させる。本文全文はブログ側の検索へ案内。
- 「すべて」では同じ公開記事に紐づく記事・動画・図解・スライドを1テーマにまとめる。各形式のリンクと保存先は元のURLを維持し、形式を絞ると個別表示する。タイトルが似ているだけのコンテンツは結合しない。
- 「おすすめ順」は媒体と読者を組み合わせた並び。個人情報による推薦ではない。番号を確認できたシリーズは第1回からの順で表示し、次の連続する回へのリンクを設ける。
- しおりは最大200件、閲覧履歴は最大30件。localStorageのみで、このブラウザーに保存。サーバー送信・アカウント・端末間同期はない。保存不可の場合は画面に表示。
- 検索条件はURLに保存できる。ブラウザーの戻る/進む、検索リンクの共有に対応。
- カタログは6時間ごとに更新する（`Update portal stats`）。`catalog-meta.json` の更新時刻が12時間以内なら、表示時に公開RSS（約1.6MB）・資料一覧を取得しない。GitHubの定期実行は数時間遅れることがあるため、更新2回分の余裕を取る。古いときだけ、表示後の空き時間に取得して反映する。
- 記事カードの画像は、図解マニフェストの `blog_url` が一致する図解を優先し、無ければアイキャッチから作った `thumbs/articles/` を使う（2026-10-21 から。それ以前は図解マニフェストの一致だけで、記事1,337件中159件にしか画像が無かった）。本文に画像が1枚も無い記事は、形式の図柄で表示する。
- 公開フィード取得に失敗しても同梱カタログで検索できる。図解の画像は `thumbs/` の軽量版だけを使い、原寸PNG（1枚約2MB）は読まない。軽量版が無いものは形式の図柄で代替。
- 文字はOS標準の日本語フォント（Mac/iPhoneはヒラギノ、WindowsはBIZ UDPゴシック）。明朝の見出しだけ、しっぽり明朝 B1（極太）を使う文字に絞って読む。文字サイズは rem 指定で、ブラウザーの文字サイズ設定を反映する。
- スマホ（幅680px以下）は一覧の初期表示と「もっと見る」を6件ずつ、PCは9件ずつ。
- 表示される日付は記事/資料の公開日。日付不明のものに推測の日付を付けない。
- トップの「おすすめ3件」は `weekly_picks.py` が公開カタログから記事・図解・ツールを各1件選ぶ。日本時間の月曜を週の区切りとし、その週の最初の自動更新処理で切り替える。週内は選んだURLを維持する。
- トップの枠のうち、**手で選ぶのは制作こぼれ話だけ**。ほかの枠は下の「トップの自動更新枠」で6時間ごとに確認・更新する。おすすめの入れ替えは週1回。

### 2026-12-22　テーマ別ページの組み直し

- 脳卒中・てんかん・パーキンソン病・めまい・手足のしびれ・睡眠障害・医療とAIの7ページは、`topics.json` に書いた選定を `topic_pages.py` が組み立てる。生成物の `stroke.html` などは直接直さない。頭痛・認知症の2ページは手作りのまま。
- 並び順は、119番の案内（`hub.py` の `EMERGENCY`）→ 受診の目安 → まず読む記事 → 動画・図解 → ツール → 新しい記事。`tests/test_topic_pages.py` が検査する。
- `care` は受診の目安。`level` は `now`（すぐに）・`soon`（早めに）・`ask`（相談先）で、急ぐものから並べる。文言は公開記事の記述だけから書く。根拠との対応表は `docs/home-stage4-20261222/DELIVERY.md`。変えるときは記事の本文と照合する。
- `general`・`clinical` は記事を「年/月/日/時刻」で書く。`media` も記事で指定し、同じ記事のまとまりにある動画・図解・スライドを自動で並べる。1つの記事に動画が複数あるときは `v` に動画IDを書く。
- カタログ（`search-index.json`）から消えた記事・動画・ツールは、次の更新で自動的に外れる。セルフチェック（check.ichisouzo-lab.com）はカタログに無いため外れない。URLを変えたときは `topics.json` も直す。
- 削除・非公開になった動画は `refresh_home.py` の「テーマページの動画」が見つけ、`scripts/home_state.json` の `hidden_videos` に記録して外す。限定公開に変えた動画は見分けられないので、`topics.json` から手で外す。
- 「新しい記事」は、題名の前半にテーマの言葉がある記事を新しい順に3件。上の欄に載せた記事は除く。
- 見た目は `assets/lumen-base.css` と `assets/lumen-pages.css`（2026-12-24〜）。
## テスト

```powershell
python -m pytest tests -q -p no:cacheprovider --basetemp ./test-tmp
python tests/browser_redesign.py
python tests/browser_runtime.py
python tests/browser_subpages.py
node --check app.js
python scripts/stage_site.py
```

`browser_redesign.py` は自前の一時HTTPサーバーを使う。5画面幅、検索・絞り込み、URL復元、保存・履歴・テーマの永続化、キーボード、壊れたデータ・画像・通信失敗を検証。
新ガイドの各画面幅・テーマ切替、実カタログの検索とシリーズ順も検証する。`browser_runtime.py` は制御したカタログとRSSで、検索別名・テーマの結合境界・形式ごとの保存・シリーズ・更新時のメタデータ保持を検証する。
`browser_home.py` と `browser_image_fallback.py` は旧トップのテスト（履歴用）。新版の検収には使わない。
冒頭の光・鍵盤・音を直したら `python -X utf8 tests/browser_lumen.py` を通す（`pc`・`phone`・`fallback`・`flash` を同時に実行。GPUのある端末で動かす。exit 2 はWebGL2が使えず未検査）。

## 表示速度（2026-12-22）

- 検索データと計測は、最初の内容が画面に出てから読む（`app.js`・`assets/analytics.js` の `afterPaint`）。最初の画面に要らないものを足すときも、この後に読む。
- 画面の外の欄は `.tr-late` の間だけ割り付けを後回しにする。続きは `assets/top-enhance.js`。画面テストで欄の高さを測るときは、`tr-late` が外れるのを待つ。
- 資料一覧の最初の件数やカードの高さを変えたら、`assets/lumen.css` の `min-height`（`.content-grid[aria-busy=true]`）も合わせる。
- 直したら `python -X utf8 tests/browser_speed.py` を通す。測り方と結果は `docs/home-stage5-20261222/DELIVERY.md`。

## 公開（最終工程・要承認）

`main` へのpushで `.github/workflows/pages.yml` が公開するため、完成版の確認と先生の最終承認後に行う。
公開対象は `_site/` のみ。制作記録・テスト・ローカルメタデータは配信しない。

定期更新（6時間ごと）でサムネイル生成と公開カタログ更新を行う。`Update portal stats` 完了後に `workflow_run` でPagesを再配信する。
GITHUB_TOKENによる自動コミットのpushだけに再配信を依存させない。新ワークフローの実運用確認は公開後に行う。

承認後はremoteの最新状態を確認し、変更分だけを統合。公開完了後に本番URLで検索・しおり・モバイル表示を再確認する。
戻す場合は公開コミットを `git revert` し、mainへpushして再配信を確認する。

## トップの自動更新枠（2026-10-21）

`scripts/refresh_home.py` が公開情報だけから `home-feed.json` を作り、`build_portal.py` が `src/index.html` の
目印（`<!-- MEDICAL_NEWS -->` など6つ）へ埋め込む。定期実行 `Update portal stats` が、カタログの更新に続けて
両方を実行し、変わったファイルをコミットする（Pages の再配信は従来どおり）。設定は `home-config.json`。

| 枠 | データの出どころ | 選び方 |
|---|---|---|
| 医学の新着記事と解説動画 | ブログRSS | `medical_categories` のどれかが付いた最新3件。説明はリード文の「この記事では〜」の文（無ければ最初の文）。末尾の【医師向け】などは読者表示に回す |
| 今週のおすすめ3件 | 公開カタログ `search-index.json` | 記事・図解・ツールを各1件。月曜始まりの日本時間の週単位で固定し、直近8週の掲載と同じ公開記事に紐づくテーマの重複を避ける。新しく選ぶURLは公開ページが開けることを確認 |
| 解説動画のリンク | 記事に埋め込んだYouTube ＋ チャンネルの公開フィード | 公開フィードで見えた動画だけリンクする。限定公開や公開前の動画はリンクしない（見えた動画IDは `scripts/home_state.json` に保持） |
| 最近更新した記事 | サイトマップの lastmod ＋ 公開本文 | 下の「最近更新した記事」の自動登録を参照 |
| 実用ツールの近道（医療従事者向け） | ツール一覧（tools のトップ） | 初めて見た日が新しいツール2件 ＋ 定番3件（`pro_tool_staples`） |
| 実用ツールの近道（一般向け） | 配布資料マニフェスト | 対象が患者・一般・ご家族の資料で、初めて見た日が新しい2件 |
| オフライン版 | GitHub の最新リリース `offline-v*` | 版・日付（リリース名か本文冒頭の日付）・ZIPの大きさ・収録件数（本文から読む。読めなければ件数なしの文） |

- 枠ごとに取得・検証し、失敗した枠は前回のデータのまま残す。不正な値（想定外のURL・動画ID・日付）は埋め込まずに失敗させる。
- ツールと配布資料の「初めて見た日」は、導入時に tools リポジトリの追加日で埋めた。以後は定期実行で初めて見た日を記録する。
- オフライン版の注意書き（`download-note`）と見出しは `src/index.html` の固定文。版ごとに内容が変わったら手で直す。

```powershell
python scripts/refresh_home.py --dry-run   # 書き込まずに結果を表示
python scripts/refresh_home.py
python build_portal.py
python -m pytest tests/test_home_feed.py -q -p no:cacheprovider
```

## 制作こぼれ話を追加する

`columns.json` に、日付・タイトル・短文・関連リンクを追加する。HTMLの知識や外部サービスの登録は不要。
配列の先頭がトップページの先頭になる。最新3件をカード表示し、4件目以降も「以前の制作こぼれ話を読む」で開ける。
`date` はこのコラムを掲載した日（YYYY-MM-DD）。関連動画や記事の公開日とは区別する。
`body` は普通の文章。空行（JSONでは `\n\n`）で段落を分けられる。HTMLは安全のため文字として表示する。
`id` は重複しない英小文字・数字・ハイフン、`links` は任意でHTTPSのURLを使う。

```json
{
  "id": "new-production-note",
  "date": "2026-10-12",
  "title": "コラムの見出し",
  "body": "ここに短い文章を書く。",
  "links": [{"label": "関連記事を読む", "url": "https://blog.ichisouzo-lab.com/entry/2026/10/08/121828"}]
}
```

```powershell
python -X utf8 build_portal.py
python -m pytest tests/test_columns.py -q -p no:cacheprovider
```

生成した `index.html` とデータ・関連ソースをコミットし、公開承認後に `main` へpushする。
公開後は https://ichisouzo-lab.com/#columns で文章・リンク・スマホ表示を確認する。
制作時の実感として書き、AIの医学的正確性や人間以上の性能を客観的に保証する表現にはしない。
2026-10-12の初期3話は本人の発言に基づく制作メモ。記事や動画の公開日を変更しない。

同日のPICK UPはMNIアトラスの実ツール画面（`assets/mni-atlas-learning-20261012.webp`）と直接リンクを掲載。
正本の編集箇所は `src/index.html` の `.hero-feature`。制作記事へのリンクをフッター側に置いている。
2026-11-01 にPICK UPを「てんかん発作重積状態 初期対応・薬剤投与計算」の実ツール画面（`assets/se-calculator-20261031.webp`・60歳60kgでイーケプラを選んだ例）と紹介記事へ差し替えた。

## 初回の配色（2026-10-12）

未選択時はOS設定にかかわらず既存のダークテーマを使う。`src/index.html` と `guide.html` の
`html[data-theme="dark"]` を初期値にし、CSSより前に保存済み `ichisouzo-theme`（light/dark）だけを反映する。
明示的に選んだライト／ダークは従来どおり保存し、リロードやページ移動でも尊重する。
保存値が不正・保存領域にアクセスできない・JavaScriptが無効の場合も、未選択時のダークを維持する。
配色そのものとコンテンツは変更していない。

```powershell
python -X utf8 tests/browser_theme.py --shots <検証画像の保存先>
```

## 最近更新した記事

既存記事の改訂は article-updates.json に載る。2026-10-21 から、本文に日付付きの改訂告知がある改訂は定期実行が自動で登録する（`source: auto`）。告知の無い改訂は従来どおり公開確認後に手で登録する。登録・検証・両トップへの初回設置・差し戻しは [更新登録手順](docs/article-updates-workflow.md) を参照。新着の公開日やRSS順位とは独立している。


### 2026-10-18 トップページの掲載更新
- 初回表示は薄茶色のライトテーマ。保存済みのライト／ダーク選択を優先する（上記10/12時点の初期ダーク設定を変更）。
- （2026-10-21 から自動更新。上の「トップの自動更新枠」を参照）`src/index.html` の `medical-news` に公開確認済みの医学記事・対応YouTubeを掲載。記事の公開日を表示し、動画公開日や既存記事の改訂日として流用しない。
- 掲載を入れ替える際は記事本文・公開日時とYouTube oEmbedのタイトルを確認する。新着記事と `article-updates.json` の改訂履歴を混同しない。
- 実用ツールには日常生活自立度・MNIアトラス・不眠の配布資料を追加。記事本文、共有更新台帳、コラム本文は変更しない。
- `python build_portal.py` 後、`python -m pytest -q` と `python tests/browser_theme.py --shots <出力先>` で検証する。幅320/390/768/1440で新着・ツール・改訂履歴・コラムと検索を確認する。
- 公開確認の根拠: `docs/home-refresh-20261018.md`。

### 2026-11-03 トップの検索・読者別入口と新着一覧

- 冒頭に検索・読者切り替え・目的別の近道を配置する。標語・説明文・配色は既存のものを使う。
- 対象読者は、冒頭のボタンと検索エリアの選択欄で同期し、候補語・検索・URL共有にも引き継ぐ。対象不明のコンテンツを推測で読者別に分類しない。
- 「新着記事」「最近更新」「おすすめ3件」は同じ場所で切り替える。矢印・Home/Endキーに対応。JavaScript無効時は全枠の静的リンクを表示する。既存の `#recent-updates` へのリンクも維持する。
- トップの更新情報だけ `home_sections.render_home_updates` で直近3件・説明1行にまとめる。`article-updates.json`、全履歴ページ、ブログ用ウィジェットは従来どおり保持する。新着と改訂の日付は混同しない。
- 医療従事者向けの近道は鑑別・評価と薬剤の計算、一般向けでは症状チェックと図解。説明資料の一覧は共通の入口とする。
- スマホのカタログは小さなサムネイルと見出しを並べ、形式ごとのリンクと保存先を保持する。画像の無いカードは大きな空欄を作らない。
- 詳細と検証結果は `docs/home-discovery-20261103/DELIVERY.md`。追加検査は次のコマンド。

```powershell
python tests/browser_home_discovery.py --shots tests/browser-artifacts/home-discovery
```

### 2026-11-03 おすすめ3件の週替わり自動選定

- `scripts/refresh_home.py` が、カタログ更新後に `weekly_picks.select_weekly` を呼ぶ。既存の6時間ごとの定期実行で動作し、追加のスケジュールは不要。月曜0時以降の最初の成功した処理で、その週の3件に切り替わる（GitHubの実行遅延があるため0時ちょうどの切り替えではない）。
- 選定結果は `home-feed.json` の `weekly_picks`、直近8週の履歴は `scripts/home_state.json` の `weekly_picks_history`。公開カタログに明示された対象読者だけを採用し、記事は一般・両方向けを優先する。
- 各形式の新しい順100件以内から、直近の掲載履歴と週・URLから決まる順序で選ぶ。同じ公開記事に紐づく記事と図解を重複させない。選べる別候補がある場合は直近8週の掲載を避ける。
- 週内は同じ3件を維持する。カタログから選定中の項目が消えた場合は、その項目だけを差し替える。リンク確認や選定に失敗した場合は前回の選定を残し、次回の処理で再試行する。
- HTMLは `home_sections.render_weekly_picks` で生成し、`src/index.html` の `<!-- WEEKLY_PICKS -->` に埋め込む。表示する週は実際の選定結果に合わせる。画像の無い候補や画像の取得失敗には形式のアイコンを使う。
- 月曜の日本時間境界、年跨ぎ、週内の固定、翌週の入れ替え、テーマ重複、リンク切れ、カタログからの削除、履歴上限、取得失敗時の継続を `tests/test_weekly_picks.py` で検証する。

### 2026-12-12　読者別の新着とテーマ案内

- トップの正本は `src/index.html`。追加の配色とレイアウトは `assets/hub.css`。共通の `python build_portal.py` で `hub.py` が読者別の新着と動画、テーマ別の7ページを生成する。出力先は `scripts/stage_site.py` と定期更新の対象にも登録済み。
- 読者別の新着は検索カタログから該当読者と両者向けを選び、医学カテゴリー・医療制度から新しい順に3件を表示。動画は `scripts/home_state.json` のチャンネル公開確認済みIDに限定する。全体の新着は従来のRSSと公開チャンネルを使う。
- ブログ全体のアクセス上位5件は `scripts/refresh_home.py` がはてなの公開順位から取得する。取得に失敗した場合は前回取得日と順位を維持。一覧に該当記事がなければブログ側の人気欄を案内する。
- 週間おすすめに添える引用は2026年10月28日の制作メモ。新着通知は、はてなブログの読者登録とメール通知機能を利用する。サイトはメールアドレスを収集しない。
- `python scripts/stage_site.py` 後、`python -m http.server 4189 --bind 127.0.0.1 --directory _site` で配信対象を確認できる。

### 2026-12-22　救急の案内・医学記事の人気順・アクセス計測

- 脳卒中・てんかん・めまい・手足のしびれのページ先頭に「すぐに119番へ」を表示する。文言は `hub.py` の `EMERGENCY`、根拠との対応表は `docs/home-stage1-20261222/DELIVERY.md`。
- 人気記事は、アクセス上位30件から医学記事だけを順位どおりに5件載せる（`hub.popular_articles`）。
- 計測タグは `scripts/stage_site.py` が公開用ファイルにだけ入れる。検索語は送らない。計測のコードを変えたら、`python scripts/stage_site.py` の後に `python tests/browser_analytics.py` を通す。

### 2026-12-22　話し言葉の検索・読者区分の仕分け・結果の位置

- 話し言葉から案内と資料を選ぶ表は `assets/search-guides.js`。上の行から調べ、最初に合った1行だけを使う。`terms` には公開記事の題名に実際にある言葉だけを書く。症状と病名を同義語にしない。
- 119番の文言を変えるときは、`docs/home-stage2-20261222/DELIVERY.md` の対応表と原典を照合する。
- 読者区分の仕分けは `scripts/audience_reviewed.json`。`refresh_catalog.py` が6時間ごとの更新で反映し、ブログの明記を優先する。
- 検索中は選択肢をたたむ（`#library.is-searching`）。検索まわりを変えたら、`python scripts/stage_site.py` の後に `python tests/browser_search.py` を通す。

### 2026-12-22　テーマを上へ・京都空覧を小さく・特集の週替わり

- 並び順は、読者別の案内 → テーマから探す → 特集 → 新着 → 動画 → よく読まれている医学記事 → 資料をさがす → …… → 制作こぼれ話 → 京都空覧 → ラボについて。`tests/test_weekly_feature.py` が順番を検査する。パソコン幅の冒頭は CSS の `order` で並べている。
- 特集は `features.json` の一覧から、`weekly_feature.py` が日本時間の週ごとに1件選ぶ。まだ出していないもの、次に、前回から最も長く空いたものを選ぶ。月曜0時（日本時間）を過ぎて最初の自動更新で切り替わる。
- 特集を足すときは `features.json` に1件加える。`article`・`video`・`figure` は、同じ記事のまとまりとしてカタログ（`search-index.json`）にあるものだけが候補になる。`title` は1つか2つの文字列で、パソコン幅ではその境目で改行する。`image` を省くと YouTube のサムネイルを使う。
- 記事か動画の公開を確かめられない候補は飛ばす。候補が1件も残らないときは前回の特集を残す。
- 京都空覧はトップでは読み込まず、別タブで開く。

### 2026-12-23　トップの見た目を全面刷新

- 冒頭は、光る綿毛と9本のガラスの鍵。光1つが公開中の資料1件（`search-index.json`）で、鍵を押すとその資料が集まって花になる。脳や臓器の絵は使わない。
- 鍵の件数と最新3件は `lumen_home.py` が `build_portal.py` の中で書き込む（`src/index.html` の目印 `LUMEN_KEYS`・`LUMEN_DATA`）。どの資料がどのテーマに入るかの規則も `lumen_home.py` の `RULES` にあり、画面側の光の数と同じ規則を使う。
- 音は「音を出す」を押したときだけ鳴る。録音は使わず、`assets/lumen-sound.js` がその場で合成する。設定は覚えない。「動きを止める」は次に開いたときも引き継ぐ。
- WebGL2が使えない端末、JavaScriptなし、通信量を抑える設定では、静止画（`assets/lumen/poster-*.webp`・`flower-*.webp`）に替わる。光の描き方を変えたら `python -X utf8 docs/home-lumen-20261223/render_posters.py` で静止画を作り直し、表示された背景の濃淡（`wide`・`tall`）を `assets/lumen.css` の `.lm-stage` に写す。
- 綿毛・鍵盤・入口の写真・見出しの書体は、最初の表示が済んでから始める（`assets/lumen-ui.js` の `afterPaint()` と、`src/index.html` の `lmFont()`）。冒頭に新しいグラデーションや影を足すと最初の表示が遅くなるので、足したら速度を測る。
- 見出しの書体はしっぽり明朝 B1 の極太（800）だけ。使う文字は `build_portal.py` の `home_text()` が集める。スクリプトが後から書く見出しを増やしたら `HOME_EXTRA` に足す。
- 資料一覧が並ぶまで取っておく高さは `assets/lumen.css` の `--grid-wait`。カードの作りや件数を変えたら、幅ごとに測り直す。
- 光が飛ぶ場面の明るさや速さを変えたら、点滅の検査（`--part flash`）を必ず通す。
- 経緯・確認結果・画像の作り方は `docs/home-lumen-20261223/DELIVERY.md`。

### 2026-12-24　ほかのページの見た目をトップにそろえる

- 対象はテーマ別の9ページ・`guide.html`・`article-updates.html`・`comment.html` の12ページと、SNS共有画像10枚。冒頭にテーマの花（テーマのないページは綿毛）を置き、押す所・棚・夜の帯・フッターをトップと同じ部品にした。
- 枠は `lumen_pages.py` が作る。生成する8ページ（テーマ7・更新一覧）は毎回すべて組み立てる。手書きの4ページ（`guide`・`headache`・`dementia`・`comment`）は、`<!-- lp:名前 -->` から `<!-- /lp:名前 -->` の間だけを `build_portal.py` が書き直す。文章はその外に書く。コメントのページは、これまでどおり札の中を書き換えて push すれば反映される。
- 見た目を変えたら版を上げる。`assets/lumen-pages.css`・`lumen-pages.js` は `lumen_pages.py` の `VERSION`、`assets/lumen-base.css` は `SHARED` と `src/index.html` の `?v=` の両方（食い違いは `tests/test_lumen_pages.py` が見つける）。
- 開いた直後の順番は決まっている。文字と地の色だけの1枚目 → 花・濃淡・影（`lm-lit`）→ 見出しの書体 → 本文の欄を上から1つずつ仕上げる（`lp-near`。写真・濃淡・影が入り、済むと `lm-late` が外れる）→ 花に集まる光。合図は `lumen_pages.py` の `SCRIPT` と `assets/lumen-pages.js` にある。
- 冒頭とそのすぐ下の欄には、濃淡・影・ぼかし・`opacity`・マスク・角丸の切り抜きをむやみに足さない。起動直後のスマホでは、描き方の種類が1つ増えるごとに0.1〜0.3秒かかる。足したら速度を測る。
- `assets/lumen-base.css` はトップとも共通。ここを変えたら、トップの速さも測る（ロゴの輪を遅らせる1行だけで、トップが90点台から70点台に落ちたことがある）。
- スマホの冒頭の「夜の光」と、頭痛・認知症の2枚の札の濃淡は、CSSの濃淡を写した小さな画像（`assets/lumen/` の `night-*.webp`・`card-*.webp`）。テーマの色か濃淡を変えたら `python -X utf8 scripts/build_night_images.py` で作り直す（食い違いは `tests/test_lumen_pages.py` が見つける）。
- 花に集まる光は、5秒以内に止まる。動きを減らす設定と、トップで「動きを止める」を選んだときは動かない。音は鳴らない。
- 119番の案内があるページは、題名を上に寄せて、開いてすぐの画面に案内が入るようにしている（`is-urgent`）。
- 文節で折る指定でも、語の途中で行が折れることがある。`tests/browser_subpages.py --part layout` が「語の途中の折れ」として挙げた語は、`lumen_pages.py` の `KEEP` に足す。
- 印刷は、いつも明るい配色で、花と夜の色を外して刷る。
- 以前の `styles.css`・`assets/topic-guides.css`・`assets/topic-page.css`・`assets/og-image.png`・`assets/topics/*.jpg` は、どのページからも使っていない。古い版を開いたままの端末と、元に戻すときのために置いてある。
- 画面を変えたら `python tests/browser_subpages.py`（配置・文字の濃さ・操作・Firefox と WebKit の4組）を通す。経緯と確認結果は `docs/home-lumen-20261223/PAGES.md`。
