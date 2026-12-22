/* アクセス計測。scripts/stage_site.py が公開時に各ページへ読み込みタグを入れる。
 * 送るのは、見たページ・直前のページ・押したリンクの行き先（どれも「?」より後ろは落とす）と、どの欄のリンクかだけ。
 * 検索語・読者の選択・保存した資料は送らない。本番のホスト以外では動かない。
 * Google側の自動計測に検索語を読ませないため、本体は assets/measure.html の中で動かす。 */
(function () {
  'use strict';
  if (location.hostname !== 'ichisouzo-lab.com') return;
  function clean(url) {
    if (!url) return '';
    try { var u = new URL(url, location.href); return /^https?:$/.test(u.protocol) ? u.origin + u.pathname : ''; } catch (e) { return ''; }
  }
  var page = { page_location: clean(location.href), page_referrer: clean(document.referrer), page_title: document.title };
  var frame = document.createElement('iframe'), waiting = [], ready = false;
  frame.style.cssText = 'position:fixed;left:0;bottom:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none';
  frame.title = 'アクセス計測'; frame.tabIndex = -1;
  frame.setAttribute('aria-hidden', 'true');
  frame.referrerPolicy = 'origin'; // 親ページのURL（検索語を含むことがある）を渡さない
  function send(name, data) {
    if (ready) frame.contentWindow.gtag('event', name, data); else waiting.push([name, data]);
  }
  frame.addEventListener('load', function () {
    if (ready || !frame.contentWindow.measure) return;
    frame.contentWindow.measure(page); ready = true;
    waiting.splice(0).forEach(function (item) { send(item[0], item[1]); });
  });
  frame.src = '/assets/measure.html';
  function start() { document.body.appendChild(frame); }
  // 画面の表示と取り合わないよう、最初の内容が画面に出てから呼ぶ。「手が空いた」や「次の描画」の合図は、実際に画面へ出る前に来ることがある。裏で開いたタブと古いブラウザでは3秒で始める。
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
  function startAfterPaint() { afterPaint(start); }
  if (document.readyState === 'complete') startAfterPaint(); else window.addEventListener('load', startAfterPaint);
  /* どの欄のリンクが押されたか。欄ごとにイベント名を分け、管理画面の追加設定なしで件数を見られるようにする。 */
  document.addEventListener('click', function (event) {
    var link = event.target.closest && event.target.closest('a[href]');
    if (!link) return;
    var area = link.closest('section[id],aside[class],header,footer,dialog');
    var name = !area ? 'page' : area.id || (area.className || '').split(' ')[0] || area.tagName;
    send('click_' + name.toLowerCase().replace(/[^a-z0-9]+/g, '_').slice(0, 30), { link_to: clean(link.href).slice(0, 100) });
  });
})();
