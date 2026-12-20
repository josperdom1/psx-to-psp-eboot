#!/usr/bin/env bash
# Build every external tool pop-fe needs to make PSP EBOOTs.
# Safe to re-run: each step is skipped when it is already in place.
set -euo pipefail

POPFE_REPO="${POPFE_REPO:-$HOME/projects/pop-fe}"
SRC_DIR="${SRC_DIR:-$HOME/.local/src}"
BIN_DIR="${BIN_DIR:-$HOME/.local/bin}"
JOBS="$(nproc 2>/dev/null || echo 4)"

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

# ---------------------------------------------------------------- pop-fe ----
say "pop-fe repository"
if [ ! -d "$POPFE_REPO/.git" ]; then
    git clone --recursive https://github.com/sahlberg/pop-fe.git "$POPFE_REPO"
else
    git -C "$POPFE_REPO" submodule update --init --recursive || true
fi

# ------------------------------------------------------------------ lzrc ----
# Mandatory: PSP EBOOTs are Sony-LZRC compressed and pop-fe aborts with
# "PSP EBOOTs need the LZRC library (lzrc/)" when libps3lzrc.so is missing.
say "lzrc (Sony LZRC, mandatory for PSP EBOOTs)"
make -C "$POPFE_REPO/lzrc"

# ------------------------------------------------------------ atracdenc ----
# Only needed to encode SND0 (XMB music) into ATRAC3.
say "atracdenc (WAV -> ATRAC3 for SND0)"
git -C "$POPFE_REPO" submodule update --init atracdenc
# The pinned sources predate CMake 3.5 policy removal and miss <cstdint>.
cmake -B "$POPFE_REPO/atracdenc/src" -S "$POPFE_REPO/atracdenc/src" \
      -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
      -DCMAKE_CXX_FLAGS="-include cstdint" >/dev/null
make -C "$POPFE_REPO/atracdenc/src" -j"$JOBS" >/dev/null
ls -la "$POPFE_REPO/atracdenc/src/atracdenc"

# ------------------------------------------------------------ python deps --
say "python modules (pycdlib is required to read SYSTEM.CNF)"
pip_install() {
    pip3 install --user --break-system-packages "$@" 2>/dev/null && return 0
    pip3 install --break-system-packages "$@" 2>/dev/null && return 0
    pip3 install --user "$@" 2>/dev/null && return 0
    pip3 install "$@" 2>/dev/null && return 0
    return 1
}
pip_install pycdlib ecdsa yt-dlp PyPDF2 rarfile || {
    echo "!! could not install the python modules; install pycdlib and ecdsa by hand" >&2
    exit 1
}

# ---------------------------------------------------------------- chdman ----
# The upstream github.com/libchdc/libchdc repository is gone (404). This is a
# MAME fork that still builds chdman, which is what pop-fe shells out to for
# .chd inputs ("chdman extractcd -f -i in.chd -ob out.bin -o out.cue").
say "chdman (CHD -> CUE/BIN)"
if ! command -v chdman >/dev/null 2>&1; then
    mkdir -p "$SRC_DIR" "$BIN_DIR"
    [ -d "$SRC_DIR/chdman/.git" ] || \
        git clone --depth 1 https://github.com/charlesthobe/chdman.git "$SRC_DIR/chdman"
    cmake -B "$SRC_DIR/chdman/build" -S "$SRC_DIR/chdman" \
          -DCMAKE_BUILD_TYPE=Release >/dev/null
    cmake --build "$SRC_DIR/chdman/build" -j"$JOBS" >/dev/null
    install -Dm755 "$SRC_DIR/chdman/build/chdman" "$BIN_DIR/chdman"
fi

say "done"
command -v chdman || echo "note: add $BIN_DIR to your PATH"
echo "pop-fe:   $POPFE_REPO"
echo "chdman:   $(command -v chdman || echo "$BIN_DIR/chdman")"
echo "next:     scripts/to-eboot.sh <disc image> <output dir>"
