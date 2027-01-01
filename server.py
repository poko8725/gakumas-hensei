#!/usr/bin/env python3
"""学マス編成の画面とデータを出すローカルサーバー。127.0.0.1 だけで待ち受け、外には一切つながない。

  server.py            起動してブラウザで開く
  server.py --no-open  起動だけ（アプリの窓から使うとき）

本人のデータは、アプリ本体とは別の場所に置く（place.py）。
"""
import hashlib, io, json, os, re, sys, tempfile, threading, time, urllib.parse, urllib.request, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import place
from place import DATA, MY, PAGES, REF, ROOT

STATE, THUMB = MY / "state.json", MY / "thumb"
PORT = int(os.environ.get("GAKUMAS_PORT", 8771))
URL = f"http://127.0.0.1:{PORT}/"
IDLE_LIMIT = 30 * 60
MAX_UPLOAD = 1500 * 1024 * 1024
BUILD = hashlib.sha1(repr([str(ROOT)] + [(p.name, p.stat().st_mtime_ns) for d in (ROOT, ROOT / "tools", ROOT / "web")
                                         for p in sorted(d.glob("*")) if p.suffix in (".py", ".js", ".html")]).encode()).hexdigest()[:12]
FILES = {"/": ("web/index.html", "text/html"), "/engine.js": ("web/engine.js", "text/javascript"),
         "/worker.js": ("web/worker.js", "text/javascript"), "/data.json": (DATA, "application/json")}
EMPTY = {"idol": None, "cards": {}, "memories": [], "opts": {}, "fixed": [], "ban": []}

last_seen = time.monotonic()
lock = threading.Lock()
batches = {}      # 1回の取り込みで選ばれた複数ファイルの読み取り結果


def ready():
    """カードのデータが用意できているか。"""
    return DATA.exists() and any(REF.glob("*.png"))


def load():
    if STATE.exists():
        return {**EMPTY, **json.loads(STATE.read_text(encoding="utf-8"))}
    return json.loads(json.dumps(EMPTY))


def save(state):
    MY.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE)


def clean(d):
    """画面から来た内容のうち、決まった形のものだけを残す。"""
    cards = {}
    for k, v in dict(d.get("cards") or {}).items():
        if re.fullmatch(r"SP_(SSR|SR|R)_\d+", k):
            lv = v.get("lv")
            cards[k] = {"lv": min(60, max(1, int(lv))) if lv else None, "uncap": min(4, max(0, int(v.get("uncap") or 0))),
                        "check": bool(v.get("check"))}
    ids = lambda x: [i for i in (d.get(x) or []) if isinstance(i, str) and i in cards]
    mem = [{"name": str(m["name"])[:60], "hif": bool(m.get("hif")), "note": str(m.get("note") or "")[:200]}
           for m in (d.get("memories") or []) if m.get("name")]
    opts = {str(k)[:40]: v for k, v in dict(d.get("opts") or {}).items() if isinstance(v, (int, float, str, bool, list))}
    return {"idol": d.get("idol") if isinstance(d.get("idol"), str) else None, "cards": cards, "memories": mem,
            "opts": opts, "fixed": ids("fixed"),
            "ban": [i for i in (d.get("ban") or []) if isinstance(i, str) and re.fullmatch(r"SP_(SSR|SR|R)_\d+", i)]}


def read_upload(batch, name, path):
    import cv2
    import recognize
    got = recognize.read_file(path)
    with lock:
        for old in [b for b in batches if b != batch]:
            del batches[old]
        batches.setdefault(batch, []).extend(got)
        merged = recognize.merge(batches[batch])
        state = load()
        THUMB.mkdir(parents=True, exist_ok=True)
        result = {"file": name, "found": len({r["id"] for r in got}), "new": 0, "changed": 0}
        for r in recognize.merge(got).values():
            cid, m, had = r["id"], merged[r["id"]], state["cards"].get(r["id"])
            if m["thumb"] is not None:
                cv2.imencode(".jpg", m["thumb"], [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tofile(str(THUMB / f"{cid}.jpg"))
            if m["check"] and had and not had.get("check"):
                continue                       # 前に確かに読めている（または本人が直した）値を、読めなかった結果で消さない
            now = {"lv": m["lv"], "uncap": m["uncap"] or 0, "check": bool(m["check"])}
            result["new"] += had is None
            result["changed"] += had is not None and had != now
            state["cards"][cid] = now
        save(state)
    return {"result": result, "state": state}


def pack():
    """手持ちの登録を、別の PC へ持っていける1つのファイルにまとめる。"""
    b = io.BytesIO()
    with lock, zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("state.json", json.dumps({"app": "gakumas-hensei", "state": load()}, ensure_ascii=False, indent=1))
        for p in sorted(THUMB.glob("SP_*.jpg")):
            z.write(p, f"thumb/{p.name}")
    return b.getvalue()


def unpack(body):
    """pack() で作ったファイルから手持ちを戻す。それまでの登録は before-restore.json に残す。"""
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            if sum(i.file_size for i in z.infolist()) > 200 * 1024 * 1024:
                raise ValueError("ファイルが大きすぎます")
            d = json.loads(z.read("state.json"))
            if d.get("app") != "gakumas-hensei":
                raise KeyError
            state = clean(d["state"])
            thumbs = {m[1]: z.read(n) for n in z.namelist() if (m := re.fullmatch(r"thumb/(SP_(?:SSR|SR|R)_\d+\.jpg)", n))}
    except (zipfile.BadZipFile, KeyError, AttributeError, UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("このアプリで書き出したファイルではありません") from None
    with lock:
        if STATE.exists():
            (MY / "before-restore.json").write_bytes(STATE.read_bytes())
        THUMB.mkdir(parents=True, exist_ok=True)
        for name, raw in thumbs.items():
            if raw[:2] == b"\xff\xd8":
                (THUMB / name).write_bytes(raw)
        save(state)
    return {"cards": len(state["cards"])}


def add_page(name, body):
    """保存したページを1つ受け取って置く。"""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", Path(name).name)[-120:]
    if Path(name).suffix.lower() not in (".mhtml", ".mht", ".html", ".htm", ".webarchive"):
        raise ValueError("ブラウザで保存したページを選んでください")
    PAGES.mkdir(parents=True, exist_ok=True)
    (PAGES / name).write_bytes(body)


def import_pages():
    """置いてあるページからカードのデータを作り直す。"""
    sys.path[:0] = [p for p in [str(ROOT / "tools")] if p not in sys.path]
    import import_data
    PAGES.mkdir(parents=True, exist_ok=True)
    with lock:
        got = import_data.build(PAGES)
        for f in got["files"]:
            if not f["page"]:
                (PAGES / f["name"]).unlink(missing_ok=True)      # 関係のないページを溜めない
        bad = [] if got["lost"] else import_data.install(got)
        if not got["lost"]:
            import recognize
            for f in (recognize.index, recognize.rarity, recognize.reference):
                f.cache_clear()
    return {"files": got["files"], "pages": got["pages"], "lost": got["lost"], "cards": len(got["cards"]), "noimage": len(bad),
            "ready": ready(), "done": not got["lost"] and len(bad) <= len(got["cards"]) / 2}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("" if ctype.startswith("image") else "; charset=utf-8"))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def ours(self):
        """別のサイトから読み書きされないよう、自分の画面からの要求だけ受ける。"""
        return self.headers.get("Host") == f"127.0.0.1:{PORT}" and self.headers.get("Origin") in (None, URL.rstrip("/"))

    def do_GET(self):
        global last_seen
        last_seen = time.monotonic()
        path = self.path.split("?")[0]
        if not self.ours():
            return self.send(403, {"error": "forbidden"})
        if path in FILES:
            f, ctype = FILES[path]
            return self.send(200, (ROOT / f).read_bytes(), ctype)
        if path == "/api/backup":
            return self.send(200, pack(), "application/octet-stream")
        if path == "/api/ping":
            return self.send(200, {"app": "gakumas-hensei", "build": BUILD})
        if path == "/api/state":
            thumbs = [p.stem for p in THUMB.glob("*.jpg")] if THUMB.exists() else []
            return self.send(200, {"state": load(), "thumbs": thumbs, "ready": ready()})
        if (m := re.fullmatch(r"/thumb/(SP_\w+)\.jpg", path)) and (THUMB / f"{m[1]}.jpg").exists():
            return self.send(200, (THUMB / f"{m[1]}.jpg").read_bytes(), "image/jpeg")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        global last_seen
        last_seen = time.monotonic()
        if not self.ours():
            return self.send(403, {"error": "forbidden"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.path == "/api/save":
                state = clean(json.loads(self.rfile.read(size) or b"{}"))
                with lock:
                    save(state)
                return self.send(200, {"ok": True})
            if self.path == "/api/quit":
                self.send(200, {"ok": True})
                return threading.Thread(target=lambda: (self.server.shutdown(), self.server.server_close()), daemon=True).start()
            if self.path == "/api/page":
                if size > 100 * 1024 * 1024:
                    raise ValueError("ファイルが大きすぎます")
                add_page(urllib.parse.unquote(self.headers.get("X-File-Name", "")), self.rfile.read(size))
                return self.send(200, {"ok": True})
            if self.path == "/api/restore":
                if size > 100 * 1024 * 1024:
                    raise ValueError("ファイルが大きすぎます")
                return self.send(200, unpack(self.rfile.read(size)))
            if self.path == "/api/import":
                return self.send(200, import_pages())
            if self.path == "/api/read":
                if size > MAX_UPLOAD:
                    raise ValueError("ファイルが大きすぎます（1.5GB まで）")
                name = urllib.parse.unquote(self.headers.get("X-File-Name", ""))
                with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
                    path = Path(d) / ("upload" + re.sub(r"[^.\w]", "", Path(name).suffix.lower())[:8])
                    with path.open("wb") as f:
                        while size > 0 and (part := self.rfile.read(min(size, 1 << 20))):
                            f.write(part)
                            size -= len(part)
                    out = read_upload(self.headers.get("X-Batch", ""), name, path)
                last_seen = time.monotonic()
                return self.send(200, out)
            self.send(404, {"error": "not found"})
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            self.send(400, {"error": str(e)})
        except Exception as e:                       # 壊れた画像などでサーバーごと止まらないように
            self.send(500, {"error": f"読み取りに失敗しました（{type(e).__name__}）"})


class Server(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"      # Windows では同じ番号を2重に開けてしまうため


def running():
    """すでに動いているか。アプリを新しくしたあとに古い本体が残っていたら、止めてから False を返す。"""
    def ping():
        try:
            with urllib.request.urlopen(URL + "api/ping", timeout=1) as r:
                d = json.load(r)
                return d if d.get("app") == "gakumas-hensei" else None
        except Exception:
            return None
    d = ping()
    if not d or d.get("build") == BUILD:
        return bool(d)
    try:
        urllib.request.urlopen(urllib.request.Request(URL + "api/quit", data=b""), timeout=3).close()
    except Exception:
        return True                                  # 止め方を知らない古い版。そのまま使う
    for _ in range(40):
        if not ping():
            return False
        time.sleep(0.25)
    return True


def start(idle=True):
    """サーバーを別スレッドで動かし始める。"""
    place.bring()
    srv = Server(("127.0.0.1", PORT), Handler)

    def watchdog():
        seen, quiet = last_seen, 0          # 時計で測ると PC のスリープ明けに止まってしまうので、起きている間だけ数える
        while quiet < IDLE_LIMIT:
            time.sleep(30)
            quiet = quiet + 30 if seen == last_seen else 0
            seen = last_seen
        srv.shutdown()

    def warm():                                      # 初回の読み取りを待たせないよう、先に索引を作っておく
        if ready():
            import recognize
            recognize.index()

    if idle:
        threading.Thread(target=watchdog, daemon=True).start()
    threading.Thread(target=warm, daemon=True).start()
    t = threading.Thread(target=srv.serve_forever)
    t.start()
    return srv, t


def main():
    if running():
        webbrowser.open(URL)
        return
    _, t = start()
    if "--no-open" not in sys.argv:
        webbrowser.open(URL)
    t.join()


if __name__ == "__main__":
    main()
