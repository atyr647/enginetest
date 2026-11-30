#!/bin/bash
# Headless Doomsday 2.3 screenshot tour (Xvfb + Mesa).
#
# Usage: ./render_shots.sh [views...]        (default: 1 2 3 4 5 6 -> MAP01..MAP06)
#
# Each viewpoint is its own map (see build.py VIEWS), so every view is a separate
# engine run. Doomsday has no window manager under Xvfb and opens its window at
# 70% of the screen, so the X screen is sized so the window is exactly 1280x720
# and the window area is cropped out of a root-window grab.
#
# The Hexen-format maps make the importer log harmless "XLinedef has no ArgN"
# warnings, which raise the client's warning (alert) icon. It auto-hides after
# 3 minutes (Config.alert.autoHide), hence the long default WAIT.
#
# Env: WAIT (seconds before grab, default 200), JOBS (parallel runs, default 1; under parallel
#      load the map loads late and the alert is still up at grab time),
#      SHIM (path to compiled patches/sdl_joyname_shim.c; built if missing).
# Needs: doomsday, freedoom, Xvfb, ImageMagick (import), python3-pil, a C compiler.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
B="$HERE/build"
OUT="$HERE/screenshots"
WAIT=${WAIT:-200}
JOBS=${JOBS:-1}
SHIM=${SHIM:-/tmp/sdl_joyname_shim.so}
VIEWS=("$@"); [ ${#VIEWS[@]} -eq 0 ] && VIEWS=(1 2 3 4 5 6)

[ -f "$B/showcase.wad" ] || python3 "$HERE/build.py"
[ -f "$SHIM" ] || cc -shared -fPIC -O2 -o "$SHIM" "$HERE/patches/sdl_joyname_shim.c" -ldl
mkdir -p "$OUT"

shot() {
    local n=$1 disp=$((90 + $1)) home tmp
    home=$(mktemp -d); tmp=$(mktemp --suffix=.png)
    Xvfb :$disp -screen 0 1829x1029x24 >/dev/null 2>&1 & local xp=$!
    sleep 2
    # -nosound crashes on map unload in 2.3.1; use a dummy SDL audio driver instead.
    DISPLAY=:$disp HOME=$home SDL_AUDIODRIVER=dummy LD_PRELOAD="$SHIM" \
        doomsday -game doom2-freedoom -wnd -warp "$n" \
        -file "$B/showcase.wad" "$B/showcase.pk3" "$B/net.enginetest.showcase.pack/" \
        >"$home/run.log" 2>&1 & local dp=$!
    sleep "$WAIT"
    DISPLAY=:$disp import -window root "$tmp"
    kill $dp 2>/dev/null || true; sleep 2; kill -9 $dp 2>/dev/null || true
    kill $xp 2>/dev/null || true
    python3 - "$tmp" "$OUT/view$n.jpg" <<'EOF'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert('RGB')
w, h = im.size
x, y = (w - 1280) // 2, (h - 720) // 2
im.crop((x, y, x + 1280, y + 720)).save(sys.argv[2], quality=92)
EOF
    rm -rf "$home" "$tmp"
    echo "view$n.jpg"
}

for n in "${VIEWS[@]}"; do
    shot "$n" &
    while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do sleep 1; done
done
wait
