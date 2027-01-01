"""ゲームの絵も wiki のデータも使わない動作確認。適当に描いた絵をカードに見立てて、取り込みから読み取りまで動かす。

  python tests/smoke.py        環境変数 GAKUMAS_APP で、試すアプリの場所を変えられる
"""
import base64, email.message, json, os, plistlib, random, sys, tempfile, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("GAKUMAS_APP") or Path(__file__).resolve().parent.parent)
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
sys.stdout.reconfigure(encoding="utf-8")
tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
HOME = Path(tmp.name) / "データ 置き場"
os.environ["GAKUMAS_HOME"], os.environ["GAKUMAS_PORT"] = str(HOME), "8778"
import cv2
import numpy as np
import server

rnd = random.Random(1)
ids = [f"SP_SSR_{i:04d}" for i in range(1, 31)]


def art():
    im = np.full((180, 320, 3), [rnd.randrange(256) for _ in range(3)], np.uint8)
    for _ in range(90):
        p, c = (rnd.randrange(320), rnd.randrange(180)), [rnd.randrange(256) for _ in range(3)]
        if rnd.random() < 0.5:
            cv2.circle(im, p, rnd.randrange(3, 22), c, -1)
        else:
            cv2.rectangle(im, p, (p[0] + rnd.randrange(4, 50), p[1] + rnd.randrange(4, 30)), c, -1)
    return im


def row(cells, t="td"):
    return "<tr>" + "".join(f"<{t}>{c}</{t}>" for c in cells) + "</tr>"


arts = {i: art() for i in ids}
SITE = "https://example.test/"
png = {f"{SITE}{i}.png": cv2.imencode(".png", a)[1].tobytes() for i, a in arts.items()}
LIST = "<table>" + row(["編成", "レアリティ", "カード画像", "カード名(wiki用ID)", "a", "b", "c"], "th") + "".join(
    row(["", f'<img src="{SITE}{i}.png">', f"試験{i[-2:]}<br>{i}", "x", "ボーカル", "2026/1/1", ""]) for i in ids) + "</table>"
TABLE = "<table>" + row(["名前", "アビ1", "アビ2", "アビ3", "アビ4", "アビ5", "イベ1", "イベ2"], "th") + "</table>"
IDOLS = "<h3>SSR</h3><table>" + row(["名前", "プラン<br>おすすめ効果"], "th") + row(["【試験】<br>山田 花子", "センス<br>好調", "", "100", "10%", "90", "20%", "80", "15%", "2026/1/1"]) + "</table>"


def mhtml(body):
    m = email.message.EmailMessage()
    m.set_type("multipart/related")
    for loc, kind, raw in [(SITE, "text/html", body.encode())] + [(u, "image/png", b) for u, b in png.items() if u in body]:
        p = email.message.Message()
        p["Content-Type"], p["Content-Location"], p["Content-Transfer-Encoding"] = kind, loc, "base64"
        p.set_payload(base64.encodebytes(raw).decode())
        m.attach(p)
    return m.as_bytes()


def webarchive(body):
    return plistlib.dumps({"WebMainResource": {"WebResourceData": body.encode(), "WebResourceURL": SITE},
                           "WebSubresources": [{"WebResourceURL": u, "WebResourceData": b} for u, b in png.items()]}, fmt=plistlib.FMT_BINARY)


def call(path, body=None, name=""):
    req = urllib.request.Request(server.URL + path, data=body, headers={"X-File-Name": urllib.parse.quote(name), "X-Batch": "1"})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read()
        return json.loads(raw) if "json" in r.headers["Content-Type"] else raw


srv, thread = server.start(idle=False)
try:
    assert call("api/state")["ready"] is False
    for how, make in (("mhtml", mhtml), ("webarchive", webarchive)):
        for folder in ("wiki", "ref"):
            for p in (HOME / folder).glob("*"):
                p.unlink()
        for k, body in enumerate((LIST, TABLE, IDOLS)):
            call("api/page", make(body), f"ページ{k}.{how}")
        got = call("api/import", b"")
        assert got["done"] and got["cards"] == 30 and got["noimage"] == 0, got
        print("取り込み", how, "OK")

    w, dx, dy = 326, 338, 196
    page = np.full((60 + dy * 10, 60 + dx * 3, 3), 245, np.uint8)
    for k, i in enumerate(ids):
        y, x = 30 + dy * (k // 3), 30 + dx * (k % 3)
        page[y:y + 181, x:x + w] = cv2.resize(arts[i], (w, 181), interpolation=cv2.INTER_CUBIC)
    path = str(Path(tmp.name) / "movie.mp4")
    out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 30, (page.shape[1] // 2 * 2, 1400))
    assert out.isOpened()
    for y in range(0, page.shape[0] - 1400, 12):
        out.write(page[y:y + 1400, :page.shape[1] // 2 * 2])
    out.release()
    still = set(call("api/read", cv2.imencode(".png", page)[1].tobytes(), "a.png")["state"]["cards"])
    call("api/save", json.dumps({"cards": {}}).encode())
    movie = set(call("api/read", Path(path).read_bytes(), "録画.mp4")["state"]["cards"])
    print("静止画", len(still), "録画", len(movie), "/ 30")
    assert len(still) >= 28 and len(movie) >= 28 and still | movie <= set(ids)

    call("api/save", json.dumps({"idol": "x|y", "cards": {ids[0]: {"lv": 60, "uncap": 4}, "SP_SSR_9999": {"lv": 1, "uncap": 0}}}).encode())
    kept = call("api/backup")
    call("api/save", json.dumps({"cards": {}}).encode())
    call("api/restore", kept)
    s = call("api/state")["state"]
    assert len(s["cards"]) == 2 and s["cards"][ids[0]]["uncap"] == 4 and s["idol"] == "x|y", s
    assert json.loads((HOME / "my/before-restore.json").read_text(encoding="utf-8"))["cards"] == {}
    for junk in (b"abc", b"PK\x03\x04" + b"0" * 50):
        try:
            call("api/restore", junk)
            raise SystemExit("壊れたファイルを受け付けた")
        except urllib.error.HTTPError as e:
            assert e.code == 400
    assert len(call("api/state")["state"]["cards"]) == 2
    print("書き出しと復元 OK")
finally:
    srv.shutdown()
    srv.server_close()
print("すべて正常")
