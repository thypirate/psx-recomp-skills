# Pipeline: disc to bootable build

The framework's `docs/GAME_PROJECT_SETUP.md` ("New Project Layout", "Local development loop", "Shared tools") is
the authority for commands; `docs/config_schema.md` for `game.toml`; `docs/BUILDING.md` and
`docs/WINDOWS_TOOLCHAIN_TRAPS.md` for toolchains. This file is the order of work and the traps around it.

## 1. Scaffold

- Create the game repo with the framework's New Project Layout scaffold
  (`psxrecomp/tools/new_project_layout/setup_project.sh`): game code and config at the root, `psxrecomp/` as a
  submodule. If the newest framework commit fails to configure or build, pin the submodule to the last commit that
  does and record why; report the upstream breakage where the user allows.
- Put the disc dump in `disc/` and the BIOS in `bios/` (both gitignored). On Windows, symlinks need admin or
  Developer Mode, so copies are simpler. Committed files use repo-relative paths only.
- Check `.gitignore` before the first commit: disc and BIOS folders, `*.bin`, `*.cue`, `SCPH*`, `analysis/`,
  `generated/`, evidence folders, build trees, release zips, scratch notes.

## 2. Probe and identity

- `psxrecomp/tools/new_project_layout/probe_disc.py <cue> --write-game-toml game.toml --write-catalog ...
  --write-seeds seeds/...` fills the identity (serial, disc hashes, boot EXE), a catalog entry and first-pass seeds
  (the boot EXE's direct-JAL targets plus the entry). See its `--help`.
- Record the baseline in the log as a table: disc file(s), size, track mode, SHA-1/MD5/CRC, serial, `SYSTEM.CNF`
  contents (BOOT path, stack, TCB/EVENT), boot EXE size and hash, EXE header (pc, gp, text address and size, stack),
  BIOS file and hash, framework pin. Write next to each value how you verified it.
- Extract the filesystem for analysis: `python -I scripts/extract_disc.py <image.bin> analysis/extracted`. Files with
  Form 2 sectors (XA audio, STR video) are written raw. Treat the disc as untrusted input (`-I`, output away from
  scripts).
- Make an analysis ELF of the boot EXE: `python -I scripts/psxexe_to_elf.py <BOOT_EXE> build/boot.elf`.
- Identify the SDK startup stub at the EXE entry (zeroes BSS, sets `$gp` and the stack, calls the BIOS heap init,
  jumps to `main`). Its BSS end and heap base usually tell you where the overlay arena starts.
- If the game exists in other editions (a later re-release, an emulator package for a newer console), it is rarely
  a better base: those packages are usually encrypted (DRM; out of scope) and contain the same PS1 disc image.

## 3. Emitters, generate, rebuild

- Build the emitters (`psxrecomp/tools/ci/build_emitters.sh`, optionally `--build-dir`), then:
  - `python psxrecomp/psxrecomp_cli.py generate --config game.toml --project-root . --disc <cue>`
  - `python psxrecomp/psxrecomp_cli.py rebuild --config game.toml --project-root . --build-dir <dir> --no-pgo`
- Use `rebuild`, not a bare `cmake --build`: it stages the overlay toolchain, without which every overlay gap stays
  interpreted. If `rebuild` cannot find what it stages, export the emitter paths (`PSXRECOMP_GAME`,
  `PSXRECOMP_BIOS`) and the BIOS ROM path its overlay pass reads (`PSXRECOMP_BIOS_ROM` at the time of writing).
- The CLI searches an existing `build-recompiler/` before anything else. Delete stale emitter folders (for example
  ones copied from another OS) or export the emitter paths explicitly.
- Editing `game.toml` does not always re-stage it: rerun `cmake <builddir>` (configure) after editing it, or the
  build keeps the old copy.
- `generated/` is large (hundreds of MB) and derived from the disc: gitignored, regenerated locally, never edited.
- Generate output should be reproducible across hosts; when it is not byte-identical, find out which files differ
  and why (on one port only the overlay shards that record the compiler path differed).
- A fresh build may compile the BIOS backend on its first start. Warm it up once before timing a smoke test.

## 4. Boot smoke test

`scripts/smoke_boot.py --exe <runtime> --disc <cue> --bios <bios> --watch state=0xADDR:4 --expect state=VALUE`.
It runs headless and muted with the debug server on, samples the frame counter and the watched words, takes
screenshots, quits over TCP and reads the runtime's run report. PASS = stayed up, frames advanced, clean quit, the
expected value seen.

- You need one "game state" word to watch: find the main loop's state variable statically (a `switch` on a global
  in `main`), then confirm it by watching it change across title, menu and gameplay (an O finding).
- Run both BIOS paths: HLE (fast, skips the boot logo) and full LLE (the real shell; slower; the correctness
  oracle). Something that only breaks under LLE is usually a framework rule that assumes the game owns RAM from
  power-on (example: a lowered overlay-region floor classed the RAM-resident BIOS shell at `0x80030000` as game
  overlay code and crashed the cold LLE boot; the fix applies the floor at game entry instead).
- Runtime facts that trip people up (check your version): Release builds open the debug server only with
  `PSX_DEBUG_SERVER=1`; it takes one JSON command per connection; native listens on 4370 and Beetle on 4380 by
  default; there may be no `--help` and an unknown flag may just launch the game. `screenshot` / `screenshot_file`
  capture native VRAM and cannot show PGXP or upscaling; use the hi-res capture commands for that.
- Multi-player games: set the player count in `game.toml` and the build if the game has a two-player mode.

## 5. Toolchain traps

- **Windows**: follow `docs/WINDOWS_TOOLCHAIN_TRAPS.md`. Source the toolchain's environment script in every shell;
  Git Bash or MSYS put their own `bin` first, and a foreign `libstdc++`/`libc++` DLL makes tools exit non-zero with no
  output. A bare `python` may be the Microsoft Store stub. Newer clang versions can reject vendored libraries
  (one port needed a define to disable a consteval check in a bundled formatting library): fix it in the framework.
- **macOS**: a stale partial libc++ under the Command Line Tools include path can shadow the SDK's (`#include
  <string>` fails with the system clang). Fixing it needs the user (admin rights); ask.
- **Disk space**: probes and burst captures fill disks fast (tens to hundreds of GB of PNGs). Delete raw frames after
  measuring; keep JSON summaries and comparison images. Ask before deleting anything you did not create.
- **Machine load**: a busy machine (a game running, a runaway system audio daemon, battery power) skews timing
  measurements. Check before trusting a slowdown.
