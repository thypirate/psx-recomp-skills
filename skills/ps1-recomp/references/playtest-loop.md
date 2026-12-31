# Testing and triage with a human playtester

Agents cannot feel controls or judge "looks right"; a playtester cannot read traces. The loop below lets each do
their part. Agree on it with the user at the start; the specifics (folders, who commits, when to push) are theirs.
Framework docs: `docs/PLAYTEST_DIAGNOSTICS.md` (feedback bundles), `docs/PLAYER_REPLAYS.md`, `docs/MOD_SNAPSHOTS.md`,
`docs/memory-card-manager.md`.

## The loop

1. **Report.** Ask for: build (version or zip name), a savestate made just before the bug, settings (Classic/Smooth,
   PGXP, 60 fps, aspect, resolution), steps, seen vs expected, how often. A short recording at 60 fps (30 fps
   recordings drop every other picture, so one-frame flashes vanish), starting a second before the bug.
   No save given? Look in the kit's save folders for files newer than the kit: a save the player made while
   playing is often the best repro, even when it overwrote a library slot. Copy it out before anything else runs.
2. **Check the scene.** Load the savestate (or decode its thumbnail; thumbnails can be stale) and confirm it shows
   what the report describes before anyone works on it.
3. **Copy, never write in place.** Copy the player's cards and savestates into a scratch folder for each task. Never
   write, restamp or delete files in the player's save folders without asking; keep backups when they ask you to.
4. **Reproduce headless**, muted, with external pads blocked, on your own debug port, with a frame-exact route (a
   savestate load plus held input, the capture starting N vblanks after the load). For a 60 fps bug use a hidden
   window instead: a headless run presents nothing and draws no in-betweens.
5. **Is it ours?** Compare with Classic / 4:3 / 60 fps off in the same build, then with Beetle or a real-hardware
   video for the base game. If the original does it, it is not a port bug: record it as original behaviour and,
   if wanted, as an optional fix. For flicker, compare flash series, not single pictures ("Is it the original?
   Compare flash series with Beetle" below).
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
  holds changes (a framework fix one port made). On a later framework version, a build that only added
  `mod_instruction_sites` kept the stamp, and the save library still loaded: check before you remake anything. Hook
  sites plus an optional mod snapshot provider (a mod's own section in the savestate) also kept the codegen hash, ABI
  tag and layout cookie.
- Read the stamp from the header. In one framework version the `.pst` header was 9 little-endian 32-bit words:
  magic, format version, BIOS checksum, entry PC, codegen hash, ABI tag, codegen version, section count, layout
  cookie. Compare the header of a fresh save of the new build with an old save. All equal: the old saves load. Only
  the codegen hash and ABI tag (words 4 and 5, counted from 0) differ: a restamp passes the load gate. Anything else
  differs: remake. Across an ABI bump that changed emulation (for example CPU load timing), remake even when a
  restamp would load: the payload still holds the old timing state.
- Loading in a probe: send the load request, then wait until the savestate status reports a new generation with
  nothing pending and the last load OK, before reading anything. Read the game-state word and the level number
  right after the load and again after a few hundred frames; the game's own main-loop counter must advance and the
  debug server should report no dirty-RAM aborts. A screenshot taken in the first frames after a load can still
  show the previously presented frame; take the scene check a few frames later.
- Save and load requests run at the next frame boundary after the host pause is released (`host_pause` off), not
  while paused. For a repeatable frame, pause at an exact frame, send the request, then release.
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
  build or scratch folder. A verify pass writes too (one save script's `--verify-only` wrote screenshots into the
  library): run it on a copy, and split the levels over two processes on two ports to halve the time.
- When a build changes the compatibility stamp, remake or restamp the library (and say which) before the next
  test round, so no test is skipped because a save was refused. Check before you remake: make one fresh save on the
  new build and compare its header words with a library save ("Read the stamp from the header" above). All equal:
  reuse the library as it is, verified on the new build (about a minute, against about 45 minutes for a remake on
  one port). A framework pin move or a build flavour change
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
  minutes, so give it a longer startup timeout or warm the cache first. A probe that kills the game during that
  compile leaves only a `.tmp` module, so the next start compiles again. The compile child does finish, but it prints a
  line to the dead game's pipe just before the rename; that print fails and ends it. Warm each build once with a long
  timeout before smoke tests and timing runs (pipeline.md, "Warm up a fresh build"). A kit build made without the
  retail BIOS, started with `--bios <retail>`, compiled the retail BIOS on first start (minutes) and smoke tests
  timed out: test such a build with the open BIOS file it ships, and look for its saves in the open-BIOS save
  folder, not the retail one. With an empty overlay cache, the first load
  of a big level compiles its overlays and can block the debug server for more than 5 s: give verify runs a longer
  per-frame timeout or one retry. A launch that times out leaves the game
  running and holding its debug port: kill the process you started on any startup failure. The runtime starts in
  the executable's folder, so pass the save folder (`--memcard-dir`), the input schedule (`PSX_INPUT_SCHEDULE`) and
  output paths as absolute paths; relative ones resolve against the build folder and fail. A relative `present_shot`
  file path failed silently that way: no error, no file.
- **A menu step that times out now and then is a race in the script until proven otherwise.** One port's save
  script lost 3 of 21 disc prompts in one run and 3 of 7 title waits in another. Both were first put down to a
  busy machine and re-run. The real causes were the two races below; with both fixed, 17 of 17 saves passed first
  try, with four runs at once. Read the frame at which each step was accepted: a title "found" at frame 622 when the
  intro ends near frame 1,800 is the bug. Then compare the old and the new script with a short probe (5-8 starts
  each, same load on the machine) before you blame the host, the build or your change.
  - *A state word that already holds the wanted value.* A menu sub-state of 0 meant "title screen", but the word is
    also 0 before the overlay sets it up. Wait for the state in between first (here the intro movie), then for the
    one you want.
  - *A write that must land on one exact frame.* The menu cleared the requested-level word on the frame it entered
    the load state, and opened the disc prompt only if the new value was there on that same frame. A script that
    polled the running game was 1-3 frames late and opened the prompt in 1 of 5 runs. Pause the guest, step it one
    frame at a time until the state changes, write, then continue (`PSX_X_DEBUG_PAUSE=1` and the debug server's
    `pause`, `step` and `continue` in one framework version): 8 of 8. Release the pause in a `finally` block.
  - With no races left, the saves can be split over four processes, each with its own build copy and port.
- Watch a run through the debug server, not its log: the runtime's redirected stdout is buffered, so a line such as
  the savestate's `LOADED` reaches the log file only at exit. Read the frame counter with the `frame` command; in one
  runtime version `ping` carried no frame field. A `PSX_LOAD_SLOT` load happens at boot, so that counter counts
  from boot and "600 frames after the load" is frame 600.
- Replays: native replay files may desync on a build whose code changed. Block connected pads when playing them
  (a pad press can stop playback).

- **One save folder per run.** `--memcard-dir` gives each run its own savestate folder: parallel runs and sets of slots
  past the limit do not clash.
- **In 3D menus write the position, do not time presses.** A menu that is driven like a level (steer to a door or a disc)
  gives another result each run with timed buttons; setting the position or the index is repeatable.
- **Everything on, everywhere.** After each new feature run all levels with all options at their heaviest together, for a
  minute each. One hang needed 60 fps, the widest view and a nearly full draw buffer at once.
- **Hidden entries.** Before driving menus for a save library, look for unlock bytes that gate list entries (one
  racer had a "track sets" count). Poking the unlock at the main menu reaches all content without playing through;
  the saves then carry the unlock, so say so in the library README.
- **The game's own cheats first.** Look for a table of short codes next to texts such as "level select". Entering a
  code is a normal route; RAM writes can leave the game in a state it never has.
- **Enemies that only a script wakes:** call the game's own record activator from a hook (`psx_mod_call_guest`) and
  make a savestate.
- **A practice mode starts in play at once.** It gives a clean sample where a level start passes through movies. Look
  at a picture with every measurement.
- **Two-player menus** often appear only with a second pad connected: connect port 2 through the debug server before
  the main menu, and again in the verify process before loading a two-player save.
- **One library per build flavour.** A PGXP build flavour and the 8 MB RAM mode change what a save holds: the whole
  library has to be remade, and 8 MB saves load only in 8 MB mode. Keep each library in its own folder named after
  the flavour, and point each kit launcher at the matching one.

## A playtest kit

When the playtester should check many levels, hand over one folder: a copy of the build, the disc roster set up
(multi-disc games), the savestates (plus an overflow folder past the slot limit), one launcher script per disc or
save folder, and a slot map (UI slot = file slot + 1; what each shows). Add a short checklist of only what automation
cannot judge (looks, controls, audio, mission scripts, the natural disc change), each item with its disc and UI slot.

To test a mod option the way the player sets it (in the launcher, not by environment variable), write the
launcher's saved option file before the run. In one framework version that was `mods/state.toml` beside the
executable: `[[feature]]` tables with `package_id`, `id` and `enabled`, values under `[feature.values]`. Restore it
to its empty form (only `format_version = 2` there) before you hand the kit over, or the player starts with your
test options.

**A kit to finish the game from a later level** (the player has played the first part and wants the rest):

- Start from the build players run (the release executable), not a dev build, so the test covers what ships.
- Its `game.toml` disc roster holds absolute paths from the machine and folder it was built in, which may be gone
  (a deleted release worktree): point them at the disc copies that exist.
- Make saves on that executable for the remaining levels only, with the open BIOS it ships if it has no retail
  BIOS backend (the saves land in the open-BIOS save folder), and verify each in a fresh process.
- One launcher starts straight in the first level: `PSX_LOAD_SLOT=<file slot>` (0-based) with `--no-launcher`, the
  disc that level needs and `--memcard-dir` set to the kit's play folder. Add a launcher that boots the same disc
  for loading any later slot from the menu (after a crash), and one per overflow save folder.
- Ship two copies of the saves: a play folder the launchers use (it also takes the player's memory card and own
  savestates) and a clean `library/` to copy back from.
- Before handing it over, run the main launcher's command line (hidden window, muted, debug port) on a copy of the
  play folder and read the game's level, state and disc words.

**A kit with every level** (the player picks any level, in any order):

- Before a first release, make it from the release workflow's dry-run kit (packaging-release.md, "Test the kit the CI
  made, too"), built from the real disc the way a player builds it. The player's last test then covers what ships.
- Two launchers are enough: "new game", and "pick a level", which asks for a number (or takes it as its first
  argument) and sets the save folder, `PSX_LOAD_SLOT` and the disc from it. The player never counts slots.
- Print the level list with the mission names the game shows. Check each name against that level's briefing
  screenshot; internal level names and their order are easy to mismatch.
- Let the launcher pass extra arguments on to the game. A script can then test every number the way the player
  starts it, with `--headless-opengl --debug-port <port>` added: read the state, level and disc words, wait about 90
  frames, read them again, quit. 41 levels of two games took 45 s in four lanes.
- Also check the number list without starting anything: parse the launcher and compare each number's folder, slot
  and printed name with the library's index, for every number at once.
- Judge "it runs on" by the game's logic steps per guest frame, not by what happened inside a wall-time limit. A
  headless run at the default 4x internal resolution rendered in software so slowly that 3 of 76 starts failed for
  the test's time limit alone; at 1x all 76 passed (pipeline.md, "4. Boot smoke test").
- Run that test on a copy of the kit, above all once the player has used it: each start writes memory cards into the
  save folder.
- The graphical launcher writes its settings and disc choice into the game folder the first time it opens. After
  testing it, put the folder back as it was: list the folder before and after the test starts, and remove only what
  they added (settings, input and key files, the run report, memory cards and save markers in the save folders).
- Check every claim in the kit's README against the game itself. One kit said a battle pauses without enough
  controllers, copied from older notes; the game kept running and the other cars stood still.
- To put a newly merged fix into a kit the player already uses, replace only the executable and keep their saves,
  recordings and settings. A fix in the port's own source may leave the savestate stamp unchanged: try the old saves
  on the new build, in a copy, before you remake them (20 of 20 loaded on one port).
- When the player asks whether a fix is in their kit, compare the commit the kit was built from with the fix's
  commit (`git merge-base --is-ancestor`). Write the build commit into the kit's README for that.

Before you hand a kit over, strip what a build folder collects while you test: the runtime's overlay capture file
(`overlay_captures.json.d` in one version, which holds game code as base64) and the `cache/` folder. The player's
first run rebuilds both.

Kits, test folders and analysis worktrees pile up (several GB each). List them for the user now and then and delete
only with their OK. Keep any folder a running agent still copies from (its build, layout or saves) until that agent
has finished.

### A/B kits for one bug

When a bug is intermittent or only the playtester sees it, give them switches instead of one build per guess:

- Put every fix and every suspect feature behind its own environment variable (or debug command), read once at
  start. One build then serves every variant.
- Ship one launcher script per variant, named for what it changes: "A - feature on, fix on", "B - fix off
  (before)", "C - feature off (original)", "D - launcher (change any option)", then more letters as suspects come
  up ("E - vsync on"). Keep the scripts in the kit root, pointing at the kit's own save folder.
- Ask which letters show the bug, not "is it fixed". "Only in A and B" (feature on, fix on or off) eliminated the
  window size, the fix itself and the original game in one answer; "A and B the same" proved a fix did nothing
  the player could see, although the detector said it halved the flash count.
- When an answer rules something out, say so and drop that line of work; do not keep tuning a fix the player
  cannot see.
- Some variants need a variable set to an empty value (for example "no post shader"). A batch `set X=` and a
  PowerShell `$env:X = ''` both delete the variable, so the game falls back to its default. Start the game from a
  small PowerShell launcher that builds a `System.Diagnostics.ProcessStartInfo` and fills
  `EnvironmentVariables[name] = value`: an empty value then reaches the game. Each letter's `.cmd` calls the
  launcher with its own list of `NAME=value` pairs.

## Recording the playtester's own session

Your own runs can differ from the player's (window, resolution, display rate, GPU load, pads, how they move). When
the player sees a bug that your captures do not show, record what their run does instead of guessing:

1. Add a kit script that starts the same variant with the debug server on (`PSX_DEBUG_SERVER=1`) on a port no other
   tool uses (`--debug-port`).
2. Before they play, start a poller in the background (`scripts/live_poll.py`): once a second it asks the debug
   server for cheap counters (frame, game state, level, the provider's per-vblank trace and pacing counters) and
   appends JSON lines; it waits for the game to appear and stops on its own a while after the game closes. Ask only
   for commands that return quickly; never screenshots or bursts during the player's run (they slow the game and
   change what you are measuring).
3. Ask the player to play to the bug, note roughly when they saw it (seconds after loading), and close the game.
4. Read the timeline: per second, how many game frames, in-betweens, late or held vblanks, and whether the counts
   change when they saw the bug.

What it settled once: the player's session showed a perfect game-frame / in-between cadence for 50 seconds with
no late vblank, so the remaining flicker had to be in the picture content, not in pacing or presentation. A
step-back fix aimed at pacing was correct but could not be what they saw.

A per-vblank trace in the provider is worth adding early: one letter per vblank (new game frame, which in-between,
late, held past the hold, no pair, wrong area, cut, screen without 3D, render failed) plus the in-between index and
hold, in a ring buffer read by a debug command. It costs nothing and answers "what did the screen show" for any run.

## Frame-exact clips for the player

You cannot watch motion; the player can. When a detector and the player disagree, render the same route frame by
frame (paused stepping, one present per step, with the provider's trace letter recorded for each step) with the
feature on and off, encode both as 60 fps clips, and ask the player whether the clip shows the bug. Yes: it is in
the frames, so find it there with them pointing at the spot. No: it happens after the frames (presentation,
display, post-processing on their machine).

## Is it the original? Compare flash series with Beetle

A flicker report on a moving surface (terrain under the player, a far floor) cannot be settled from a few
screenshots: both the port and the original change many pixels each frame. Compare the flicker as a series:

1. Drive the same route on both: a Beetle run from New Game (or a memory-card save) to the spot, and the port from
   a library save at the same spot, in Classic at native resolution. Anchor both at the first gameplay frame.
2. Capture every frame of a fixed window on both (see differential-testing.md for frame-exact Beetle captures).
3. Run the flash detector on a crop of the reported region and keep the count per frame as a series.
4. Correlate the two series and list the worst frames of each. One port found a correlation of 0.82 and the same
   worst frames on both: the flicker was the original's.
5. Then measure flashes per game frame on the port with each feature off in turn (vertex correction, 60 fps,
   depth, widescreen, post shader, near clip, filtering). Equal ratios with each feature on and off mean no port
   feature adds the flicker. Also look for a period of 3 (in-betweens of a 20 fps game).
6. Encode both runs as 60 fps clips and ask the player whether they show what they saw. The finding covers only
   the route you ran; if the player's spot is unknown, say so.

The original's cause is often the PS1 itself: affine texturing and whole-pixel vertices make terrain triangles swim
and pop as the camera moves.

### A flicker sweep over every level

To find flicker before players report it (walls, ceilings, ground, windows), sweep the whole game once. One port
found three 60 fps-only bugs this way in 21 levels, each fixed by its own agent afterwards.

1. **Views.** From each level save, a few static views (camera still, player idle). Run each on the port at 60 fps,
   on the port with in-betweens off (20 fps on a 20 fps game), and on Beetle with the camera matched
   (differential-testing.md, "Spot compares"; within 0.4 degrees there).
2. **Metric.** Per pixel over a fixed window, count flips that return (A, B, A). Keep only pixels with 3 or more
   flips, inside a 2x2 opening (drops single noisy pixels), and stop the window at a scene cut. Count on every
   present, cropping a strip if full frames cost too much: sampling every third present hid flashes that only the
   in-betweens had. Switch the in-between governor off and record each burst's vblank span (smooth-motion-60fps.md,
   "Testing").
3. **Classify.** Also on Beetle: original. Port at 60 fps only: an in-between bug. At 20 fps too: a port bug in the
   game frames. A switch that turns in-betweens off in the same run separates the scene's own animation from
   in-between dropouts.
4. **Widescreen margins.** Beetle has no widescreen: check the margins against the port at the same width with
   in-betweens off.
5. **Exclude** views whose content changes on its own (alarm and disco lights, an opening camera slide, a level on
   a moving vehicle, a view the game does not let stand idle) and list them as not measured.
6. **Repeat.** Flip counts are noisy: one configuration gave 4,826 and 7,524 in two runs. Repeat every bisect step.

7. **Beyond flicker.** The same matched views answer more questions in one pass: lighting and brightness, shadows,
   fog, particle speed (rain, snow) and water animation (differential-testing.md, "Beetle as an image oracle"). Run
   lighting as its own agent on its own ports: it needs option toggles on every level. Level starts often have no
   weather or water at all; scan for mid-level spots and make spot saves there.

A later sweep of another port found its one port bug, thin diagonal HUD lines shimmering at 60 fps, by comparing
in-between frames against game frames on a still scene (smooth-motion-60fps.md, "Draw lines as the renderer draws
them"). Every other difference came from player options or was the original's.

Keep each finding's spot save and evidence images for the fix agent. The spot save may not show the sweep's view:
re-read the camera heading after loading it and steer to the sweep's heading (differential-testing.md).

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
- Real-time bursts change the run they record: writing images makes the host late, so the provider skips
  in-betweens and the burst shows a cadence the player never sees. Use bursts for content, the live trace for
  cadence.
- A flash detector also counts real motion: a door frame close to the camera that moves 190 px per game frame
  lands, in a correct in-between, where neither neighbour has it. Before calling a flash a bug, dump the corners
  there: interpolated from both frames on the normal path means motion, not error.
- Before calling a dark or flashing frame a 60 fps bug, run the same input at 20 fps and on Beetle and compare the
  series. Detectors also trip on camera shake, gunfire and rotors; a real in-between bug shows as A-B-A across
  single presents (a present that differs from both neighbours while they agree).
- **Find holes with a loud colour.** In a temporary build, fill the frame with magenta before the scene is drawn and
  count the pixels that stay magenta. The same trick proves that geometry you drop was out of view: paint it instead
  of dropping it. Paint only while the list is sent and restore the colour after it: games copy a packet's colour
  to its neighbours, and those then count as false hits.
- After a savestate load, the first few frames shown were drawn before the save (about 5 on one port): compare later ones.
- To test an effect that depends on the place (tyre marks belong to the piece of road they start on), make it at the
  spot under test, not at the start line.
- In one framework version the runtime's present-image ring stayed empty with an OpenGL hidden window: use
  `present_shot` bursts there.
- Render-path check: force the in-between's blend factor to 1 (a debug command) and compare it with the next game
  frame. Pixel-equal means both renderers draw the same (shading, depth, masks, post-processing); any difference
  is a renderer mismatch to fix first. Alpha 1 also tells a rule mismatch from motion: the two in-betweens and the
  game frame after them then show the same moment, so a region that changes among those three presents has a
  rendering-rule bug, not motion.
- The car, room or sky may change brightness by itself (lights passing a moving vehicle). Measure the frames'
  mean brightness over time before blaming the port for "flicker" there, and test in the phase the player saw.
- On Windows Git Bash, a POSIX path (`/c/...`) passed inside an environment variable or a debug-command argument is
  not converted, and the game's `fopen` fails silently. Pass `C:/...` paths to the game.

## Automated runs

- Muted: `SDL_AUDIO_DRIVER=dummy` (SDL3) and `SDL_AUDIODRIVER=dummy` (SDL2).
- No stray input: `SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=0` plus disabling the platform joystick backends (on Windows
  SDL3: `SDL_XINPUT_ENABLED=0 SDL_JOYSTICK_RAWINPUT=0 SDL_JOYSTICK_HIDAPI=0 SDL_JOYSTICK_WGI=0
  SDL_DIRECTINPUT_ENABLED=0 SDL_JOYSTICK_DIRECTINPUT=0 SDL_JOYSTICK_GAMEINPUT=0
  SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT=0x0001/0x0001`; the last one hides pads that get past the driver switches,
  such as a Steam Controller). Runs made while a pad was in use may
  be contaminated; re-run them.
- **A run in the player's own folder uses the player's memory cards.** One boot test left a few new bytes in an empty card:
  the game had written to the card's write-test frame (frame 63), and no save was touched. Give tests their own cards. If
  they must run in that folder, hash the cards before and after, and compare the directory frames when they differ.
- Send `quit` once, without the retry loop the other commands use. A client that retries every failed call kept
  calling a game that had already closed, and each try waited for its timeout: minutes per test start.
- Before trusting a run, check that the debug port you talk to belongs to the process you started (a stale headless
  run on the same port answers with a huge frame count or unknown commands). A run whose runtime was slow to start
  can leave a process bound to its port after the script gives up: give parallel runs distinct ports and look for
  leftovers after any failed run.
- Many short debug-server connections from parallel drivers ran Windows out of socket buffers (`WinError 10055`).
  Keep to about three drivers at a time, or reuse one connection where the runtime allows it.
- A sweep's "clean" for a bug that shows on some frames can be timing luck: one 4:3 view read clean in a sweep and
  showed the bug in a deterministic burst later. Before you clear a mode, rerun it deterministically (savestate,
  input route from the load, `present_shot` burst at a fixed vblank after the load).
- Host hotkeys (a performance display, a menu key) can be tested in a window that has no focus: on Windows, post a
  `WM_KEYDOWN` / `WM_KEYUP` pair with the key's scan code in `lParam` to the game window; SDL3 handled them as key
  presses on one port. `present_shot` captures include the host's on-screen display, `screenshot` (VRAM) does not.

## The plain-words fix log

Keep a local file (the user decides whether it is committed) with one entry per bug, fix and feature:

- **Seen**: what a player saw. **Why**: what the game or the port did to cause it. **Fix**: what changed (commit id).
- Sections for "looked like a bug, but the original does it" and "still open".
- A closing list of engine habits the bugs revealed (for example "decides on whole pixels", "assumes 4:3",
  "has no near clipping"). It is the best briefing for the next agent and for the next game on the same engine.

Ask the user whether they want it, and whether entries are added at fix time or at commit time.
