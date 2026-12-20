# psx-to-psp-eboot

A [Pi](https://github.com/badlogic/pi) skill that converts PlayStation 1 disc
images into **PSP / PS Vita ready `EBOOT.PBP`** files — with the cover art,
screenshots, XMB music and the full disc contents (FMV videos included).

It wraps [pop-fe](https://github.com/sahlberg/pop-fe) (POPstation-FEtcher,
LGPLv2.1), adds the missing toolchain, and adds a verification step that
proves the conversion was lossless.

## Install

```bash
git clone https://github.com/josperdom1/psx-to-psp-eboot \
            ~/.pi/agent/skills/psx-to-psp-eboot
```

Then `/reload` in Pi (the skill is picked up on the next session too).

## Use

```bash
# one-time toolchain build: chdman, lzrc, atracdenc, python modules
~/.pi/agent/skills/psx-to-psp-eboot/scripts/setup.sh

# CHD (or cue/img/bin/ccd/zip) -> EBOOT.PBP
~/.pi/agent/skills/psx-to-psp-eboot/scripts/to-eboot.sh \
    "~/Downloads/miyo mini/Roms/PS/Breath of Fire IV.chd" \
    ~/projects/bof4-psp

# prove the disc survived, videos included
~/.pi/agent/skills/psx-to-psp-eboot/scripts/verify.sh \
    ~/projects/bof4-psp/PSP/GAME/SLES03552/EBOOT.PBP \
    ~/projects/breath-of-fire-iv-work/"Breath of Fire IV.bin"
```

Result:

```
~/projects/bof4-psp/PSP/GAME/SLES03552/EBOOT.PBP     (264 MB)
```

That tree is exactly what a PSP/Vita SD card wants — copy the `PSP` folder to
the card root.

## What the scripts do

| Script | Purpose |
|---|---|
| `scripts/setup.sh` | builds `chdman` (the upstream `libchdc` repo is gone — this uses the `charlesthobe/chdman` MAME fork), the `lzrc` library (mandatory: PSP EBOOTs are Sony-LZRC compressed), `atracdenc` (SND0 → ATRAC3) and the python modules `pycdlib`, `ecdsa`, `yt-dlp` |
| `scripts/to-eboot.sh` | extracts a CHD with `chdman`, then runs `pop-fe.py --psp-dir=… --fetch-metadata` from the pop-fe directory |
| `scripts/verify.sh` | runs pop-fe's own `launcher/verify_lzrc_pbp.py` (every 0x9300 block vs. the source image) and hashes the `.STR` movies and the executable inside the EBOOT against the source disc |
| `scripts/eboot_iso.py` | decodes the PSISOIMG block index of an EBOOT back into a readable ISO (LZRC or stored blocks) |

## The output contains

- **ICON0.PNG** 80×80 — cover scan from psxdatacenter, in the PS Classic frame
- **PIC0.PNG** 310×180 — the logo (LaunchBox artwork via `gamedb.py`)
- **PIC1.PNG** 480×272 — the background art
- **SND0.AT3** — XMB music, ATRAC3, trimmed to PSP's 59 s / 500 KB
- **DATA.PSP** — pop-fe's CFW launcher with feature word `0x22`
  (`lzrcfix | rawfix`), so the EBOOT boots on a CFW PSP instead of hard-locking
- **PSISOIMG** — the whole disc, LZRC compressed

## Notes

- The EBOOT is **unsigned**: it needs a CFW PSP/Vita with POPS. The same PBP
  also loads in RetroArch's pcsx_rearmed.
- pop-fe must be run from its own checkout (it keeps temp files in
  `./pop-fe-work/` and finds `atracdenc`/`lzrc` by relative path).
- PAL discs run at 50 Hz on PSP; the repo's `pspconfigs/` folder holds
  per-game tweaks and a `<cue>.pspconfig` next to the cue overrides them.
- `references/troubleshooting.md` lists every error message and its fix.

## Credits

- [pop-fe](https://github.com/sahlberg/pop-fe) — the converter itself
- [chdman](https://github.com/charlesthobe/chdman) (MAME fork) — CHD support
- [atracdenc](https://github.com/dcherednik/atracdenc) — ATRAC3 encoder
