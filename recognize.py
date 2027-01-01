"""所持サポートカード一覧のスクリーンショットから、カード・Lv・凸数を読む。

ゲームには一切触れない。受け取るのは、本人が端末の標準機能で撮った画像（または画面収録）だけ。
 1. 絵柄の特徴点を、wiki の縮小画像から作った索引と照合してカードを決める
 2. 一覧が等間隔の格子であることを使って、各タイルの位置を求める
 3. タイル左下の数字から Lv、その右の4つの印の点灯数から凸数を読む
"""
import json, subprocess, sys, tempfile
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
MARGIN_X, MARGIN_Y = 12, 26    # タイルを切り出すときの余白（横幅 326 に揃えた座標）
SURE = 0.6                     # これ以上なら数字を読めたとみなす
REF_W = 320
PER_REF = 260          # 1枚あたりの特徴点。増やしても精度は上がらず遅くなる
WORK_W = 1100          # 画像の横幅をこれに揃えてから探す
MIN_INLIERS = 9
ROW_STEP = 192         # 一覧の行間の目安（横幅を揃えたあと）
SAME_ART = 0.7          # 拡大照合で、絵柄の色の並びがこれ以上似ていれば同じカードとみなす
CAPS = {"SSR": (40, 45, 50, 55, 60), "SR": (30, 35, 40, 45, 50), "R": (20, 25, 30, 35, 40)}


def load_image(path, mode=cv2.IMREAD_COLOR):
    """cv2.imread は Windows で日本語の入ったパスを開けないので、中身を読んでから渡す。"""
    return cv2.imdecode(np.fromfile(str(path), np.uint8), mode)


@lru_cache(maxsize=1)
def index():
    sift = cv2.SIFT_create(nfeatures=PER_REF, contrastThreshold=0.02)
    ids, pts, des, owner = [], [], [], []
    for f in sorted((ROOT / "cache/ref").glob("*.png")):
        im = load_image(f, cv2.IMREAD_GRAYSCALE)
        im = cv2.resize(im, (REF_W, round(REF_W * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_CUBIC)
        k, d = sift.detectAndCompute(im, None)
        if d is None:
            continue
        owner += [len(ids)] * len(k)
        ids.append(f.stem)
        pts += [p.pt for p in k]
        des.append(d)
    m = cv2.FlannBasedMatcher({"algorithm": 1, "trees": 4}, {"checks": 40})
    m.add([np.vstack(des)])
    m.train()
    return ids, np.float32(pts), np.array(owner), m


def find_art(im, points=9000):
    """画像の中の絵柄を探す。戻り値は {カードID: (一致点数, 縮尺, x, y)}。"""
    ids, rp, owner, flann = index()
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    k, d = cv2.SIFT_create(nfeatures=points, contrastThreshold=0.02).detectAndCompute(g, None)
    if d is None or len(k) < 8:
        return {}
    ip = np.float32([p.pt for p in k])
    by = {}
    for nn in flann.knnMatch(d, k=4):
        a = nn[0]
        other = next((b for b in nn[1:] if owner[b.trainIdx] != owner[a.trainIdx]), nn[-1])
        if a.distance < 0.8 * other.distance or owner[other.trainIdx] == owner[a.trainIdx]:
            by.setdefault(int(owner[a.trainIdx]), []).append((a.queryIdx, a.trainIdx))
    out = {}
    for o, pairs in by.items():
        if len(pairs) < MIN_INLIERS:
            continue
        q, t = np.array(pairs).T
        A, inl = cv2.estimateAffinePartial2D(rp[t], ip[q], ransacReprojThreshold=4, maxIters=1500)
        if A is None:
            continue
        s, rot, n = float(np.hypot(A[0, 0], A[1, 0])), abs(float(np.arctan2(A[1, 0], A[0, 0]))), int(inl.sum())
        if n >= MIN_INLIERS and s > 0.3 and rot < 0.05:
            out[ids[o]] = (n, s, float(A[0, 2]), float(A[1, 2]))
    return out


def grid(found):
    """等倍で切り出されているカードから、格子の原点と間隔を求める。"""
    scales = np.array(sorted(s for _, s, _, _ in found.values()))
    if len(scales) < 3:
        return None
    best = max(scales, key=lambda s: (np.sum(np.abs(scales / s - 1) < 0.02), -s))
    base = [(x, y) for _, s, x, y in found.values() if abs(s / best - 1) < 0.02]
    s0 = float(np.median([s for s in scales if abs(s / best - 1) < 0.02]))
    w = REF_W * s0
    dx, dy = w * 1.0365, w * 0.602
    def phase(v, step):      # 円周平均で位相を出す（端の外れ値に引きずられない）
        a = np.angle(np.mean(np.exp(2j * np.pi * np.array(v) / step)))
        return a / (2 * np.pi) * step
    return {"w": w, "h": w * 0.556, "dx": dx, "dy": dy, "x0": phase([b[0] for b in base], dx),
            "y0": phase([b[1] for b in base], dy), "s": s0, "n": len(base)}


def tiles(im, found, g):
    out = {}
    for cid, (n, s, x, y) in found.items():
        if s > g["s"] * 1.95:      # 上に大きく出ている選択中カード。同じカードが一覧側にもある
            continue
        cx, cy = x + REF_W * s / 2, y + REF_W * 0.5625 * s / 2
        c = round((cx - g["w"] / 2 - g["x0"]) / g["dx"])
        r = round((cy - g["h"] / 2 - g["y0"]) / g["dy"])
        key = (c, r)
        if key not in out or out[key][1] < n:
            out[key] = (cid, n, x, y, n >= 20 and abs(s / g["s"] - 1) < 0.02)
    # 参照画像の切り抜き方が違うカードは自分の位置が当てにならない。同じ段（無ければ近い段）の確かなカードに揃える
    shift = {}
    for (c, r), (_, _, _, y, sure) in out.items():
        if sure:
            shift.setdefault(r, []).append(y - (g["y0"] + r * g["dy"]))
    for (c, r), (cid, n, x, y, sure) in out.items():
        if not sure:
            near = min(shift, key=lambda k: abs(k - r), default=None)
            x = g["x0"] + c * g["dx"]
            y = g["y0"] + r * g["dy"] + (float(np.median(shift[near])) if near is not None else 0)
        out[(c, r)] = (cid, n, x, y)
    return out


def comb(prof, lo, hi, step0, gap, near=(0.82, 1.06)):
    """白い溝が等間隔に並び、その脇が細い枠線で暗くなる所を探す。戻り値は (点数, 間隔, 最初の溝の中心)。"""
    a, b = max(1, int(gap * 0.2)), max(3, int(gap * 0.95))
    n, side = len(prof), np.pad(prof, b, constant_values=1)
    left = np.min([side[b - d:b - d + n] for d in range(a, b + 1)], axis=0)
    right = np.min([side[b + d:b + d + n] for d in range(a, b + 1)], axis=0)
    edge = prof - (left + right) / 2
    best = (-1.0, step0, lo)
    for step in np.arange(step0 * near[0], step0 * near[1], 0.5):
        start = np.arange(lo - step / 2, lo + step / 2)
        x = np.round(start[:, None] + np.arange(int((hi - lo) / step) + 2) * step).astype(int)
        ok = (x >= 0) & (x < n) & (x <= hi + step / 2)
        score = np.where(ok, edge[np.clip(x, 0, n - 1)], 0).sum(axis=1) / np.maximum(ok.sum(axis=1), 3)
        k = int(score.argmax())
        if score[k] > best[0]:
            best = (float(score[k]), float(step), float(start[k]))
    return best


def frame_tiles(im, found):
    """見本との位置合わせに頼らず、画像に写っているカードの枠線からタイルの位置を求める。

    見本の切り抜き方が違うカード（背景の白い SR・R）ばかりの画面では grid() の大きさと位置がずれるため、
    そこで読めなかったカードの読み直しに使う。戻り値は (格子, {カードID: (一致点数, x, y)})。
    """
    # 見本の縮尺は切り抜き方で2倍近く違う。画像は横幅を揃えてあるので、行間はおよそ ROW_STEP になる
    mid = {c: (n, x + REF_W * s / 2, y + REF_W * 0.5625 * s / 2) for c, (n, s, x, y) in found.items()
           if REF_W * s < ROW_STEP * 4.4}       # これより大きいのは上に出ている選択中カード
    if not mid:
        return None
    cx, cy = np.array([m[1] for m in mid.values()]), np.array([m[2] for m in mid.values()])
    white = (im.min(axis=2) > 225).astype(np.float32)
    left, right = max(0, int(cx.min() - ROW_STEP)), int(cx.max() + ROW_STEP)
    top, bottom = max(0, int(cy.min() - ROW_STEP * 0.6)), int(cy.max() + ROW_STEP * 0.6)
    gap = ROW_STEP * 0.07
    px, py = white[top:bottom].mean(axis=0), white[:, left:right].mean(axis=1)
    sy, dy, y0 = comb(py, top, bottom, ROW_STEP, gap, (0.86, 1.14))
    # 行間は画面幅いっぱいの白い帯で確かに測れる。列の間隔はその比率の近くだけを探す
    sx, dx, x0 = comb(px, cx.min() - dy * 0.87, min(cx.max() + dy * 0.87, im.shape[1]), dy / 0.5765, gap, (0.98, 1.02))
    if sx < 0.3 or sy < 0.3:
        return None

    def width(prof, first, step):           # 溝の幅と中心のずれ。両脇の枠線までを測った中央値
        out = []
        for c in np.arange(first, len(prof) - 1, step):
            a = b = int(round(c))
            if a < 0 or prof[a] < 0.6:
                continue
            while a > 0 and prof[a - 1] > prof[int(round(c))] * 0.75 and b - a < step * 0.1:
                a -= 1
            while b < len(prof) - 1 and prof[b + 1] > prof[int(round(c))] * 0.75 and b - a < step * 0.1:
                b += 1
            if b - a < step * 0.1:          # 一覧の外側の余白は幅が広いので数えない
                out.append((b - a + 1, (a + b) / 2 - c))
        return np.median(out, axis=0).tolist() if out else (gap * 0.8, 0.0)

    gx, ox = width(px, x0, dx)
    gy, oy = width(py, y0, dy)
    w = dx - gx
    cell = {}
    for cid, (n, x, y) in mid.items():
        key = (int((x - x0) // dx), int((y - y0) // dy))
        if key not in cell or cell[key][1] < n:
            cell[key] = (cid, n)
    spot = {cid: (n, x0 + ox + gx / 2 + c * dx, y0 + oy + gy / 2 + r * dy) for (c, r), (cid, n) in cell.items()}
    return {"w": w, "h": w * 0.556, "dx": dx, "dy": dy}, spot


@lru_cache(maxsize=None)
def reference(cid):
    im = load_image(ROOT / f"cache/ref/{cid}.png")
    return cv2.resize(im, (REF_W, round(REF_W * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_CUBIC)


def likeness(tile, cid, A):
    """見本を重ねたときの色の並びの似かた（-1〜1）。文字と印のある下側と、枠の近くは比べない。"""
    size = tile.shape[1], tile.shape[0]
    ref = reference(cid)
    mask = np.zeros(tile.shape[:2], np.uint8)
    mask[12:112, 10:316] = 1
    mask &= cv2.warpAffine(np.ones(ref.shape[:2], np.uint8), A, size)
    if mask.sum() < 8000:
        return -1.0
    a, b = (cv2.GaussianBlur(x, (0, 0), 2).astype(np.float64)[mask > 0] for x in (tile, cv2.warpAffine(ref, A, size)))
    a, b = a - a.mean(axis=0), b - b.mean(axis=0)
    return float((a * b).sum() / max(np.sqrt((a * a).sum() * (b * b).sum()), 1e-9))


def identify(tile):
    """1枚分の枠だけを拡大して照合する。淡い絵柄など、画面全体からは見つけられなかったカード用。"""
    ids, rp, owner, flann = index()
    g = cv2.cvtColor(resize(tile[:130], 2), cv2.COLOR_BGR2GRAY)
    if g.std() < 8:            # 空き枠
        return None
    k, d = cv2.SIFT_create(nfeatures=1500, contrastThreshold=0.01).detectAndCompute(g, None)
    if d is None or len(k) < 8:
        return None
    ip = np.float32([p.pt for p in k]) / 2
    by = {}
    for nn in flann.knnMatch(d, k=3):
        for m in nn:
            by.setdefault(int(owner[m.trainIdx]), []).append((m.queryIdx, m.trainIdx))
    best = (SAME_ART, None)
    for o, pairs in by.items():
        if len(pairs) < 4:
            continue
        q, t = np.array(pairs).T
        A, inl = cv2.estimateAffinePartial2D(rp[t], ip[q], ransacReprojThreshold=4, maxIters=1000)
        if A is None or inl.sum() < 4:
            continue
        s, rot = float(np.hypot(A[0, 0], A[1, 0])), abs(float(np.arctan2(A[1, 0], A[0, 0])))
        if 0.9 < s < 2.4 and rot < 0.05:
            best = max(best, (likeness(tile, ids[o], A), ids[o]), key=lambda b: b[0])
    return best[1]


def vacant(im, g, spot):
    """カードが並んでいる範囲で、まだ何のカードか分かっていない枠の位置。"""
    px, py = (np.array([p[i] for p in spot.values()]) for i in (1, 2))
    x0, y0 = px.min() % g["dx"], py.min()
    for r in range(-1, round((py.max() - y0) / g["dy"]) + 2):
        for c in range(int((im.shape[1] - g["w"] - x0) // g["dx"]) + 1):
            x, y = x0 + c * g["dx"], y0 + r * g["dy"]
            if 0 <= y and y + g["h"] <= im.shape[0] and not ((abs(px - x) < 9) & (abs(py - y) < 9)).any():
                yield x, y


@lru_cache(maxsize=1)
def digits():
    return np.load(ROOT / "data/digits.npy")


@lru_cache(maxsize=1)
def rarity():
    return {c["id"]: c["rarity"] for c in json.loads((ROOT / "data/data.json").read_text(encoding="utf-8"))["cards"]}


def cut(im, g, x, y):
    """タイルを横幅 326 に揃え、少し余白をつけて切り出す。"""
    z = 326 / g["w"]
    m = np.float32([[z, 0, MARGIN_X - x * z], [0, z, MARGIN_Y - y * z]])
    return cv2.warpAffine(im, m, (326 + 2 * MARGIN_X, 181 + 2 * MARGIN_Y), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_CONSTANT)


def read_level(tile):
    """左下の数字と、その右の4つの印を読む。戻り値は (Lv, 凸数, 確からしさ)。"""
    low = tile.min(axis=2).astype(np.float32)
    t = digits()
    h, w = t.shape[2:]
    base = MARGIN_Y + 149
    y0, y1 = base - h // 2 - 9, min(base + h // 2 + 9, low.shape[0])

    def response(cx):
        x0 = max(cx - w // 2 - 4, 0)
        area, out = low[y0:y1, x0:cx + w // 2 + 4], []
        for shape, mask in t:
            r = np.nan_to_num(cv2.matchTemplate(area, shape, cv2.TM_CCOEFF_NORMED, mask=mask), nan=-1, posinf=-1, neginf=-1)
            core = (shape > 0.9).astype(np.float32)
            white = cv2.matchTemplate(area, core, cv2.TM_CCORR) / core.sum()
            out.append((r * np.clip((white - 120) / 80, 0, 1)).max(axis=1))
        return np.array(out)

    a, b = response(MARGIN_X + 22), response(MARGIN_X + 52)
    n = a.shape[1]
    b = np.array([[row[max(0, y - 1):y + 2].max() for y in range(n)] for row in b])
    cand = []
    for lv in range(1, 61):
        s = str(lv)
        score = a[int(s[0])] if lv < 10 else (a[int(s[0])] + b[int(s[1])]) / 2
        y = int(score.argmax())
        cand.append((float(score[y]), lv, y, float(b[:, y].max())))
    two, one = max(c for c in cand if c[1] > 9), max(c for c in cand if c[1] < 10)
    score, lv, y, _ = two if two[3] > 0.6 else one
    cy, x = y0 + y + h // 2, MARGIN_X + (97 if lv > 9 else 68)
    lit = [float(low[cy - 1:cy + 8, x + 39 * i - 5:x + 39 * i + 6].mean()) for i in range(4)]
    uncap = next((i for i, v in enumerate(lit) if v < 185), 4)
    if any(v > 185 for v in lit[uncap:]):      # 左から順に点くはずなのに飛んでいる＝何かに隠れている
        score = min(score, 0.3)
    return lv, uncap, score


def resize(im, s):
    return cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)


def locate(im):
    """横長の画像（PC のデスクトップ全体など）から、一覧が写っている横の範囲と、読みやすい倍率を求める。"""
    s = min(2200 / im.shape[0], 5000 / im.shape[1])
    big = resize(im, s)
    found = find_art(big, 24000)
    g = grid(found)
    if not g or g["n"] < 3:
        return None
    xs = [x for _, _, x, _ in tiles(big, found, g).values()]
    x0, x1 = min(xs) - g["w"] * 0.12, max(xs) + g["w"] * 1.12
    return max(0, round(x0 / s)), min(im.shape[1], round(x1 / s)), 310 / (g["w"] / s)


def is_wide(im):
    return im.shape[1] > im.shape[0] * 0.8


def read_image(im, view=None):
    """1枚の画像から [{id, lv, uncap, score, thumb}] を読む。一覧の画面でなければ空。"""
    if is_wide(im):
        view = view or locate(im)
        if not view:
            return []
        im = resize(im[:, view[0]:view[1]], view[2])
    else:
        im = resize(im, WORK_W / im.shape[1])
    found = find_art(im)
    g = grid(found)
    usual = bool(g and g["n"] >= 3)
    if not usual and len(found) < 2:
        return []

    def read(cid, n, x, y, g):
        r = {"id": cid, "lv": None, "uncap": None, "score": 0.0, "match": n, "thumb": None}
        if y >= -2 and x >= -8 and y + g["h"] * 0.97 <= im.shape[0]:
            t = cut(im, g, x, y)
            r["thumb"] = t[MARGIN_Y:MARGIN_Y + 181, MARGIN_X:MARGIN_X + 326]
            lv, uncap, score = read_level(t)
            if score >= SURE and lv <= CAPS[rarity()[cid]][uncap]:
                r |= {"lv": lv, "uncap": uncap, "score": score}
        return r

    out = {cid: read(cid, n, x, y, g) for cid, n, x, y in tiles(im, found, g).values()} if usual else {}
    # 見本との位置合わせで読めなかったカードと、何のカードか分からなかった枠を、枠線の位置から読み直す
    g, spot = frame_tiles(im, found) or (None, {})
    for cid, (n, x, y) in spot.items():
        if cid not in out or out[cid]["lv"] is None:
            out[cid] = read(cid, n, x, y, g)
    for x, y in vacant(im, g, spot) if spot else ():
        cid = identify(cut(im, g, x, y)[MARGIN_Y:MARGIN_Y + 181, MARGIN_X:MARGIN_X + 326])
        if cid and (cid not in out or out[cid]["lv"] is None):
            out[cid] = read(cid, 20, x, y, g)
    return list(out.values())


def merge(readings):
    """複数の画像・コマで読んだ結果を、カードごとに多数決でまとめる。"""
    by = {}
    for r in readings:
        by.setdefault(r["id"], []).append(r)
    out = {}
    for cid, rs in by.items():
        votes = {}
        for r in rs:
            if r["lv"] is not None:
                k = (r["lv"], r["uncap"])
                votes[k] = votes.get(k, 0) + r["score"]
        thumb = max((r for r in rs if r["thumb"] is not None), key=lambda r: (r["score"], r["match"]), default=None)
        best = max(votes, key=votes.get) if votes else (None, None)
        split = len(votes) > 1 and sorted(votes.values())[-2] > votes[best] * 0.5
        out[cid] = {"id": cid, "lv": best[0], "uncap": best[1], "check": best[0] is None or split,
                    "thumb": thumb["thumb"] if thumb else None, "match": max(r["match"] for r in rs), "seen": len(rs)}
    return out


def frames(path):
    """画面収録から、スクロールが動いた分だけコマを抜き出す。"""
    v = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG if sys.platform == "win32" else cv2.CAP_ANY)
    try:
        fps = v.get(cv2.CAP_PROP_FPS) or 30
        step, i, last, gap = max(1, round(fps / 5)), 0, None, 0
        while v.grab():
            i += 1
            if i % step:
                continue
            ok, f = v.retrieve()
            if not ok:
                break
            small = cv2.cvtColor(cv2.resize(f, (90, 160)), cv2.COLOR_BGR2GRAY).astype(np.float32)
            gap += 1
            # 画面の一部だけが動く場合もあるので、縦に6分割していちばん動いた所で見る
            move = 99 if last is None else np.abs(small - last).mean(axis=0).reshape(6, 15).mean(axis=1).max()
            if move > 4 or (gap >= 10 and move > 1):
                last, gap = small, 0
                yield f
    finally:
        v.release()


VIDEO = {".mov", ".mp4", ".m4v", ".webm"}


def read_file(path):
    """画像または動画を1つ読む。"""
    path = Path(path)
    if path.suffix.lower() in VIDEO:
        out, n, view = [], 0, None
        for f in frames(path):
            if is_wide(f):
                view = view or locate(f)
                out += read_image(f, view) if view else []
            else:
                out += read_image(f)
            n += 1
            if n >= 400:
                break
        seen = {}
        for r in out:
            seen[r["id"]] = seen.get(r["id"], 0) + 1
        return [r for r in out if seen[r["id"]] > 1 or r["match"] >= 20]    # 1コマだけの弱い一致は捨てる
    im = load_image(path)
    if im is None and sys.platform == "darwin":             # HEIC などは macOS 標準の sips で PNG にしてから読む
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["sips", "-s", "format", "png", str(path), "--out", f"{d}/a.png"], capture_output=True, timeout=30)
            im = load_image(f"{d}/a.png") if Path(f"{d}/a.png").exists() else None
    if im is None:
        raise ValueError("画像を開けませんでした")
    return read_image(im)


if __name__ == "__main__":
    import sys
    names = {c["id"]: c["name"] for c in json.loads((ROOT / "data/data.json").read_text(encoding="utf-8"))["cards"]}
    for r in merge([r for f in sys.argv[1:] for r in read_file(f)]).values():
        print(r["id"], names[r["id"]], "要確認" if r["check"] else f"Lv{r['lv']} {r['uncap']}凸")
