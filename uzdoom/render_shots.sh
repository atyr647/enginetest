#!/usr/bin/env bash
# Headless screenshot tour of the UZDoom showcase (Xvfb + Mesa llvmpipe/lavapipe).
#
#   ./render_shots.sh [WIDTH HEIGHT] [VIEW ...]      views are SC_Director sc_view indices 0-7
#
# Env overrides:
#   UZDOOM  uzdoom binary (default: extracted AppImage at /tmp/eng/squashfs-root/usr/bin/uzdoom;
#           extract with: ./Linux-UZDoom-Release-x86_64.AppImage --appimage-extract)
#   IWAD    default /usr/share/games/doom/freedoom2.wad (apt install freedoom)
#   SETTLE  tics to wait after switching view before capturing (default 70)
# JPEGs land in screenshots/view<N>.jpg.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UZDOOM="${UZDOOM:-/tmp/eng/squashfs-root/usr/bin/uzdoom}"
IWAD="${IWAD:-/usr/share/games/doom/freedoom2.wad}"
SETTLE="${SETTLE:-70}"
W="${1:-1280}"; H="${2:-720}"; shift 2 || true
VIEWS="${*:-0 1 2 3 4 5 6 7}"

# AppImage layout: shared libs in usr/lib, engine pk3s in usr/share/games/uzdoom
ROOT="$(dirname "$(dirname "$UZDOOM")")"
if [[ -d "$ROOT/lib" ]]; then export LD_LIBRARY_PATH="$ROOT/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"; fi
if [[ ! -e "$(dirname "$UZDOOM")/uzdoom.pk3" && -d "$ROOT/share/games/uzdoom" ]]; then
  ln -sf "$ROOT"/share/games/uzdoom/*.pk3 "$(dirname "$UZDOOM")/"
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
OUT="$HERE/screenshots"
mkdir -p "$OUT"

# one console script: let the map settle, then visit every view and capture it
SCRIPT="wait $SETTLE"
for v in $VIEWS; do SCRIPT+="; sc_view $v; wait $SETTLE; screenshot"; done
SCRIPT+="; wait 10; quit"

HOME="$TMP" timeout "${TIMEOUT:-600}" xvfb-run -a -s "-screen 0 ${W}x${H}x24" "$UZDOOM" \
  -iwad "$IWAD" -file "$HERE/pk3" -nosound -width "$W" -height "$H" \
  +vid_fullscreen 0 +win_w "$W" +win_h "$H" +vid_scalemode 0 +vid_scalefactor 1 \
  +screenblocks 12 +crosshair 0 +show_messages 0 \
  +screenshot_dir "$TMP/shots" +map SHOW01 +"$SCRIPT" > "$TMP/uzdoom.log" 2>&1 || true
grep -iE "error|warning" "$TMP/uzdoom.log" || true

mapfile -t PNGS < <(ls "$TMP/shots"/*.png 2>/dev/null | sort)
set -- $VIEWS
[[ ${#PNGS[@]} -eq $# ]] || { echo "expected $# screenshots, got ${#PNGS[@]}"; tail -30 "$TMP/uzdoom.log"; exit 1; }
i=0
for v in "$@"; do
  python3 -c "import sys; from PIL import Image; Image.open(sys.argv[1]).convert('RGB').save(sys.argv[2], quality=88)" \
    "${PNGS[$i]}" "$OUT/view$((v + 1)).jpg"
  i=$((i + 1))
done
ls -la "$OUT"
