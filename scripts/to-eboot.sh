#!/usr/bin/env bash
# Convert a PS1 disc image into a PSP-ready EBOOT.PBP.
#
#   to-eboot.sh <input.chd|.cue|.img|.bin|.ccd|.zip> [output-dir]
#
# output-dir defaults to ~/projects/<slug>-psp and receives the standard
# PSP/GAME/<GAMEID>/EBOOT.PBP tree. The extracted disc image and the fetched
# artwork land in ~/projects/<slug>-work.
set -euo pipefail

POPFE_REPO="${POPFE_REPO:-$HOME/projects/pop-fe}"
WORK_ROOT="${WORK_ROOT:-$HOME/projects}"

usage() { echo "usage: $(basename "$0") <input.chd|.cue|.img|.bin|.ccd|.zip> [output-dir]" >&2; exit 2; }

[ $# -ge 1 ] || usage
INPUT="$(realpath "$1")"
[ -f "$INPUT" ] || { echo "no such file: $INPUT" >&2; exit 1; }

slug="$(basename "${INPUT%.*}" | tr '[:upper:] ' '[:lower:]-' | tr -s '-' | sed 's/^-//;s/-$//')"
OUT="${2:-$WORK_ROOT/$slug-psp}"
WORK="$WORK_ROOT/$slug-work"

mkdir -p "$OUT/PSP/GAME" "$WORK"

# ------------------------------------------------------------------ CHD -----
# pop-fe can read cue/img/bin/ccd/zip on its own, but a .chd needs chdman to
# become a cue + bin first.
case "${INPUT,,}" in
    *.chd)
        if ! command -v chdman >/dev/null 2>&1; then
            echo "chdman not found - run scripts/setup.sh first" >&2
            exit 1
        fi
        name="$(basename "${INPUT%.*}")"
        cue="$WORK/$name.cue"
        bin="$WORK/$name.bin"
        if [ ! -f "$cue" ] || [ ! -f "$bin" ]; then
            echo "==> extracting $name.chd"
            ( cd "$WORK" && chdman extractcd -f -i "$INPUT" -ob "$(basename "$bin")" \
                                           -o "$(basename "$cue")" )
        else
            echo "==> reusing extracted $cue"
        fi
        TARGET="$cue"
        ;;
    *)
        TARGET="$INPUT"
        ;;
esac

# ---------------------------------------------------------------- pop-fe ---
# pop-fe must run from its own directory: it keeps temp files in ./pop-fe-work
# and reaches for ./atracdenc/src/atracdenc, ./lzrc and ./Cue2cu2 by relative
# path.
# pop-fe only writes the PSP/GAME/<ID> layout when <out>/PSP/GAME already
# exists; otherwise it drops the EBOOT straight into <out>/<ID>/.
echo "==> converting with pop-fe"
cd "$POPFE_REPO"
./pop-fe.py -v --psp-dir="$OUT" --fetch-metadata "$TARGET"

# ---------------------------------------------------------------- report ----
echo
echo "==> result"
find "$OUT" -name 'EBOOT.PBP' -print -exec ls -la {} \;
echo
echo "work dir (cue + bin + artwork): $WORK"
