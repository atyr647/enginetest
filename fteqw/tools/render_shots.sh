#!/usr/bin/env bash
# Headless screenshot tour (Xvfb + Mesa). Usage:
#   tools/render_shots.sh [WIDTH HEIGHT] [shot names / fly@T ...]
# PNGs land in build/showcase/screenshots/; then convert with tools/pack_shots.py.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FTE="${FTE:-/tmp/eng/fte/fteqw64}"
W="${1:-1280}"; H="${2:-720}"; shift 2 || true
SHOTS="${*:-plaza water bridge wallwalk arcade overview fountain sunset}"
DELAY="${DELAY:-6}"
cd "$HERE/build"
mkdir -p showcase/screenshots; rm -f showcase/qconsole.log
cat > showcase/autoshot.cfg <<CFG
set sc_autoshot_delay $DELAY
set sc_autoshot "$SHOTS"
CFG
timeout "${TIMEOUT:-900}" xvfb-run -a -s "-screen 0 ${W}x${H}x24" "$FTE" -basedir . -game showcase -nosound -window \
  +vid_fullscreen 0 +vid_width "$W" +vid_height "$H" -condebug +map plaza +exec autoshot.cfg ${EXTRA:-} || true
ls -la showcase/screenshots
