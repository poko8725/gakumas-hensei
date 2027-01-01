// H.I.F の育成結果を見積もり、手持ちから編成を選ぶ。画面からも node からも使う。
(function (root) {
  'use strict';
  const S = ['vo', 'da', 'vi'], JP = { vo: 'ボーカル', da: 'ダンス', vi: 'ビジュアル', as: 'アシスト' };
  const CAPS = { SSR: [40, 45, 50, 55, 60], SR: [30, 35, 40, 45, 50], R: [20, 25, 30, 35, 40] };
  // n=通常 / s=SP。[選んだ能力, もう一方]。star=SP を逃したときに減るスター性
  const LESSONS = [
    { d: '選抜2日目', n: [50, 10], s: [60, 20], star: 10 }, { d: '選抜4日目', n: [60, 20], s: [80, 50], star: 5 },
    { d: '選抜9日目', n: [70, 10], s: [80, 20], star: 10 }, { d: '選抜11日目', n: [80, 30], s: [100, 60], star: 5 },
    { d: '選抜15日目', n: [90, 10], s: [100, 20], star: 10 }, { d: '選抜18日目', n: [100, 40], s: [120, 70], star: 5 },
    { d: '本戦2日目', n: [110, 10], s: [120, 20], star: 10, main: 1 }, { d: '本戦5日目', n: [120, 50], s: [140, 80], star: 5, main: 1 }];
  const CLASSES = [{ d: '選抜3日目', v: 120 }, { d: '選抜6日目', v: 120 }, { d: '選抜10日目', v: 150 }, { d: '選抜17日目', v: 150 },
    { d: '本戦1日目', v: 180, main: 1 }, { d: '本戦4日目', v: 180, main: 1 }];
  const EXAMS = [{ d: '選抜7日目', f: 20, v: 80 }, { d: '選抜13日目', f: 80, v: 200 }, { d: '選抜20日目', f: 100, v: 220 }];
  const FREE = [['選抜1日目', 'csp'], ['選抜5日目', 'oc'], ['選抜8日目', 'os'], ['選抜12日目', 'cp'], ['選抜14日目', 'os'],
    ['選抜16日目', 'ocs'], ['選抜19日目', 'cp'], ['本戦3日目', 'os'], ['本戦6日目', 'c']];
  const FREE_JP = { o: 'おでかけ', c: '相談', s: '差し入れ', p: '特別指導' };
  const RANKS = [[35000, 'S5'], [30000, 'S4+'], [26000, 'S4'], [23000, 'SSS+'], [20000, 'SSS'], [18000, 'SS+'], [16000, 'SS'],
    [14500, 'S+'], [13000, 'S'], [11500, 'A+'], [10000, 'A']];
  const DEFAULTS = {
    levelMode: 'max', rental: true, hif: 1, trueEnd: false, popular: 1, r1: 700000, r2: 1500000, star: 1335, itemTiming: 1, extra: [0, 0, 0],
    skill_get: 20, active_get: 8, mental_get: 8, ssr_get: 8, effect_get: 8, genki_get: 6, skill_enhance: 5, skill_delete: 4,
    custom: 3, change: 4, p_drink: 11, p_item: 3, rest: 0,
  };
  // 試験の得点配分の型。前から順に多く取る能力
  const PERM = [[0, 1, 2], [0, 2, 1], [1, 0, 2], [1, 2, 0], [2, 0, 1], [2, 1, 0]];
  const SHARES = [...[0, 1, 2].map(i => S.map((_, j) => (i === j ? 0.7 : 0.15))),
    ...PERM.map(p => { const v = [0, 0, 0]; v[p[0]] = 0.5; v[p[1]] = 0.35; v[p[2]] = 0.15; return v; })];

  // 自由に選べる日の組み合わせを「回数の組」でまとめ、日ごとの割り当ても1つ持っておく
  const FREE_SETS = (() => {
    const m = new Map();
    (function walk(i, pick) {
      if (i === FREE.length) {
        const n = { o: 0, c: 0, s: 0, p: 0 };
        pick.forEach(x => n[x]++);
        const k = `${n.o}${n.c}${n.s}${n.p}`;
        if (n.c >= 2 && n.o >= 1 && n.s >= 1 && !m.has(k)) m.set(k, { n, pick: pick.slice() });
        return;
      }
      for (const x of FREE[i][1]) { pick.push(x); walk(i + 1, pick); pick.pop(); }
    })(0, []);
    return [...m.values()];
  })();

  const capOf = (card, u) => CAPS[card.rarity][u];
  const levelOf = (card, own, o) => (own.rental || o.levelMode === 'max' || !own.lv ? capOf(card, own.uncap) : Math.min(own.lv, capOf(card, own.uncap)));
  function valueAt(e, lv, uncap) {
    if (e.from) return lv >= e.from ? e.v[uncap] : 0;
    if (!e.lv) return e.v[uncap];
    let x = 0;
    for (const [l, v] of e.lv) { if (l > lv) break; x = v; }
    return x;
  }

  // 1枚のカードを、いまの Lv・凸数での数値に落とす
  function resolve(card, own, o) {
    const lv = levelOf(card, own, o), r = { card, own, lv, flat: [], para: [0, 0, 0], sp: [0, 0, 0], event: [0, 0, 0], add: [] };
    let boost = 0;
    for (const e of card.effects) {
      const v = valueAt(e, lv, own.uncap);
      if (!v) continue;
      if (e.k === 'event_boost') boost += v;
      else if (e.k === 'para') e.s.forEach(s => (r.para[S.indexOf(s)] += v));
      else if (e.k === 'sp') (e.s.length ? e.s : S).forEach(s => (r.sp[S.indexOf(s)] += v));
      else if (e.k === 'event') e.s.forEach(s => (r.event[S.indexOf(s)] += v));
      else if (e.k === 'flat') e.s.forEach(s => r.flat.push({ i: S.indexOf(s), v, t: e.t, max: e.max || Infinity, need: e.need, item: e.src === 'item' }));
      else if (e.k === 'add') r.add.push({ key: e.add, v, t: e.t, max: e.max || Infinity, need: e.need });
    }
    r.event = r.event.map(v => v * (1 + boost / 100));
    return r;
  }

  function context(data, idol, opt) {
    const o = Object.assign({}, DEFAULTS, opt), te = o.trueEnd && data.trueEnd[idol.chara] && data.trueEnd[idol.chara].hif;
    const tr = data.trends[idol.chara], line = [0, 0, 0], order = tr ? tr.order.map(s => S.indexOf(s)) : null;
    if (order) (tr.type === 'バランス' ? [1870, 1390, 1090] : [1960, 1310, 1090]).forEach((v, k) => (line[order[k]] = v));
    const pop = {}, top = data.top100[idol.chara];
    if (top) for (const x of top.item) pop[x.name] = x.n;
    return {
      o, idol, line, order, trend: tr, pop, cap: [3000, 3000 + 200 * o.hif],
      base: idol.base.map((v, i) => v + (te ? te.base[i] : 0) + 100 * o.hif + (+o.extra[i] || 0)),
      para: idol.para.map((v, i) => v + (te ? te.para[i] : 0) + 10 * o.hif),
    };
  }

  // 条件つきの能力が、契機のうちどれくらいの割合で満たされるか（見積もり）
  function needRate(need, cx) {
    if (!need) return 1;
    let m = need.match(/^(ボーカル|ダンス|ビジュアル)(\d+)以(上|下)/);
    if (m) {
      const i = { ボーカル: 0, ダンス: 1, ビジュアル: 2 }[m[1]], end = Math.max(1500, (cx.line[i] || 1500) * 1.3);
      const f = Math.min(1, Math.max(0, (+m[2] - 250) / (end - 250)));
      return m[3] === '上' ? 1 - f : f;
    }
    m = need.match(/^(.+?)(\d+)枚以上/);
    if (!m) return 0.5;
    if (m[1] === 'デッキ') return +m[2] <= 15 ? 0.7 : 0.5;
    if (m[1] === 'トラブル') return 0.6;
    return m[1] === cx.idol.effect ? 0.5 : 0.2;
  }

  // レッスン以外の契機の回数
  function countOf(t, cx, n, add) {
    const o = cx.o;
    switch (t) {
      case 'start': return 1;
      case 'class': return 6;
      case 'exam': return 3;
      case 'outing': return n.o;
      case 'consult': return n.c + n.p;
      case 'supply': return n.s;
      case 'special': return n.p;
      case 'consult_drink': return 2 * (n.c + n.p);
      case 'consult_skill': return n.c + n.p;
      case 'p_drink': return o.p_drink + 2 * n.s + (add.p_drink || 0);
      case 'p_item': return o.p_item + (add.p_item || 0);
      case 'skill_get': case 'active_get': case 'mental_get': case 'ssr_get': case 'custom': case 'rest': return +o[t];
      case 'skill_enhance': case 'skill_delete': case 'change': return +o[t] + (add[t] || 0);
      case 'active_enhance': case 'mental_enhance': return (o.skill_enhance + (add.skill_enhance || 0)) / 2;
      case 'active_delete': case 'mental_delete': return (o.skill_delete + (add.skill_delete || 0)) / 2;
      case 'get_元気': return o.genki_get;
    }
    if (t.startsWith('get_')) {
      const e = t.slice(4), g = { sense: ['好調', '集中'], logic: ['好印象', 'やる気'], anomaly: ['強気', '全力', '温存'] }[cx.idol.plan];
      return e === cx.idol.effect ? o.effect_get : g.includes(e) ? o.effect_get / 2 : 0;
    }
    return 0;
  }
  const isLesson = t => /^(vo|da|vi)_(sp|lesson|normal)$|^(sp|lesson)$/.test(t);
  function times(f, count, cx) {
    return Math.min(f.max, count * needRate(f.need, cx) * (f.item ? cx.o.itemTiming : 1));
  }

  // 編成1つぶんの育成を、日程の選び方まで決めて見積もる
  function simulate(team, cx, full) {
    const o = cx.o, para = cx.para.slice(), sp = [5 * o.hif, 5 * o.hif, 5 * o.hif], pre = cx.base.slice();
    const flats = [], lessonFlats = [];
    for (const r of team) {
      for (let i = 0; i < 3; i++) { para[i] += r.para[i]; sp[i] += r.sp[i]; pre[i] += r.event[i]; }
      for (const f of r.flat) (isLesson(f.t) ? lessonFlats : flats).push(f);
    }
    // 追加効果（ドリンク・削除・強化・チェンジ）と自由日の選び方
    let bestFree = null;
    const freeKey = team.some(r => r.flat.some(f => /outing|consult|supply|special|p_drink/.test(f.t))) || full ? FREE_SETS : FREE_SETS.slice(0, 1);
    for (const fs of freeKey) {
      const add = { p_item: team.filter(r => r.card.item).length };
      for (const r of team) for (const a of r.add) {
        const c = isLesson(a.t) ? (/_/.test(a.t) ? 4 : 8) : countOf(a.t, cx, fs.n, {});
        add[a.key] = (add[a.key] || 0) + a.v * times({ max: a.max, need: a.need, item: true }, c, cx);
      }
      const g = [0, 0, 0];
      let score = 0;
      for (const f of flats) { const x = f.v * times(f, countOf(f.t, cx, fs.n, add), cx); g[f.i] += x; score += x; }
      score += 0.02 * Math.min(fs.n.c, 3) + 0.01 * Math.min(fs.n.s, 3) + 0.005 * fs.n.o;   // 差がないときは相談を優先
      if (!bestFree || score > bestFree.score) bestFree = { score, g, add, fs };
    }
    const startFlat = [0, 0, 0];
    for (const f of flats) if (f.t === 'start') startFlat[f.i] += f.v;
    const main = [0, 0, 0];
    for (let i = 0; i < 3; i++) {
      const run = bestFree.g[i] - startFlat[i];
      pre[i] += startFlat[i] + run * 0.75; main[i] += run * 0.25;
    }
    const rate = sp.map(v => Math.min(1, (v + 10) / 100)), mul = para.map(v => 1 + v / 100);
    EXAMS.forEach(e => { for (let i = 0; i < 3; i++) pre[i] += e.f * mul[i]; });

    const value = (p, m) => {
      let v = 0;
      for (let i = 0; i < 3; i++) {
        const x = Math.min(cx.cap[1], Math.min(cx.cap[0], p[i]) + m[i]);
        v += 2 * x - 2 * Math.max(0, cx.line[i] - x);      // 流行ラインに届かない分は、試験の点が落ちるので重く見る
      }
      return v;
    };
    function run(L) {
      const p = pre.slice(), m = main.slice(), n = [0, 0, 0], e = [0, 0, 0];
      let star = 0;
      L.forEach((t, k) => {
        const l = LESSONS[k], q = rate[t], to = l.main ? m : p;
        to[t] += (l.s[0] * q + l.n[0] * (1 - q)) * mul[t];
        const sub = (l.s[1] * q + l.n[1] * (1 - q)) / 2;
        for (let i = 0; i < 3; i++) if (i !== t) to[i] += sub * mul[i];
        n[t]++; e[t] += q; star += l.star * (1 - q);
      });
      const N = 8, E = e[0] + e[1] + e[2];
      for (const f of lessonFlats) {
        const [a, b] = f.t.split('_'), i = S.indexOf(a);
        const c = f.t === 'sp' ? E : f.t === 'lesson' ? N : b === 'sp' ? e[i] : b === 'lesson' ? n[i] : n[i] - e[i];
        const x = f.v * times(f, c, cx);
        p[f.i] += x * 0.75; m[f.i] += x * 0.25;
      }
      const cls = [], exs = [];
      for (let k = 2; k >= 0; k--) {                        // 大きい試験から順に、いちばん伸びる配分を選ぶ
        let b = null;
        SHARES.forEach((sh, j) => {
          const q = p.map((v, i) => v + EXAMS[k].v * sh[i] * mul[i]), v = value(q, m);
          if (!b || v > b.v + 1e-9) b = { v, q, j };
        });
        exs[k] = b.j; for (let i = 0; i < 3; i++) p[i] = b.q[i];
      }
      for (let k = 5; k >= 0; k--) {
        let b = null;
        for (let i = 0; i < 3; i++) {
          const to = CLASSES[k].main ? m : p;
          to[i] += CLASSES[k].v;
          const v = value(p, m) + (cx.order ? 1e-3 * (3 - cx.order.indexOf(i)) : 0);
          if (!b || v > b.v) b = { v, i };
          to[i] -= CLASSES[k].v;
        }
        cls[k] = b.i; (CLASSES[k].main ? m : p)[b.i] += CLASSES[k].v;
      }
      return { v: value(p, m) - 7.5 * star, p, m, cls, exs, star, L, e };
    }
    let best = null;
    const tryL = L => { const r = run(L); if (!best || r.v > best.v + 1e-6) { best = r; return true; } return false; };
    for (let t = 0; t < 3; t++) {
      tryL(Array(8).fill(t));
      for (let u = 0; u < 3; u++) if (u !== t) for (const k of [2, 4]) tryL(Array.from({ length: 8 }, (_, i) => (i < k ? u : t)));
    }
    if (full) for (let go = true; go;) {
      go = false;
      for (let k = 0; k < 8; k++) for (let t = 0; t < 3; t++) if (best.L[k] !== t) { const L = best.L.slice(); L[k] = t; go = tryL(L) || go; }
    }
    const raw = best.p.map((v, i) => Math.min(cx.cap[0], v) + best.m[i]);
    return Object.assign(best, { stat: raw.map(v => Math.floor(Math.min(cx.cap[1], v))), raw, para, sp, rate, free: bestFree.fs, add: bestFree.add });
  }

  const conv1 = x => (x <= 3e5 ? 0 : x <= 7e5 ? x * 0.01 - 3000 : x <= 1e6 ? x * 0.003 + 1900 : x <= 1.2e6 ? x * 0.002 + 2900 : x <= 1.4e6 ? x * 0.001 + 4100 : 5500);
  const conv2 = x => (x <= 6e5 ? -2000 : x <= 9e5 ? x * 0.004 - 4400 : x <= 1.5e6 ? x * 0.008 - 8000 : x <= 2e6 ? x * 0.002 + 1000 : x <= 2.4e6 ? x * 0.001 + 3000 : 5400);
  function evaluate(stat, o) {
    const parts = { stat: Math.floor(2 * (stat[0] + stat[1] + stat[2])), star: Math.floor(Math.min(1335, o.star) * 7.5),
      r1: Math.floor(conv1(+o.r1)), r2: Math.floor(conv2(+o.r2)) };
    const total = parts.stat + parts.star + parts.r1 + parts.r2;
    return { total, parts, rank: (RANKS.find(r => total >= r[0]) || [0, 'B以下'])[1], toS5: Math.max(0, 35000 - total) };
  }

  const popOf = (card, cx) => (card.item && cx.pop[card.item.name]) || 0;
  const bonus = (r, cx) => 4 * cx.o.popular * popOf(r.card, cx);      // 上位での採用 1/100 を評価値 4 点ぶんとして加味

  // 手持ち 5 枚＋レンタル 1 枚を選ぶ
  function build(data, idol, owned, opt) {
    const cx = context(data, idol, opt), o = cx.o, fixed = new Set(o.fixed || []), ban = new Set(o.ban || []);
    const fits = c => (c.plan === 'free' || c.plan === idol.plan) && !ban.has(c.id);
    const mine = data.cards.filter(c => owned[c.id] && fits(c)).map(c => resolve(c, owned[c.id], o));
    const lend = !o.rental ? [] : data.cards.filter(c => fits(c) && c.rarity !== 'R' && (!o.rentalId || c.id === o.rentalId))
      .map(c => resolve(c, { uncap: 4, lv: capOf(c, 4), rental: true }, o));
    const slots = Math.min(5, mine.length);
    const score = t => simulate(t, cx).v + t.reduce((s, r) => s + bonus(r, cx), 0);
    const key = t => t.map(r => r.card.id).sort().join();
    let best = null;
    const must = mine.filter(r => fixed.has(r.card.id)).slice(0, slots);
    for (let focus = 0; focus < 3; focus++) {
      // 能力を1つに寄せた初期案から始め、1枚ずつの入れ替えで伸びなくなるまで改善する
      const rough = r => bonus(r, cx) / 2 + 3 * r.sp[focus] + r.event.reduce((a, b) => a + b, 0)
        + r.flat.reduce((s, f) => s + f.v * (isLesson(f.t) ? (f.t === 'sp' || f.t.startsWith(S[focus]) ? 8 : 0) : Math.min(f.max, 5)), 0);
      const by = (a, b) => rough(b) - rough(a);
      // 借りるカードを先に決め、同じカードは手持ち側から外す
      let rent = lend.slice().sort(by).find(r => !must.some(x => x.card.id === r.card.id)) || null;
      let own = must.concat(mine.filter(r => !must.includes(r) && !(rent && rent.card.id === r.card.id)).sort(by)).slice(0, slots);
      const team = () => (rent ? own.concat(rent) : own);
      let cur = score(team());
      for (let round = 0; round < 12; round++) {
        let hit = null;
        const seen = new Map();
        for (let k = must.length; k < own.length; k++) for (const r of mine) {
          if (own.includes(r) || (rent && rent.card.id === r.card.id)) continue;
          const old = own[k]; own[k] = r;
          const v = score(team()); own[k] = old;
          seen.set(r, Math.max(v, seen.has(r) ? seen.get(r) : -Infinity));
          if (v > cur + 0.01 && (!hit || v > hit.v)) hit = { v, k, r };
        }
        if (rent) for (const r of lend) {
          if (r === rent) continue;
          const dup = own.findIndex(x => x.card.id === r.card.id), old = rent;
          if (dup >= 0) {
            // 手持ちに入っているカードを完凸で借りるなら、空いた枠をほかの手持ちで埋める
            if (dup < must.length) continue;
            for (const s of mine) {
              if (own.includes(s) || s.card.id === r.card.id) continue;
              const was = own[dup]; own[dup] = s; rent = r;
              const v = score(team()); own[dup] = was; rent = old;
              if (v > cur + 0.01 && (!hit || v > hit.v)) hit = { v, rent: r, k: dup, r: s };
            }
            continue;
          }
          rent = r;
          const v = score(team()); rent = old;
          if (v > cur + 0.01 && (!hit || v > hit.v)) hit = { v, rent: r };
        }
        if (!hit) {
          // 1枚ずつでは伸びないとき、有望な控えとの2枚同時の入れ替えを試す（SP発生率のように、揃って初めて効くものがある）
          const near = [...seen].sort((a, b) => b[1] - a[1]).slice(0, 14).map(x => x[0]);
          for (let a = must.length; a < own.length; a++) for (let b = a + 1; b < own.length; b++)
            for (let i = 0; i < near.length; i++) for (let j = i + 1; j < near.length; j++) {
              const [p, q] = [own[a], own[b]]; own[a] = near[i]; own[b] = near[j];
              const v = score(team());
              if (v > cur + 0.01 && (!hit || v > hit.v)) hit = { v, all: own.slice() };
              own[a] = p; own[b] = q;
            }
          if (!hit) break;
        }
        if (hit.all) own = hit.all;
        if (hit.rent) rent = hit.rent;
        if (hit.r) own = own.map((x, i) => (i === hit.k ? hit.r : x));
        cur = hit.v;
      }
      if (!best || cur > best.v) best = { v: cur, own, rent, key: key(team()) };
    }
    const team = best.rent ? best.own.concat(best.rent) : best.own;
    return finish(data, cx, team, mine, score);
  }

  const LABEL = {
    start: '初期値', class: '授業終了時', exam: '試験終了時', outing: 'おでかけ終了時', consult: '相談時', supply: '差し入れ時', special: '特別指導時',
    consult_drink: '相談でのドリンク交換時', consult_skill: '相談でのカード交換時', p_drink: 'ドリンク獲得時', p_item: 'Pアイテム獲得時', custom: 'カスタマイズ時',
    change: 'チェンジ時', rest: '休む選択時', skill_get: 'スキルカード獲得時', active_get: 'アクティブ獲得時', mental_get: 'メンタル獲得時', ssr_get: 'SSRカード獲得時',
    skill_enhance: 'カード強化時', active_enhance: 'アクティブ強化時', mental_enhance: 'メンタル強化時', skill_delete: 'カード削除時', active_delete: 'アクティブ削除時',
    mental_delete: 'メンタル削除時', sp: 'SPレッスン終了時', lesson: 'レッスン終了時',
  };
  const labelOf = t => LABEL[t] || (/^get_/.test(t) ? `${t.slice(4)}カード獲得時` : `${JP[t.slice(0, 2)]}${{ sp: 'SPレッスン', lesson: 'レッスン', normal: '通常レッスン' }[t.slice(3)]}終了時`);

  // このカードがどこで何点ぶん効くか
  function reasons(r, sim, cx) {
    const out = [];
    const n = [0, 0, 0]; sim.L.forEach(t => n[t]++);
    const E = sim.e[0] + sim.e[1] + sim.e[2];
    for (const f of r.flat) {
      let c;
      if (isLesson(f.t)) {
        const [a, b] = f.t.split('_'), i = S.indexOf(a);
        c = f.t === 'sp' ? E : f.t === 'lesson' ? 8 : b === 'sp' ? sim.e[i] : b === 'lesson' ? n[i] : n[i] - sim.e[i];
      } else c = countOf(f.t, cx, sim.free.n, sim.add);
      const k = times(f, c, cx), v = f.v * k;
      if (v >= 0.5) out.push({ v, text: f.t === 'start' ? `初期値 ${JP[S[f.i]]}+${f.v}` : `${labelOf(f.t)} ${JP[S[f.i]]}+${f.v}×約${+k.toFixed(1)}回` });
    }
    const ev = r.event.reduce((a, b) => a + b, 0);
    if (ev) out.push({ v: ev, text: `イベント +${Math.round(ev)}` });
    r.para.forEach((v, i) => { if (v) out.push({ v: v * 8, text: `${JP[S[i]]}パラメータボーナス +${v}%` }); });
    const sps = r.sp.filter(v => v);
    if (sps.length === 3) out.push({ v: 90, text: `全SPレッスン発生率 +${sps[0]}%` });
    else r.sp.forEach((v, i) => { if (v) out.push({ v: n[i] ? 200 : 1, text: `${JP[S[i]]}SPレッスン発生率 +${v}%` }); });
    const names = { p_drink: 'Pドリンク追加', skill_delete: 'カード削除を追加', skill_enhance: 'カード強化を追加', change: 'カードチェンジを追加' };
    for (const a of r.add) out.push({ v: 5, text: names[a.key] });
    return out.sort((a, b) => b.v - a.v).map(x => x.text);
  }

  function finish(data, cx, team, mine, score) {
    const o = cx.o, sim = simulate(team, cx, true), ev = evaluate(sim.stat, o), base = score(team);
    const info = (r, extra) => Object.assign({ id: r.card.id, lv: r.lv, uncap: r.own.uncap, rental: !!r.own.rental, now: r.own.lv,
      pop: popOf(r.card, cx), spUp: r.sp, para: r.para }, extra);
    const cards = team.map(r => {
      const without = simulate(team.filter(x => x !== r), cx);
      return info(r, { gain: Math.round(sim.v - without.v), why: reasons(r, sim, cx) });
    });
    const ids = new Set(team.map(r => r.card.id)), own = team.filter(r => !r.own.rental), fixed = new Set(o.fixed || []);
    const next = mine.filter(r => !ids.has(r.card.id)).map(r => {
      let b = null;
      for (const x of own) {
        if (fixed.has(x.card.id)) continue;
        const t = team.map(y => (y === x ? r : y)), v = score(t);
        if (!b || v > b.v) b = { v, x, t };
      }
      return b && { r, b };
    }).filter(Boolean).sort((a, b) => b.b.v - a.b.v).slice(0, 5).map(({ r, b }) => {
      const s2 = simulate(b.t, cx, true);
      return info(r, { swap: b.x.card.id, diff: evaluate(s2.stat, o).total - ev.total, spDiff: s2.sp.map((v, i) => v - sim.sp[i]), why: reasons(r, s2, cx) });
    });
    // 編成中の手持ちを1つ凸したら何点伸びるか
    const grow = own.filter(r => r.own.uncap < 4).map(r => {
      const up = resolve(r.card, { uncap: r.own.uncap + 1, lv: capOf(r.card, r.own.uncap + 1) }, o);
      return { id: r.card.id, to: r.own.uncap + 1, diff: evaluate(simulate(team.map(x => (x === r ? up : x)), cx, true).stat, o).total - ev.total };
    }).sort((a, b) => b.diff - a.diff);
    const timing = [['早期', 1.5], ['標準', 1], ['遅い', 0.5], ['未取得', 0]].map(([name, k]) => {
      const c2 = Object.assign({}, cx, { o: Object.assign({}, o, { itemTiming: k }) });
      const s = simulate(team, c2, true);
      return { name, sum: s.stat[0] + s.stat[1] + s.stat[2], total: evaluate(s.stat, o).total };
    });
    const over = sim.raw.map((v, i) => Math.max(0, Math.round(v - cx.cap[1])));
    const need = own.filter(r => r.own.lv && r.own.lv < r.lv).map(r => ({ id: r.card.id, from: r.own.lv, to: r.lv }));
    return { cards, next, grow, timing, need, over, stat: sim.stat, para: sim.para, sp: sim.sp, rate: sim.rate, spLessons: sim.e, line: cx.line, order: cx.order, trend: cx.trend,
      eval: ev, cap: cx.cap[1], starLoss: Math.round(sim.star * 10) / 10, score: base, calendar: calendar(sim), shares: sim.exs.map(j => SHARES[j]), free: sim.free.n, base: cx.base, basePara: cx.para };
  }

  function calendar(sim) {
    const days = [];
    LESSONS.forEach((l, k) => days.push({ d: l.d, kind: 'lesson', s: S[sim.L[k]] }));
    CLASSES.forEach((c, k) => days.push({ d: c.d, kind: 'class', s: S[sim.cls[k]], v: c.v, change: k > 1 }));
    EXAMS.forEach((e, k) => days.push({ d: e.d, kind: 'exam', share: SHARES[sim.exs[k]], no: k + 1 }));
    FREE.forEach((f, k) => days.push({ d: f[0], kind: 'free', pick: FREE_JP[sim.free.pick[k]], alt: [...f[1]].filter(x => x !== sim.free.pick[k]).map(x => FREE_JP[x]) }));
    const pos = d => (d.startsWith('本戦') ? 100 : 0) + parseInt(d.replace(/\D+/, ''), 10);
    return days.sort((a, b) => pos(a.d) - pos(b.d));
  }

  // 登録したメモリーから4枚。上位で使われている順、同じカードは1枚まで
  function memories(data, idol, list) {
    const top = (data.top100[idol.chara] || { memory: [] }).memory.filter(m => m.plan === 'free' || m.plan === idol.plan);
    const strip = s => s.replace(/\++$/, ''), rank = {};
    top.forEach(m => (rank[strip(m.name)] = Math.max(rank[strip(m.name)] || 0, m.n)));
    const seen = new Set(), pick = [];
    const sorted = list.map((m, i) => ({ m, i, n: rank[strip(m.name)] || 0 })).sort((a, b) => b.n + (b.m.hif ? 8 : 0) - a.n - (a.m.hif ? 8 : 0));
    for (const x of sorted) {
      const p = data.skillPlan && data.skillPlan[strip(x.m.name)];
      if (seen.has(strip(x.m.name)) || (p && p !== 'free' && p !== idol.plan)) continue;
      seen.add(strip(x.m.name)); pick.push(x);
      if (pick.length === 4) break;
    }
    return { pick, want: top.slice(0, 10).map(m => ({ name: m.name, n: m.n, have: list.some(x => strip(x.name) === strip(m.name)) })) };
  }

  const api = { S, JP, CAPS, DEFAULTS, SHARES, build, context, resolve, simulate, evaluate, memories, capOf, conv1, conv2 };
  if (typeof module !== 'undefined') module.exports = api; else root.Engine = api;
})(typeof window !== 'undefined' ? window : globalThis);
