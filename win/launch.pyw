"""Windows での起動役。サーバーを立て、Edge（無ければ Chrome、それも無ければ既定のブラウザ）を専用の窓で開く。

窓を閉じるとサーバーも止まる。うまくいかなかったときは log.txt に理由を残す。
"""
import ctypes, os, subprocess, sys, time, traceback, webbrowser
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
HOME = APP.parent
sys.path.insert(0, str(APP))
if sys.stdout is None:                      # pythonw には出力先が無く、警告の出力だけで落ちることがある
    sys.stdout = sys.stderr = open(HOME / "log.txt", "w", encoding="utf-8", buffering=1)


def browser():
    roots = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for name in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for r in roots:
            if r and (Path(r) / name).exists():
                return str(Path(r) / name)
    return None


def window(url):
    exe = browser()
    if not exe:
        webbrowser.open(url)
        return None
    return subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={HOME / 'window'}", "--no-first-run",
                             "--no-default-browser-check", "--window-size=1180,900"])


def main():
    import server
    if server.running():                    # すでに開いている
        window(server.URL)
        return
    srv, thread = server.start()
    began, p = time.monotonic(), window(server.URL)
    if p:
        p.wait()
    if not p or time.monotonic() - began < 15:
        thread.join()                       # 窓の終わりを追えないときは、使われなくなって30分で止まるのに任せる
    else:
        srv.shutdown()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        text = traceback.format_exc()
        (HOME / "error.txt").write_text(text, encoding="utf-8")
        ctypes.windll.user32.MessageBoxW(0, "開けませんでした。\n\n" + text[-600:], "学マス編成", 0x10)
