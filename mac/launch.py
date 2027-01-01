"""Mac での起動役。本体を裏で動かし、いつものブラウザで画面を開いたらすぐ終わる。

すぐ終わるのは、アイコンをもう一度押したときにまた画面を開けるようにするため。
本体は、画面を閉じて30分たつと自分で止まる。
"""
import subprocess, sys, time, traceback, webbrowser
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(APP), str(APP.parent / "lib")]
import place

LOG = place.HOME / "log.txt"


def main():
    import server
    if "--serve" in sys.argv:
        server.start()[1].join()
        return
    if not server.running():
        with LOG.open("w", encoding="utf-8") as log:
            p = subprocess.Popen([sys.executable, "-I", "-B", __file__, "--serve"], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 cwd="/", start_new_session=True)
        for _ in range(240):                   # 初回は macOS の検査で時間がかかる
            if server.running():
                break
            if p.poll() is not None:
                raise RuntimeError(LOG.read_text(encoding="utf-8")[-600:] or "本体がすぐに終わりました")
            time.sleep(0.25)
        else:
            raise RuntimeError("本体が応答しません")
    if "--no-open" not in sys.argv:
        webbrowser.open(server.URL)


if __name__ == "__main__":
    place.HOME.mkdir(parents=True, exist_ok=True)
    try:
        main()
    except Exception as e:
        (place.HOME / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        if "--serve" in sys.argv:
            raise
        subprocess.run(["osascript", "-e", "on run a", "-e", 'display alert "学マス編成を開けませんでした" message (item 1 of a)', "-e", "end run", str(e)[-600:]])
        sys.exit(1)
