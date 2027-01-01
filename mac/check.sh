#!/bin/bash
# できた zip を展開して、同梱の Python と .app が本当に動くかを確かめる。
set -euo pipefail
cd "$(dirname "$0")/.."
U=http://127.0.0.1:8771
W=$(mktemp -d)
ditto -x -k "dist/gakumas-hensei-mac-$(uname -m).zip" "$W"
A="$W/学マス編成/学マス編成.app"; R="$A/Contents/Resources"
echo "== 読み取り（同梱の Python と部品で）"
GAKUMAS_APP="$R/app" PYTHONPATH="$R/lib" "$R/python/bin/python3" -B tests/smoke.py
echo "== アプリとして開く"
open "$A"
for _ in $(seq 120); do curl -fs $U/api/ping && break; sleep 0.5; done
echo; curl -fs $U/api/state; echo
sleep 3
open "$A"; sleep 4                       # もう一度押しても、本体は1つのまま
N=$(pgrep -f -- "launch.py --serve" | wc -l | tr -d ' '); echo "本体の数: $N"; [ "$N" = 1 ]
D="$HOME/Library/Application Support/GakumasHensei"; ls "$D"; cat "$D/log.txt"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --hide-scrollbars --window-size=1100,900 --virtual-time-budget=4000 \
  --user-data-dir="$W/chrome" --screenshot="$PWD/dist/screen-$(uname -m).png" $U/ 2>/dev/null & 
sleep 15; ls -l dist
curl -fs -X POST $U/api/quit; echo; sleep 3
if pgrep -f -- "launch.py --serve"; then echo "本体が止まらない"; exit 1; fi
codesign --verify --deep --strict "$A" && echo "署名は崩れていない"
