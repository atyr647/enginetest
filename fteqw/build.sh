#!/usr/bin/env bash
# Builds the FTEQW showcase game directory from sources.
#
#   ./build.sh            full build into build/showcase (+ build/default.fmf)
#   ./build.sh --pk3      additionally pack build/showcase.pk3 (assets + progs)
#   ./build.sh --quick    skip photo material/sky regeneration if they already exist
#
# Tool locations can be overridden with env vars:
#   FTEQCC   (default /tmp/eng/fte/fteqcc64)
#   ERICW    (ericw-tools bin dir, default /tmp/eng/ericw/ericw-tools-v0.18.1-Linux/bin)
#   VISMODE  ("full" | "fast" | "none", default full)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FTEQCC="${FTEQCC:-/tmp/eng/fte/fteqcc64}"
ERICW="${ERICW:-/tmp/eng/ericw/ericw-tools-v0.18.1-Linux/bin}"
VISMODE="${VISMODE:-full}"
PY="${PYTHON:-python3}"

PK3=0; QUICK=0
for a in "$@"; do
  case "$a" in
    --pk3) PK3=1 ;;
    --quick) QUICK=1 ;;
    *) echo "unknown arg $a"; exit 1 ;;
  esac
done

B="$HERE/build"
G="$B/showcase"
W="$B/work"
mkdir -p "$G/maps" "$W" "$W/textures"
export LD_LIBRARY_PATH="$ERICW${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

step() { printf '\n=== %s ===\n' "$*"; }
t0=$(date +%s)

step "manifest"
cat > "$B/default.fmf" <<'EOF'
FTEManifestVer 1
game showcase
name "FTE Showcase"
protocolname "FTE-Showcase"
basegame showcase
EOF

step "map geometry"
"$PY" "$HERE/tools/gen_map.py" --out "$W"

if [[ $QUICK -eq 0 || ! -f "$G/textures/cobble.png" || ! -f "$W/textures/cobble.png" ]]; then
  step "CC0 photo materials, model skins and HDRI skybox (Poly Haven)"
  "$PY" "$HERE/tools/cc0_textures.py" --out "$G" --qbsptex "$W" --credits "$HERE/CREDITS-CC0.md"
fi

step "particle sprites"
"$PY" "$HERE/tools/gen_fx.py" --out "$G"

step "IQM models (geometry/animation; skins come from cc0_textures.py)"
"$PY" "$HERE/tools/gen_models.py" --out "$G" --notex

step "qbsp texture wad"
"$PY" "$HERE/tools/make_wad.py" --src "$W/textures" --out "$W/showcase.wad"
[[ $(stat -c %s "$W/showcase.wad") -gt 1024 ]] || { echo "texture wad is empty (no stand-ins in $W/textures)"; exit 1; }

step "qbsp"
( cd "$W" && "$ERICW/qbsp" -notex -wadpath "$W" plaza.map plaza.bsp ) > "$W/qbsp.log" 2>&1 \
  || { tail -40 "$W/qbsp.log"; exit 1; }
grep -iE "leak|error" "$W/qbsp.log" || true

case "$VISMODE" in
  full) step "vis"; ( cd "$W" && "$ERICW/vis" plaza.bsp ) > "$W/vis.log" 2>&1 || { tail -20 "$W/vis.log"; exit 1; } ;;
  fast) step "vis -fast"; ( cd "$W" && "$ERICW/vis" -fast plaza.bsp ) > "$W/vis.log" 2>&1 || { tail -20 "$W/vis.log"; exit 1; } ;;
  *) echo "skipping vis" ;;
esac

step "light (bounce + dirt + phong, BSPX RGB + deluxe)"
( cd "$W" && "$ERICW/light" -extra4 -soft -bspx -lit -lux plaza.bsp ) > "$W/light.log" 2>&1 \
  || { tail -40 "$W/light.log"; exit 1; }
grep -iE "error" "$W/light.log" || true

cp "$W/plaza.bsp" "$G/maps/plaza.bsp"
for ext in lit lux; do [[ -f "$W/plaza.$ext" ]] && cp "$W/plaza.$ext" "$G/maps/plaza.$ext"; done
cp "$W/plaza.rtlights" "$G/maps/plaza.rtlights"

step "game data (cfg, shaders, particles, glsl)"
cp -r "$HERE/game/." "$G/"

step "QuakeC"
( cd "$HERE/qc/ss" && "$FTEQCC" -srcfile progs.src ) > "$W/ssqc.log" 2>&1 || { cat "$W/ssqc.log"; exit 1; }
grep -iE "warning|error" "$W/ssqc.log" || true
( cd "$HERE/qc/cs" && "$FTEQCC" -srcfile progs.src ) > "$W/csqc.log" 2>&1 || { cat "$W/csqc.log"; exit 1; }
grep -iE "warning|error" "$W/csqc.log" || true

if [[ $PK3 -eq 1 ]]; then
  step "pk3"
  rm -f "$B/showcase.pk3"
  ( cd "$G" && zip -qr "$B/showcase.pk3" . -x 'qconsole.log' -x 'screenshots/*' -x '*.fmf' )
  ls -la "$B/showcase.pk3"
fi

step "done in $(( $(date +%s) - t0 ))s"
echo "run with: $HERE/run.sh"
