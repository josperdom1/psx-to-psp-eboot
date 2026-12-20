# pop-fe troubleshooting: PS1 → PSP EBOOT

Everything here was hit for real while converting
`Breath of Fire IV.chd` → `SLES03552/EBOOT.PBP` on Arch/Omarchy.

## pop-fe errors

| Message | Cause | Fix |
|---|---|---|
| `PSP EBOOTs need the LZRC library (lzrc/)` | `lzrc/libps3lzrc.so` not built | `make -C lzrc` in the pop-fe repo |
| `CHDMAN not found` | no `chdman` for `.chd` inputs | build it (see below) / convert the CHD by hand |
| `atracdenc not found` | `atracdenc/src/atracdenc` missing | `git submodule update --init atracdenc` then build it |
| `pycdlib is not installed` | cannot read `SYSTEM.CNF` | `pip3 install --user --break-system-packages pycdlib` |
| `libcrypt-patcher is not installed` | protected PAL release | install `lcp`, or `--no-libcrypt` |
| `DISC NOT IN DATABASE <md5>` + *THIS PROBABLY MEANS THAT THE DUMP IS BAD* | the md5 of the disc image is unknown to pop-fe | **benign**: pop-fe still reads the game id from `SYSTEM.CNF`. Check the dump against redump.org if the game misbehaves |
| `Please specify one romhack for each disk` | `--romhacks` count mismatch | one entry per disc, `none` for the ones you skip |

## Building the missing tools

### chdman (CHD → CUE/BIN)

`github.com/libchdc/libchdc` — the upstream home of chdman — **is deleted**
(the org and the repo both return 404). Use the MAME fork:

```bash
git clone --depth 1 https://github.com/charlesthobe/chdman.git ~/.local/src/chdman
cmake -B ~/.local/src/chdman/build -S ~/.local/src/chdman -DCMAKE_BUILD_TYPE=Release
cmake --build ~/.local/src/chdman/build -j$(nproc)
install -Dm755 ~/.local/src/chdman/build/chdman ~/.local/bin/chdman
```

pop-fe calls it exactly like this (`pop-fe.py:4959`):

```bash
chdman extractcd -f -i game.chd -ob game.bin -o game.cue
```

Check what is inside a CHD before converting:

```bash
chdman info -i game.chd
#   TRACK:1 TYPE:MODE2_RAW SUBTYPE:NONE FRAMES:294066 PREGAP:0
```

A single `TRACK:1` means a pure data disc: no CDDA audio, so the EBOOT needs
no ATRAC3 audio tracks and `--psp-use-cdda` is irrelevant.

### atracdenc (SND0 → ATRAC3)

The pinned sources predate CMake 3.5's policy removal and miss `<cstdint>`,
so a plain build fails on a current toolchain:

```bash
git submodule update --init atracdenc
cmake -B atracdenc/src -S atracdenc/src \
      -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
      -DCMAKE_CXX_FLAGS="-include cstdint"
make -C atracdenc/src -j$(nproc)
```

### lzrc (mandatory for PSP)

```bash
make -C lzrc        # produces lzrc/libps3lzrc.so
```

pop-fe compresses PSP EBOOTs with Sony's LZRC and ships a CFW launcher
(`DATA.PSP`) whose feature word must be `0x22` = `lzrcfix (2) | rawfix (32)`.
Without both bits the PSP hard-locks. Verify with:

```bash
grep -oba PFLC EBOOT.PBP     # then read the 4 bytes after it
```

## Disc image formats

| Format | Sector size | User data at | Notes |
|---|---|---|---|
| MODE1/2352 | 2352 | offset 16 | the classic PS1 dump |
| MODE2/2352 | 2352 | offset 24 | what `chdman extractcd` produces for this disc |
| raw ISO | 2048 | — | already an ISO, no conversion needed |

pop-fe reads `SYSTEM.CNF` from the ISO9660 volume, which starts at LBA 16.
`scripts/eboot_iso.py` detects the offset automatically (it looks for the
`CD001` signature at LBA 16).

## Multi-disc games

- Pass **every** disc to `to-eboot.sh`: pop-fe writes them into one
  multi-disc `EBOOT.PBP`, each disc as its own `PSISOIMG` section. The offsets
  of those sections live in the `PSTITLEIMG` blob at `0x200 + disc * 4`,
  relative to the start of the PSAR area - that is how `scripts/eboot_iso.py`
  finds them.
- **Add `--swap-discs`.** It sets the "Allow Swap Disc" bit in the POPS
  config (config byte `0x09 |= 0x80`, and `0x8d` for the second copy).
  Without it the game cannot switch discs on the PSP. pop-fe's README calls
  the flag PS3-only, but `make_psp_configs()` is shared with the PSP path, so
  it does set the bit in the EBOOT's config. The per-game configs in
  `pspconfigs/` do **not** have it (Xenogears `SLUS-00664`: byte `0x09` =
  `0x10`), so the flag is the only way to get it.
- The discs of one game often have **different disc ids** (The Legend of
  Dragoon EU: SCES-03047 / SCES-13047 / SCES-23047 / SCES-33047). pop-fe
  looks the POPS config up per disc id, so the repo's `pspconfigs/` folder
  has one file per disc.
- `scripts/verify.sh` takes one source image per disc and checks each:
  `verify.sh EBOOT.PBP disc1.bin disc2.bin ...`.

## Shell quoting

ROM names contain spaces ("Xenogears Disco 1.bin"). Always use
`"${SRC[@]}"` when passing them on, never a bare `$SRC` - the unquoted form
word-splits the name into three arguments and the check then fails with a
confusing "the EBOOT has 2 disc(s) but 3 source image(s) were given".

## Games and regions

- The id in the folder name and in `PARAM.SFO` is **dash-less**
  (`SLES03552`), because pop-fe uses psxdatacenter-style ids. POPS reads the
  real id from `SYSTEM.CNF` at runtime, so this is only cosmetic.
- Japan-only releases (SLPS/SLPM) work too, but they may have no entry in
  `pspconfigs/` - Harmful Park (SLPS-00498) converts and runs without one.
- PAL discs (`SLES`/`SCES`) run at **50 Hz** on the PSP. The repo's
  `pspconfigs/` and `ps3configs/` folders hold per-game tweaks; add your own by
  dropping `<cue>.pspconfig` next to the cue.
- Force 60 Hz / NTSC with the `force_ntsc` config flag (pop-fe's
  `--resolution` only affects PS3 packages).
- Multi-disc games: pass several cue files, one per disc:
  `./pop-fe.py --psp-dir=OUT disc1.cue disc2.cue`.

## Artwork and music

- ICON0 comes from the psxdatacenter cover scan of the game's page.
- PIC0/PIC1 come from the URLs in `gamedb.py` (LaunchBox artwork). pop-fe
  prefers pre-rendered copies in `github.com/sahlberg/pop-fe-assets`, keyed by
  the md5 of the URL, so the log says *Found cached prebuilt PIC0/PIC1*.
- SND0 comes from the YouTube link in `gamedb.py`, keyed by its md5 in the
  same assets repo, already in ATRAC3. It is trimmed to PSP's 59 s / 500 KB
  limit.
- Local overrides beat the network, and must be named after the cue:
  `<cue>_cover.png` (icon), `<cue>_pic0.png`, `<cue>_pic1.png`, `<cue>.snd0`,
  `<cue>.manual.zip` / `<cue>.manual.pdf` / `<cue>.manual/`.
  `--fetch-metadata` saves what it downloaded under those names, so a second
  run is offline and repeatable.
- Downloads are cached in `~/.cache/pop-fe/` (sha1 of the URL is the file
  name); a 404 is remembered for 24 h.

## Other output formats

pop-fe does more than PSP EBOOTs:

| Target | Flag | Extra requirements |
|---|---|---|
| PS3 PKG | `--ps3-pkg=out.pkg` | `make -C PSL1GHT/tools/ps3py`, `Cue2cu2` submodule, `pkg.py` |
| PSClassic / AutoBleem | `--psc-dir=` | — |
| PSIO | `--psio-dir=` | `Cue2cu2` submodule |
| PS2 VCD | `--ps2-dir=` | — |
| RetroArch | `--retroarch-pbp-dir=`, `--retroarch-cue-dir=`, `--retroarch-bin-dir=` | — |

## Verifying the result

```bash
scripts/verify.sh OUT/PSP/GAME/<ID>/EBOOT.PBP work/game.bin [more discs...]
```

* `mismatches=0 bad_sha=0` → every 0x9300 block of the EBOOT decodes to the
  exact bytes of the source image.
* the movie table → each `.STR` FMV and the game executable hash identically
  in the source disc and in the EBOOT.

`scripts/eboot_iso.py` can also be used on its own:

```bash
scripts/eboot_iso.py blocks  EBOOT.PBP disc1.bin [disc2.bin ...]   # byte level
scripts/eboot_iso.py compare EBOOT.PBP disc1.bin [disc2.bin ...]   # movies
scripts/eboot_iso.py extract EBOOT.PBP out.iso [disc]               # plain ISO
```

## Housekeeping

- pop-fe must run **from its own directory**: it writes `./pop-fe-work/` and
  reaches `./atracdenc/src/atracdenc`, `./lzrc`, `./Cue2cu2` by relative path.
- The EBOOT is **unsigned**: it needs a CFW PSP/Vita (with POPS). Retail
  firmware will not boot it.
- The source `.chd` is never modified; the extracted `.bin` is a full copy
  (≈ the size of the disc), so budget ~700 MB per game.
