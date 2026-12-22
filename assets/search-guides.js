/* 話し言葉の検索から「関連する案内」と「関連する資料」を選ぶ表（2026-12-22）。
   症状と病名は同義語にしない。検索語に一致した資料とは分けて、関連として示すためだけに使う。
   terms は公開記事の題名に実際にある言葉だけを書く。増減したら tests/browser_search.py を通す。
   119番の文言は総務省消防庁「救急車を上手に使いましょう」と照合済み（docs/home-stage2-20261222/DELIVERY.md）。
   古い iOS Safari でも動くよう var と function で書く。 */
(function () {
  'use strict';
  var urgent = {
    stroke: { text: '突然現れたときは、すぐに119番へ連絡してください。軽く見えても、数分で治まっても同じです。', href: 'stroke.html' },
    // 病名で探した人には、どの症状のことかを書く。
    strokeName: { text: '顔の片側が動かない、片方の手足に力が入らない、ろれつが回らないなどの症状が突然現れたときは、すぐに119番へ連絡してください。', href: 'stroke.html' },
    vertigo: { text: '支えなしでは立てないほど急にふらつくときは、すぐに119番へ連絡してください。', href: 'vertigo.html' },
    numbness: { text: '顔や手足の片側が突然しびれたときは、すぐに119番へ連絡してください。', href: 'numbness.html' },
    headache: { text: '突然の激しい頭痛は、すぐに119番へ連絡してください。', href: 'headache.html' },
    seizure: { text: 'けいれんが5分以上続くとき、止まっても意識が戻らないときは、すぐに119番へ連絡してください。', href: 'epilepsy.html' },
    faint: { text: '意識がない、返事がない、もうろうとしているときは、すぐに119番へ連絡してください。', href: '' },
    chest: { text: '胸が締めつけられるような痛みが2〜3分続くとき、突然の激しい痛みや急な息切れがあるときは、すぐに119番へ連絡してください。', href: '' }
  };
  // 上から順に調べ、最初に当てはまった1行だけを使う。狭い言い方を先に置く。
  var rules = [
    { when: /(頭|あたま).{0,4}(打|ぶつ|うっ)/, terms: ['頭をぶつけ'] },
    { when: /(まぶた|目|顔|頬|ほほ).{0,6}(ピクピク|ぴくぴく|ピクつ|ぴくつ|けいれん|痙攣)/, terms: ['目がピクピク', '顔がピクピク', '片側顔面', '眼瞼けいれん'] },
    { when: /(顔|かお|口|くち|頬|ほほ).{0,8}(動か|動き|うごか|ゆが|歪|曲が|まが|垂れ|下が|麻痺|まひ|マヒ)/, terms: ['顔がゆがむ', '顔面神経麻痺'], guide: 'stroke', urgent: 'stroke' },
    { when: /(ろれつ|呂律|言葉|ことば|しゃべ|喋|うまく話|話せな|話しに|話しづ).{0,8}(回|まわ|出な|出に|出て|でな|でて|にく|づら|せな|れな|な)|話せな|^(ろれつ|呂律)$/, terms: ['ろれつが回', '脳卒中とtia', '失語', '構音障害'], guide: 'stroke', urgent: 'stroke' },
    { when: /二重に|ダブって見|だぶって見|(二つ|2つ|ふたつ)に見|視野.{0,4}(狭|欠)|(目|片目|急に|突然).{0,8}(見えな|見えにく|みえな)|見える範囲/, terms: ['二重に見え', '複視', '半盲'], guide: 'stroke', urgent: 'stroke' },
    { when: /むずむず|ムズムズ/, terms: ['むずむず脚'], guide: 'sleep' },
    { when: /(足|あし|脚|ふくらはぎ).{0,4}(つる|つっ|つり|攣)|こむら/, terms: ['足がつる'] },
    { when: /しびれ|痺れ|ピリピリ|ぴりぴり|ビリビリ|びりびり|ジンジン|じんじん|感覚が(な|に|鈍)/, terms: ['しびれ', '手根管', '坐骨神経痛'], guide: 'numbness', urgent: 'numbness' },
    { when: /(震え|ふるえ|振るえ|震わ)/, terms: ['震える', 'ふるえ', '手の震え', '振戦'], guide: 'parkinson' },
    { when: /(動作|動き).{0,4}(遅|おそ|にぶ|鈍)|小刻み|すり足/, terms: ['歩き方', 'パーキンソン病の非運動症状', 'パーキンソン病とは'], guide: 'parkinson' },
    { when: /歩(き|け|行).{0,6}(にく|づら|な|遅|ふらつ|おかし)|つまず|つまづ|転び|転ぶ|ころび|ころぶ|転倒/, terms: ['歩き方', 'つまずき', '転倒予防'] },
    { when: /(半身|片側|片方|左側|右側|手|足|腕|脚|体|からだ).{0,8}(動か|うごか|力が|力の|入らな|麻痺|まひ|マヒ)|力が(入|はい)|脱力/, terms: ['力が入らない', '筋力低下', '脳卒中とtia'], guide: 'stroke', urgent: 'stroke' },
    { when: /立ちくら|たちくら|立ち上が.{0,6}(くら|ふら)/, terms: ['立ちくらみ', '起立性低血圧'], guide: 'vertigo' },
    { when: /目が(回|まわ)|めまい|眩暈|ふらつ|ふらふら|フラフラ|ふわふわ|フワフワ|くらくら|クラクラ|ぐるぐる|グルグル|よろけ|よろめ/, terms: ['めまい', 'ふらつき', '立ちくらみ'], guide: 'vertigo', urgent: 'vertigo' },
    { when: /ひきつけ|(けいれん|痙攣)(?!性)|(^|[^抗])発作(?!性|型|薬|間)|白目|泡を(吹|ふ)/, terms: ['けいれん', 'てんかん発作'], guide: 'epilepsy', urgent: 'seizure' },
    { when: /(意識|気)(が|を)?.{0,4}(な|失|うしな|遠|飛)|失神|気絶|(急に|突然|バタ|ばた).{0,3}倒れ/, terms: ['失神', '意識消失', '意識を失う'], guide: 'epilepsy', urgent: 'faint' },
    { when: /胸.{0,6}(痛|いた|苦し|締め|しめ|圧迫)/, terms: ['胸痛'], urgent: 'chest' },
    { when: /(息|呼吸).{0,4}(苦し|くるし|切れ|できな|しにく|しづら|止ま|とま)/, terms: ['呼吸困難', '息切れ', '睡眠時無呼吸'], urgent: 'chest' },
    { when: /(昼|日中).{0,4}(眠|ねむ)|居眠り|いびき/, terms: ['昼間ねむい', '睡眠時無呼吸', 'いびき'], guide: 'sleep' },
    { when: /眠れ|ねむれ|寝れ|寝られ|寝付|寝つ|不眠|(夜|途中|何度も|朝早く).{0,8}目が(覚|さ)|眠りが浅/, terms: ['眠れない', '不眠'], guide: 'sleep' },
    { when: /忘れ|わすれ|ぼけ|ボケ|思い出せ|名前が出|同じ(こと|事|話)|道に迷|認知症か/, terms: ['物忘れ', '名前が出てこない', '認知症かも'], guide: 'dementia' },
    { when: /(頭|あたま).{0,6}(痛|いた|重|おも|割れ|ズキ|ずき|ガン|がん|締め)|頭痛|ズキズキ|ずきずき/, not: /片頭痛|群発頭痛|緊張型|薬物乱用|咽頭|喉頭/, terms: ['頭痛'], guide: 'headache', urgent: 'headache' },
    { when: /むせ|(飲み|のみ|飲)(込|こ).{0,6}(にく|づら|な)/, terms: ['むせ', '嚥下'] },
    { when: /(匂い|におい|臭い|香り).{0,6}(しな|わから|分から|感じ)/, terms: ['嗅覚'] },
    { when: /味.{0,4}(しな|わから|分から|感じ|変)/, terms: ['味覚'] },
    { when: /(首|くび).{0,4}(痛|いた|こ|凝|張)|肩.{0,3}(こ|凝|痛|張)/, terms: ['首が痛い', '首の痛み', '頸椎症', '緊張型頭痛'] },
    { when: /(腰|こし|お尻|おしり|太もも|ふともも).{0,4}(痛|いた)|ぎっくり/, terms: ['坐骨神経痛'] },
    { when: /耳鳴|耳.{0,4}(鳴|キーン|きーん)/, terms: ['耳鳴'] },
    { when: /耳が遠|(聞こえ|きこえ|聞き取).{0,4}(にく|な|づら)/, terms: ['難聴', '補聴器'] },
    { when: /(トイレ|おしっこ|尿|小便).{0,6}(近|もれ|漏れ|回数|多|間に合)/, terms: ['頻尿'] },
    { when: /疲れ(やす|が|て|る)|だる(い|さ|く)|倦怠/, terms: ['仕事の疲れ', '慢性疲労症候群'] },
    { when: /便.{0,3}(出な|でな|秘)/, terms: ['便秘'] },
    { when: /むく(み|む|ん)/, terms: ['むくみ', '浮腫'] }
  ];
  // 病名・テーマ名そのものの検索では、テーマページへの案内だけを出す。
  var names = {
    '脳卒中': ['stroke', 'strokeName'], '脳梗塞': ['stroke', 'strokeName'], '脳出血': ['stroke', 'strokeName'],
    'tia': ['stroke', 'strokeName'], '一過性脳虚血発作': ['stroke', 'strokeName'], 'くも膜下出血': ['stroke', 'headache'],
    'てんかん': ['epilepsy', 'seizure'], 'パーキンソン': ['parkinson'],
    'パーキンソン病': ['parkinson'], '睡眠': ['sleep'], '睡眠障害': ['sleep'], '認知症': ['dementia'], '医療とai': ['medical-ai'], '医療ai': ['medical-ai']
  };
  function find(query) {
    var text = String(query || ''), i, name;
    if (text.normalize) text = text.normalize('NFKC');
    text = text.toLowerCase().replace(/\s+/g, ' ').replace(/^ | $/g, '');
    if (!text) return null;
    if (Object.prototype.hasOwnProperty.call(names, text)) {
      name = names[text];
      return { terms: [], guide: name[0], urgent: name[1] ? urgent[name[1]] : null };
    }
    for (i = 0; i < rules.length; i += 1) {
      if (rules[i].when.test(text) && !(rules[i].not && rules[i].not.test(text))) return { terms: rules[i].terms, guide: rules[i].guide || '', urgent: rules[i].urgent ? urgent[rules[i].urgent] : null };
    }
    return null;
  }
  window.IchisouzoGuides = { find: find, rules: rules };
}());
