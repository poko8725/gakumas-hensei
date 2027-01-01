"""保存した wiki のページから、アプリが使う カードデータ（data.json と ref/）を作る。置き場所は place.py。

  python tools/import_data.py <保存したページのあるフォルダ>

通信は一切しない。読むのは、利用者が自分のブラウザで保存したファイルだけ。手順は docs/データの用意.md。
"""
import csv, datetime, email, email.policy, html, json, plistlib, re, sys, urllib.parse
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT)]
from effects import STAT, parse, plain
from place import DATA, REF

BUNDLED = ROOT / "data/gakumas-tools"
CAPS = {"SSR": (40, 45, 50, 55, 60), "SR": (30, 35, 40, 45, 50), "R": (20, 25, 30, 35, 40)}
PLAN = {"センス": "sense", "ロジック": "logic", "アノマリー": "anomaly", "フリー": "free"}
MODES = {"『初』": "hajime", "N.I.A": "nia", "H.I.F": "hif"}
NEED = {"list": "サポートカード一覧", "table": "サポートカード能力早見表", "idols": "プロデュースアイドル一覧"}


class Tables(HTMLParser):
    """ページ内の表を、セルの文字と画像の並びとして取り出す。"""

    def __init__(self, text):
        super().__init__()
        self.in_head = False
        self.found, self.stack, self.cell, self.title, self.in_title = [], [], None, "", False
        self.heads, self.head = [], None        # 表ごとの、すぐ上にある見出し
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            self.found.append([])
            self.heads.append((self.head or "").strip())
            self.stack.append(self.found[-1])
        elif tag == "tr" and self.stack:
            self.stack[-1].append([])
        elif tag in ("td", "th") and self.stack and self.stack[-1]:
            self.cell = {"t": "", "img": None, "link": None}
            self.stack[-1][-1].append(self.cell)
        elif tag == "br" and self.cell:
            self.cell["t"] += " / "
        elif tag == "img" and self.cell:
            self.cell["img"] = self.cell["img"] or a.get("src")
        elif tag == "a" and self.cell and a.get("href"):
            self.cell["link"] = self.cell["link"] or a["href"]
        elif tag == "title":
            self.in_title = True
        elif re.fullmatch(r"h[2-5]", tag) and not self.stack:
            self.head, self.in_head = "", True

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag):
        if tag == "table" and self.stack:
            self.stack.pop()
        elif tag in ("td", "th"):
            self.cell = None
        elif tag == "title":
            self.in_title = False
        elif re.fullmatch(r"h[2-5]", tag):
            self.in_head = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif self.cell is not None:
            self.cell["t"] += data.strip()
        elif self.in_head:
            self.head += data


def same(name):
    """書き方のゆれ（空白、波線）を除いた名前。"""
    return re.sub(r"[\s　～〜]", "", html.unescape(name))


def decode(raw):
    """wiki は EUC-JP だが、ブラウザが保存するときに UTF-8 へ直すことがあり、そのときもページ内の表記は EUC-JP のまま残る。"""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("euc_jp", "replace")


def pages(folder):
    """(表, 画像の場所 → 画像の中身を返す関数, ファイル名) を1ページずつ返す。"""
    for path in sorted((p for p in folder.rglob("*") if p.is_file()), key=lambda p: -p.stat().st_mtime):   # 新しく保存したものを優先
        kind = path.suffix.lower()
        if kind in (".mhtml", ".mht"):
            msg = email.message_from_bytes(path.read_bytes(), policy=email.policy.default)
            parts = {}
            for p in msg.walk():                            # 広告の枠が本文と同じ場所を名乗ることがあるので、先に出てきたものを使う
                if not p.is_multipart():
                    parts.setdefault(p.get("Content-Location", ""), p)
            body = next((p for p in parts.values() if p.get_content_type() == "text/html"), None)
            if body is not None:
                yield Tables(decode(body.get_payload(decode=True))), lambda s, q=parts: q[s].get_payload(decode=True) if s in q else None, path
        elif kind == ".webarchive":                         # Safari の保存形式
            try:
                arc = plistlib.loads(path.read_bytes())
                raw = arc["WebMainResource"]["WebResourceData"]
                parts = {r["WebResourceURL"]: r["WebResourceData"] for r in arc.get("WebSubresources", [])}
            except (plistlib.InvalidFileException, KeyError, TypeError, ValueError):
                continue
            yield Tables(decode(raw)), lambda s, q=parts: q.get(s), path
        elif kind in (".html", ".htm") and not any(p.name.endswith("_files") for p in path.parents):
            def read(src, base=path.parent):
                name = urllib.parse.unquote(src)
                f = base / name
                return f.read_bytes() if "://" not in name and f.is_file() else None
            yield Tables(decode(path.read_bytes())), read, path


def grow(rarity, col, e, levels):
    """最大 Lv の値から、Lv ごとの値を決める。同じ最大値の能力は、ほぼ同じ伸び方をする。"""
    sort = "start" if e.get("t") == "start" else e["k"] if e["k"] in ("para", "sp", "event_boost") else "x"
    for key in (f"{rarity}|{col}|{sort}|{e['v']:g}|{e.get('max', '')}", f"{rarity}|{col}|{sort}|{e['v']:g}", f"{rarity}|{sort}|{e['v']:g}"):
        if key in levels:
            return [[int(a), float(b)] for a, b in levels[key]]
    low = {"SSR": 51, "SR": 41, "R": 26}[rarity]            # 見たことのない値は、最後の段だけ2〜3割低いとみなす
    return [[1, round(e["v"] * 0.75, 1)], [low, e["v"]]]


def at(lv_table, lv):
    v = 0.0
    for a, b in lv_table:
        if a <= lv:
            v = b
    return v


def finish(rarity, col, e, text, levels):
    if e["k"] == "other":
        return {"k": "other", "text": text, "slot": col, "v": [0.0] * 5}
    lv = grow(rarity, col, e, levels)
    return {**e, "text": text, "slot": col, "lv": lv, "v": [at(lv, c) for c in CAPS[rarity]]}


def boost(rarity, levels):
    lv = levels[f"{rarity}|boost"]
    return {"k": "event_boost", "text": "このサポートカードのイベントによるパラメータ上昇を100%増加", "lv": lv,
            "v": [at(lv, c) for c in CAPS[rarity]]}


def events(rarity, texts, levels):
    """サポートイベントで上がる能力と、その上昇量を増やす能力。イベントで能力が上がらないカードには、どちらも無い。"""
    out = []
    for text in texts:
        if m := re.match(r"(ボーカル|ダンス|ビジュアル)(?:上昇)?\+(\d+)", plain(text)):
            out.append({"k": "event", "s": [STAT[m[1]]], "v": [float(m[2])] * 5, "text": "サポートイベント", "from": 1 if rarity == "R" else 20})
    return [boost(rarity, levels)] + out if out else []


def item_effects(text):
    return [{**e, "v": [e["v"]] * 5, "src": "item"} for e in parse(text, item=True) if e["k"] != "other"]


def from_table(rows, levels):
    """能力早見表 → {名前: カードの中身}"""
    out = {}
    for r in rows:
        t = [c["t"] for c in r]
        rarity = t[0].split(" / ")[0] if t else ""              # 「SSR / (コイン)」のように入手先が付くことがある
        if len(t) < 12 or rarity not in CAPS:
            continue
        effects = [finish(rarity, i, e, re.sub(r"^[ｦ-ﾟ]+", "", x).replace(" / ", ""), levels) for i, x in enumerate(t[8:12]) for e in parse(x)]
        effects += events(rarity, t[6:8], levels)
        item = None
        if "アイテム" in t[4]:
            parts = [p for p in re.sub(r"^[ｦ-ﾟ]+", "", t[4]).split(" / ") if p and not re.match(r"[（(]?プロデュース|アイテム", p)]
            item = {"name": parts[0] if parts else "", "text": t[5]}
            if "プロデュース" in t[4]:
                limit = re.search(r"[（(]プロデュース中\d+回[）)]", t[4])
                effects += item_effects(t[5] + (limit[0] if limit else ""))
        plan = next((v for k, v in PLAN.items() if k in t[3]), "free")
        out[same(t[1])] = {"plan": plan, "effects": effects, "item": item}
    return out


def from_bundled(levels):
    """gakumas-tools の記録（最大まで育てた状態の文）→ {名前: カードの中身}"""
    out = {}
    for c in csv.DictReader((BUNDLED / "support_cards.csv").open(encoding="utf-8")):
        if int(c["level"]) != CAPS[c["rarity"]][4]:
            continue
        col, effects = 0, []
        for text in c["abilities"].split("|"):
            e = parse(text)[0]
            if "スキルカードサポート発生率" in text:
                continue
            if e["k"] != "event_boost":
                effects.append(finish(c["rarity"], col, e, text, levels))
                col += 1
        effects += events(c["rarity"], c["events"].split("|"), levels)
        out[same(c["name"])] = {"plan": c["plan"], "effects": effects, "item": None}
    return out


def from_card_page(tables, levels):
    """カード1枚のページ → (名前の候補, カードの中身)。凸ごと・Lv ごとの値がそのまま載っている。"""
    info, abilities, exact, item = {}, {}, {}, None
    gains = []
    for rows in tables.found:
        for r in rows:
            if len(r) == 2 and r[0]["t"]:
                info.setdefault(r[0]["t"], r[1]["t"])
            if len(r) == 3 and r[1]["t"] == "アイテム名":
                item = {"name": r[2]["t"], "text": next((x[1]["t"] for x in rows if len(x) == 2 and x[0]["t"] == "効果"), "")}
        if rows and [c["t"] for c in rows[0]][:2] == ["解放", "効果"]:
            gains = [r[1]["t"] for r in rows[1:] if len(r) > 1]
        flat = [c["t"] for r in rows[:3] for c in r]
        if "サポートカードLv" in flat and "上限解放4" in flat:
            for r in rows[3:]:
                if len(r) >= 7:
                    abilities[r[1]["t"]] = [number(c["t"]) for c in r[-5:]]
        elif "サポートカードLv" in flat and len(rows) > 3:
            heads = [int(c["t"]) for c in rows[2] if c["t"].isdigit()]
            for r in rows[3:]:
                for lv, c in zip(heads, r[len(r) - len(heads):]):
                    if (v := number(c["t"])) is not None:
                        exact.setdefault(r[0]["t"], {})[lv] = v
    if not abilities or info.get("レア") not in CAPS:
        return None
    effects = []
    for slot, (text, v) in enumerate(abilities.items(), 1):
        one = re.sub(r"\([\d.]+%?\)", "", text)
        e = parse(one)[0]
        if e["k"] == "other" or None in v:
            effects.append({"k": "other", "text": one, "slot": slot, "v": [0.0] * 5})
            continue
        steps, last = [], None
        for lv, x in sorted(exact.get(text, {}).items()):
            if x != last:
                steps.append([lv, x])
                last = x
        effects.append({**e, "text": one, "slot": slot, "v": v, **({"lv": steps} if steps else {})})
    effects += [e for e in events(info["レア"], gains, levels) if e["k"] == "event"]
    if item and any("プロデュースアイテム" in g for g in gains):
        effects += item_effects(item["text"])
    plan = next((p for k, p in PLAN.items() if k in info.get("プラン制限", "")), "free")
    return {"plan": plan, "effects": effects, "item": item, "how": info.get("入手方法", "")}


def number(text):
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(m[0]) if m else None


def idol_data(tables):
    idols, ends = [], {}
    for title, rows in zip(tables.heads, tables.found):
        head = [c["t"] for c in rows[0]] if rows else []
        if head and head[0] in MODES:
            for r in rows[2:]:
                if len(r) >= 7:
                    v = [number(c["t"]) or 0.0 for c in r[1:7]]
                    ends.setdefault(r[0]["t"], {})[MODES[head[0]]] = {"base": v[:3], "para": v[3:]}
        elif "プラン / おすすめ効果" in head:
            for r in rows[1:]:
                m = re.match(r"【(.+?)】(?: / )?(.+)", r[0]["t"]) if len(r) >= 10 else None
                p = re.sub(r"^[ｦ-ﾟ]+", "", r[1]["t"]).split(" / ") if m else []
                v = [number(c["t"]) for c in r[3:9]] if m else [None]
                if m and len(p) == 2 and p[0] in PLAN and None not in v:
                    idols.append({"title": m[1], "chara": m[2].strip(), "rarity": title if title in CAPS else "SSR", "plan": PLAN[p[0]], "effect": p[1],
                                  "base": v[0::2], "para": v[1::2], "date": r[9]["t"]})
    return idols, ends


def build(folder):
    """保存したページをまとめて読む。{"pages": 見つかったページ, "lost": 足りないページ, "cards": …} を返す。"""
    levels = json.loads((ROOT / "data/levels.json").read_text(encoding="utf-8"))
    cards, table, single, idols, ends, images, seen, files = [], {}, {}, [], {}, {}, set(), []
    for tables, read, path in pages(folder):
        used = None
        for rows in tables.found:
            head = [c["t"] for c in rows[0]] if rows else []
            if len(head) > 5 and "(wiki用ID)" in "".join(head):
                used = "list"
                for r in rows[1:] if "list" not in seen else ():
                    m = re.search(r"SP_(SSR|SR|R)_\d+", r[2]["t"]) if len(r) > 5 else None
                    if not m or m[0].endswith("_0000") or m[0] in images:
                        continue
                    last = [plain(c["t"]) for c in r[-3:]]
                    date = re.search(r"\d{4}/\d+/\d+", " ".join(c["t"] for c in r[-3:]))
                    cards.append({"id": m[0], "name": r[2]["t"].split(" / ")[0].replace("\u3000", " "), "rarity": m[1],
                                  "date": date[0] if date else "", "type": next((v for k, v in STAT.items() if k in "".join(last)), "as"),
                                  "page": r[2]["link"] or ""})
                    images[m[0]] = read(r[1]["img"]) if r[1]["img"] else None
            elif {"アビ1", "アビ5", "イベ2"} <= set(head):
                used = "table"
                table = table or from_table(rows, levels)
        if not used:
            i, t = idol_data(tables)
            if i:
                used = "idols"
                if not idols:
                    idols, ends = i, t
            elif c := from_card_page(tables, levels):
                single.setdefault(same(re.split(r"\s+[-|｜]\s+", tables.title)[0]), c)
                used = "card"
        seen.add(used)
        files.append({"name": path.name, "page": used})
    bundled = from_bundled(levels)
    for c in cards:
        k = same(c["name"])
        body = single.get(k) or table.get(k) or bundled.get(k)
        c["exact"], c["known"] = k in single, bool(body)
        c.update(body or {"plan": "free", "effects": [], "item": None})
        c.setdefault("how", "")
        c["skill"] = None
    return {"files": files, "pages": sorted(seen - {None}), "lost": [n for k, n in NEED.items() if k not in seen],
            "cards": cards, "idols": idols, "ends": ends, "images": images}


def install(got):
    """読んだ内容を、アプリが使う場所に書き出す。画像のないカードの名前を返す。"""
    import cv2
    import numpy as np
    extra = json.loads((BUNDLED / "extra.json").read_text(encoding="utf-8"))
    ref, bad = REF, []
    ref.mkdir(parents=True, exist_ok=True)
    ready = {}
    for c in got["cards"]:
        raw = got["images"].get(c["id"])
        im = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR) if raw else None
        if im is not None:
            ready[c["id"]] = cv2.imencode(".png", im)[1]
        elif not (ref / f"{c['id']}.png").exists():
            bad.append(c["name"])
    if len(bad) > len(got["cards"]) / 2:                     # 「HTMLのみ」で保存したとき。今あるデータは触らない
        return bad
    for cid, png in ready.items():
        png.tofile(str(ref / f"{cid}.png"))
    data = {"built": datetime.date.today().isoformat(), "cards": [{k: v for k, v in c.items() if k != "exact"} for c in got["cards"]],
            "idols": got["idols"], "trueEnd": got["ends"], **extra}
    tmp = DATA.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(DATA)
    return bad


def main(argv):
    if len(argv) != 1 or not Path(argv[0]).is_dir():
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    got = build(Path(argv[0]))
    for f in got["files"]:
        print(f"  {'読めた  ' if f['page'] else '使わない'} {f['name']}")
    if got["lost"]:
        sys.exit("\n次のページが見つかりません。保存し直してください: " + "、".join(got["lost"]))
    cards, bad = got["cards"], install(got)
    if len(bad) > len(cards) / 2:
        sys.exit("\nカードの絵が入っていません。種類を「Webページ、1つのファイル」（Safari は「Webアーカイブ」）にして保存し直してください。")
    print(f"\nカード {len(cards)}枚（画像 {len(cards) - len(bad)}枚）、アイドル {len(got['idols'])}人分を用意しました。")
    unknown = [c for c in cards if not c["known"]]
    if unknown:
        print(f"  {len(unknown)}枚は能力が分からず、編成には選ばれません。使うカードのページも保存して、もう一度実行してください:")
        for c in unknown:
            print(f"    {c['name']}  {c['page']}")


if __name__ == "__main__":
    main(sys.argv[1:])
