(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  // スマホは1列なので、最初の表示と追加分を6件にして、ツールやシリーズの入口までの距離を縮める。
  var pageSize = window.matchMedia && window.matchMedia('(max-width: 680px)').matches ? 6 : 9;
  var catalog = [], byURL = Object.create(null), searchByGroup = Object.create(null), articleImages = Object.create(null), loaded = false, limit = pageSize, timer, toastTimer, omittedTopics = [];
  var kinds = ['記事', '図解', '動画', 'スライド', 'ツール'];
  var hosts = ['ichisouzo-lab.com', 'blog.ichisouzo-lab.com', 'tools.ichisouzo-lab.com', 'check.ichisouzo-lab.com', 'www.youtube.com'];
  var imageHosts = ['tools.ichisouzo-lab.com', 'i.ytimg.com', 'cdn.image.st-hatena.com', 'cdn-ak.f.st-hatena.com'];
  var audienceLabels = { general: '一般の方・ご家族', professional: '医療従事者向け', both: '一般・医療従事者', unspecified: '読者区分なし' };
  var seriesLabels = { 'anti-aging': '医師が採点するアンチエイジング', 'body-mysteries': 'からだの不思議' };
  // 同じ語の表記だけをそろえる。症状と病名、関連する別の疾患は同義語にしない。
  var searchAliases = [
    ['頭痛', ['頭が痛い', 'ずつう']], ['hit-6', ['HIT6', 'HIT‐6', 'HIT‑6']],
    ['物忘れ', ['もの忘れ', '物忘れ', '物わすれ', 'ものわすれ']],
    ['しびれ', ['しびれ', '痺れ']], ['めまい', ['めまい', '眩暈']], ['けいれん', ['けいれん', '痙攣']],
    ['ssri', ['SSRI', 'SSRIs', '選択的セロトニン再取り込み阻害薬']],
    ['snri', ['SNRI', 'SNRIs', 'セロトニン・ノルアドレナリン再取り込み阻害薬', 'セロトニンノルアドレナリン再取り込み阻害薬']],
    ['nsaids', ['NSAIDs', 'NSAID', '非ステロイド性抗炎症薬']],
    ['ppi', ['PPI', 'PPIs', 'プロトンポンプ阻害薬']],
    ['レベチラセタム', ['LEV', 'レベチラセタム']], ['ブリーバラセタム', ['BRV', 'ブリーバラセタム']]
  ];
  // 置き換えの規則は最初に1回だけ作る。約2,400件ごとに作り直すと、スマホで1秒以上固まる（2026-12-22）。
  var aliasRules = [];
  searchAliases.forEach(function (rule) {
    rule[1].forEach(function (alias) {
      var word = alias.normalize('NFKC').toLowerCase(), escaped = word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      // 略語は英数字の一部に一致させない（例: LEVとlevodopa）。
      var bounded = /^[a-z0-9-]+$/.test(word);
      aliasRules.push({ word: word, to: rule[0], bounded: bounded, pattern: bounded ? new RegExp('(^|[^a-z0-9])' + escaped + '(?=$|[^a-z0-9])', 'g') : new RegExp(escaped, 'g') });
    });
  });
  // 英字の略語は単語の一部に一致させない（例: NSAIDsやBRAINのai、RCTやinteractのct）。
  var topicRules = {
    '脳・神経': /脳|神経|てんかん|頭痛|認知症|パーキンソン|めまい|しびれ|振戦/,
    '生活習慣': /生活習慣|血圧|糖尿|睡眠|肥満|禁煙|飲酒|認知症|アンチエイジング/,
    '薬・治療': /薬|治療|投与|処方|ワクチン|副作用|抗菌|ステロイド|サプリ/,
    '検査・診断': /検査|診断|鑑別|画像|(^|[^a-z])(mri|ct)(?![a-z])|心電図|脳波|スコア|基準/,
    '栄養・運動': /栄養|運動|筋トレ|食事|ビタミン|サプリ|nmn|フレイル|たんぱく|リハビリ/,
    '医療とAI': /(^|[^a-z])ai(?![a-z])|人工知能|chatgpt|gemini|claude|生成ai|llm|機械学習/
  };
  var state = { q: '', audience: 'all', kind: 'all', topic: '', sort: 'recommended', series: '' };
  // 検索・絞り込みの結果を見るときは、選択肢の列をたたんで1件目を近くに出す（2026-12-22）。
  var compact = false;
  var segmenter = typeof Intl !== 'undefined' && typeof Intl.Segmenter === 'function' ? new Intl.Segmenter('ja', { granularity: 'word' }) : null;
  var relatedLimit = 6;
  // 題名の並び順の規則は1つを使い回す（比べるたびに作ると、一覧の並べ替えが遅い）。
  var byTitle = new Intl.Collator('ja').compare;
  var storageOK = true;
  var saved = readStore('ichisouzo-saved'), recent = readStore('ichisouzo-recent'), collectionView = 'saved';
  var bookmark = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4h12v17l-6-4-6 4Z"/></svg>';
  var paths = {
    '記事': '<path d="M4 5h7a3 3 0 0 1 3 3v13a4 4 0 0 0-4-3H4Z"/><path d="M14 8a3 3 0 0 1 3-3h5v13h-4a4 4 0 0 0-4 3M7 9h3M7 12h3M17 9h2M17 12h2"/>',
    '図解': '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8" cy="8" r="2"/><path d="m4 18 6-6 4 4 3-3 4 5"/>',
    '動画': '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m10 8 6 4-6 4Z"/>',
    'スライド': '<rect x="3" y="3" width="18" height="13" rx="1"/><path d="M12 16v6M8 22l4-3 4 3M7 12l3-3 3 2 4-5"/>',
    'ツール': '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 7h6M9 11h6M9 15h2M14 15h1"/>'
  };
  function escapeHTML(value) { return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function safeURL(value, allowed) {
    try { var u = new URL(value); return u.protocol === 'https:' && !u.username && !u.password && !u.port && allowed.indexOf(u.hostname) >= 0 ? u.href : ''; } catch (e) { return ''; }
  }
  function safeImage(value) {
    // 自サイトの軽量サムネイル（thumbs/*.webp・記事用の thumbs/articles/*.webp）か、許可した画像ホストのURLだけを表示する。
    return /^thumbs\/(?:articles\/)?[A-Za-z0-9_-]+\.webp$/.test(String(value || '')) ? value : safeURL(value, imageHosts);
  }
  function decodeTitle(value) {
    var text = String(value || ''), named;
    if (text.indexOf('&') < 0) return text;
    named = { amp: '&', quot: '"', apos: "'", lt: '<', gt: '>', nbsp: ' ' };
    // 文字参照だけを復号し、HTMLとして解釈しない。二重エスケープにも対応する。
    for (var pass = 0; pass < 3; pass += 1) {
      var decoded = text.replace(/&(#\d{1,7}|#x[0-9a-f]{1,6}|amp|quot|apos|lt|gt|nbsp);/gi, function (entity, code) {
        if (code[0] !== '#') return named[code.toLowerCase()];
        var point = code[1].toLowerCase() === 'x' ? parseInt(code.slice(2), 16) : parseInt(code.slice(1), 10);
        return point > 0 && point <= 0x10ffff && !(point >= 0xd800 && point <= 0xdfff) ? String.fromCodePoint(point) : entity;
      });
      if (decoded === text) break;
      text = decoded;
    }
    return text;
  }
  function plain(value) { return decodeTitle(value).normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim(); }
  function unify(text) {
    aliasRules.forEach(function (rule) {
      if (text.indexOf(rule.word) < 0) return;
      text = text.replace(rule.pattern, function (match, prefix) { return (rule.bounded ? prefix || '' : '') + rule.to; });
    });
    return text;
  }
  function normalized(value) { return unify(plain(value)); }
  function matchesTerm(text, term) {
    return /^(ssri|snri|nsaids|ppi)$/.test(term) ? new RegExp('(^|[^a-z0-9])' + term + '(?=$|[^a-z0-9])').test(text) : text.indexOf(term) >= 0;
  }
  function searchable(value) {
    // 略語へ置き換えた後も元の「薬」等の語を残し、テーマ絞り込みを保つ。
    var text = plain(value);
    return unify(text) + ' ' + text;
  }
  function clean(item) {
    if (!item || typeof item.t !== 'string' || !item.t.trim() || !safeURL(item.u, hosts) || kinds.indexOf(item.k) < 0) return null;
    var tags = Array.isArray(item.tags) ? item.tags.filter(function (x) { return typeof x === 'string'; }).slice(0, 30) : [];
    var aliases = Array.isArray(item.aliases) ? item.aliases.filter(function (x) { return typeof x === 'string'; }).slice(0, 30) : [];
    var record = { t: decodeTitle(item.t).slice(0, 500), u: safeURL(item.u, hosts), k: item.k, a: Object.prototype.hasOwnProperty.call(audienceLabels, item.a) ? item.a : 'unspecified', d: /^\d{4}-\d{2}-\d{2}$/.test(item.d || '') ? item.d : '', tags: tags, aliases: aliases, summary: typeof item.summary === 'string' ? decodeTitle(item.summary).slice(0, 180) : '', img: safeImage(item.img), pages: Number(item.pages) > 0 ? Number(item.pages) : 0 };
    if (item.k === '記事' && item.series && Object.prototype.hasOwnProperty.call(seriesLabels, item.series.id) && Number.isInteger(item.series.number) && item.series.number > 0 && item.series.number <= 999) record.series = { id: item.series.id, number: item.series.number };
    record.searchTitle = normalized(record.t);
    record.text = searchable(record.t + ' ' + tags.join(' ') + ' ' + aliases.join(' '));
    record.group = safeURL(item.group, ['blog.ichisouzo-lab.com']) || (record.k === '記事' ? record.u : '');
    return record;
  }
  function readStore(key) { try { var data = JSON.parse(localStorage.getItem(key) || '[]'); return Array.isArray(data) ? data.map(clean).filter(Boolean).slice(0, 200) : []; } catch (e) { return []; } }
  function writeStore(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch (e) { storageOK = false; return false; } }
  function toast(message) { $('toast').textContent = message; $('toast').classList.add('visible'); clearTimeout(toastTimer); toastTimer = setTimeout(function () { $('toast').classList.remove('visible'); }, 3200); }
  // 件数の多いカタログの下ごしらえを小分けにして、合間に画面の操作を受け付ける。
  // 裏で開いたタブでも遅くならないよう、setTimeout ではなく MessageChannel で続きを呼ぶ。
  function cleanInSlices(items) {
    return new Promise(function (resolve, reject) {
      var records = [], index = 0, channel = new MessageChannel();
      channel.port1.onmessage = function () {
        try {
          var until = performance.now() + 8;
          while (index < items.length && performance.now() < until) { records.push(clean(items[index])); index += 1; }
        } catch (error) { channel.port1.close(); reject(error); return; }
        if (index < items.length) channel.port2.postMessage(null);
        else { channel.port1.close(); resolve(records); }
      };
      channel.port2.postMessage(null);
    });
  }
  function merge(items) { if (Array.isArray(items)) mergeRecords(items.map(clean)); }
  function mergeRecords(records) {
    records.forEach(function (item) {
      if (!item) return;
      var prev = byURL[item.u];
      if (prev) {
        if (!item.img) item.img = prev.img;
        if (item.a === 'unspecified') item.a = prev.a;
        if (!item.group) item.group = prev.group;
        if (!item.summary) item.summary = prev.summary;
        if (!item.series && prev.series) item.series = prev.series;
        item.aliases = item.aliases.concat(prev.aliases || []).filter(function (alias, index, all) { return all.indexOf(alias) === index; }).slice(0, 30);
        item.text = searchable(item.t + ' ' + item.tags.join(' ') + ' ' + item.aliases.join(' '));
      }
      if (articleImages[item.u]) item.img = articleImages[item.u];
      byURL[item.u] = item;
    });
    catalog = Object.keys(byURL).map(function (url) { return byURL[url]; });
    searchByGroup = Object.create(null);
    catalog.forEach(function (item) { var key = item.group || item.u; searchByGroup[key] = (searchByGroup[key] || '') + ' ' + item.text; });
  }
  function fetchText(url) {
    var controller = new AbortController(), timeout = setTimeout(function () { controller.abort(); }, 12000);
    return fetch(url, { signal: controller.signal }).then(function (r) { if (!r.ok) throw new Error('fetch'); return r.text(); }).finally(function () { clearTimeout(timeout); });
  }
  function classify(title, tags) {
    var text = tags.join(' '), pro = /医療従事者|医療者|医師向け|(?:初期)?研修医|医向け/.test(text), general = /一般向け|一般の方|一般読者|一般・|一般$/.test(text);
    if (/医療従事者向け|医師向け|医向け/.test(title)) return 'professional';
    return pro && general ? 'both' : pro ? 'professional' : general ? 'general' : 'unspecified';
  }
  function readURL() {
    var params = new URLSearchParams(location.search);
    state.q = (params.get('q') || '').slice(0, 200);
    state.audience = ['all', 'general', 'professional'].indexOf(params.get('audience')) >= 0 ? params.get('audience') : 'all';
    state.kind = kinds.indexOf(params.get('kind')) >= 0 ? params.get('kind') : 'all';
    state.topic = Object.prototype.hasOwnProperty.call(topicRules, params.get('topic')) ? params.get('topic') : '';
    state.sort = ['newest', 'title'].indexOf(params.get('sort')) >= 0 ? params.get('sort') : 'recommended';
    state.series = Object.prototype.hasOwnProperty.call(seriesLabels, params.get('series')) ? params.get('series') : '';
    $('site-search').value = state.q; $('hero-q').value = state.q; $('sort-order').value = state.sort;
    compact = !!(state.q || state.series || state.topic || state.kind !== 'all');
  }
  function updateURL(push) {
    var url = new URL(location.href);
    ['q', 'audience', 'kind', 'topic', 'sort', 'series'].forEach(function (key) { var value = state[key]; if (value && value !== 'all' && value !== 'recommended') url.searchParams.set(key, value); else url.searchParams.delete(key); });
    if (url.href !== location.href) history[push ? 'pushState' : 'replaceState']({}, '', url);
  }
  function art(item) {
    var cls = { 'ツール': 'kind-tool', 'スライド': 'kind-slides', '動画': 'kind-video' }[item.k] || '';
    var topic = Object.keys(topicRules).filter(function (x) { return topicRules[x].test(item.text); })[0] || '医療と健康';
    return '<div class="media-art ' + cls + '" aria-hidden="true"><svg viewBox="0 0 24 24">' + paths[item.k] + '</svg><span class="art-title">' + escapeHTML(topic) + '</span></div>';
  }
  function saveMarkup(item) {
    var isSaved = saved.some(function (x) { return x.u === item.u; });
    return '<button type="button" class="save-button" data-save="' + escapeHTML(item.u) + '" aria-pressed="' + isSaved + '" aria-label="' + escapeHTML((isSaved ? '保存を解除：' : 'あとで読むに保存：') + item.k + '：' + item.t) + '">' + bookmark + '</button>';
  }
  function effectiveAudience(item) {
    var source = item.group && byURL[item.group];
    return item.a === 'unspecified' && source && source.k === '記事' ? source.a : item.a;
  }
  function seriesFor(item) {
    // シリーズ名と番号が明記された記事のみを正本とし、その記事URLで関連する形式へ引き継ぐ。
    var source = item.k === '記事' ? item : item.group && byURL[item.group];
    if (!source || source.k !== '記事') return null;
    if (source.series) return { id: source.series.id, number: source.series.number, article: source };
    var title = decodeTitle(source.t).normalize('NFKC'), match = title.match(/医師が採点するアンチエイジング\s*第\s*(\d{1,3})\s*回/);
    if (match && Number(match[1]) > 0) return { id: 'anti-aging', number: Number(match[1]), article: source };
    match = title.match(/【からだの不思議\s*#\s*(\d{1,3})\s*】/);
    return match && Number(match[1]) > 0 ? { id: 'body-mysteries', number: Number(match[1]), article: source } : null;
  }
  function seriesEntries(id) {
    return catalog.filter(function (item) { var episode = seriesFor(item); return item.k === '記事' && episode && episode.id === id; }).map(function (item) { return seriesFor(item); }).sort(function (a, b) { return a.number - b.number || a.article.u.localeCompare(b.article.u); });
  }
  function seriesNext(item) {
    var episode = seriesFor(item); if (!episode) return '';
    var next = seriesEntries(episode.id).find(function (entry) { return entry.number === episode.number + 1; });
    return next ? '<a class="series-next" data-track href="' + escapeHTML(next.article.u) + '">次へ：第' + next.number + '回 <span aria-hidden="true">→</span></a>' : '';
  }
  function episodeMarkup(item) {
    var episode = seriesFor(item);
    return episode ? '<span class="series-episode">' + escapeHTML(seriesLabels[episode.id]) + ' 第' + episode.number + '回</span>' : '';
  }
  function summaryMarkup(item) { return item.summary ? '<p class="card-summary">' + escapeHTML(item.summary) + '</p>' : ''; }
  function card(item) {
    var image = item.img ? '<img src="' + escapeHTML(item.img) + '" alt="" loading="lazy" decoding="async" data-fallback-url="' + escapeHTML(item.u) + '">' : art(item);
    var note = item.d ? '<time datetime="' + item.d + '">' + item.d.replace(/-/g, '.') + '</time>' : '<span class="record-note">' + (item.k === 'ツール' ? '診断支援ツール' : '公開コンテンツ') + '</span>';
    var reader = effectiveAudience(item);
    return '<article class="content-card' + (item.img ? '' : ' no-preview') + '" data-reader="' + reader + '"><a class="card-link" data-track href="' + escapeHTML(item.u) + '"><div class="card-media">' + image + '<span class="kind-label">' + item.k + '</span></div><div class="card-body"><div class="card-category"><span>' + audienceLabels[reader] + '</span>' + (item.pages ? '<span>' + item.pages + '枚</span>' : '') + '</div>' + episodeMarkup(item) + '<h3>' + escapeHTML(item.t) + '</h3>' + summaryMarkup(item) + '</div></a><div class="card-footer">' + note + saveMarkup(item) + '</div>' + seriesNext(item) + '</article>';
  }
  function topicCard(topic) {
    var item = topic.primary, preview = topic.members.find(function (member) { return member.img; }) || item;
    var image = preview.img ? '<img src="' + escapeHTML(preview.img) + '" alt="" loading="lazy" decoding="async" data-fallback-url="' + escapeHTML(item.u) + '">' : art(item);
    var formats = topic.members.map(function (member) {
      var label = { '記事': '記事を読む', '図解': '図解を見る', '動画': '動画を見る', 'スライド': 'スライドを見る', 'ツール': 'ツールを使う' }[member.k];
      return '<div class="format-option"><a class="format-link" data-track href="' + escapeHTML(member.u) + '" aria-label="' + escapeHTML(label + '：' + member.t) + '">' + label + (member.pages ? '（' + member.pages + '枚）' : '') + ' <span aria-hidden="true">↗</span></a>' + saveMarkup(member) + '</div>';
    }).join('');
    var note = item.d ? '<span class="record-note">' + (item.k === '記事' ? '記事公開 ' : item.k + '公開 ') + '<time datetime="' + item.d + '">' + item.d.replace(/-/g, '.') + '</time></span>' : '<span class="record-note">公開コンテンツ</span>';
    var formatCount = topic.members.map(function (member) { return member.k; }).filter(function (kind, index, all) { return all.indexOf(kind) === index; }).length;
    return '<article class="content-card topic-card' + (preview.img ? '' : ' no-preview') + '" data-reader="' + topic.a + '" data-group="' + escapeHTML(topic.key) + '"><a class="card-link" data-track href="' + escapeHTML(item.u) + '"><div class="card-media">' + image + '<span class="kind-label">' + (formatCount > 1 ? formatCount + 'つの形式' : item.k) + '</span></div><div class="card-body"><div class="card-category"><span>' + audienceLabels[topic.a] + '</span></div>' + episodeMarkup(item) + '<h3>' + escapeHTML(item.t) + '</h3>' + summaryMarkup(item) + '</div></a><div class="topic-formats" aria-label="このテーマのコンテンツ">' + formats + '</div><div class="card-footer">' + note + '</div>' + seriesNext(item) + '</article>';
  }
  function grouped(items) {
    var groups = Object.create(null);
    items.forEach(function (item) { var key = item.group || item.u; if (!groups[key]) groups[key] = []; groups[key].push(item); });
    return Object.keys(groups).map(function (key) {
      var members = groups[key].sort(function (a, b) { return kinds.indexOf(a.k) - kinds.indexOf(b.k) || a.u.localeCompare(b.u); });
      var primary = members.find(function (item) { return item.k === '記事'; }) || members[0];
      var readers = members.map(effectiveAudience).filter(function (reader, index, all) { return all.indexOf(reader) === index; });
      var audience = readers.length === 1 ? readers[0] : readers.indexOf('both') >= 0 || readers.indexOf('general') >= 0 && readers.indexOf('professional') >= 0 ? 'both' : effectiveAudience(primary);
      return { key: key, primary: primary, members: members, t: primary.t, d: primary.d, a: audience, text: members.map(function (item) { return item.text; }).join(' ') };
    });
  }
  function freshHomeURLs() {
    // 上の「新着記事」に並んでいる記事のURL。一覧の初期表示で同じ記事を繰り返さないために使う。
    var urls = Object.create(null);
    document.querySelectorAll('#home-panel-new .medical-news-card[data-home-url]').forEach(function (entry) { urls[entry.dataset.homeUrl] = true; });
    return urls;
  }
  function queryTerms() { return normalized(state.q).split(' ').filter(Boolean); }
  function candidateItems() {
    return catalog.filter(function (item) {
      var reader = effectiveAudience(item), episode = state.series && seriesFor(item);
      return (state.audience === 'all' || reader === state.audience || reader === 'both') && (state.kind === 'all' || item.k === state.kind) && (!state.series || episode && episode.id === state.series);
    });
  }
  function readerOf(entry) { return entry.members ? entry.a : effectiveAudience(entry); }
  function titleHas(entry, term) {
    return (entry.members || [entry]).some(function (member) { return matchesTerm(member.searchTitle, term); });
  }
  // 「頭痛の薬」のような言い方を語に分ける。そのままでは0件のときだけ使う。
  function looseTerms() {
    if (!segmenter) return [];
    var whole = normalized(state.q), stop = /^(です|ます|でき|する|した|して|いる|ある|なる|なに|どう|どんな|どの|どれ|こと|もの|とき|ため|から|まで|について|とは|なら|ない|たい|ください|教え|知り|方法|場合)$/;
    var words = Array.from(segmenter.segment(whole)).filter(function (part) { return part.isWordLike; }).map(function (part) { return part.segment; }).filter(function (word, index, all) {
      return all.indexOf(word) === index && !stop.test(word) && (word.length > 1 || /[一-龯a-z0-9]/.test(word));
    });
    return words.length > 1 ? words.slice(0, 6) : [];
  }
  // 話し言葉に対応する関連資料。題名に関連語があるものだけを、一般向けから順に並べる。
  function relatedResults(list) {
    var guide = window.IchisouzoGuides && window.IchisouzoGuides.find(state.q);
    if (!guide || !guide.terms.length || state.series || list.length >= relatedLimit) return [];
    var seen = Object.create(null), terms = guide.terms.map(normalized), order = { general: 0, both: 0, unspecified: 1, professional: 2 };
    list.forEach(function (entry) { seen[entry.key || entry.u] = true; });
    var items = candidateItems(), entries = state.kind === 'all' ? grouped(items) : items;
    return entries.map(function (entry) {
      return { entry: entry, rank: seen[entry.key || entry.u] || state.topic && !topicRules[state.topic].test(entry.text) ? -1 : terms.findIndex(function (term) { return titleHas(entry, term); }) };
    }).filter(function (row) { return row.rank >= 0; }).sort(function (a, b) {
      return order[readerOf(a.entry)] - order[readerOf(b.entry)] || a.rank - b.rank || b.entry.d.localeCompare(a.entry.d) || byTitle(a.entry.t, b.entry.t);
    }).map(function (row) { return row.entry; });
  }
  function results(terms) {
    omittedTopics = [];
    var candidates = candidateItems();
    var list = (state.kind === 'all' ? grouped(candidates) : candidates).filter(function (item) {
      var text = state.kind === 'all' ? item.text : searchByGroup[item.group || item.u] || item.text;
      return (!state.topic || topicRules[state.topic].test(text)) && terms.every(function (term) { return matchesTerm(text, term); });
    });
    // 関連度では、検索語と一致する見出しを、タグだけが一致した新着より先に出す。
    function titleScore(entry) {
      var title = (entry.primary || entry).searchTitle;
      if (title === terms.join(' ')) return 4;
      if (title.startsWith(terms.join(' '))) return 3;
      if (terms.every(function (term) { return matchesTerm(title, term); })) return 2;
      var members = entry.members || [];
      return members.some(function (member) {
        return terms.every(function (term) { return matchesTerm(member.searchTitle, term); });
      }) ? 1 : 0;
    }
    list.sort(function (a, b) {
      if (state.sort === 'title') return byTitle(a.t, b.t);
      if (state.sort === 'recommended') {
        if (state.series) return seriesFor(a.primary || a).number - seriesFor(b.primary || b).number || byTitle(a.t, b.t);
        if (terms.length) {
          var scoreDifference = titleScore(b) - titleScore(a);
          if (scoreDifference) return scoreDifference;
        }
      }
      return b.d.localeCompare(a.d) || byTitle(a.t, b.t);
    });
    if (state.sort === 'recommended' && state.kind === 'all' && !state.series && !state.q && !state.topic && state.audience === 'all') {
      // 最初の一段に両方の読者と診断支援ツールへの入口を置く。重複は記事URLでのみまとめる。
      // 何も絞り込んでいない初期表示では、すぐ上の「新着記事」と同じ記事を一覧から外す。検索・絞り込みのときは外さない。
      var fresh = freshHomeURLs(), omitted = [];
      var featured = [], remaining = list.filter(function (topic) {
        var shown = fresh[topic.key] || topic.members.some(function (member) { return fresh[member.u]; });
        if (shown) omitted.push(topic);
        return !shown;
      });
      // 一覧が空になるときは外さない（公開数が少ないときの保険）。
      if (remaining.length) omittedTopics = omitted; else remaining = list.slice();
      [['記事', 'general'], ['記事', 'professional'], ['ツール', 'professional']].forEach(function (choice) {
        var index = remaining.findIndex(function (topic) { return topic.primary.k === choice[0] && (topic.a === choice[1] || topic.a === 'both') && (choice[0] !== 'ツール' || /頭痛/.test(topic.t)); });
        if (index >= 0) featured.push(remaining.splice(index, 1)[0]);
      });
      list = featured.concat(remaining);
    }
    return list;
  }
  function renderSeries() {
    var nav = $('series-navigation'); if (!nav) return;
    nav.hidden = !state.series;
    if (!state.series) { nav.innerHTML = ''; return; }
    var entries = seriesEntries(state.series), first = entries.find(function (entry) { return entry.number === 1; });
    nav.innerHTML = '<div class="series-heading"><span>回の順に学ぶ</span><strong>' + escapeHTML(seriesLabels[state.series]) + '</strong></div><div class="series-actions">' + (first ? '<a class="series-start" data-track href="' + escapeHTML(first.article.u) + '">第1回から読む <span aria-hidden="true">↗</span></a>' : '') + '<button class="series-clear" type="button" data-clear-series>シリーズの絞り込みを解除</button></div><p class="series-note">記事に明記された回番号で並べます。表示順を変更するときは「表示順」から選べます。</p>';
  }
  var narrowSearch = window.matchMedia('(max-width: 365px)');
  var originalExample = $('hero-q').placeholder;
  function fitExample() {
    $('hero-q').placeholder = narrowSearch.matches ? '例　頭痛、物忘れ' : originalExample;
  }
  fitExample();
  if (narrowSearch.addEventListener) narrowSearch.addEventListener('change', fitExample);

  var shownReader = 'all';
  var newsGrid = document.querySelector('#home-panel-new .medical-news-grid');
  var videoShelf = $('video-shelf');
  var defaultNews = newsGrid && newsGrid.innerHTML;
  var defaultVideos = videoShelf && videoShelf.innerHTML;
  function switchShelves(reader) {
    if (!newsGrid || !videoShelf || shownReader === reader) return;
    newsGrid.innerHTML = reader === 'all' ? defaultNews : $('news-' + reader).innerHTML;
    videoShelf.innerHTML = reader === 'all' ? defaultVideos : $('videos-' + reader).innerHTML;
    if (!videoShelf.querySelector('.home-video')) videoShelf.textContent = 'この対象の動画は準備中です。';
    $('videos-title').textContent = reader === 'all' ? '最新の解説動画' :
      (reader === 'general' ? '一般・ご家族向けの動画' : '医療者向けの動画');
    shownReader = reader;
  }

  function initReadingQuiz() {
    var quiz = $('reading-quiz');
    if (!quiz) return;
    var words = [['片頭痛','へんずつう'],['脳梗塞','のうこうそく'],['嚥下','えんげ'],['脳卒中','のうそっちゅう'],
      ['脊髄','せきずい'],['貧血','ひんけつ'],['不整脈','ふせいみゃく'],['複視','ふくし'],['耳鳴り','みみなり']];
    var pair = words[Math.floor((Date.now() + 9 * 3600000) / 86400000) % words.length];
    $('quiz-word').textContent = '「' + pair[0] + '」を何と読みますか？';
    var answer = $('quiz-answer'), toggle = quiz.querySelector('button');
    answer.textContent = pair[1] + '　';
    var link = document.createElement('a');
    link.href = './?q=' + encodeURIComponent(pair[0]) + '#library';
    link.textContent = '関連資料を見る →';
    answer.appendChild(link);
    toggle.onclick = function () {
      answer.hidden = !answer.hidden;
      toggle.setAttribute('aria-expanded', String(!answer.hidden));
      toggle.textContent = answer.hidden ? '読み方を確認する' : '答えを閉じる';
    };
    quiz.hidden = false;
  }
  initReadingQuiz();
  function updateHomeAudience() {
    switchShelves(state.audience);
    if ($('library-audience')) $('library-audience').value = state.audience;
    document.querySelectorAll('[data-home-url], [data-home-reader]').forEach(function (entry) {
      var item = byURL[entry.dataset.homeUrl], reader = item ? effectiveAudience(item) : entry.dataset.homeReader || 'unspecified';
      if (entry.closest("#home-panel-new") && shownReader !== "all") return;
      entry.hidden = state.audience !== 'all' && reader !== state.audience && reader !== 'both';
      var meta = entry.querySelector('.medical-news-date');
      if (meta && !meta.dataset.audienceLabel && reader !== 'unspecified') {
        meta.querySelector('.home-news-reader').textContent = ' · ' + audienceLabels[reader]; meta.dataset.audienceLabel = reader;
      }
    });
    document.querySelectorAll('.home-feed-panel').forEach(function (panel) {
      var entries = panel.querySelectorAll('[data-home-url], [data-home-reader]'), empty = panel.querySelector('.home-feed-empty');
      if (empty) empty.hidden = Array.prototype.some.call(entries, function (entry) { return !entry.hidden; });
    });
    var picks = document.querySelectorAll('.home-pick:not([hidden])').length;
    if ($('home-tab-picks')) $('home-tab-picks').textContent = 'おすすめ' + picks + '件';
    // 症状の候補から探すときも、直前に選んだ読者を引き継ぐ。
    $('hero-chips').querySelectorAll('[data-query]').forEach(function (chip) {
      var url = new URL('./', location.href); url.searchParams.set('q', chip.dataset.query);
      if (state.audience !== 'all') url.searchParams.set('audience', state.audience);
      chip.setAttribute('href', './' + url.search + '#library');
    });
    var assessment = document.querySelector('[data-discovery-route="assessment"]'), medication = document.querySelector('[data-discovery-route="medication"]');
    if (assessment && medication) {
      var general = state.audience === 'general';
      assessment.href = general ? 'https://check.ichisouzo-lab.com/' : './?audience=professional&kind=' + encodeURIComponent('ツール') + '&topic=' + encodeURIComponent('検査・診断') + '#library';
      assessment.querySelector('span').textContent = general ? '症状チェック' : '鑑別・評価';
      medication.href = general ? './?audience=general&kind=' + encodeURIComponent('図解') + '#library' : './?audience=professional&kind=' + encodeURIComponent('ツール') + '&topic=' + encodeURIComponent('薬・治療') + '&q=' + encodeURIComponent('計算') + '#library';
      medication.querySelector('span').textContent = general ? '図解で知る' : '薬剤の計算';
    }
  }
  function renderGuideResults() {
    var panel = $('guide-results'), found = window.IchisouzoGuides && window.IchisouzoGuides.find(state.q);
    var topic = normalized(state.q) === 'hit-6' ? 'hit6' : found && found.guide;
    // 119番の目安は、医療従事者向けに絞ったとき以外は形式や並び順に関係なく出す。
    var alertBox = $('search-emergency'), notice = found && state.audience !== 'professional' && !state.series ? found.urgent : null;
    alertBox.hidden = !notice;
    if (notice) {
      alertBox.querySelector('span').textContent = notice.text;
      if (notice.href) alertBox.querySelector('a').setAttribute('href', notice.href);
    }
    var show = !!topic && !state.series && !state.topic && state.sort === 'recommended' &&
      (state.kind === 'all' || (topic === 'hit6' && state.kind === 'ツール')) &&
      (topic !== 'hit6' || state.audience !== 'general');
    panel.hidden = !show;
    // 案内ページへのリンクが下に出るときは、枠の中のリンクを重ねない。
    alertBox.querySelector('a').hidden = show || !notice || !notice.href;
    if (!show) return;
    var fragment = { general: '#family', professional: '#clinical', all: '' }[state.audience];
    panel.querySelectorAll('a').forEach(function (link) {
      link.hidden = link.dataset.guide !== topic;
      // 119番の目安はページの先頭にあるので、そこを飛ばさない。
      if (link.dataset.guide !== 'hit6') link.hash = /119番/.test(link.textContent) ? '' : fragment;
    });
  }
  function render() {
    updateHomeAudience();
    $('library').classList.toggle('is-searching', compact);
    $('library').classList.toggle('has-topic', !!state.topic);
    $('show-routes').hidden = !compact;
    renderGuideResults();
    [['audience-filters', 'audience'], ['kind-filters', 'kind'], ['topic-filters', 'topic']].forEach(function (pair) {
      $(pair[0]).querySelectorAll('button').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset[pair[1]] === state[pair[1]])); });
    });
    if (!loaded) return;
    var list = results(queryTerms()), related = relatedResults(list), loose = [];
    if (!list.length && state.q && !state.series) {
      // 「頭痛の薬」のように名詞をつないだ言い方は、両方の語を含む資料を関連する資料より先に出す。
      loose = related.length && !/^[^のがをはにでと\s]+の[^のがをはにでと\s]+$/.test(normalized(state.q)) ? [] : looseTerms();
      list = loose.length ? results(loose) : [];
      if (!list.length && !related.length && loose.length) {
        // 関連する資料もないときは、漢字・カタカナ・英数字の語だけでもう一度探す。
        loose = loose.filter(function (word) { return /^[一-龯々ァ-ヶーa-z0-9-]+$/.test(word); });
        list = loose.length ? results(loose) : [];
      }
      if (list.length) related = relatedResults(list);
    }
    var draw = state.kind === 'all' ? topicCard : card, heading = '<p class="related-heading"><strong>関連する資料</strong><span>検索した言葉に近い内容の資料です。診断を示すものではありません。</span></p>';
    $('content-grid').innerHTML = list.slice(0, limit).map(draw).join('') + (related.length && limit > list.length ? heading + related.slice(0, limit - list.length).map(draw).join('') : '');
    $('content-grid').setAttribute('aria-busy', 'false');
    // 件数は「新着記事」に回した分も含めた全体を示す。
    var all = list.concat(omittedTopics);
    var unit = state.kind === 'all' ? 'テーマ' : '件', count = state.kind === 'all' ? '（' + all.reduce(function (total, topic) { return total + topic.members.length; }, 0).toLocaleString('ja-JP') + 'コンテンツ）' : '';
    $('result-status').textContent = all.length.toLocaleString('ja-JP') + unit + count + (state.q ? '「' + state.q + '」' : '') + (related.length ? '＋関連する資料' + related.length + unit : '') + ' / ' + Math.min(limit, list.length + related.length) + unit + 'を表示';
    if (!list.length && related.length) $('result-status').textContent = '「' + state.q + '」と書かれた資料はありません。関連する資料 ' + related.length + unit;
    if (list.length && loose.length) $('result-status').textContent = loose.map(function (word) { return '「' + word + '」'; }).join('') + 'を含む資料 ' + list.length.toLocaleString('ja-JP') + unit + (related.length ? '＋関連する資料' + related.length + unit : '') + ' / ' + Math.min(limit, list.length + related.length) + unit + 'を表示';
    if (omittedTopics.length) {
      // 注記は途中で折り返さないよう、ひとかたまりの要素にする。
      var note = document.createElement('span');
      note.className = 'result-note';
      note.textContent = '（新着の' + omittedTopics.length + '件は上に掲載）';
      $('result-status').appendChild(note);
    }
    $('empty-state').hidden = list.length + related.length !== 0;
    // 読者で絞ったために0件のときは、絞り込みを外せば見つかる件数を示す。
    var reader = state.audience, wider = 0;
    if (!$('empty-state').hidden && reader !== 'all') { state.audience = 'all'; wider = results(queryTerms()).length; state.audience = reader; }
    $('all-readers').hidden = !wider;
    $('all-readers').textContent = 'すべての読者で探す（' + wider + unit + '）';
    $('load-more').hidden = list.length + related.length <= limit;
    $('fulltext-link').href = 'https://blog.ichisouzo-lab.com/search?q=' + encodeURIComponent(state.q || state.topic);
    $('reset-filters').hidden = !state.q && !state.topic && !state.series && state.audience === 'all' && state.kind === 'all';
    bindImages($('content-grid'));
    if ($('home-panel-picks')) bindImages($('home-panel-picks'));
    renderSeries();
  }
  function bindImages(root) {
    // 図解は thumbs/ の軽量版（16:9のWebP）を使う。原寸PNG（1枚約2MB）へは切り替えない。
    root.querySelectorAll('img[data-fallback-url]').forEach(function (img) {
      if (img.dataset.fallbackBound) return;
      img.dataset.fallbackBound = 'true';
      function fallbackArt() {
        var item = byURL[img.dataset.fallbackUrl];
        var card = img.closest('.content-card'); if (card) card.classList.add('no-preview');
        if (item) { var box = document.createElement('div'); box.innerHTML = art(item); img.replaceWith(box.firstChild); }
        else img.hidden = true;
      }
      function checkPlaceholder() {
        // YouTubeの小さな灰色代替画像はHTTP 200でもサムネイルとして表示しない。
        if (img.src.indexOf('https://i.ytimg.com/') === 0 && /\/hqdefault\.jpg$/.test(img.src) && img.naturalWidth <= 120 && img.naturalHeight <= 90) fallbackArt();
      }
      img.addEventListener('load', checkPlaceholder);
      img.addEventListener('error', fallbackArt);
      if (img.complete) { if (img.naturalWidth) checkPlaceholder(); else img.dispatchEvent(new Event('error')); }
    });
  }
  function change(push) { limit = pageSize; $('hero-q').value = state.q; updateURL(push); render(); }
  function savedUI() {
    $('saved-count').textContent = saved.length;
    $('open-collection').setAttribute('aria-label', 'あとで読む：' + saved.length + '件');
    document.querySelectorAll('[data-save]').forEach(function (button) {
      var isSaved = saved.some(function (x) { return x.u === button.dataset.save; });
      var item = byURL[button.dataset.save] || saved.find(function (x) { return x.u === button.dataset.save; }) || recent.find(function (x) { return x.u === button.dataset.save; });
      button.setAttribute('aria-pressed', String(isSaved));
      if (item) button.setAttribute('aria-label', (isSaved ? '保存を解除：' : 'あとで読むに保存：') + item.k + '：' + item.t);
    });
  }
  function renderCollection() {
    var data = collectionView === 'saved' ? saved : recent;
    document.querySelectorAll('[data-collection]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.collection === collectionView)); });
    $('collection-list').innerHTML = data.length ? data.map(function (item) { return '<div class="collection-item"><a data-track href="' + escapeHTML(item.u) + '"><span>' + item.k + ' ・ ' + audienceLabels[item.a] + '</span><h3>' + escapeHTML(item.t) + '</h3></a>' + saveMarkup(item) + '</div>'; }).join('') : '<div class="collection-empty">' + (collectionView === 'saved' ? '気になるコンテンツのしおりボタンを押すと、<br>ここに保存されます。' : 'このページから開いたコンテンツが<br>ここに表示されます。') + '</div>';
    $('clear-history').hidden = collectionView !== 'recent' || !recent.length;
  }
  function toggleSaved(url) {
    var idx = saved.findIndex(function (x) { return x.u === url; });
    var item = byURL[url] || recent.find(function (x) { return x.u === url; });
    if (idx >= 0) saved.splice(idx, 1);
    else if (item) { if (saved.length >= 200) { toast('保存は200件までです。不要な保存を解除してください。'); return; } saved.unshift(item); }
    else return;
    var persisted = writeStore('ichisouzo-saved', saved);
    savedUI();
    if ($('collection-dialog').open) { renderCollection(); $('close-collection').focus(); }
    toast(persisted ? (idx >= 0 ? '保存を解除しました' : 'あとで読むに保存しました') : 'ブラウザーに保存できないため、この画面内だけで保持します');
  }
  function track(url) {
    var item = byURL[url] || saved.find(function (x) { return x.u === url; });
    if (!item) return;
    recent = [item].concat(recent.filter(function (x) { return x.u !== url; })).slice(0, 30);
    writeStore('ichisouzo-recent', recent);
  }
  var menu = document.querySelector('.menu-button'), nav = $('global-nav');
  function closeMenu() { menu.setAttribute('aria-expanded', 'false'); menu.setAttribute('aria-label', 'メニューを開く'); nav.classList.remove('open'); }
  menu.addEventListener('click', function () { var open = menu.getAttribute('aria-expanded') !== 'true'; menu.setAttribute('aria-expanded', String(open)); menu.setAttribute('aria-label', open ? 'メニューを閉じる' : 'メニューを開く'); nav.classList.toggle('open', open); });
  nav.addEventListener('click', closeMenu);
  document.addEventListener('keydown', function (event) { if (event.key === 'Escape') closeMenu(); if (event.key === '/' && !event.ctrlKey && !event.metaKey && !event.altKey && !event.target.isContentEditable && !/INPUT|TEXTAREA|SELECT/.test(event.target.tagName) && !$('collection-dialog').open) { event.preventDefault(); $('site-search').focus(); } });
  document.addEventListener('click', function (event) {
    var save = event.target.closest('[data-save]'); if (save) { toggleSaved(save.dataset.save); return; }
    var trackLink = event.target.closest('a[data-track]'); if (trackLink) track(trackLink.href);
    var seriesLink = event.target.closest('[data-series-id]');
    if (seriesLink && Object.prototype.hasOwnProperty.call(seriesLabels, seriesLink.dataset.seriesId)) {
      event.preventDefault(); state = { q: '', audience: 'all', kind: 'all', topic: '', sort: 'recommended', series: seriesLink.dataset.seriesId };
      $('site-search').value = ''; $('sort-order').value = state.sort; compact = true; change(true); $('library').scrollIntoView({ block: 'start', behavior: 'smooth' });
    }
    var series = event.target.closest('[data-series]'); if (series) { state = { q: series.dataset.series, audience: 'all', kind: 'all', topic: '', sort: 'recommended', series: '' }; $('site-search').value = state.q; $('sort-order').value = state.sort; change(true); }
    if (event.target.closest('[data-clear-series]')) { state.series = ''; change(true); }
    var kind = event.target.closest('[data-kind-link]'); if (kind) { state.kind = kind.dataset.kindLink; state.q = ''; state.topic = ''; state.series = ''; $('site-search').value = ''; change(true); }
  });
  document.addEventListener('auxclick', function (event) { var link = event.target.closest('a[data-track]'); if (link && event.button === 1) track(link.href); });
  [['audience-filters', 'audience'], ['kind-filters', 'kind'], ['topic-filters', 'topic']].forEach(function (pair) { $(pair[0]).addEventListener('click', function (event) { var b = event.target.closest('button'); if (!b) return; var value = b.dataset[pair[1]]; state[pair[1]] = pair[1] === 'topic' && state.topic === value ? '' : value; change(true); }); });
  if ($('library-audience')) $('library-audience').addEventListener('change', function () { state.audience = this.value; change(true); });
  document.querySelectorAll('[data-home-show-all]').forEach(function (link) { link.addEventListener('click', function (event) { if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return; event.preventDefault(); state.audience = 'all'; change(true); }); });
  $('site-search').addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { state.q = $('site-search').value.slice(0, 200); change(false); }, 160); });
  $('search-form').addEventListener('submit', function (event) { event.preventDefault(); clearTimeout(timer); state.q = $('site-search').value.slice(0, 200); compact = !!state.q; change(true); if (window.matchMedia('(pointer: coarse)').matches) $('site-search').blur(); showLibrary(); });
  $('show-routes').addEventListener('click', function () { compact = false; render(); showLibrary(); $('library').querySelector('.purpose-links a').focus({ preventScroll: true }); });
  // ヒーローの検索窓と症状の候補は、新しい検索として下の一覧に結果を出す。JavaScriptが無い場合は ?q= のリンクとして働く。
  function showLibrary() { $('library').scrollIntoView({ block: 'start', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' }); }
  function searchFromHero(query) {
    clearTimeout(timer);
    state = { q: query.slice(0, 200), audience: state.audience, kind: 'all', topic: '', sort: 'recommended', series: '' };
    $('site-search').value = state.q; $('hero-q').value = state.q; $('sort-order').value = state.sort;
    compact = !!state.q; change(true);
    if (!$('guide-results').hidden) $('guide-results').querySelector('a:not([hidden])').focus({ preventScroll: true });
    showLibrary();
  }
  $('hero-search').addEventListener('submit', function (event) { event.preventDefault(); searchFromHero($('hero-q').value.trim()); });
  $('hero-chips').addEventListener('click', function (event) { var chip = event.target.closest('[data-query]'); if (!chip || event.ctrlKey || event.metaKey || event.shiftKey) return; event.preventDefault(); searchFromHero(chip.dataset.query); });
  $('sort-order').addEventListener('change', function () { state.sort = this.value; change(true); });
  $('all-readers').addEventListener('click', function () { state.audience = 'all'; change(true); showLibrary(); $('result-status').focus({ preventScroll: true }); });
  $('reset-filters').addEventListener('click', function () { state = { q: '', audience: 'all', kind: 'all', topic: '', sort: 'recommended', series: '' }; $('site-search').value = ''; $('sort-order').value = 'recommended'; compact = false; change(true); });
  $('load-more').addEventListener('click', function () { var old = limit; limit += pageSize; render(); var next = $('content-grid').querySelectorAll('.content-card')[old]; if (next) next.querySelector('a').focus({ preventScroll: true }); });
  window.addEventListener('popstate', function () { readURL(); limit = pageSize; render(); });
  $('share-search').addEventListener('click', function () { updateURL(false); var url = new URL(location.href); url.hash = 'library'; if (!navigator.clipboard) { toast('アドレスバーのURLをコピーして共有できます'); return; } navigator.clipboard.writeText(url.href).then(function () { toast('検索条件のリンクをコピーしました'); }).catch(function () { toast('アドレスバーのURLをコピーして共有できます'); }); });
  $('open-collection').addEventListener('click', function () { renderCollection(); $('collection-dialog').showModal(); });
  $('close-collection').addEventListener('click', function () { $('collection-dialog').close(); });
  $('collection-dialog').addEventListener('click', function (event) { if (event.target === this) { var rect = this.getBoundingClientRect(); if (event.clientX < rect.left || event.clientX > rect.right) this.close(); } });
  document.querySelectorAll('[data-collection]').forEach(function (b) { b.addEventListener('click', function () { collectionView = b.dataset.collection; renderCollection(); }); });
  $('clear-history').addEventListener('click', function () { recent = []; var persisted = writeStore('ichisouzo-recent', recent); renderCollection(); toast(persisted ? '閲覧履歴を消去しました' : '保存領域にアクセスできず、履歴の消去を記録できませんでした'); });
  function themeUI() { var dark = document.documentElement.dataset.theme === 'dark'; $('theme-toggle').setAttribute('aria-pressed', String(dark)); $('theme-toggle').setAttribute('aria-label', dark ? 'ライトモードに切り替える' : 'ダークモードに切り替える'); }
  $('theme-toggle').addEventListener('click', function () { var dark = document.documentElement.dataset.theme !== 'dark'; document.documentElement.dataset.theme = dark ? 'dark' : 'light'; try { localStorage.setItem('ichisouzo-theme', dark ? 'dark' : 'light'); } catch (e) {} themeUI(); });
  window.addEventListener('storage', function (event) { if (event.key === 'ichisouzo-saved' || event.key === 'ichisouzo-recent') { saved = readStore('ichisouzo-saved'); recent = readStore('ichisouzo-recent'); savedUI(); if ($('collection-dialog').open) renderCollection(); } });
  function updateRSS(xml) {
    var doc = new DOMParser().parseFromString(xml, 'application/xml');
    if (doc.querySelector('parsererror')) throw new Error('rss');
    var records = Array.prototype.map.call(doc.querySelectorAll('item'), function (node) {
      function val(tag) { var n = node.querySelector(tag); return n ? n.textContent.trim() : ''; }
      var tags = Array.prototype.map.call(node.querySelectorAll('category'), function (x) { return x.textContent.trim(); });
      var date = new Date(val('pubDate'));
      // フィードの暦日を優先し、時差で前日へずらさない。
      var formatted = isNaN(date.getTime()) ? '' : new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Tokyo' }).format(date);
      return { t: val('title'), u: safeURL(val('link'), ['blog.ichisouzo-lab.com']), k: '記事', a: classify(val('title'), tags), d: formatted, tags: tags };
    });
    if (!records.some(function (item) { return clean(item); })) throw new Error('empty rss');
    merge(records);
  }
  function updateManifest(data, kind) {
    var entries = data[kind === '図解' ? 'items' : 'decks']; if (!Array.isArray(entries) || !entries.length) throw new Error('manifest');
    var records = [];
    entries.forEach(function (item) {
      if (!item || !/^[a-zA-Z0-9_-]+$/.test(item.slug || '') || typeof item.title !== 'string') return;
      var tags = (Array.isArray(item.tags) ? item.tags : []).concat([item.audience || '', item.subtitle || '']);
      var record = { t: item.title, u: 'https://tools.ichisouzo-lab.com/' + (kind === '図解' ? 'infographics/' : 'slides/') + item.slug + '/', k: kind, a: classify(item.title, tags), d: item.date || item.published_date || '', tags: tags, pages: kind === 'スライド' ? item.slide_count : 0, group: item.blog_url };
      // 軽量サムネイルは日次更新で作る。未作成の新着は代替図柄で表示する。
      if (kind === '図解') record.img = 'thumbs/' + item.slug + '.webp';
      else record.img = record.u + 'card.webp';  // スライドは診断支援ツール側の一覧カード画像
      records.push(record);
      if (/^[\w-]{11}$/.test(item.youtube_id || '')) records.push({ t: item.title, u: 'https://www.youtube.com/watch?v=' + item.youtube_id, k: '動画', a: record.a, d: record.d, tags: tags, img: 'https://i.ytimg.com/vi/' + item.youtube_id + '/hqdefault.jpg', group: item.blog_url });
      if (kind === '図解' && safeURL(item.blog_url, ['blog.ichisouzo-lab.com'])) { articleImages[item.blog_url] = record.img; if (byURL[item.blog_url]) byURL[item.blog_url].img = record.img; }
    });
    merge(records);
  }
  function refreshPublic() {
    return Promise.allSettled([
      fetchText('https://blog.ichisouzo-lab.com/rss').then(updateRSS),
      fetchText('https://tools.ichisouzo-lab.com/infographics/manifest.json').then(function (s) { updateManifest(JSON.parse(s), '図解'); }),
      fetchText('https://tools.ichisouzo-lab.com/slides/manifest.json').then(function (s) { updateManifest(JSON.parse(s), 'スライド'); })
    ]).then(function (statuses) {
      if (!loaded && catalog.length) { loaded = true; render(); }
      else if (loaded) render();
      var complete = statuses.every(function (x) { return x.status === 'fulfilled'; });
      $('catalog-status').textContent = complete ? '公開ブログ・資料一覧の新着を反映しています。読者の絞り込みは対象が明記された情報のみ。' : '保存済みのカタログを表示しています。一部の新着情報は取得できませんでした。';
      if (!catalog.length) { $('result-status').textContent = '検索データを取得できませんでした'; $('content-grid').setAttribute('aria-busy', 'false'); $('empty-state').hidden = false; $('empty-state').querySelector('h3').textContent = '検索データを読み込めません'; $('empty-state').querySelector('p').textContent = '通信をご確認のうえ再読み込みするか、ブログ一覧をご利用ください。'; }
    });
  }
  // JavaScriptが無効なら各枠を縦に表示し、有効なときだけアクセシブルなタブにする。
  function initHomeFeed() {
    var tablist = $('home-feed-tabs'); if (!tablist) return;
    var tabs = Array.prototype.slice.call(tablist.querySelectorAll('[role="tab"]'));
    function activate(tab, focus) {
      tabs.forEach(function (candidate) {
        var selected = candidate === tab, panel = $(candidate.getAttribute('aria-controls'));
        candidate.setAttribute('aria-selected', String(selected)); candidate.tabIndex = selected ? 0 : -1;
        panel.hidden = !selected; panel.setAttribute('role', 'tabpanel'); panel.setAttribute('aria-labelledby', candidate.id); panel.tabIndex = 0;
      });
      if (focus) tab.focus();
    }
    function fromHash() {
      if (location.hash === '#recent-updates' || location.hash === '#home-panel-updates') activate($('home-tab-updates'), false);
      else if (location.hash === '#home-panel-picks') activate($('home-tab-picks'), false);
    }
    tablist.hidden = false; document.documentElement.classList.add('home-enhanced'); activate(tabs[0], false); fromHash();
    tabs.forEach(function (tab, index) {
      tab.addEventListener('click', function () { activate(tab, false); });
      tab.addEventListener('keydown', function (event) {
        var next = event.key === 'ArrowRight' ? (index + 1) % tabs.length : event.key === 'ArrowLeft' ? (index + tabs.length - 1) % tabs.length : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
        if (next >= 0) { event.preventDefault(); activate(tabs[next], true); }
      });
    });
    window.addEventListener('hashchange', fromHash);
  }
  // スマホでは下の3節を要点だけにして、続きをボタンで開く（畳む見た目はCSSの幅680px以下だけ）。
  // JavaScriptが無効ならボタンは出ず、全部表示のまま。ページ内リンクの飛び先が畳んだ中にあれば開く。
  function initFold() {
    var buttons = Array.prototype.slice.call(document.querySelectorAll('.fold-toggle')); if (!buttons.length) return;
    function setOpen(section, open) {
      if (open) section.classList.add('fold-open'); else section.classList.remove('fold-open');
      buttons.forEach(function (button) { if (button.getAttribute('data-fold') === section.id) button.setAttribute('aria-expanded', String(open)); });
    }
    function hashTarget() {
      var id = location.hash.slice(1);
      try { id = decodeURIComponent(id); } catch (error) { return null; }
      return id ? $(id) : null;
    }
    function topOf(target) { return target ? target.getBoundingClientRect().top : 0; }
    // 飛び先を囲む節（と折りたたみ）を開き、位置がずれたら飛び先へ合わせ直す。
    function reveal(target, before) {
      var node;
      if (!target) return;
      for (node = target; node && node !== document.body; node = node.parentNode) {
        if (node.classList && node.classList.contains('fold-on') && !node.classList.contains('fold-open')) setOpen(node, true);
        if (node.tagName === 'DETAILS' && !node.open) node.open = true;
      }
      if (Math.abs(topOf(target) - before) > 1) target.scrollIntoView(true);
    }
    var first = hashTarget(), firstTop = topOf(first);
    buttons.forEach(function (button) {
      var section = $(button.getAttribute('data-fold')); if (!section) return;
      if (section.id === 'columns' && !section.querySelector('.column-card')) return;
      section.classList.add('fold-on');
      button.addEventListener('click', function () {
        var open = !section.classList.contains('fold-open');
        setOpen(section, open);
        if (!open && section.getBoundingClientRect().top < 0) section.scrollIntoView(true);
      });
    });
    reveal(first, firstTop);
    window.addEventListener('hashchange', function () { var target = hashTarget(); reveal(target, topOf(target)); });
  }
  initHomeFeed(); initFold(); readURL(); render(); savedUI(); themeUI();
  // カタログは6時間ごとに更新する（GitHubの定期実行は数時間遅れることがある）。
  // 更新から12時間以内は、ブログRSS（約1.6MB）などを表示のたびに取得しない。
  var freshFor = 12 * 60 * 60 * 1000;
  var catalogUpdated;
  function scheduleRefresh(updated) {
    var age = Date.now() - updated;
    if (!loaded) { refreshPublic(); return; }
    if (age >= 0 && age < freshFor) {
      $('catalog-status').textContent = '公開ブログ・資料一覧を' + new Date(updated).toLocaleString('ja-JP', { timeZone: 'Asia/Tokyo', month: 'long', day: 'numeric', hour: 'numeric', minute: '2-digit' }) + 'に反映したカタログです。読者の絞り込みは対象が明記された情報のみ。';
      keepPlace();
      return;
    }
    (window.requestIdleCallback || function (callback) { return setTimeout(callback, 1200); })(function () { refreshPublic(); }, { timeout: 3000 });
  }
  // 最初の内容が画面に出てから呼ぶ。「手が空いた」や「次の描画」の合図は、実際に画面へ出る前に来ることがある。裏で開いたタブと古いブラウザでは3秒で始める。
  function afterPaint(next) {
    var done = false;
    function go() { if (!done) { done = true; next(); } }
    try {
      new PerformanceObserver(function (list, observer) {
        if (list.getEntriesByName('first-contentful-paint').length) { observer.disconnect(); go(); }
      }).observe({ type: 'paint', buffered: true });
    } catch (e) {}
    setTimeout(go, 3000);
  }
  // 検索データ（圧縮後で約165KB）は最初の画面に要らないので、画面が出てから読む。
  // 検索や絞り込みのURL・ページ内リンクで来たときと、何か操作したときは待たずに読む。
  var starters = ['click', 'focusin', 'keydown', 'touchstart', 'wheel'], catalogStarted = false;
  // 一覧のカードは後から差し込むので、下の欄へページ内リンクで来ていると位置がずれる。自分で動かしていなければ飛び先へ合わせ直す。
  var movedByHand = false;
  ['wheel', 'touchmove'].forEach(function (name) { document.addEventListener(name, function () { movedByHand = true; }, { passive: true }); });
  document.addEventListener('keydown', function (event) { if (/^(Arrow|Page|Home|End| )/.test(event.key)) movedByHand = true; });
  window.addEventListener('hashchange', function () { movedByHand = false; });
  function keepPlace() {
    var id = location.hash.slice(1), target;
    try { target = id && !movedByHand ? $(decodeURIComponent(id)) : null; } catch (error) { target = null; }
    if (target && $('content-grid').compareDocumentPosition(target) & Node.DOCUMENT_POSITION_FOLLOWING) target.scrollIntoView();
  }
  // 冒頭の光（assets/lumen-ui.js）は、同じカタログと同じ探し方を使う。光の数と、下の一覧の件数を食い違わせないため。
  function asIfSearching(query, work) {
    var kept = state, left = omittedTopics;
    state = { q: query.slice(0, 200), audience: kept.audience, kind: 'all', topic: '', sort: 'recommended', series: '' };
    try { return work(); } finally { state = kept; omittedTopics = left; }
  }
  function shareCatalog() {
    window.IchisouzoCatalog = {
      items: catalog,
      find: function (query) {
        return asIfSearching(query, function () {
          var terms = queryTerms(), found = terms.length ? results(terms) : [];
          if (terms.length && !found.length && looseTerms().length) found = results(looseTerms());
          return found.reduce(function (all, topic) { return all.concat(topic.members); }, []);
        });
      },
      readable: function () { return asIfSearching('', candidateItems); }
    };
    try { document.dispatchEvent(new CustomEvent('ichisouzo:catalog')); } catch (e) {}
  }
  function showCatalog() { loaded = true; render(); keepPlace(); shareCatalog(); }
  function startCatalog() {
    if (catalogStarted) return;
    catalogStarted = true;
    starters.forEach(function (name) { document.removeEventListener(name, startCatalog, true); });
    catalogUpdated = fetchText('catalog-meta.json').then(function (s) { return Date.parse(JSON.parse(s).updated) || 0; }).catch(function () { return 0; });
    fetchText('search-index.json').then(function (s) { var data = JSON.parse(s); if (!Array.isArray(data)) throw new Error('catalog'); return cleanInSlices(data); }).then(function (records) { mergeRecords(records); return cleanInSlices([]); }).then(showCatalog).catch(function () { $('catalog-status').textContent = '公開サイトから検索情報を取得しています…'; }).finally(function () { catalogUpdated.then(scheduleRefresh); });
  }
  if (location.search || location.hash || document.readyState === 'complete') startCatalog();
  else {
    starters.forEach(function (name) { document.addEventListener(name, startCatalog, { capture: true, passive: true }); });
    window.addEventListener('load', function () { afterPaint(startCatalog); });
  }
})();
