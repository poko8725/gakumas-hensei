"""利用者のデータの置き場所。アプリ本体とは分けて、入れ替えたり消したりしても残るようにする。

  Windows  %APPDATA%\\GakumasHensei
  Mac      ~/Library/Application Support/GakumasHensei

  my/        手持ちの登録（state.json と、スクショから切り出した小さなカード画像）
  wiki/      利用者が保存した wiki のページ
  data.json  そこから作ったカードデータ
  ref/       そこから取り出したカードの絵
"""
import os, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _home():
    if os.environ.get("GAKUMAS_HOME"):
        return Path(os.environ["GAKUMAS_HOME"])
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / "GakumasHensei"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/GakumasHensei"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "gakumas-hensei"


HOME = _home()
MY, PAGES, DATA, REF = HOME / "my", HOME / "wiki", HOME / "data.json", HOME / "ref"


def bring():
    """アプリのフォルダの中に保存していた頃のデータがあれば写す。元のデータは消さない。"""
    HOME.mkdir(parents=True, exist_ok=True)
    for old, new, mark in ((ROOT / "my", MY, "state.json"), (ROOT / "cache/ref", REF, ""), (ROOT / "data/data.json", DATA, "")):
        if new.exists() or not (old / mark if mark else old).exists():
            continue
        tmp = new.with_name(new.name + ".tmp")          # 途中で止まっても、半端なものを本物と取り違えない
        if old.is_dir():
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.copytree(old, tmp)
        else:
            shutil.copy2(old, tmp)
        tmp.replace(new)
