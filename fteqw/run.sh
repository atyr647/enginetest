#!/usr/bin/env bash
# Launches the showcase in FTEQW. Extra args are passed through, e.g.
#   ./run.sh +sc_fly 1          start the flythrough
#   ./run.sh +sc_view sunset    start on a named shot
#   ./run.sh -window +vid_width 1920 +vid_height 1080
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FTE="${FTE:-/tmp/eng/fte/fteqw64}"
[[ -f "$HERE/build/showcase/maps/plaza.bsp" ]] || { echo "build first: $HERE/build.sh"; exit 1; }
cd "$HERE/build"
exec "$FTE" -basedir . -game showcase +map plaza "$@"
