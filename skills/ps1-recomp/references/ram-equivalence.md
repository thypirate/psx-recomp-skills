# RAM equivalence: does the new build still play the game the same way?

Beetle tells you whether the port matches the console (differential-testing.md). A cheaper question comes up after
every fix, enhancement and framework move: does the new build play the game exactly like the old one? Answer it with
the native runtime alone, by comparing guest RAM.

## What it proves, and what it does not

- **Proves**: for these starts, these inputs and these frames, the two builds left the guest in the same state. A
  change meant to be presentation only (widescreen, PGXP, 60 fps in-betweens, filters, launcher, a framework render
  fix) must pass, or differ only through render cost as "Read a difference" below explains. A pass also shows the
  enhancement's off switch really turns it off (mod off == build without the mod).
- **Does not prove**: anything about frames, inputs, levels or options you did not run; that the picture is right
  (compare images for that); that the game matches the console (Beetle); that code you never reached is safe.
  Hook-site coverage from Release traces sees only dispatch targets and block leaders: 47 of 68 hook sites showed no
  hit on one port, including one whose effect the gate did detect. Report "no hit" as unconfirmed, not unreached.
- A feature that changes **what the emulated GPU draws** (a moved camera, full models instead of simpler ones, the
  aspect ratio) is not host-only: with it on, the game's frame tick can move by a vblank and the runs diverge. Judge
  it as "Render-only features that move the tick" below says, and require only its off state to match exactly.
- A **gameplay** change (a camera wall margin, a mouse-aim mod that is on) should fail, and the failure should name
  the code that writes differently. An enhancement that is on in the shipped profile may differ there by design;
  it must still match in the profile where it is off.

## Two ways to build it

**A. Write-order gate from power-on** (thorough, slower). Both builds boot, replay one input schedule, and compare a
per-frame fingerprint of every write.

1. *Prove determinism first.* Run one build several times on the same frame-anchored input schedule and compare a
   per-frame fingerprint from the debug server (one framework version had a `frame_fingerprint` ring: hashes and
   counts of RAM, scratchpad and device-register writes, plus guest cycles; it works in Release builds with the
   debug server on). On one port 3 sequential and 3 parallel runs matched over about 6,100 frames.
2. *Compare.* Same game-entry frame: compare writes in order from power-on. Different entry frame (a different BIOS
   phase): compare frame by frame from game entry. A locate mode that re-runs with recording and names the first
   differing write (address, value, PC, return address) turns a failure into a lead. Exit codes: identical, differs,
   run failed.
3. Cost: 11 scenarios took 6-11 minutes per profile with BASE and NEW in parallel.

**B. RAM checkpoints from a savestate** (quick, per level). Both builds load the same savestate, get the same input
at the same frames, pause at fixed frames, and hash main RAM and the scratchpad. One port compared every enhancement
this way: module on, module off and a build without the module, at fixed frames on five levels, plus screenshots and
in-between images, and later all 21 levels. `scripts/ram_checkpoints.py` does the RAM part: `run` once per build,
then `compare`. With the savestate library (playtest-loop.md) this covers every level in minutes.

## Make it deterministic

- **Start**: power-on with a fresh, empty memory-card folder per run, or one savestate copied into each run's own
  folder. With a full card one title screen asked "not enough space, continue?" with No preselected; the scripted
  Cross picked No, and the probe still reported "identical" because only boot and title were compared.
- **Anchor frames to the guest, never to the wall clock.** Count frames from process start, game entry or the load,
  as the debug server's counter gives them. A frame number taken when a poll happened to see a state change varies
  from run to run (by a few frames on one test), and every checkpoint then differs.
- **Line up traces by the game's own clock.** A trace that a debug command starts begins at a frame that depends on
  host timing. Compare two builds' traces only on the passes whose game clock both have. Check the length too: a
  wait in the test script with a wall-time limit cut every trace on one port to 120-180 passes, where 900 were
  expected. The headless software renderer at 4x was slower than real time. A hidden window with the real renderer,
  and waits in chunks, gave the full count.
- **Input**: a frame-anchored schedule (`frame pad [hold [lx ly rx ry]]`; active-low pad word; axes 0-255 with 128 at
  centre), sent while the host is paused at that frame. Both builds need the same schedule parser. Block physical
  pads (playtest-loop.md, "Automated runs").
- **Input after a savestate load**: in the fork's `PSX_INPUT_SCHEDULE` (differential-testing.md), frame 0 is the
  first cycle-watch hit. After the load, pause at an exact frame and arm a cycle watch (`cyc_watch`) on a function
  the game runs once per frame; the schedule starts at the next hit, so it lands on the same frame in every run.
- **Options pinned**: run each build from a private staged copy with one common options file, so a build folder's
  own settings cannot leak in. Use two profiles: *faithful* (every enhancement off) and *shipped* (player defaults).
  Name every option and its value in the report.
- **Compile cache**: a cold and a warm run-time compile cache diverged a few frames after game entry on one framework
  version (compiled code charged different memory timing than the interpreter; investigation.md, "Framework fixes";
  fixed there, and a later check found live compiled and interpreted code charging the same cycles).
  Restore the same cache before each run, or turn background compilation off, and re-run any pair whose cache grew.
  A "run-time compile cache kept growing" error on both builds of a freshly staged pair is first-run compile churn,
  not a difference: rerun only those scenarios (one gate took a `--scenario` option); they then compare normally.
  For a quick build-against-build check, share one overlay cache: run both from one folder and swap only the
  executable. Two folders with different cache histories differed in 1-16 bytes of timing state on one port.
- **Assert checkpoints, not only equality**: the game state or level you expect at a frame, a RAM value after an
  action (`ram16@addr = value`: health after damage, an item after a pickup). Fail fast when the guest frame stops or
  game entry is not reached in time. Routes are brittle (a turn of 12-15 frames reached a pickup; 10, 11 and 16+
  missed): record frame counts in the schedule header.
- **Memory cards**: compare the card images after shutdown. A deliberate one-byte fault in card saving matched all
  3,100 frame fingerprints and was caught only by the card diff.
- **List coverage**: write which scenarios, levels, frames and options each run covered, and which hook sites were
  seen to run. A pass is only as wide as that list.

- **Halt before reading RAM.** A determinism check must stop emulation at an exact frame before reading (debug
  pause plus step; `PSX_X_DEBUG_PAUSE=1` in one version). Reading a game paused by its own pause menu while the
  emulator runs compares different moments: music streaming and timers keep moving. One 60 fps on/off check found
  7.5 KB of differences that way, and none once both runs were halted at the same frame (six runs, one of them with
  an 8 ms host stall every frame).
- **On/off checks without a frame ring.** Drive a frame-exact input schedule anchored on the game's frame end, and
  run an off-against-off control for the noise floor before reading an on-against-off difference.

## Read a difference before calling it a regression

- **Frame offset.** A host pause can land a frame late, and one frame of game time changes thousands of words. On one
  port a build without the module differed only where the harness pressed or captured one frame late; another run
  stopped at frame 601 instead of 600. Record the frame each checkpoint really stopped at, and treat unequal frames as
  "re-run", not as a difference. Exact pausing (the runtime or a mod stopping the host at vblank N) removes it.
  For a one-off RAM identity check without the checkpoint script, pause both builds on the same exact vblank
  before you dump, and dump main against main the same way: those differences are the noise floor. On one
  framework version the pause and step commands needed `PSX_X_DEBUG_PAUSE=1`; then load the save, pause, step N
  frames and dump RAM or take native screenshots, and both builds stop on the same frame. Build the base in the same
  tree as the change: a base built in another tree, with no code change, differed in 17 bytes of the BIOS's
  exception register save area (the interrupt landing points below).
  **Run at least three times per configuration.** A save loaded while the game runs lands on one of a few distinct
  outcomes, so two identical samples prove nothing: on one port two runs of each setup matched each other and
  differed across setups (1,263 words in one level), and more runs showed that difference was run-to-run noise. Compare
  the spread within each setup with the difference across setups; only a difference no setup shows on its own
  counts. The same holds for compiled against interpreted code (overlays.md, "Proving that a hot PC runs native").
- **Timers.** Render work changes how long the GPU and DMA take, and a game can read that time through hardware
  timers. On one port a shipped-profile widescreen change differed from main only in render-side state (primitive
  pool, ordering tables, render counters) and a controller serial timer baseline; no serial timeout was taken and
  the pad buffer matched in every snapshot. Name each differing word, show the gameplay-side words (pad buffer,
  player state, mission script) match, and say so in the report. Exclude a word from the hash only after that.
- **Render-only features that move the tick.** The emulated GPU and DMA take time in proportion to what is drawn. A
  feature that changes the picture (camera collision moves the eye, full models replace simpler ones) changes that
  cost, and a game that waits for a vblank count can then run its fixed-rate tick one vblank earlier or later. From
  there a scripted route diverges: on one port a scripted firefight was lost with camera collision off and survived
  with it on. That alone does not mean the feature changes gameplay. Tell the two apart:
  1. **Control**: an existing render-only setting (4:3 against 16:9) shifts the tick the same way on the same route.
  2. **Measure-only mode**: a debug mode that runs every hook and computes the result but does not write it.
     Measure-only against off isolates the cost of the hooks from the effect of the change.
  3. **Matched ticks**: record per game tick the player's position and the gameplay data the change could touch
     (there: the player's collision face list), match the two runs by tick and position, and compare on matched
     ticks. Equal data on matched ticks means the feature changed timing, not rules.
  Off must still equal a build without the feature exactly. Make verdicts with deterministic checkpoint runs (exact
  pauses at fixed frames): a tool that pauses or reads every vblank changes timing itself.
- **Random numbers.** Not seen on these ports, but expect it in games that seed or step a generator from a timer,
  from the pad or once per drawn object: one timing or render-count difference then spreads into AI and effects.
  Find the generator's state word, check whether it is the first word to differ, and trace what fed it.
- **Interrupt landing points.** A framework move can change where in the instruction stream an interrupt is taken
  by a few instructions. On one bump the RAM of 48 of 72 checkpoints was identical, and every difference sat in
  words that record where an interrupt landed: the BIOS kernel's register save area, a hardware-timer copy, and
  spin counters of wait loops. The game state matched in all of them, and a cold boot showed the same pattern.
  Sort differing words by area (kernel save area, timers, wait-loop counters vs game globals and heap) and check a
  cold boot before calling the move unfaithful. Differences in game globals still need the steps above.
  New hook sites alone can do the same with their option off: the hooked code runs a little differently, so an
  interrupt lands elsewhere. One option-off build differed from main only in a few interrupt-context words and in
  bytes of GPU packets still in flight. Compare such a run to main-vs-main runs at the same frame, and confirm
  the game state converges at a later frame (it was identical again there).
- **Heap addresses** belong to one fixture savestate, not to the game; an allocation-order change moves them.
- **Lead from the first difference**: the earliest frame and the first differing write (address, value, PC, return
  address) name the code. The 64 KB blocks that differ tell you the region (stack, game globals, heap, overlay).
- **Prove the gate with controls**: a host-only change (60 fps in-betweens) must pass; a gameplay change must fail
  and locate the code; a debugger write on NEW only must be caught at the next checkpoint. Run BASE against itself
  too.

- **Steer.** Recorded input with turns, from several states, found faults that straight runs did not show
  (smooth-motion-replay.md, "Proof").

## Prove the unit test too

A plugin's unit test can pass because it checks nothing. Plant faults: change one operator, limit or address in a copy
of the source, run the test, and expect it to fail. Do that for each rule in the file.

- On one port the first test caught 17 of 33 planted faults. Rewritten with expected values worked out **by hand**, it
  caught all 53.
- A planted fault that no test catches is a missing test or a line that does nothing. Find out which.

## When to run it

- **Every enhancement**, before the playtester sees it: module on vs off vs a build without the module, at least in
  the faithful profile, on the levels the change touches and then on all levels.
- **Every framework move**, before and after: same game commit, old pin vs new pin. A pin move can change the
  savestate ABI tag or codegen hash, and the runtime refuses older savestates (`abi_tag=...(want ...)` or
  `codegen_hash` in the log). Then compare from power-on routes, re-save the fixtures on the new runtime in a new
  folder, or stage header-patched copies (rewrite only the ABI field, payload byte-identical) for diagnostics only.
  Report a refusal as a result, not a pass.
- **Before a release**, on the release commit against the previous release.
- Never quote such runs as performance numbers (measuring-performance.md).
