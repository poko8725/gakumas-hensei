// 編成計算は1〜2秒かかるので、画面を止めないよう別スレッドで動かす
importScripts('/engine.js');
let data = null;
onmessage = async ev => {
  if (ev.data.reload) { data = null; return; }
  const { id, title, owned, opt } = ev.data;
  try {
    if (!data) data = await (await fetch('/data.json')).json();
    const idol = data.idols.find(i => i.title + '|' + i.chara === title);
    const now = Engine.build(data, idol, owned, opt);
    postMessage({ id, now });
    const full = {};
    for (const k in owned) full[k] = { lv: null, uncap: 4 };
    const f = Engine.build(data, idol, full, Object.assign({}, opt, { levelMode: 'max' }));
    postMessage({ id, full: { total: f.eval.total, rank: f.eval.rank, cards: f.cards.map(c => c.id) } });
  } catch (e) { postMessage({ id, error: String(e && e.message || e) }); }
};
