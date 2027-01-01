"""Windows 向けの配布用 zip を作る。

  python tools/package.py <Python の入ったフォルダ> <ライブラリの入ったフォルダ> [出力先]

1つ目は python.org の embeddable package を展開したもの、2つ目は pip install --target で requirements.txt を入れたもの。
git に登録したファイルだけを入れるので、手持ちのデータや wiki 由来のデータは混ざらない。
"""
import subprocess, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOP = "学マス編成"
PTH = "python314.zip\n.\n..\\lib\n..\\app\n"
OUTSIDE = {"win/はじめる.bat": "cp932", "win/使い方.txt": "utf-8-sig"}      # いちばん上に置くもの
SKIP = {".gitignore", "README.md", "requirements.txt", "tools/package.py"}
SKIP_IN = ("docs/", "mac/", "tests/", ".github/")


def main(argv):
    python, lib = Path(argv[0]), Path(argv[1])
    out = Path(argv[2]) if len(argv) > 2 else ROOT / "dist/gakumas-hensei-windows.zip"
    files = subprocess.run(["git", "-C", str(ROOT), "-c", "core.quotepath=off", "ls-files", "-z"], capture_output=True, check=True).stdout.decode().split("\0")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in filter(None, files):
            if f in OUTSIDE:
                text = (ROOT / f).read_text(encoding="utf-8").replace("\r\n", "\n").replace("\n", "\r\n")
                z.writestr(f"{TOP}/{Path(f).name}", text.encode(OUTSIDE[f]))
            elif f not in SKIP and not f.startswith(SKIP_IN):
                z.write(ROOT / f, f"{TOP}/app/{f}")
        for base, name in ((python, "python"), (lib, "lib")):
            for p in sorted(base.rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts and p.suffix != "._pth":
                    z.write(p, f"{TOP}/{name}/{p.relative_to(base).as_posix()}")
        z.writestr(f"{TOP}/python/python314._pth", PTH)
    print(out, f"{out.stat().st_size / 1e6:.0f}MB")


if __name__ == "__main__":
    main(sys.argv[1:])
