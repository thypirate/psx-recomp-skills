---
name: ps1-recomp
description: Recompile a PlayStation 1 (PS1/PSX) game into a native PC port with the PSXRecomp static recompiler, starting from a disc the user owns - disc probe and identity, seeds, generate/rebuild, headerless overlays, boot smoke tests, coverage, multi-disc games and disc swaps, differential testing against the Beetle PSX reference, RAM equivalence checks between builds, packaging and releases. Also covers finding hook sites for enhancements (widescreen, PGXP sub-pixel geometry, 60 fps in-between frames, camera collision, draw distance, texture and movie filters, fast loading, analog input, latency) and running a bug-triage loop with a human playtester and several agents. Use this skill whenever the user works on a PSXRecomp game project or mentions recompiling, porting or enhancing a PS1/PSX game, game.toml, overlays, psx-runtime or psx-beetle, GTE/MIPS hook sites, or a recomp bug such as flicker, wobble or black wedges, even if they do not name PSXRecomp.
license: MIT
compatibility: Needs a PSXRecomp checkout (https://github.com/mstan/psxrecomp), git, Python 3, a C/C++ toolchain, and the user's own disc dump and BIOS. Bundled scripts are Python 3 (some need numpy and Pillow) and bash. Optionally a MIPS-capable decompiler such as Ghidra, directly or through the REA MCP server.
metadata:
  version: "0.44.0"
  status: draft
---

# PS1 static recompilation with PSXRecomp

PSXRecomp translates a PS1 game's MIPS code into C ahead of time and links it into a runtime that emulates the
rest of the console (GPU, GTE, CD drive, SPU, pads). This skill is the workflow for one game project: from the
user's own disc to a playable, tested, released build, then enhancements, then a bug loop with a human
playtester. It was distilled from a complete port of one 3D action game; lessons that only apply to that game's
engine are left out, and game addresses appear only as clearly labelled examples.

**"The framework"** in this skill means PSXRecomp itself: the recompiler and the runtime, the same for every game
(usually the `psxrecomp/` submodule). **"The game project"** means the per-game repo built on it: its config, hooks,
enhancements and release scripts. A framework bug can hit any game, and its fix goes into PSXRecomp, not the game.

The framework moves fast. Command names, config keys and debug commands below are the ones that existed when
this was written; check the framework's own docs (named below, all under `docs/` in the PSXRecomp repo) before
relying on any of them, and trust the code over this skill when they disagree.

## Before you start

1. Read the game project's own instruction files (`AGENTS.md`, `CLAUDE.md`, a scratchpad or handoff notes); the
   game project's rules beat this skill. The framework's `psxrecomp/CLAUDE.md` and `AGENTS.md` are the rules for
   *changing the framework*: keep their principles (faithful core, no stubs, no printf debugging, never edit
   generated code, fix broken tools), but their session checklist, phase gates ("never load a game"), required
   tools (a specific decompiler server, a browser assistant), the owner's machine paths and kill-by-image-name
   commands do not apply to a game project. For game work follow the framework's `docs/GAME_PROJECT_SETUP.md` and
   this skill.
2. Ask the user (do not guess) and record the answers in the project's notes. Most are scaffold prompts, so asking
   them first lets you run the scaffold non-interactively:
   - Which disc dump (region, serial, revision) and which BIOS they own. Never download either.
   - The project folder, and which framework fork and branch the submodule tracks (the scaffold defaults to the
     upstream repo's default branch).
   - Whether to include the launcher UI, setup wizard, netplay and CI; the player count (two-player modes need it).
   - Whether `generated/` is committed (the framework's bundled-release model) or stays local (this skill's
     default, see [references/legal.md](references/legal.md)).
   - Where framework fixes go: upstream PRs, a personal fork, or nowhere without approval.
   - Push and commit policy (commit only after their OK? push only when asked?) and the commit author identity.
   - Whether automated runs must be muted (assume yes), which savestate/memory-card folders are theirs, and which
     debug port you may use.
   - Which machine and OS builds the release, and whether other agents or sessions work in the same repo.
3. Before the scaffold, check that the framework clone has every nested submodule initialized at the pin you will
   use (the shared cores in particular): a missing one only fails at the first configure. See
   [references/pipeline.md](references/pipeline.md), "1. Scaffold".
4. Keep a running log (a gitignored scratchpad): baseline facts with how each was verified, findings tagged
   observed vs inferred, decisions, open questions, and a handoff section updated at the end of each session.
   Start it right after the scaffold: the scaffold refuses a target folder that already exists.

## Ground rules

These exist because breaking them cost real time on a real port. Read
[references/investigation.md](references/investigation.md) for the reasoning and examples.

- **Players bring their own disc and BIOS.** Never commit or publish disc images, BIOS files, files extracted from
  the disc, `generated/` code, decompiled code, analysis evidence bundles, runtime dumps, savestates or memory
  cards. Respect the framework licence (PolyForm Noncommercial). Details: [references/legal.md](references/legal.md).
- **Evidence over inference.** A claim cites an address plus an observation (a debug-server trace, a RAM read, a
  disassembly listing you produced). Everything else is an open question. Static analysis never counts as
  having observed execution.
- **Never edit generated code.** A wrong generated file means fixing the recompiler or the config.
- **Framework bugs get framework fixes** (with a test), sent where the user decided, never kept as per-game
  patches in the game repo. Per-game hooks are for enhancements, not for faking correctness.
- **Check the original before calling it a bug.** Many "port bugs" are the PS1 game's own behaviour.
- **Fix broken tools first.** A capture or probe that lies wastes more time than it saves.

## The pipeline (disc to playable build)

Follow the phases in order; each has a reference with commands, checks and traps.

1. **Probe and identity.** Scaffold the project with the framework's New Project Layout, probe the disc (identity,
   boot EXE, first-pass seeds), extract the filesystem for analysis, wrap the boot EXE as an ELF for your
   disassembler. Read [references/pipeline.md](references/pipeline.md). Music on CD audio tracks? Also
   [references/cd-audio.md](references/cd-audio.md).
2. **Understand the loader before generating.** Find how and where code overlays load (most 3D games have them;
   many are headerless). Load addresses come from the loader's code, never from guessing. If the overlay arena is
   a zero hole inside the boot EXE's text, set the overlay-region floor now, not later: otherwise all overlay code
   runs interpreted. Read [references/overlays.md](references/overlays.md).
   If the boot EXE is a small loader that unpacks compressed code, decode it at build time from the player's
   disc before anything else (overlays.md, "A loader boot EXE and packed game code").
3. **Generate and rebuild.** `generate` from the disc (it builds the emitters; pass `--bios` with the user's BIOS
   to get the retail BIOS backend), then `rebuild` (not a bare build: it stages pieces a plain build skips).
   [references/pipeline.md](references/pipeline.md).
4. **Boot smoke test.** Headless, muted, debug server on: the frame counter advances, a known game state is
   reached and holds, clean quit. Use `scripts/smoke_boot.py` (it can press buttons at given frames to get past
   long intros). Try both the HLE and the full LLE BIOS boot. Bound runs by frame (`--until-frame`) with a
   short `--seconds` safety limit; a build whose frame counter stops ends after `--stall-seconds` (20). Several
   builds can run at once: each run picks its own free debug port.
5. **Coverage.** Play into real gameplay and count native vs interpreted dispatches; chase interpreted hot spots
   (undeclared overlay entries, self-modifying code, recompiler gaps). [references/overlays.md](references/overlays.md).
6. **Differential testing against Beetle.** Same disc and BIOS on both, compare state writes, RAM and screens at
   milestones, frame-locked at the game EXE entry. For one spot, match Beetle's camera (eye and heading), not only
   the player's position, before calling a missing polygon a port bug.
   [references/differential-testing.md](references/differential-testing.md).
7. **Package and release.** Decide the model with the user (a build kit that builds from the player's disc, or a
   prebuilt executable), one `VERSION` file as the version source, a kit tested in a fresh folder the way a player builds it,
   audited archives with checksums. [references/packaging-release.md](references/packaging-release.md).
   RecompLauncher profile (`recomplauncher.json`): deliver its store page with it (4 screenshots, summary,
   description, feature checklist, every claim checked against the code).
   [references/store-listing.md](references/store-listing.md).

Before and after each fix, enhancement and framework move, a RAM equivalence check proves that the new build still
plays the game like the old one: a write-order gate from power-on, or RAM checkpoints from savestates
(`scripts/ram_checkpoints.py`). What it proves, how to make it deterministic and how to read a difference:
[references/ram-equivalence.md](references/ram-equivalence.md).

Game on more than one disc? Compare the discs, find the disc-change gate and test the swap on the port before the
first release, and make the build kit and setup wizard take every disc:
[references/multi-disc.md](references/multi-disc.md).

## Enhancements

Enhancements are per-game hooks on top of a faithful core. Start with the generic recipe for finding hook sites,
then the topic reference:

| Task | Read |
|---|---|
| Find where the game transforms, culls, packs and draws (any enhancement) | [references/hook-sites.md](references/hook-sites.md) |
| Widescreen (Hor+), black wedges or missing objects at the wide edges | [references/widescreen.md](references/widescreen.md) |
| Sub-pixel geometry (PGXP), wobble, face slivers, holes, depth buffer | [references/pgxp-geometry.md](references/pgxp-geometry.md) |
| 60 fps when the logic counts elapsed vblanks: let the game draw the in-betweens (try first) | [references/smooth-motion-replay.md](references/smooth-motion-replay.md) |
| 60 fps by letting elapsed-time logic run on every vblank, and finding what counts passes | [references/variable-step-60fps.md](references/variable-step-60fps.md) |
| 60 fps in-between frames from recorded geometry and their flicker/stretch bugs | [references/smooth-motion-60fps.md](references/smooth-motion-60fps.md) |
| Camera collision, draw distance, fog, level-of-detail swaps | [references/camera-and-draw-distance.md](references/camera-and-draw-distance.md) |
| Texture filtering, dithering, post shaders, movie (MDEC) filters | [references/image-quality.md](references/image-quality.md) |
| HD replacement pictures, menus and movies (private packs), upscaling without shimmer or invented detail | [references/hd-pictures-and-movies.md](references/hd-pictures-and-movies.md) |
| In-game menu, save states screen and launcher in the game's own style; settings rows that show the wrong value | [references/in-game-menus.md](references/in-game-menus.md) |
| Fast loading, analog input, deadzone, multitap (3+ players), late input read, VSync, latency | [references/input-latency-loading.md](references/input-latency-loading.md) |

Two habits hold for every enhancement:

- Keep the original reachable. Every enhancement has an off switch (player option or environment variable), and
  "Classic" (all off) must render like the original. That is how you and the playtester tell port bugs from
  game behaviour.
- Expect the game's decisions to be made on rounded, clamped, 4:3, 15-bit, 20 fps data. Change the data and every
  decision that reads it must change too. Most enhancement bugs are a decision you did not find yet.

## Testing with a human playtester

The slowest part of every fix is reproducing the bug. Set up the loop in
[references/playtest-loop.md](references/playtest-loop.md): bug reports with build, save, settings and steps;
savestates copied (never written in place); an all-levels save library to test every feature and fix on every
level; frame-exact routes; one-frame flash detection
(`scripts/flash_detect.py`); a flicker sweep of every level against Beetle; compare against Classic / 4:3 /
60 fps off and Beetle before calling it a port bug; before/after numbers with repeats; a test zip; commit only
after the playtester's OK; a plain-words fix log.
When only the player sees a bug, give them an A/B kit (one launcher script per switch) and record their own
session through the debug server (`scripts/live_poll.py`) instead of guessing from your runs.

Frame-rate and pacing numbers are easy to get wrong (debug polling, other processes, background compilation,
loads at boot instead of in-game, a window that catches a disc-streaming stall): read
[references/measuring-performance.md](references/measuring-performance.md) before any speed A/B. A feature that
changes what is drawn can move the game's tick by a vblank and make scripted runs diverge without changing gameplay:
[references/ram-equivalence.md](references/ram-equivalence.md) says how to tell.

## A second game on the same engine

Porting a finished port's features to a sibling game (sequel, prequel): find sites by pattern, re-derive each data
layout, re-measure cost, walk a feature-parity checklist, and move the framework pin (savestates, game-side work, RAM
diffs where interrupts land). Read
[references/sibling-ports.md](references/sibling-ports.md).

## Several agents or sessions

Give each task its own git worktree, build directory and debug port; never kill processes by image name; brief
subagents with the save, the settings, what is ruled out and what "done" means.
Read [references/multi-agent.md](references/multi-agent.md) before starting a second agent, and its
"Guarding pushes to a public repo" section before the first push to a public repo.

## Bundled scripts

Run each with `--help` first. All take paths and addresses as parameters; none contains game data.

| Script | Purpose |
|---|---|
| `scripts/extract_disc.py` | Extract the ISO9660 filesystem of a MODE2/2352 image; manifest with LBA, size, form, SHA-1; prints the boot EXE header. Run with `python -I`; output goes to a gitignored folder. |
| `scripts/psxexe_to_elf.py` | Wrap a PS-X EXE or a headerless overlay (`--raw --load ADDR`) as ELF32 MIPS for a disassembler; `--overlay FILE@ADDR` builds a per-phase RAM image and refuses to overwrite non-zero bytes. |
| `scripts/smoke_boot.py` | Headless, muted boot test over the debug server: `--watch` addresses, `--expect` values that must hold, `--press FRAME:BUTTONS`, sampling by frame; a stuck frame counter ends the run early; compound expects (`step=VALUE,count>=VALUE`), `--max-seconds` to wait longer on a loaded PC, `--quit-wait`. Separate liveness and goal verdicts in `result.json`; `--clean-quit`, and `--strict` for release tests. A port keeps a pinned copy and passes its game's values from a small wrapper; it never edits the copy. |
| `scripts/mips_xref.py` | No disassembler installed? Disassemble a range, find who builds an address (`lui`/`addiu`, `jal`, `$gp`-relative with `--gp`; KUSEG and KSEG0 forms), list call targets, score a headerless overlay's load base by its internal calls. |
| `scripts/ram_checkpoints.py` | Hash guest RAM and the scratchpad at fixed frames from a savestate with scheduled input, then compare two builds' runs (frame offsets reported apart from real differences). |
| `scripts/live_poll.py` | Record a playtester's own session: poll cheap debug commands once a second while they play, JSON lines out, stops after the game closes. |
| `scripts/flash_detect.py` | Find one-frame flashes in a folder of consecutive frames (burst captures or frames pulled from a video). |
| `scripts/audit_release.py` | Refuse a release zip, tar.gz or folder that holds disc images, BIOS files, saves, cards, generated code, private notes or account files; it also reads every file for a PS-X EXE header, a GitHub token or a local path with your user name, and warns on a path with another user's name near the kit root; `--manifest` checks it against the kit's allowlist. |
| `scripts/make_icon.py` | App icon (`.ico`/`.png`/`.svg`) drawn from plain shapes (no logo or cover art goes in): a seven-segment glyph in a reticle on a dark rounded square with glow and rim; writes a preview of every size. See packaging-release.md, "README art and the app icon". |

## What this skill does not cover yet

Audio (XA/SPU sync at 60 fps and under fast-forward), STR/MDEC decoding internals, identifying PsyQ library
functions by signature, some split-screen layouts, and player replays across builds. See
[references/gaps.md](references/gaps.md) for what is known and how to approach them carefully.
