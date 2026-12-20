#!/usr/bin/env bash
# Convert one or more PS1 disc images into a PSP-ready EBOOT.PBP.
#
#   to-eboot.sh <input.chd|.cue|.img|.bin|.ccd|.zip> [more inputs...] [--out <dir>]
#
# Several inputs are treated as the discs of ONE multi-disc game and end up
# in a single multi-disc EBOOT.PBP (pop-fe does this natively, the game can
# then swap discs). The output dir defaults to ~/projects/<slug>-psp and
# receives the standard PSP/GAME/<GAMEID>/EBOOT.PBP tree. The extracted disc
# images and the fetched artwork land in ~/projects/<slug>-work.
set -euo pipefail

POPFE_REPO="${POPFE_REPO:-$HOME/projects/pop-fe}"
WORK_ROOT="${WORK_ROOT:-$HOME/projects}"

usage() {
    echo "usage: $(basename "$0") <input.chd|.cue|.img|.bin|.ccd|.zip> [more...] [--out <dir>] [--swap-discs] [--game-id ID]" >&2
    exit 2
}

OUT=""
GAME_ID=""
SWAP_DISCS=0
POSITIONAL=()
while [ $# -gt 0 ]; do
    case "$1" in
        --out) OUT="${2:-}"; shift 2 ;;
        --game-id) GAME_ID="${2:-}"; shift 2 ;;
        --swap-discs) SWAP_DISCS=1; shift ;;
        -h|--help) usage ;;
        *) POSITIONAL+=("$1"); shift ;;
    esac
done
[ ${#POSITIONAL[@]} -ge 1 ] || usage

INPUTS=()
for p in "${POSITIONAL[@]}"; do
    [ -f "$p" ] || { echo "no such file: $p" >&2; exit 1; }
    INPUTS+=("$(realpath "$p")")
done

slug="$(basename "${INPUTS[0]%.*}" | tr '[:upper:] ' '[:lower:]-' | tr -s '-' | sed 's/^-//;s/-$//')"
OUT="${OUT:-$WORK_ROOT/$slug-psp}"
WORK="$WORK_ROOT/$slug-work"

mkdir -p "$OUT/PSP/GAME" "$WORK"

# ------------------------------------------------------------------ CHD -----
# pop-fe can read cue/img/bin/ccd/zip on its own, but a .chd needs chdman to
# become a cue + bin first.
TARGETS=()
for INPUT in "${INPUTS[@]}"; do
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
            TARGETS+=("$cue")
            ;;
        *)
            TARGETS+=("$INPUT")
            ;;
    esac
done

if [ ${#TARGETS[@]} -gt 1 ]; then
    echo "==> ${#TARGETS[@]} discs, they will go into one multi-disc EBOOT"
    if [ "$SWAP_DISCS" -eq 0 ]; then
        echo "    (use --swap-discs to let the game swap discs on the PSP)"
    fi
fi

# ---------------------------------------------------------------- pop-fe ---
# pop-fe must run from its own directory: it keeps temp files in ./pop-fe-work
# and reaches for ./atracdenc/src/atracdenc, ./lzrc and ./Cue2cu2 by relative
# path.
echo "==> converting with pop-fe"
cd "$POPFE_REPO"
POPFE_ARGS=(--psp-dir="$OUT" --fetch-metadata)
[ "$SWAP_DISCS" -eq 1 ] && POPFE_ARGS+=(--swap-discs)
[ -n "$GAME_ID" ] && POPFE_ARGS+=(--game_id="$GAME_ID")
./pop-fe.py -v "${POPFE_ARGS[@]}" "${TARGETS[@]}"

# ---------------------------------------------------------------- report ----
echo
echo "==> result"
find "$OUT" -name 'EBOOT.PBP' -print -exec ls -la {} \;
echo
echo "work dir (cue + bin + artwork): $WORK"
