# Measuring frame rate and pacing

"Does this feature slow the game?" and "is this build faster?" are easy to answer wrongly. Each trap below gave a
wrong conclusion on a real port before it was found. Framework docs: `docs/HOST_WALL_TIME_RINGS.md`,
`docs/RENDER_THREAD.md`, `docs/FRAME_RATE.md`.

## Measure the right thing

- Report the **guest rate** (vblanks per second; must stay at the console's rate, about 59.94 for NTSC) separately
  from the **picture rate** (presented pictures per second). A game can run at full speed and still show 20 pictures
  a second when in-between frames are skipped, or show 60 pictures while the game itself runs slow.
- **Find the slack first.** The runtime's performance diagnostics (`PSX_RUNTIME_PERF_DIAG=1` at the time of writing)
  print guest work time and pacer (idle) time per second. Pacer time near 0 means the emulation thread has no slack,
  whatever the presentation does. In one heavy level emulation already used about 95% of each vblank with 60 fps off.
- **Profile from inside the runtime.** Time each phase of a present inside the runtime: CPU timestamps plus GPU
  timestamp queries per phase, read back many presents later so the readback never stalls. Gaps between calls of a
  presentation provider, measured from outside, include the provider itself: on one port such gaps blamed 4-5 ms on
  the runtime, while the runtime's own share was about 0.1 ms.
- Frame-period maxima in scripted runs include harness pauses (screenshot writes, RAM hashes, burst captures). Note
  the frames where the harness acted, and read p95 next to the maximum.

## Keep the measurement from changing the result

- Polling the debug server once a second slowed one game (44-47 pictures a second polled, 56-60 unpolled). Read
  counters only at the start and end of a measuring window. Know which counters reset when read.
- Two processes of one build started at the same instant can refuse to start, because both write the same settings
  file. Stagger launches by a few seconds.

## Keep the machine quiet

- Other agents' game runs and builds on the same host invalidate timing. In one sweep under another agent's load,
  even the feature-off runs fell to 47-53 vblanks a second. Check that the machine is quiet (no other game
  executables, low CPU load) before **each** run, not once per batch: short-lived compiler processes slip past a
  check made only at the start. Re-run outliers.
- Steady background load (an editor, a music player) can be part of the baseline if the user agrees and it stays
  steady. Record it with the results.
- **Background compilation.** A fresh build compiles overlay code at run time for its first runs. On one port a
  single-run A/B (41 vs 60 pictures a second) blamed a missing file, while both builds were still compiling that
  disc's code. Repeated, alternating runs showed no difference. Warm or restore the same compile cache before each run,
  alternate A and B, and repeat each setup several times.

## Test the player's path

Harness shortcuts hide bugs. Before you hand over a performance fix, test what the player does:

- **In-game savestate loads, not only loads at boot.** A 60 fps pacing governor got stuck after loads made from the
  in-game menu or hotkey, and most levels then showed 20 pictures a second. Every test that loaded a savestate at boot
  passed. Test several loads in a row, across levels and discs.
- **A visible window on the player's display.** Hidden and visible windows can pace differently. Ask the user for
  their display (resolution, refresh rate, variable refresh, windowed or fullscreen) and test as close to it as
  you can.
- **The player's settings,** not environment-variable overrides that a player never sets.

## Report

Per level, setup and run: vblanks a second, pictures a second, skipped in-betweens, input-to-swap percentiles and
frame-period p95 and maximum. Several interleaved runs per setup. List the runs you dropped and why.
