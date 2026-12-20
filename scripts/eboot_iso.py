#!/usr/bin/env python3
"""Inspect the disc image inside a PSP EBOOT.PBP.

    eboot_iso.py extract <eboot.pbp> <out.iso> [disc]
        Decode the PSISOIMG block index (LZRC or stored) and write a plain
        2048-byte-per-sector ISO that pycdlib can read. "disc" is 1-based and
        defaults to 1; a multi-disc EBOOT holds one image per game disc.

    eboot_iso.py compare <eboot.pbp> <source.bin> [more sources ...]
        Rebuild the ISOs from the source .bin files and compare files (by
        default every .STR movie plus the executable and SYSTEM.CNF) between
        the source discs and the discs inside the EBOOT. Proves that videos and
        data survived. With several sources the EBOOT is treated as a
        multi-disc game and each disc is compared with the source at the same
        position.

    eboot_iso.py blocks <eboot.pbp> <source.bin> [more sources ...]
        Decode every 0x9300 block of every disc and compare it with the source
        image byte for byte, including the SHA1 field the PSP checks. This is
        what pop-fe's launcher/verify_lzrc_pbp.py does for a single disc.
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


def disc_offsets(f):
    """Return the file offset of the PSISOIMG of every disc in the EBOOT.

    The PSTITLEIMG blob keeps a table at 0x200 with one 32-bit offset per
    disc, relative to the start of the PSAR area.
    """
    f.seek(0x24)
    psar = struct.unpack("<I", f.read(4))[0]
    f.seek(psar)
    blob = f.read(0x1000)
    if blob[:16] != b"PSTITLEIMG000000":
        # no PSTITLEIMG: the first PSISOIMG follows the header area
        offs = []
        pos = psar
        while True:
            f.seek(pos)
            if f.read(12) != b"PSISOIMG0000":
                break
            offs.append(pos)
            pos += 0x100000
            if len(offs) > 8:
                break
        return offs
    offs = []
    for n in range(8):
        rel = struct.unpack_from("<I", blob, 0x200 + n * 4)[0]
        if rel == 0:
            break
        off = psar + rel
        f.seek(off)
        if f.read(12) != b"PSISOIMG0000":
            break
        offs.append(off)
    return offs


def extract(eboot, out_iso, disc=1):
    ps = popstation()
    with open(eboot, "rb") as f:
        offs = disc_offsets(f)
        if not offs:
            raise SystemExit("no PSISOIMG found in %s" % eboot)
        if disc < 1 or disc > len(offs):
            raise SystemExit("disc %d does not exist, the EBOOT has %d disc(s)"
                             % (disc, len(offs)))
        iso = offs[disc - 1]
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
    print("disc %d: decoded %d blocks -> %s (%d bytes)"
          % (disc, blocks, out_iso, os.path.getsize(out_iso)))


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


def compare(eboot, src_bins):
    """Compare every disc of the EBOOT with its source image."""
    with open(eboot, "rb") as f:
        ndiscs = len(disc_offsets(f))
    print("the EBOOT holds %d disc(s), %d source image(s) given" % (ndiscs, len(src_bins)))
    if len(src_bins) != ndiscs:
        print("!! give one source image per disc")
        return 1
    ok = True
    for n, src_bin in enumerate(src_bins, start=1):
        tmp_iso = "/tmp/eboot_iso_cmp%d.iso" % n
        src_iso = "/tmp/eboot_src_cmp%d.iso" % n
        print()
        print("=== disc %d ===" % n)
        extract(eboot, tmp_iso, n)
        bin_to_iso(src_bin, src_iso)
        iso_a, files_a = iso_files(tmp_iso)
        iso_b, files_b = iso_files(src_iso)
        paths = [p for p in files_a if strip_version(p).upper().endswith(".STR")]
        paths += [p for p in files_a if strip_version(p).upper().endswith(".EXE")]
        paths += [p for p in files_a if strip_version(p).upper().endswith("SYSTEM.CNF")]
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


def blocks_check(eboot, src_bins):
    """Decode every block of every disc and compare it with the source image."""
    ps = popstation()
    with open(eboot, "rb") as f:
        offs = disc_offsets(f)
    if len(offs) != len(src_bins):
        print("!! the EBOOT has %d disc(s) but %d source image(s) were given"
              % (len(offs), len(src_bins)))
        return 1
    ok = True
    with open(eboot, "rb") as f:
        for n, (off, src) in enumerate(zip(offs, src_bins), start=1):
            f.seek(off + 0x4000)
            index = f.read(0x100000 - 0x4000)
            with open(src, "rb") as srcf:
                blocks = lz = raw = mismatch = badsha = 0
                for i in range(0, len(index), 32):
                    o, ln = struct.unpack_from("<IH", index, i)
                    if ln == 0:
                        break
                    entry = index[i:i + 32]
                    f.seek(off + 0x100000 + o)
                    stored = f.read(ln)
                    ref = srcf.read(BLOCK)
                    ref = ref + bytes(BLOCK - len(ref))
                    if ln != BLOCK:
                        lz += 1
                        out = ps.ps3_lzrc_decompress(stored)
                    else:
                        raw += 1
                        out = stored
                    if out != ref:
                        mismatch += 1
                    if hashlib.sha1(stored).digest()[:16] != entry[8:24]:
                        badsha += 1
                    blocks += 1
            good = (mismatch == 0 and badsha == 0)
            ok = ok and good
            print("disc %d: blocks=%d lzrc=%d stored=%d mismatches=%d bad_sha=%d %s"
                  % (n, blocks, lz, raw, mismatch, badsha, "OK" if good else "FAILED"))
    return 0 if ok else 1


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    if cmd == "extract" and len(sys.argv) >= 4:
        disc = int(sys.argv[4]) if len(sys.argv) > 4 else 1
        extract(sys.argv[2], sys.argv[3], disc)
        return 0
    if cmd == "compare" and len(sys.argv) >= 4:
        return compare(sys.argv[2], sys.argv[3:])
    if cmd == "blocks" and len(sys.argv) >= 4:
        return blocks_check(sys.argv[2], sys.argv[3:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
