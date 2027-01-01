"""カードの効果文を、編成計算で使う形に直す。

ゲーム内の文（「スキルカード削除時、ダンス上昇+20（プロデュース中4回）」）と、
早見表の略した書き方（「スキル / 削除時 / Da+20 / （4回のみ）」）のどちらも読む。
"""
import re

STAT = {"ボーカル": "vo", "ダンス": "da", "ビジュアル": "vi"}
STATUS = "好印象|やる気|好調|集中|強気|全力|温存|元気"
X = "(ボーカル|ダンス|ビジュアル)"
TRIGGERS = [
    (X + r"SP(?:レッスン)?終了時", lambda m: STAT[m[1]] + "_sp"),
    (X + r"通常(?:レッスン)?終了時", lambda m: STAT[m[1]] + "_normal"),
    (X + r"(?:レッスン|レス)終了時", lambda m: STAT[m[1]] + "_lesson"),
    (r"SP(?:レッスン)?終了時", "sp"), (r"レッスン終了時", "lesson"),
    (r"授業・営業終了時", "class"), (r"(?:試験・オデ|試験・オーディション)(?:終了|開始)時", "exam"),
    (r"おでかけ終了時", "outing"), (r"特別指導開始時", "special"),
    (r"相談で?Pドリンク交換後", "consult_drink"), (r"相談で?スキル(?:カード)?交換後", "consult_skill"),
    (r"相談選択時", "consult"), (r"(?:活動支給・?)?差し入れ選択時", "supply"), (r"休む選択時", "rest"),
    (r"Pドリンク獲得時", "p_drink"), (r"Pアイテム獲得時", "p_item"),
    (r"スキル(?:カード)?(?:カスタム|カスタマイズ)時", "custom"), (r"スキル(?:カード)?チェンジ時", "change"),
    (r"(アクティブ|メンタル)(?:スキルカード)?(獲得|強化|削除)時",
     lambda m: {"アクティブ": "active", "メンタル": "mental"}[m[1]] + {"獲得": "_get", "強化": "_enhance", "削除": "_delete"}[m[2]]),
    (r"スキル(?:カード)?\(SSR\)獲得時", "ssr_get"),
    (rf"({STATUS})(?:効果)?の?(?:スキルカード|カード)?獲得時", lambda m: "get_" + m[1]),
    (r"スキル(?:カード)?獲得時", "skill_get"), (r"(?:スキル|スキルカード|カード)強化時", "skill_enhance"),
    (r"(?:スキル|スキルカード|カード)削除時", "skill_delete"),
]


def plain(text):
    s = re.sub(r"^[ｦ-ﾟ]+", "", text)                       # 早見表の並べ替え用の文字
    s = s.translate(str.maketrans("（）％＋：", "()%+:")).replace("活動支給 / 差し入れ", "活動支給・差し入れ")
    s = re.sub(r"[\s　/、]", "", s)
    for short, full in (("Vo", "ボーカル"), ("Da", "ダンス"), ("Vi", "ビジュアル")):
        s = s.replace(short, full)
    return s


def num(s):
    return float(s)


def parse(text, item=False):
    """効果文1つ → 効果のリスト。v は文に書かれた値そのまま。計算に使わない効果は k="other"。"""
    s = plain(text)
    if m := re.search(r"イベントによるパラメータ上昇を\+?([\d.]+)", s):
        return [{"k": "event_boost", "v": num(m[1])}]
    if m := re.search(r"SP(?:レッスン発生)?率\+([\d.]+)", s):
        who = [STAT[x] for x in STAT if x in s]
        return [{"k": "sp", "s": who if who and "すべて" not in s else ["vo", "da", "vi"], "v": num(m[1])}]
    if m := re.search(X + r"(?:パラボ|パラメータボーナス)\+([\d.]+)", s):
        return [{"k": "para", "s": [STAT[m[1]]], "v": num(m[2])}]
    if m := re.search(rf"初期{X}上昇\+([\d.]+)|{X}初期値\+([\d.]+)", s):
        return [{"k": "flat", "t": "start", "s": [STAT[m[1] or m[3]]], "v": num(m[2] or m[4])}]
    hit = None
    for pat, name in TRIGGERS:
        if m := re.search(pat, s):
            hit = name(m) if callable(name) else name
            rest = s[m.end():]
            break
    if not hit:
        return [{"k": "other"}]
    base = {"t": hit}
    if m := re.search(r"\((?:プロデュース中)?(\d+)回(?:のみ)?\)", s):
        base["max"] = int(m[1])
    if m := re.search(X + r"が?(\d+)以(上|下)の場合", rest):
        base["need"] = f"{m[1]}{m[2]}以{m[3]}"
        rest = rest.replace(m[0], "")
    elif m := re.search(rf"({STATUS}|トラブル)(?:効果の)?(?:スキル)?カードが?(\d+)枚以上|(?:デッキ|スキルカードが)(\d+)枚以上", rest):
        base["need"] = f"{m[1] or 'デッキ'}{m[2] or m[3]}枚以上"
    out = [{"k": "flat", **base, "s": [STAT[m[1]]], "v": num(m[2])} for m in re.finditer(X + r"(?:上昇)?\+([\d.]+)(?!%)", rest)]
    if item:
        for key, pat in (("p_drink", r"Pドリンク(?!交換|獲得時)|プロテイン獲得"), ("skill_delete", r"スキルカード(?:\(.+?\))?を選択して削除"),
                         ("skill_enhance", r"スキル(?:カード)?を(?:\d枚まで)?選択して強化|ランダムなスキルカードを強化|ランダム強化"),
                         ("change", r"スキルカードを選択してチェンジ")):
            if re.search(pat, rest):
                n = re.search(r"Pドリンク(?:\(.+?\))?を?(\d)つ", rest) if key == "p_drink" else None
                out.append({"k": "add", "add": key, **base, "v": num(n[1]) if n else 1.0})
    return out or [{"k": "other"}]
