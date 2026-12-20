#!/usr/bin/env python3
"""Inspect the disc image inside a PSP EBOOT.PBP.

    eboot_iso.py extract <eboot.pbp> <out.iso>
        Decode the PSISOIMG block index (LZRC or stored) and write a plain
        2048-byte-per-sector ISO that pycdlib can read.

    eboot_iso.py compare <eboot.pbp> <source.bin> [path ...]
        Rebuild the ISO from the source .bin and compare files (by default every
        .STR movie plus the executable and SYSTEM.CNF) between the source disc
        and the disc inside the EBOOT. Proves that videos and data survived.
"""
import hashlib
import os
import struct
import sys

BLOCK = 0x9300          # 16 sectors of 2352 bytes
SECTOR = 2352
USER = 2048


def popstation():
    """Import pop-fe's popstation module (it holds the LZRC decoder)."""
    repo = os.environ.get("POPFE_REPO", os.path.expanduser("~/projects/pop-fe"))
    sys.path.insert(0, repo)
    import popstation as ps
    return ps


def eboot_iso_offset(f):
    """Return the file offset of the PSISOIMG block index."""
    f.seek(0x24)
    psar = struct.unpack("<I", f.read(4))[0]
    f.seek(psar)
    if f.read(16) == b"PSTITLEIMG000000":
        f.seek(psar + 0x200)
        psar = psar + struct.unpack("<I", f.read(4))[0]
    f.seek(psar)
    if f.read(12) != b"PSISOIMG0000":
        raise SystemExit("no PSISOIMG for disc 1 in this EBOOT")
    return psar


def extract(eboot, out_iso):
    ps = popstation()
    with open(eboot, "rb") as f:
        iso = eboot_iso_offset(f)
        f.seek(iso + 0x4000)
        index = f.read(0x100000 - 0x4000)
        blocks = 0
        with open(out_iso, "wb") as out:
            for i in range(0, len(index), 32):
                off, ln = struct.unpack_from("<IH", index, i)
                if ln == 0:
                    break
                f.seek(iso + 0x100000 + off)
                stored = f.read(ln)
                block = ps.ps3_lzrc_decompress(stored) if ln != BLOCK else stored
                for s in range(BLOCK // SECTOR):
                    sec = block[s * SECTOR:(s + 1) * SECTOR]
                    out.write(sec[24:24 + USER])   # MODE2/2352 user data
                blocks += 1
    print("decoded %d blocks -> %s (%d bytes)" % (blocks, out_iso, os.path.getsize(out_iso)))


def bin_to_iso(src_bin, out_iso):
    """Convert a 2352-byte-per-sector disc image into a 2048-byte ISO."""
    size = os.path.getsize(src_bin)
    if size % 2352 == 0:
        with open(src_bin, "rb") as f:
            head = f.read(2352 * 20)
        offset = None
        for cand in (16, 24):                      # MODE1/2352, MODE2/2352
            if head[2352 * 16 + cand + 1:2352 * 16 + cand + 6] == b"CD001":
                offset = cand
                break
        if offset is None:
            raise SystemExit("cannot find the ISO9660 volume in %s" % src_bin)
        print("source image: %d-byte sectors, user data at offset %d" % (SECTOR, offset))
        with open(src_bin, "rb") as f, open(out_iso, "wb") as out:
            while True:
                chunk = f.read(SECTOR * 200)
                if not chunk:
                    break
                out.write(b"".join(chunk[i + offset:i + offset + USER]
                                   for i in range(0, len(chunk), SECTOR)))
    elif size % USER == 0:
        print("source image: already a 2048-byte ISO")
        with open(src_bin, "rb") as f, open(out_iso, "wb") as out:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
    else:
        raise SystemExit("unrecognised disc image size %d" % size)


def iso_files(iso_path):
    import pycdlib
    iso = pycdlib.PyCdlib()
    iso.open(iso_path)
    files = []
    for root, _dirs, names in iso.walk(iso_path="/"):
        for n in names:
            # pycdlib yields "/" for the root, so join without doubling it
            files.append(root.rstrip("/") + "/" + n)
    return iso, files


def strip_version(path):
    """/BIN/XA/ZBOF4.STR;1 -> /BIN/XA/ZBOF4.STR"""
    return path[:-2] if path.endswith(";1") else path


def sha_of(iso, path):
    import tempfile
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        name = tmp.name
    try:
        with open(name, "wb") as o:
            iso.get_file_from_iso_fp(o, iso_path=path)
        with open(name, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest(), os.path.getsize(name)
    finally:
        os.unlink(name)


def compare(eboot, src_bin, paths):
    tmp_iso = "/tmp/eboot_iso_cmp.iso"
    extract(eboot, tmp_iso)
    src_iso = "/tmp/eboot_src_cmp.iso"
    bin_to_iso(src_bin, src_iso)

    iso_a, files_a = iso_files(tmp_iso)
    iso_b, files_b = iso_files(src_iso)
    if not paths:
        # every movie, the game executable and the id file
        paths = [p for p in files_a if strip_version(p).upper().endswith(".STR")]
        paths += [p for p in files_a if strip_version(p).upper().endswith(".EXE")]
        paths += [p for p in files_a if strip_version(p).upper().endswith("SYSTEM.CNF")]
    ok = True
    print()
    print("%-28s %12s  %s" % ("file", "bytes", "sha256 (source == eboot)"))
    for p in paths:
        if p not in files_a or p not in files_b:
            print("%-28s %12s  (missing)" % (p, "-"))
            ok = False
            continue
        ha, sa = sha_of(iso_a, p)
        hb, sb = sha_of(iso_b, p)
        same = ha == hb
        ok = ok and same
        print("%-28s %12d  %s %s" % (p.split("/")[-1], sa, ha[:32],
                                     "OK" if same else "DIFFERENT"))
    os.unlink(tmp_iso)
    os.unlink(src_iso)
    print()
    print("all compared files identical" if ok else "!! differences found")
    return 0 if ok else 1


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    if cmd == "extract" and len(sys.argv) >= 4:
        extract(sys.argv[2], sys.argv[3])
        return 0
    if cmd == "compare" and len(sys.argv) >= 4:
        return compare(sys.argv[2], sys.argv[3], sys.argv[4:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
