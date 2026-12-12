# Pipeline: disc to bootable build

The framework's `docs/GAME_PROJECT_SETUP.md` ("New Project Layout", "Local development loop", "Shared tools") is
the authority for commands; `docs/config_schema.md` for `game.toml`; `docs/BUILDING.md` and
`docs/WINDOWS_TOOLCHAIN_TRAPS.md` for toolchains. This file is the order of work and the traps around it.

## 1. Scaffold

- **Preflight the framework source before scaffolding.** The emitters and the runtime need the framework's nested
  submodules (the shared cores under `external/shared-cores/`, for example `mips-recomp-core`, plus any `lib/`
  dependencies) even with the UI, netplay and rewind off. The build does not fetch them, and a missing one fails
  late, at the first configure of `generate` or `rebuild`, with `Missing shared component: <name>`. Do not trust a
  build doc that says the emitters need no submodules: check the pin you will use.
  - Run `git -C <framework clone> submodule status --recursive` on the clone or checkout the scaffold will use, at
    the commit you will pin. Every line must start with a space: `-` means not initialized, `+` means checked out at
    a different commit than the pin records, `U` means a merge conflict.
  - Fix with `git -C <framework clone> submodule update --init --recursive`. That needs network (or local mirrors);
    with neither, ask the user for a clone that already has every submodule. Do not stub or skip a shared core.
  - The scaffold initializes the submodules recursively from their recorded URLs. Cloning from a local clone with
    no network needs one `url.<local path>.insteadOf=<recorded URL>` rewrite per submodule (pointing at that
    submodule's checkout in the local clone), not just one for the framework.
  - After the scaffold, run the same status check inside the game project's `psxrecomp/`. Record the framework pin
    and the submodule list in the log's baseline.
- Create the game repo with the framework's New Project Layout scaffold
  (`psxrecomp/tools/new_project_layout/setup_project.sh`, or `setup_project.ps1` on Windows): game code and config
  at the root, `psxrecomp/` as a submodule. If the newest framework commit fails to configure or build, pin the
  submodule to the last commit that does and record why; report the upstream breakage where the user allows.
- Read the script's flags before running it (they change; the set below worked at the time of writing). With the
  answers from SKILL.md step 2, run it non-interactively:

  ```sh
  sh psxrecomp/tools/new_project_layout/setup_project.sh --yes --name "<Game Title>" --github-repo <folder> \
     --players 1 --no-recomp-ui --no-wizard --no-netplay --no-ci --no-fetch-boxart \
     --no-generate --no-build --no-github --disc "<path to the .cue>" --stage-disc
  ```

  - The target folder must not exist yet (create the running log afterwards). Its name comes from `--github-repo`,
    not `--name`.
  - `--stage-disc` copies the cue/bin into `disc/`; without it `game.toml` records the dump's absolute path, which
    is machine-specific.
  - The script calls `python3`. Check `python3 --version` prints a version first: on Windows either `python` or
    `python3` can be the Microsoft Store stub depending on the toolchain; put a one-line shim on `PATH` if needed.
  - Framework from a local clone (a fork checkout, or no network): run it with
    `git -c url.<local path>.insteadOf=<remote URL>` so the submodule records the remote URL but clones locally.
  - The scaffold makes the first commit itself (with a placeholder author) and already runs the disc probe:
    `game.toml`, `catalog_identity.json`, `disc_probe.json`, `seeds/` and the boot EXE in `disc/` exist afterwards.
- Put the disc dump in `disc/` and the BIOS in `bios/` (both gitignored). On Windows, symlinks need admin or
  Developer Mode, so copies are simpler. Committed files use repo-relative paths only.
- Check `.gitignore` before the first commit: disc and BIOS folders, `*.bin`, `*.cue`, `SCPH*`, `analysis/`,
  evidence folders, build trees, release zips, scratch notes, savestates and replays.
- **`generated/`**: the framework's scaffold does not ignore it and prints a `git add generated` hint, because its
  bundled-release model commits the recompiled code so CI can build from it. This skill's default is the opposite
  (generated code is derived from the disc; see [legal.md](legal.md)). Ask the user which model they want; for the
  local model add `/generated/` to `.gitignore` before the first `generate` and ignore the hint.

## 2. Probe and identity

- The scaffold already ran the probe. To re-run it (after changing the disc path, say):
  `psxrecomp/tools/new_project_layout/probe_disc.py <cue> --write-game-toml game.toml --write-catalog ...
  --write-seeds seeds/...` fills the identity (serial, disc hashes, boot EXE), a catalog entry and first-pass seeds
  (the boot EXE's direct-JAL targets plus the entry). See its `--help`.
- Record the baseline in the log as a table: disc file(s), size, track mode, SHA-1/MD5/CRC, serial, `SYSTEM.CNF`
  contents (BOOT path, stack, TCB/EVENT), boot EXE size and hash, EXE header (pc, gp, text address and size, stack),
  BIOS file and hash, framework pin. Write next to each value how you verified it.
- Extract the filesystem for analysis: `python -I scripts/extract_disc.py <image.bin> analysis/extracted`. Files with
  Form 2 sectors (XA audio, STR video) are written raw. Treat the disc as untrusted input (`-I`, output away from
  scripts).
- Make an analysis ELF of the boot EXE: `python -I scripts/psxexe_to_elf.py <BOOT_EXE> build/boot.elf`. With no
  disassembler on the machine, `scripts/mips_xref.py` covers the first questions (see investigation.md, "Tools").
- Identify the SDK startup stub at the EXE entry (zeroes BSS, sets `$gp` and the stack, calls the BIOS heap init,
  jumps to `main`). Its BSS end and heap base usually tell you where the overlay arena starts. If that arena lies
  inside the EXE's text range, read overlays.md "Arena inside the boot EXE text" before the first smoke test.
- If the game exists in other editions (a later re-release, an emulator package for a newer console), it is rarely
  a better base: those packages are usually encrypted (DRM; out of scope) and contain the same PS1 disc image.

## 3. Emitters, generate, rebuild

- `python psxrecomp/psxrecomp_cli.py generate --config game.toml --project-root . --disc <cue> --bios <bios>`
- `python psxrecomp/psxrecomp_cli.py rebuild --config game.toml --project-root . --build-dir <dir> --no-pgo`
- `generate` builds the emitters itself when they are missing or unstamped; run `psxrecomp/tools/ci/build_emitters.sh`
  only to debug an emitter build.
- `--bios <dump>` makes `generate` produce the retail BIOS backend from the user's BIOS (the framework commits only
  the open-source BIOS backend). Without it the build links that one only, and "full LLE boot with the user's BIOS"
  in section 4 is not what you think it is. See the framework's `docs/BIOS_SELECTION.md`.
- Use `rebuild`, not a bare `cmake --build`: it stages the overlay toolchain, without which every overlay gap stays
  interpreted. If `rebuild` cannot find what it stages, export the emitter paths (`PSXRECOMP_GAME`,
  `PSXRECOMP_BIOS`) and the BIOS ROM path its overlay pass reads (`PSXRECOMP_BIOS_ROM` at the time of writing).
- The CLI searches an existing `build-recompiler/` before anything else. Delete stale emitter folders (for example
  ones copied from another OS) or export the emitter paths explicitly.
- Editing `game.toml` does not always re-stage it: rerun `cmake <builddir>` (configure) after editing it, or the
  build keeps the old copy.
- `generated/` is large (hundreds of MB; one game: about 9,000 functions, 430 MB, under a minute) and derived from
  the disc: regenerated locally, never edited. Whole-image discovery sweeps data as code too, so reserved-opcode
  warnings by the hundred are normal (a reachable-only discovery mode is the opt-in alternative).
- Configure warnings about a stale committed open-source BIOS backend are a framework pin issue, not yours; the
  retail backend from `generate --bios` is fresh. The first configure may download dependencies that are not
  vendored, so a fresh machine needs network once.
- Generate output should be reproducible across hosts; when it is not byte-identical, find out which files differ
  and why (on one port only the overlay shards that record the compiler path differed).
- A fresh build may compile the BIOS backend on its first start. Warm it up once before timing a smoke test.

## 4. Boot smoke test

`scripts/smoke_boot.py --exe <runtime> --disc <cue> --bios <bios> --watch state=0xADDR:4 --expect state=VALUE
--every-frames 600 --until-frame N [--press FRAME:BUTTONS ...]`. It runs headless and muted with the debug server
on, samples the frame counter and the watched words, takes screenshots, quits over TCP and reads the runtime's run
report. PASS = stayed up, frames advanced, clean quit, the expected value held for consecutive samples.

- Headless runs are not paced to real time (one build ran 60-100 game frames per wall second), so schedule by
  frame, not seconds. Long intro movies (several minutes on some games) need a Start press or a long run.
- You need one "game state" word to watch: find the main loop's state variable statically (a `switch` on a global
  in `main`), then confirm it by watching it change across title, menu and gameplay (an O finding).
- When `main` has no clean switch: snapshot RAM (`read_ram`) at least three times in state A and three times in
  state B, keep words equal within each state and different across, prefer ones in BSS, then confirm over a whole
  second run: the word must hold one value for the entire state and never take it elsewhere. A word that passes
  one sighting may be a double-buffer pointer; screenshots, not the word, prove the screen until it is confirmed.
- Run both BIOS paths: HLE (fast, skips the boot logo) and full LLE (the real shell; slower; the correctness
  oracle). Something that only breaks under LLE is usually a framework rule that assumes the game owns RAM from
  power-on (example: a lowered overlay-region floor classed the RAM-resident BIOS shell at `0x80030000` as game
  overlay code and crashed the cold LLE boot; the fix applies the floor at game entry instead).
- Runtime facts that trip people up (check your version):
  - Release builds open the debug server only with `PSX_DEBUG_SERVER=1`; it takes one JSON command per connection;
    native listens on 4370 and Beetle on 4380 by default; there may be no `--help` and an unknown flag may just
    launch the game.
  - `ping` may be answered by an I/O thread without a frame number; use `frame`. `quit` may reply "emu busy or
    frozen" and still exit cleanly: the run report's `exit_origin` decides. Wait for the exit before killing, and
    kill only PIDs you started.
  - `psx_freeze_dump_*.json` pairs (slow frames + hard freeze, one frame, a PC in the BIOS) written at shutdown,
    even on clean exits, came from the watchdog at process exit on one framework version: not a game freeze.
  - Menu screenshots (the runtime menu's capture key) failed in headless runs; test menu behaviour through debug
    commands instead. On Windows an open handle on the compile cache can block the next launch's setup: retry.
  - The executable is named after the window title (underscores for spaces), not `psx-runtime`. It writes
    `psx_last_run_report.json` beside itself, an overlay cache in the build folder, and may record a replay of
    every run into the memory-card folder (check for a switch that turns boot recording off for test runs).
  - Coverage counters: `overlay_loader_status` over the debug server, and the run report's `interp_detail`
    (per-address counts by place: BIOS, EXE text, overlay; the hottest PCs).
  - `screenshot` / `screenshot_file` capture native VRAM and cannot show PGXP or upscaling; use the hi-res capture
    commands for that. `screenshot_file` replied before the file existed (wait for the file), and failed with
    "display disabled" while the game had the display off.
  - `write_ram` wrote one byte in the version used here; write words with the bulk write command.
  - The build folder holds a staged copy of `game.toml`, made when CMake configures. After editing `game.toml`,
    copy it into the build folder (or re-configure), then re-run any script that edits the staged copy (the disc
    roster, multi-disc.md).
  - Packaged player builds may link only the open BIOS: a `--bios` option for the user's retail BIOS is then
    ignored and saves go to the open-BIOS folder. Make retail-BIOS savestates with a development build.
- Multi-player games: set the player count in `game.toml` and the build if the game has a two-player mode.

## 5. Toolchain traps

- **Windows**: follow `docs/WINDOWS_TOOLCHAIN_TRAPS.md`. Source the toolchain's environment script in every shell;
  Git Bash or MSYS put their own `bin` first, and a foreign `libstdc++`/`libc++` DLL makes tools exit non-zero with no
  output. A bare `python` or `python3` may be the Microsoft Store stub (which one depends on the toolchain); check
  both print a version (the `py -3` launcher is a reliable fallback). Newer clang versions can reject vendored
  libraries (one port needed a define to disable a consteval check in a bundled formatting library): fix it in the
  framework.
- **Windows shells, for scripts and agents:**
  - Git Bash's `sed` drops carriage returns: `sed` on a CRLF file writes LF lines, also with `-i`. Use `sed -b` to
    keep CRLF, or edit such files with a tool that keeps line endings.
  - A script (Python, PowerShell) that runs a bare `bash` may start WSL's bash, not Git Bash; `cd /d/...` then
    fails. Call Git Bash by its full path (for example `C:/Program Files/Git/usr/bin/bash.exe`; ask the user where
    it is installed).
  - On one setup, a doubled backslash inside a shell heredoc sent through an agent's shell tool reached the program
    as a single one, so `\a` in a Windows path became a control character in a written file (seen once, not
    reproduced in a later check). Write files that contain Windows paths with a file-editing tool, and check scripted
    edits for control characters.
- **macOS**: a stale partial libc++ under the Command Line Tools include path can shadow the SDK's (`#include
  <string>` fails with the system clang). Fixing it needs the user (admin rights); ask.
- **Disk space**: probes and burst captures fill disks fast (tens to hundreds of GB of PNGs). Delete raw frames after
  measuring; keep JSON summaries and comparison images. Ask before deleting anything you did not create.
- **Machine load**: a busy machine (a game running, a runaway system audio daemon, battery power) skews timing
  measurements. Check before trusting a slowdown.
