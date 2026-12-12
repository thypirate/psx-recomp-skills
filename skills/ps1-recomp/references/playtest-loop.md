# Testing and triage with a human playtester

Agents cannot feel controls or judge "looks right"; a playtester cannot read traces. The loop below lets each do
their part. Agree on it with the user at the start; the specifics (folders, who commits, when to push) are theirs.
Framework docs: `docs/PLAYTEST_DIAGNOSTICS.md` (feedback bundles), `docs/PLAYER_REPLAYS.md`, `docs/MOD_SNAPSHOTS.md`,
`docs/memory-card-manager.md`.

## The loop

1. **Report.** Ask for: build (version or zip name), a savestate made just before the bug, settings (Classic/Smooth,
   PGXP, 60 fps, aspect, resolution), steps, seen vs expected, how often. A short recording at 60 fps (30 fps
   recordings drop every other picture, so one-frame flashes vanish), starting a second before the bug.
2. **Check the scene.** Load the savestate (or decode its thumbnail; thumbnails can be stale) and confirm it shows
   what the report describes before anyone works on it.
3. **Copy, never write in place.** Copy the player's cards and savestates into a scratch folder for each task. Never
   write, restamp or delete files in the player's save folders without asking; keep backups when they ask you to.
4. **Reproduce headless**, muted, with external pads blocked, on your own debug port, with a frame-exact route (a
   savestate load plus held input, the capture starting N vblanks after the load).
5. **Is it ours?** Compare with Classic / 4:3 / 60 fps off in the same build, then with Beetle or a real-hardware
   video for the base game. If the original does it, it is not a port bug: record it as original behaviour and,
   if wanted, as an optional fix.
6. **Isolate.** Turn features on one by one (PGXP, 60 fps, widescreen, depth test...). The first one that brings the
   bug back names the code to read. For a visual artifact, also render Classic at native resolution as the original
   reference (image-quality.md, "Is the artifact ours?").
7. **Fix** in a worktree (multi-agent.md), with a debug switch to toggle the fix in one build for A/B.
8. **Measure before/after** on the bug's route plus a fixed regression set of routes, repeated (report the median),
   and on an unchanged control build to know the noise.
9. **Test build.** A zip with a version suffix naming the fix, smoke-tested, handed to the playtester.
10. **Commit only after the playtester's OK** (if the user wants that rule), then update the plain-words fix log.
    Push only when asked; framework fork first.

## Savestates

- Numbering: a UI that counts slots from 1 while files count from 0 is common ("slot 3" = file `slot02`). Map the
  player's number to the file, then check the scene before briefing anyone. Saves from different BIOS setups
  (retail vs bundled open BIOS) may live in different folders.
- Compatibility stamp: savestates carry an execution cookie. In the version used here, a build with new hook sites or
  certain renderer changes could change it, and old states were refused or, worse, reported "loaded" and rendered
  black. For local tests you can restamp a copy by copying the stamp words from a fresh save of the new build; never
  ship that, never do it on the player's files without asking. Prefer a cookie that changes only when what a save
  holds changes (a framework fix one port made).
- Loading in a probe: send the load request, then wait until the savestate status reports a new generation with
  nothing pending and the last load OK, before reading anything. Read the game-state word and the level number
  right after the load and again after a few hundred frames; the game's own main-loop counter must advance and the
  debug server should report no dirty-RAM aborts. A screenshot taken in the first frames after a load can still
  show the previously presented frame; take the scene check a few frames later.
- Test loading after a cold LLE BIOS boot too, not only after HLE: a state made on one boot path should restore on
  the other (record the BIOS backend and thread scheduler the run log reports).
- Slot limits: the runtime may keep a fixed number of slots per save folder (12 in the version used here, files
  00-11, and the menu wraps). Check the capacity before a brief asks for more; use another memory-card / save folder
  for each batch beyond it.
- Frame-exact saves (for example "first gameplay frame"): accept a save only if its stored guest cycle falls
  between the cycles of the target frame and the next one; otherwise retry from an earlier checkpoint, clearing any
  held press first. Verify every save in a fresh process: game state, level, disc, 600 frames, a screenshot, and a
  checksum of the exported files.
- Keep a save library: one save per bug (just before it), a clean save at the start of each level, a list of what
  each slot shows. Do not overwrite a slot a bug still depends on.

### All-levels save library

Many users want every feature and fix tested on every level, not only where the bug was seen. Build an all-levels
savestate library as soon as the all-levels smoke passes (overlays.md, "Every level, automated"), and keep it
current:

- One save per campaign level (and per stage, where a level has several), plus the title and the first menu.
  Make each at the same well-defined point, for example the first guest frame of gameplay after the briefing or
  load state, so runs from different levels compare.
- Reuse the smoke harness route (menu save, write the requested-level variable, press through) to make the
  saves; verify each one in a fresh process (game state, level, disc, 600 frames, screenshot).
- Put a README with the library: an install step, the BIOS and boot backend used, a slot map (folder, UI slot,
  file slot, disc, level number, level name) and how to load a slot. Past the runtime's slot limit, use one
  save folder per batch, each with its own launcher or `--memcard-dir` line.
- Keep it separate from the player's own saves and never write the library in place; copy it into each task's
  build or scratch folder.
- When a build changes the compatibility stamp, remake or restamp the library (and say which) before the next
  test round, so no test is skipped because a save was refused. A framework pin move or a build flavour change
  (PGXP) can change it too: plan the library for it before the move (sibling-ports.md, "Framework pin and
  savestates").
- Test savestate loads the way the player makes them (in-game menu or hotkey, several in a row), not only at boot:
  one pacing bug appeared only after in-game loads (measuring-performance.md).
- Brief every test or fix agent with the library: which slots cover the levels the change touches, and a pass
  over all levels before the change goes to the playtester.
- For an all-levels A/B, load every slot on the old and the new build in one process per save folder and compare
  what the change could touch (debug-command counters, the game's own words), not screenshot bytes: two runs of the
  same build rarely give byte-identical frames after a load.
- Harness traps: the first launch of a fresh build copy compiles its BIOS module into `cache/` and can take over two
  minutes, so give it a longer startup timeout or warm the cache first. A launch that times out leaves the game
  running and holding its debug port: kill the process you started on any startup failure. The runtime starts in
  the executable's folder, so pass the save folder (`--memcard-dir`) and output paths as absolute paths.
- Replays: native replay files may desync on a build whose code changed. Block connected pads when playing them
  (a pad press can stop playback).

## A playtest kit

When the playtester should check many levels, hand over one folder: a copy of the build, the disc roster set up
(multi-disc games), the savestates (plus an overflow folder past the slot limit), one launcher script per disc or
save folder, and a slot map (UI slot = file slot + 1; what each shows). Add a short checklist of only what automation
cannot judge (looks, controls, audio, mission scripts, the natural disc change), each item with its disc and UI slot.

## Captures and detectors

- Burst-capture presented frames from a savestate (`present_shot` with a burst length), at a fixed internal
  resolution, with a hidden window. Label frame kinds in debug builds (game frame vs in-between).
- One-frame flash detector (`scripts/flash_detect.py`): a pixel that differs from both neighbours while the
  neighbours agree. Use a dark-only mode for holes and strips (texture shimmer on moving surfaces otherwise counts).
  Check what dark pixels are: a dark doorway is content.
- Recordings from the player: extract frames (ffmpeg, or PyAV + Pillow if ffmpeg is missing), crop the bug region
  into sheets, and look for periodic patterns (a period of 3 at 60 fps from a 20 fps game points at in-betweens).
  Phase correlation per region separates camera motion from geometry shaking.
- Capture tools can lie: one burst tool delivered an out-of-order frame periodically. Drop frames that differ
  strongly from both neighbours over the whole image before counting flashes, and fix the tool.
- Test tools must run with the player's settings. A probe that forced one setting by environment variable hid a bug
  where the in-between renderer read only that variable.
- Disk: bursts are ~1 GB each at high resolution; delete raw frames after measuring.

## Automated runs

- Muted: `SDL_AUDIO_DRIVER=dummy` (SDL3) and `SDL_AUDIODRIVER=dummy` (SDL2).
- No stray input: `SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=0` plus disabling the platform joystick backends (on Windows
  SDL3: `SDL_XINPUT_ENABLED=0 SDL_JOYSTICK_RAWINPUT=0 SDL_JOYSTICK_HIDAPI=0 SDL_JOYSTICK_WGI=0
  SDL_DIRECTINPUT_ENABLED=0 SDL_JOYSTICK_DIRECTINPUT=0 SDL_JOYSTICK_GAMEINPUT=0`). Runs made while a pad was in use may
  be contaminated; re-run them.
- Before trusting a run, check that the debug port you talk to belongs to the process you started (a stale headless
  run on the same port answers with a huge frame count or unknown commands).

## The plain-words fix log

Keep a local file (the user decides whether it is committed) with one entry per bug, fix and feature:

- **Seen**: what a player saw. **Why**: what the game or the port did to cause it. **Fix**: what changed (commit id).
- Sections for "looked like a bug, but the original does it" and "still open".
- A closing list of engine habits the bugs revealed (for example "decides on whole pixels", "assumes 4:3",
  "has no near clipping"). It is the best briefing for the next agent and for the next game on the same engine.

Ask the user whether they want it, and whether entries are added at fix time or at commit time.
