---
name: psx-to-psp-eboot
description: >
  Convert PlayStation 1 games (CHD, CUE/BIN, IMG, CCD, ISO) into PSP/PS Vita ready
  EBOOT.PBP files with cover art, screenshots and XMB music, using the pop-fe
  (POPstation-FEtcher) repository. Use when asked to make a PS1 game "PSP ready",
  "PS Classic", "a PSP ROM", to convert a CHD/cue to an EBOOT.PBP, to build a PS3
  PKG, or to fix a PSP conversion that failed, hangs, or lost its artwork or
  videos. Triggers: PSP ready, PSP ROM, EBOOT.PBP, PS Classic, convert PS1 to PSP,
  CHD to PSP, pop-fe, PS3 PKG, PS1 disc image.
---

# PS1 → PSP EBOOT (pop-fe)

Converts a PS1 disc image into a PSP/Vita `EBOOT.PBP` with the XMB artwork, the
background music and the disc contents intact. The tool is
[pop-fe](https://github.com/sahlberg/pop-fe) (POPstation-FEtcher), a clone of
POPstation that also builds PS3 PKGs, PSIO/PS2/RetroArch output.

`EBOOT.PBP` layout produced (already PSP-SD-card ready):

```
<out>/PSP/GAME/<GAMEID>/EBOOT.PBP
```

GAMEID is the psxdatacenter-style id **without a dash** (`SLES03552`), which is
what pop-fe writes into both the folder name and `PARAM.SFO`.

## Where things live

| What | Path |
|---|---|
| pop-fe checkout | `/home/jospe/projects/pop-fe` (`POPFE_REPO` to override) |
| Built `chdman` | `~/.local/bin/chdman` (CHD → CUE/BIN) |
| Per-game work dir | `~/projects/<slug>-work/` (cue + bin + fetched art) |
| Finished EBOOTs | `~/projects/<slug>-psp/PSP/GAME/<GAMEID>/EBOOT.PBP` |
| Download cache | `~/.cache/pop-fe/` |

## The whole flow

```bash
# 0. one-time toolchain build (chdman, lzrc, atracdenc, python deps)
~/.pi/agent/skills/psx-to-psp-eboot/scripts/setup.sh

# 1. convert (accepts .chd .cue .img .bin .ccd .zip)
~/.pi/agent/skills/psx-to-psp-eboot/scripts/to-eboot.sh \
    "/home/jospe/Downloads/miyo mini/Roms/PS/Breath of Fire IV.chd" \
    ~/projects/bof4-psp

# 2. prove the disc image survived the conversion, videos included
~/.pi/agent/skills/psx-to-psp-eboot/scripts/verify.sh \
    ~/projects/bof4-psp/PSP/GAME/SLES03552/EBOOT.PBP \
    ~/projects/bof4-work/"Breath of Fire IV.bin"
```

`to-eboot.sh` extracts CHDs with `chdman`, then runs pop-fe from the repo
directory (pop-fe needs a writable CWD for its temp files) with
`--psp-dir`, `--fetch-metadata` and `-v`.

## Doing it by hand

```bash
cd /home/jospe/projects/pop-fe            # pop-fe MUST run from here
./pop-fe.py -v --psp-dir=~/projects/bof4-psp --fetch-metadata \
            ~/projects/bof4-work/"Breath of Fire IV.cue"
```

Useful flags:

| Flag | Use |
|---|---|
| `--psp-dir=<dir>` | target SD-card root; writes `<dir>/PSP/GAME/<ID>/EBOOT.PBP` |
| `--fetch-metadata` | also save `<cue>_cover.png`, `_pic0.png`, `_pic1.png`, `.snd0` next to the cue |
| `--game_id=SLES03552` | override the id when `SYSTEM.CNF` can't be read |
| `--cover=<png>` `--pic0=<png>` `--pic1=<png>` | use your own artwork instead of the fetched ones |
| `--manual=<file>` | PDF/ZIP/dir of scans → `DOCUMENT.DAT` in the game folder |
| `--snd0=<wav\|url\|auto>` | XMB music (WAV 16/44100/stereo) |
| `--romhacks=a.ppf,b.xdelta` | one patch per disc |
| `--psp-use-cdda` | keep raw CDDA tracks instead of ATRAC3 |
| `--no-libcrypt` | skip the libcrypt patcher |

## Verify, do not assume

`scripts/verify.sh` runs pop-fe's own `launcher/verify_lzrc_pbp.py`, which
decodes every 0x9300 block of the EBOOT and compares it with the source image:

```
blocks=18380 lzrc=18380 stored=0 mismatches=0 bad_sha=0
```

`mismatches=0 bad_sha=0` means the disc image inside the EBOOT is bit-identical
to the source — which is the proof that FMVs, music and data are all still
there. The same script extracts the `.STR` movies from the EBOOT's ISO and
hashes them against the source, so "the videos survived" is a measured fact.

## Where the artwork and music come from

pop-fe resolves these itself; you do not need to hunt for images:

- **ICON0** (80×80 icon): the cover scan on the game's psxdatacenter page
  (`psxdatacenter.com/games/P/B/<ID>.html`), resized into the PS Classic frame
  embedded in `pop-fe.py`.
- **PIC0** (310×180) and **PIC1** (480×272): the URLs in the game's entry in
  `gamedb.py` (LaunchBox artwork). pop-fe md5s the URL and prefers a
  pre-rendered copy in `github.com/sahlberg/pop-fe-assets` (that is what the
  "Found cached prebuilt PIC0/PIC1" log lines mean).
- **SND0.AT3** (XMB music): the YouTube link in `gamedb.py`, md5'd to a
  pre-built ATRAC3 in the same assets repo, then trimmed to PSP's 59 s / 500 KB
  limit. Without a prebuilt entry pop-fe downloads it with yt-dlp and encodes it
  with `atracdenc`.
- Local overrides win if present: `<cue>_cover.png`, `<cue>_pic0.png`,
  `<cue>_pic1.png`, `<cue>.snd0` next to the cue file.

## Gotchas that cost real time

Read `references/troubleshooting.md` before debugging a failed conversion. The
short version:

- **PSP EBOOTs need the LZRC library**: `make -C lzrc` in the pop-fe repo.
  Without it pop-fe aborts with "PSP EBOOTs need the LZRC library (lzrc/)".
- **`chdman` upstream is deleted**: `github.com/libchdc/libchdc` returns 404.
  Build the `charlesthobe/chdman` mirror instead (see `scripts/setup.sh`).
- **atracdenc needs two extra cmake flags** on modern toolchains
  (`-DCMAKE_POLICY_VERSION_MINIMUM=3.5` and `-DCMAKE_CXX_FLAGS="-include cstdint"`).
- **`pycdlib` is required** or pop-fe cannot read `SYSTEM.CNF` to find the id.
- The EBOOT is **unsigned**: it runs on CFW PSPs/Vitas (with POPS), not on
  stock firmware.
- PAL discs (SLES/SCES) run 50 Hz on PSP; force 60 Hz with the
  `force_ntsc` config if the game feels slow.
