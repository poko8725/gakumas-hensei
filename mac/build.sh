#!/bin/bash
# Mac 用の配布 zip を作る。Mac の上で動かす（自分の機種向けのものができる）。
#   mac/build.sh  →  dist/gakumas-hensei-mac-<arm64|x86_64>.zip
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
TAG=20261215 VER=3.14.11
ARCH=$(uname -m)
case $ARCH in arm64) P=aarch64;; *) P=x86_64;; esac
FILE="cpython-$VER+$TAG-$P-apple-darwin-install_only_stripped.tar.gz"
BASE="https://github.com/astral-sh/python-build-standalone/releases/download/$TAG"
W=$(mktemp -d)                      # 一時フォルダ。片付けは OS に任せる
curl -fsSL -o "$W/$FILE" "$BASE/${FILE//+/%2B}"
curl -fsSL -o "$W/SHA256SUMS" "$BASE/SHA256SUMS"
(cd "$W" && grep -F " $FILE" SHA256SUMS | shasum -a 256 -c -)

NAME="学マス編成"
C="$W/out/$NAME/$NAME.app/Contents"; R="$C/Resources"
mkdir -p "$C/MacOS" "$R/app" "$W/full"
tar -xzf "$W/$FILE" -C "$W/full"    # 部品を入れる作業に使う、全部入りの Python
L=python/lib/python3.14
tar -xzf "$W/$FILE" -C "$R" --exclude "$L/test" --exclude "$L/idlelib" --exclude "$L/tkinter" --exclude "$L/turtledemo" \
  --exclude "$L/ensurepip" --exclude "$L/site-packages" --exclude "$L/lib-dynload/_tkinter*" --exclude "python/lib/tcl*" \
  --exclude "python/lib/tk*" --exclude "python/lib/itcl*" --exclude "python/lib/thread*" --exclude "python/lib/libtcl*" \
  --exclude "python/lib/libtk*" --exclude "python/include" --exclude "python/share" --exclude "__pycache__"
"$W/full/python/bin/python3" -m pip install --quiet --disable-pip-version-check --no-compile --only-binary :all: --target "$R/lib" -r requirements.txt
# git に登録したファイルだけを入れる（手持ちや wiki 由来のデータを混ぜない）
git ls-files -z recognize.py server.py place.py data web tools/effects.py tools/import_data.py LICENSE licenses mac/launch.py > "$W/list"
tar --null -T "$W/list" -cf - | tar -xf - -C "$R/app"
"$W/full/python/bin/python3" -m compileall -q --invalidation-mode unchecked-hash "$R/$L" "$R/lib" "$R/app" || true

clang -O2 -Wall -mmacosx-version-min=15.0 -o "$C/MacOS/gakumas-hensei" mac/main.c
cp mac/Info.plist "$C/"
mkdir "$W/app.iconset"
sips -s format png win/app.ico --out "$W/icon.png" >/dev/null
for s in 16 32 128 256; do
  sips -z $s $s "$W/icon.png" --out "$W/app.iconset/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) "$W/icon.png" --out "$W/app.iconset/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns -o "$R/app.icns" "$W/app.iconset"

codesign --force --deep --sign - "$W/out/$NAME/$NAME.app"
codesign --verify --deep --strict "$W/out/$NAME/$NAME.app"
cp mac/使い方.txt "$W/out/$NAME/"
mkdir -p dist
OUT="$PWD/dist/gakumas-hensei-mac-$ARCH.zip"
ditto -c -k --sequesterRsrc --keepParent "$W/out/$NAME" "$OUT"
ls -l "$OUT"
