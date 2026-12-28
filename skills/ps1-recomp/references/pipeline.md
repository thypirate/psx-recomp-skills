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
  - The scaffold initializes the submodules recursively from their recorded URLs. To clone from a local clone
    instead (a fork checkout, no network, a sandbox), see "Framework from a local clone" below.
  - After the scaffold, run the same status check inside the game project's `psxrecomp/`. Record the framework pin
    and the submodule list in the log's baseline.
- Create the game repo with the framework's New Project Layout scaffold
  (`psxrecomp/tools/new_project_layout/setup_project.sh`, or `setup_project.ps1` on Windows): game code and config
  at the root, `psxrecomp/` as a submodule. If the newest framework commit fails to configure or build, pin the
  submodule to the last commit that does and record why; report the upstream breakage where the user allows.
- Read the script's flags before running it (they change; the set below worked at the time of writing). With the
  answers from SKILL.md step 2, run it non-interactively:

  ```sh
  PSXRECOMP_URL=<framework fork URL> \
  sh <framework>/tools/new_project_layout/setup_project.sh --yes --name "<Game Title>" --github-repo <folder> \
     --dir <parent folder> --psxrecomp-ref <branch> \
     --players 1 --no-recomp-ui --no-wizard --no-netplay --no-ci --no-fetch-boxart \
     --no-generate --no-build --no-github --disc "<path to the .cue>" --stage-disc
  ```

  - The target folder must not exist yet (create the running log afterwards). Its name comes from `--github-repo`,
    not `--name`.
  - The shell script takes the framework repo only from the `PSXRECOMP_URL` environment variable (its help mentions
    URLs, but `--psxrecomp-url` is rejected); the branch comes from `--psxrecomp-ref`. The PowerShell script takes
    `-PsxrecompUrl` and `-PsxrecompRef`.
  - On Windows, if PowerShell refuses to run scripts (execution policy), run the `.sh` with Git Bash by its full
    path (for example `C:/Program Files/Git/usr/bin/bash.exe`).
  - `--stage-disc` copies the cue/bin into `disc/`; without it `game.toml` records the dump's absolute path, which
    is machine-specific.
  - The script calls `python3`. Check `python3 --version` prints a version first. On Windows, `python` and `python3`
    can be Microsoft Store stubs and `py -3` can find no Python (for example under a sandboxed agent's user); put a
    `python3` shim first on `PATH` that runs the toolchain pack's own interpreter (`<pack>/python/python.exe` in the
    retcomm cmake-clang pack), and point `PSXRECOMP_PYTHON` at it for the framework's other tools.
  - The scaffold makes the first commit itself, with a hard-coded author, after the probe has written
    `game.toml`, `catalog_identity.json`, `disc_probe.json`, `seeds/` and the boot EXE in `disc/`. With the local
    `generated/` model (below) that commit can include address lists you meant to keep local. To review it first,
    block it with a `pre-commit` hook that exits 1 (set `core.hooksPath` to the hook's folder in the same
    environment as the URL rewrites below), then fix `.gitignore`, check the index and commit with the user's
    author identity. Set `GIT_AUTHOR_NAME`/`GIT_AUTHOR_EMAIL` (and the committer pair) if the user named one.
- **Framework from a local clone** (a fork checkout, no network, or a sandboxed agent). `git -c` cannot wrap a
  script, so give the rewrites to every `git` the scaffold starts through `GIT_CONFIG_COUNT`/`GIT_CONFIG_KEY_n`/
  `GIT_CONFIG_VALUE_n` environment variables: one rewrite for the framework, one per nested submodule, file
  transport allowed for submodules, and `safe.directory` entries (an agent sandbox often runs as another OS user,
  and git then refuses a clone that user does not own). Tested in Git Bash:

  ```sh
  src=<absolute path of the local framework clone, forward slashes>
  furl() { case $1 in /*) echo "file://$1" ;; *) echo "file:///$1" ;; esac; }   # Windows: file:///D:/...
  n=0
  add() { export "GIT_CONFIG_KEY_$n=$1" "GIT_CONFIG_VALUE_$n=$2"; n=$((n+1)); }
  add "url.$(furl "$src").insteadOf" "<framework fork URL>"
  add protocol.file.allow always
  add safe.directory "$src"
  for key in $(git config --file "$src/.gitmodules" --name-only --get-regexp '^submodule\..*\.path$'); do
    path=$(git config --file "$src/.gitmodules" --get "$key")
    url=$(git config --file "$src/.gitmodules" --get "${key%.path}.url")
    add "url.$(furl "$src/$path").insteadOf" "$url"
    add safe.directory "$src/$path"
  done
  export GIT_CONFIG_COUNT=$n
  git ls-remote --get-url <framework fork URL>    # must print the local file URL
  ```

  The submodule then records the fork URL but clones locally. Nested submodules of submodules need the same
  treatment; the preflight above shows them. Nothing here touches the global git config.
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
- `disc_probe.json` can hold the absolute path of the `.cue`, and the scaffold's own commit then carries it. Make the path
  relative before the first push. `tools/sync_symbols.py` writes the checkout folder's name into its header, so a rerun in
  another folder changes the file. `record_pins.sh` only prints: redirect it into `framework_pins.txt`.
- Audio tracks in the `.cue`? Read [cd-audio.md](cd-audio.md) now: the default identity accepts a dump without its music.
- Record the baseline in the log as a table: disc file(s), size, track mode, SHA-1/MD5/CRC, serial, `SYSTEM.CNF`
  contents (BOOT path, stack, TCB/EVENT), boot EXE size and hash, EXE header (pc, gp, text address and size, stack),
  BIOS file and hash, framework pin. Write next to each value how you verified it.
- Is the boot EXE the game? A small EXE loaded high in RAM with a single EXE path string is often a loader that
  unpacks compressed code: overlays.md, "A loader boot EXE and packed game code".
- Extract the filesystem for analysis: `python -I scripts/extract_disc.py <image.bin> analysis/extracted`. Files with
  Form 2 sectors (XA audio, STR video) are written raw. Treat the disc as untrusted input (`-I`, output away from
  scripts).
- Make an analysis ELF of the boot EXE: `python -I scripts/psxexe_to_elf.py <BOOT_EXE> build/boot.elf`. With no
  disassembler on the machine, `scripts/mips_xref.py` covers the first questions (see investigation.md, "Tools").
- Identify the SDK startup stub at the EXE entry (zeroes BSS, sets `$gp` and the stack, calls the BIOS heap init,
  jumps to `main`). Its BSS end and heap base usually tell you where the overlay arena starts. If that arena lies
  inside the EXE's text range, read overlays.md "Arena inside the boot EXE text" before the first smoke test.
  The same numbers give a quick test for "no overlays": when BSS ends just below the stack, there is no room for any.
  Confirm it with a run from boot into gameplay without interpreted game code.
- **The EXE can be linked at KUSEG addresses** (no `0x80` prefix in the header's load address). Configs, seeds and tools then
  expect that form, and a search with the other form finds nothing, without an error. `scripts/mips_xref.py` accepts both.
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
- **A pinned download fails at configure** (on Windows the bundled CMake's Schannel can fail with
  `SEC_E_NO_CREDENTIALS`, under a sandboxed agent in particular): fetch it with the framework's vendoring script,
  `psxrecomp/tools/ci/vendor_deps.sh <dependency>`, which reads `third_party/deps.manifest` and checks the
  archive's SHA-256, then rerun `rebuild`. If the framework was checked out with CRLF line endings
  (`core.autocrlf=true`), the manifest's URLs end in a carriage return and `curl` rejects them: check the
  framework out with LF endings, or strip the CRs from the manifest in a scratch copy (a framework bug worth
  reporting). Never replace a pinned archive with an unverified one.
- **The build stalls with every compile job inside `ccache`** (no progress, no CPU): the toolchain's ccache may
  point at a cache folder the current user cannot use, as when an agent sandbox runs as another user. Stop the
  stalled processes by the PIDs you started, then either set `CCACHE_DIR` to a folder inside the project or rerun
  `rebuild ... --cmake-extra=-DCMAKE_C_COMPILER_LAUNCHER= --cmake-extra=-DCMAKE_CXX_COMPILER_LAUNCHER=` to build
  without the cache.
- Generate output should be reproducible across hosts; when it is not byte-identical, find out which files differ
  and why (on one port only the overlay shards that record the compiler path differed).
- **Warm up a fresh build before its first smoke test.** Without `--bios` on `generate`, the build compiles the retail
  BIOS module on its first start (30 s on one port, 267 s on another while other builds ran). The debug server stays
  silent meanwhile. `smoke_boot.py` waits only 30 s for it, then reports "debug server never answered", which looks
  like a broken build. The run log tells them apart: its last lines are "building ... backend (one-time ...)" and the
  compile command.
  - Start the runtime once, muted, with the test's own flags. Wait up to 25 minutes for `ping` to answer, send `quit`,
    then run the smoke test.
  - Do not only rerun the test: each run stops the game before the module is in place, so the next one compiles again
    (playtest-loop.md, "Harness traps"). Stop a compiler left over from the failed run first, by its PID.
  - Rebuilding with a new framework commit can need a new module, so an old build folder is not warm either.

## 4. Boot smoke test

`scripts/smoke_boot.py --exe <runtime> --disc <cue> --bios <bios> --watch state=0xADDR:4 --expect state=VALUE
--every-frames 600 --until-frame N [--press FRAME:BUTTONS ...]`. It runs headless and muted with the debug server
on, samples the frame counter and the watched words, takes screenshots, quits over TCP and reads the runtime's run
report. The verdict has two parts, printed and written to `result.json` in the output folder:

- **Liveness**: stayed up, frames advanced, exit code 0 after the quit with no forced stop, clean TCP quit when the
  run report says so, and no stale run report from an earlier run.
- **Goal**: `--until-frame` reached before `--seconds` ran out (the frame is the goal, the seconds the safety
  limit), every press sent and answered `"ok": true`, each `--expect` held for consecutive samples, and each
  `--expect-final NAME=VALUE` held in the last samples.

Give each watch a unique name. The sample reserves `frame`, `t` and `shot`. A deadline can fall between samples.
Check `last_sample_age_seconds` in the result to see how long before stopping the last sample began. A frame
target triggers a sample at the target. For a strict run, the report must be new or changed since launch.
An unchanged report from a previous run fails even if the two runs started within the same second.

A run with no goal checks passes on liveness alone and says so: that proves the build runs, not that it reached the
title or gameplay. For a release smoke test add `--strict`: it needs an `--expect-final`, a fresh run report and a
clean TCP quit. On a FAIL, read `result.json` before rerunning: it names the completion reason (`until_frame`,
`deadline`, `runtime_exited`), the last frame, the exit code, the rejected presses and the report's freshness.
Before this split, a run that hit `--seconds` short of `--until-frame`, a rejected press and a non-zero exit code
all printed PASS.

- **Look at the screenshots; a green PASS is not enough.** On one port the main state word already read "title"
  during the intro movie: the run passed while the screen still showed the movie. Accept the title only when the
  last screenshots show it, and say which image proves it.
- Use `--expect-final` for the state you end in, and check two words together when one is ambiguous: on that port
  a finer title word was zero at power-on and zero again at the real title, with another value only during the
  movie, so the pass checked the main word and the title word at the end (`--expect-final main=4
  --expect-final title=0`, names your own).
- Headless runs are not paced to real time (one build ran 60-100 game frames per wall second), so schedule by
  frame, not seconds. In a later framework version `--headless-opengl` ran unpaced (vblanks per second there is
  throughput), while `--headless` used the software rasterizer at about a third of real time; neither rate is a
  slowdown. Long intro movies (several minutes on some games) need a press or a long run.
  Set `internal_resolution` to 1x in the test copy's config: about 5 times faster than 4x on one port. The key may not
  be in a scaffolded config at all: add it under `[video]`, and check that the run took it.
- **Watch a counter through the whole boot before you wait for it.** The main loop's step counter already ran during the intro
  on one port, so "20 steps" passed before the menu. The test now also needs the boot sequence's last step.
- **Interpreted and text-guard counts from a full LLE boot are mostly BIOS.** The BIOS kernel runs interpreted, and its shell runs
  in RAM where a low-linked game keeps its code, so the guard counts millions of blocked calls. Take the game's numbers from a
  default fast boot that goes into gameplay.
- **Find the button that skips the movie, and check it worked.** Games differ: on one port a 12-frame Start press
  was accepted over TCP but did nothing, while Cross held for 30 frames ended the movie at once
  (`--press FRAME:0xBFFF:30`; masks are the PS1 pad's, active low). A press the debug server accepted is not a press
  the game acted on: confirm it on the next screenshots or in a state word.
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
    kill only PIDs you started. Other commands can get the same `{"ok":false,"err":"emu busy or frozen"}` reply on a
    loaded host: retry, and treat a missing key in a wait loop as transient, not as a failure.
  - `psx_freeze_dump_*.json` pairs (slow frames + hard freeze, one frame, a PC in the BIOS) written at shutdown,
    even on clean exits, came from the watchdog at process exit on one framework version: not a game freeze.
    A pair written at frame 1 of every launch, PC in the BIOS, means host work in the first vblank: on one version
    the power-on replay recording hashed the whole disc image on the main thread (about 3 s per 700 MB). Name the
    work from the dump's main-thread stack (`llvm-symbolizer --obj=<exe>` with the image base plus each offset), and
    time the stall by polling the runtime's heartbeat file (written by its own thread; the debug server is silent
    meanwhile). Framework fix and design rules: investigation.md, "Framework fixes".
    Time every dump against the savestate loads and the quit before blaming gameplay. Right after a load, read the
    load's frontend time (`frontend=` in milliseconds on the log's `LOADED` line in one version) first: the first
    load can wait for host work such as the replay's disc digest. Waits at quit (background compilation shutting
    down) wrote dumps too.
  - Menu screenshots (the runtime menu's capture key) failed in headless runs; test menu behaviour through debug
    commands instead. On Windows an open handle on the compile cache can block the next launch's setup: retry.
  - The executable is named after the window title (underscores for spaces), not `psx-runtime`. It writes
    `psx_last_run_report.json` beside itself, an overlay cache in the build folder, and may record a replay of
    every run into the memory-card folder (check for a switch that turns boot recording off for test runs).
  - Coverage counters: `overlay_loader_status` over the debug server, and the run report's `interp_detail`
    (per-address counts by place: BIOS, EXE text, overlay; the hottest PCs).
  - `screenshot` / `screenshot_file` capture native VRAM and cannot show PGXP or upscaling; use the hi-res capture
    commands for that. `screenshot_file` replied before the file existed (wait for the file), and failed with
    "display disabled" while the game had the display off, also during movies and screen transitions: retry a
    few frames later instead of failing the run.
  - `write_ram` wrote one byte in the version used here; write words with the bulk write command.
  - `--hidden-window` skips the launcher. To test the launcher itself unseen:
    `PSX_HIDDEN_WINDOW=1 LNG_TEST_HIDDEN=1 LNG_SCRIPT="wait:60;shot:<absolute path>;quit"` saves a picture of it.
  - In a release build (debug tools compiled out) the runtime menu's host loop did not poll the debug server, and
    opening that menu over TCP stalled the emulation thread. Test the in-game menu paths (for example a disc change
    from the menu) by hand or in a development build.
  - The build folder holds a staged copy of `game.toml`, made when CMake configures. After editing `game.toml`,
    copy it into the build folder (or re-configure), then re-run any script that edits the staged copy (the disc
    roster, multi-disc.md).
  - Packaged player builds may link only the open BIOS: a `--bios` option for the user's retail BIOS is then
    ignored and saves go to the open-BIOS folder. A playtest zip without the staged `overlay_toolchain/` folder
    did the same. Make retail-BIOS savestates, and run retail-BIOS save checks, on a development build folder or a
    kit build.
- **Boot the open BIOS up to the first menu early.** Players without a BIOS dump get it by default. One port tested only
  with the retail BIOS and found a black screen at release time: the game keys on a voice and polls its envelope until it
  moves, which works only if the SPU takes the key-on at its next sample, not at the write (fixed on the fork
  thypirate/psxrecomp). Such a loop depends on timing, so one BIOS passes and another hangs.
- Multi-player games: set the player count in `game.toml` and the build if the game has a two-player mode. Three or more
  players need more than that: input-latency-loading.md, "Multitap".

## 5. Toolchain traps

- `game.toml` is copied next to the executable only on relink (a POST_BUILD step); after a config-only change copy
  it by hand or relink before testing.
- Do not switch branches in a checkout while a build runs in it. To move to a merged main, use
  `git checkout -B main origin/main` (one step, no file churn when the trees match) or wait for the build.
- Mod packages: a manifest with `[[requirement]]` entries must be `format_version` 7. At an older format the runtime
  dropped the whole manifest with only a stdout line ("mod manifest ignored ... requirements require
  format_version 7"), so every feature of the package disappeared silently. Check stdout after manifest edits.

- **Windows**: follow `docs/WINDOWS_TOOLCHAIN_TRAPS.md`. Source the toolchain's environment script in every shell;
  Git Bash or MSYS put their own `bin` first, and a foreign `libstdc++`/`libc++` DLL makes tools exit non-zero with no
  output. A bare `python` or `python3` may be the Microsoft Store stub (which one depends on the toolchain); check
  both print a version. Do not rely on the `py -3` launcher: it finds no Python for a user (such as an agent
  sandbox's) that has none registered. The toolchain pack's own `python/python.exe` always works; use it by full
  path, and through a `python3` shim for scripts that call `python3`. Newer clang versions can reject vendored
  libraries (one port needed a define to disable a consteval check in a bundled formatting library): fix it in the
  framework.
- **Windows, shared toolchain pack emptied or copied into the user folder:** a framework bug made each setup rebuild
  delete and re-copy the pack's `latest` folder. Cause, fix and test rules:
  [packaging-release.md](packaging-release.md), "The shared toolchain pack on Windows".
- **Windows shells, for scripts and agents:**
  - Git Bash's `sed` drops carriage returns: `sed` on a CRLF file writes LF lines, also with `-i`. Use `sed -b` to
    keep CRLF, or edit such files with a tool that keeps line endings.
  - `powershell -File script.ps1 -List "a","b"` passes the array parameter one joined string, not two items.
    Call the script in-process instead: `& script.ps1 -List @("a","b")` (from another shell, through
    `powershell -Command`).
  - A `powershell -File` script started in the background from another shell (Git Bash, an agent's monitor) was
    refused by the execution policy: pass `-ExecutionPolicy Bypass`.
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
