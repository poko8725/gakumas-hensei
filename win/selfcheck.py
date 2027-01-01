"""セットアップの最後に、この PC で本当に動くかを確かめる。失敗したら 0 以外で終わる。"""
import json, os, platform, shutil, sys, tempfile, time, traceback, urllib.parse, urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr = sys.stdout
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
import place as REAL
bad = 0


def check(name, f):
    global bad
    t = time.perf_counter()
    try:
        print(f"OK  {name}: {f()} ({time.perf_counter() - t:.1f}秒)")
    except Exception:
        bad += 1
        print(f"NG  {name}\n{traceback.format_exc()}")


print(platform.platform(), platform.machine(), "Python", platform.python_version())
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    os.environ["GAKUMAS_PORT"], os.environ["GAKUMAS_HOME"] = "8779", str(Path(tmp) / "データ")
    shutil.copytree(REAL.REF, Path(tmp) / "データ/ref")
    shutil.copy(REAL.DATA, Path(tmp) / "データ/data.json")
    del sys.modules["place"]
    import cv2
    import numpy as np
    import recognize
    import server
    folder = Path(tmp) / "確認用 フォルダ"
    folder.mkdir()
    ids = sorted(p.stem for p in REAL.REF.glob("SP_SSR_*.png"))[:30]

    def sheet():
        """参照画像を一覧と同じ間隔で並べた、確認用の画面を作る。"""
        w, dx, dy = 326, 338, 196
        im = np.full((60 + dy * 10, 60 + dx * 3, 3), 245, np.uint8)
        for k, i in enumerate(ids):
            a = cv2.resize(recognize.load_image(REAL.REF / f"{i}.png"), (w, 181), interpolation=cv2.INTER_CUBIC)
            y, x = 30 + dy * (k // 3), 30 + dx * (k % 3)
            im[y:y + 181, x:x + w] = a
        return im
    page = sheet()

    def same(got):
        n = len({r["id"] for r in got} & set(ids))
        assert n >= 27 and not {r["id"] for r in got} - set(ids), f"{n}/30 枚"
        return f"{n}/30 枚"

    def video():
        path = str(folder / "録画.mp4")
        out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 30, (page.shape[1] // 2 * 2, 1400))
        assert out.isOpened(), "動画を作れない"
        for y in range(0, page.shape[0] - 1400, 12):
            out.write(page[y:y + 1400, :page.shape[1] // 2 * 2])
        out.release()
        return same(recognize.read_file(path))

    def serve():
        srv, t = server.start(idle=False)
        try:
            assert server.running(), "応答がない"
            for p in ("", "engine.js", "worker.js", "data.json", "api/state"):
                assert len(urllib.request.urlopen(server.URL + p, timeout=10).read()) > 50, p
            body = cv2.imencode(".png", page)[1].tobytes()
            req = urllib.request.Request(server.URL + "api/read", body, {"X-File-Name": urllib.parse.quote("一覧 スクショ.png"), "X-Batch": "1"})
            r = json.load(urllib.request.urlopen(req, timeout=60))
            n = len(json.load(urllib.request.urlopen(server.URL + "api/state", timeout=10))["thumbs"])
            assert r["result"]["found"] >= 27 and n >= 27, (r["result"], n)
            return f"{r['result']['found']}枚を登録、画像{n}枚を保存"
        finally:
            srv.shutdown()
            t.join()
            srv.server_close()

    check("画像の読み取り", lambda: same(recognize.read_image(page)))
    check("動画の読み取り", video)
    check("画面と保存", serve)
    if sys.platform == "win32":
        import runpy
        check("ブラウザ", lambda: runpy.run_path(str(APP / "win/launch.pyw"))["browser"]() or "既定のブラウザを使う")
print("すべて正常" if not bad else f"{bad}件の失敗")
sys.exit(1 if bad else 0)
