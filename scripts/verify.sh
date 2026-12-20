#!/usr/bin/env bash
# Verify that a PSP EBOOT.PBP really contains the source disc, videos included.
#
#   verify.sh <EBOOT.PBP> [source.bin ...]
#
# With the source images it also compares the movies and the game executable
# byte for byte between the source discs and the discs inside the EBOOT.
# Several source images mean a multi-disc game.
set -euo pipefail

POPFE_REPO="${POPFE_REPO:-$HOME/projects/pop-fe}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

[ $# -ge 1 ] || { echo "usage: $(basename "$0") <EBOOT.PBP> [source.bin ...]" >&2; exit 2; }
EBOOT="$(realpath "$1")"
shift
SRC=("$@")

[ -f "$EBOOT" ] || { echo "no such file: $EBOOT" >&2; exit 1; }

echo "==> EBOOT: $EBOOT"
ls -la "$EBOOT"
sha256sum "$EBOOT"

echo
echo "==> sections"
python3 - "$EBOOT" <<'PY'
import struct, sys
f = open(sys.argv[1], 'rb')
hdr = f.read(0x28)
print("  magic        %r" % hdr[:4])
print("  version      0x%08x" % struct.unpack_from('<I', hdr, 4)[0])
print("  param.sfo    0x%08x" % struct.unpack_from('<I', hdr, 8)[0])
f.seek(0)
data = f.read(0x200000)
for pat, name in ((b'\x89PNG\r\n\x1a\n', 'PNG'), (b'RIFF', 'RIFF/AT3'),
                  (b'PSISOIMG0000', 'PSISOIMG'), (b'PSTITLEIMG000000', 'PSTITLEIMG'),
                  (b'\x00PSF', 'PARAM.SFO'), (b'PFLC', 'launcher feature word')):
    hits = []
    start = 0
    while len(hits) < 4:
        i = data.find(pat, start)
        if i < 0:
            break
        hits.append('0x%x' % i)
        start = i + 1
    print("  %-22s %s" % (name, ', '.join(hits) if hits else 'not found'))
PY

if [ ${#SRC[@]} -gt 0 ]; then
    echo
    echo "==> block-by-block comparison against the source image(s)"
    python3 "$HERE/eboot_iso.py" blocks "$EBOOT" "${SRC[@]}"

    echo
    echo "==> movies and executable inside the EBOOT"
    python3 "$HERE/eboot_iso.py" compare "$EBOOT" "${SRC[@]}"
else
    echo
    echo "(no source image given - skipping the byte comparison)"
fi
