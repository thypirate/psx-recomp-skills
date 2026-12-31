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

- **Compare cost as CPU time per vblank**, with the in-between governor off and old and new runs interleaved or side by
  side. The number of drawn in-betweens is no measure of cost: the same build drew between 5 and 274 of about 280
  under changing load.
- **CPU time of the whole process is not frame time.** It adds up all threads, so 18 or 24 ms per vblank does not mean that
  a 16.7 ms budget is missed. One port was called too slow on that figure and held its full rate. To answer "does it
  hold 60?", report the guest rate, the share of in-betweens shown, and the time of the busiest thread.
- **CPU time per second of game** shows how much margin is left. Vblanks a second read 60 until the margin is gone, then drop
  with any other load on the machine. One spot used 84-92% of a thread: one run
  showed dips to 53-58 that did not come back in later runs.
- **Use the real renderer, per level.** A headless run with a full guest pace hid 36 vblanks a second in the player's window.
  Measure moments from the middle of a level or whole laps, not only the start.
- **Is the guest slow or the host?** Guest: more vblanks per logic step, in headless runs too. Read the guest profile
  (`gcp_ring`, always on in the version used) first: it names the guest code that uses the emulated time. On one port host
  samples pointed at the drawing code, while the guest profile showed an interrupt handler looping on corrupted data.
- **Find the hot guest function.** For host cost, sample the runtime's `g_psx_last_fn_entry` from another process
  (`ReadProcessMemory` on Windows, address from the symbol table): it names the recompiled function that runs, without a
  profiler or a special build.
- **The library's VSync loop costs host time.** Declare it in `NATIVE_IDLE_WAIT_SITES` early in the project: it changes the
  savestate header, so a library made before it has to be converted or remade.
- **An optimisation flag: build the same source twice**, with only the flag different. Then compare game-state
  traces (every logic pass of the game) and the CPU time per second of game at the slowest spots, one copy at a time,
  A and B alternating. On one port link-time optimisation lowered the mean by 7-15%, but the worst seconds by only
  0-9 points. Report both: the worst second decides whether the margin holds.
- **Check that the state loaded** before you read a figure. A refused savestate measures the boot screens.
- **Measure a race or level start on a warm process.** The first seconds after a launch add the runtime's own start-up
  work (about 20 ms per vblank on one port). Reload the savestate in the running game and measure from there.

- **Two builds side by side.** On a busy machine run A and B at the same time, from the same savestate, and compare
  CPU time (or cycles) **per picture**. Both then meet the same load. Refreshes per second follow what else the
  machine does; this figure hardly does. Repeat in turns and take the middle value.
- **Speed switches of the framework.** `PSX_DIRECT_GUEST_MEMORY`, `PSX_NATIVE_STATIC_CALLS` and
  `PSX_NATIVE_TAIL_CHAINS` gave 6 to 7 % less CPU time per picture on one port. They are part of the savestate format:
  decide before you make the library. They need generated code, so a setup build without it must leave them off.
- **Check that the switch is on.** A rebuild can wipe the CMake cache, and the "fast" build then is the normal one.
  Read `CMakeCache.txt` before you compare.
- **Compiled code is charged less than the console needs** (`PSX_NATIVE_CPU_SPANS`, on by default). A game without a
  fixed rate then shows more pictures than on Beetle in heavy scenes. That is not a fault of the port; decide with the
  user, before the savestate library.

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
- **Gate every run in the script, and retry disturbed runs.** A pace script that waits for a quiet machine before each
  run (retry every few seconds, give up after a set time, never kill anything), watches for foreign game processes
  during the run (by image path, without polling the debug server), and marks a run disturbed and re-runs it (up to a
  few tries) gave clean results with several agents on one host. Log every check and every dropped run.
- **Keep the gate's lists current.** Match every executable name the game ships under, not only the development
  build's: a playtest kit's setup launcher and release executable have other names, and a gate that knows only
  the development name misses a kit game running beside the measurement. A steady user application that uses about
  one core all the time needs an allow-list entry (ask the user which), or the gate waits until it gives up.
- **Background compilation.** A fresh build compiles overlay code at run time for its first runs. On one port a
  single-run A/B (41 vs 60 pictures a second) blamed a missing file, while both builds were still compiling that
  disc's code. Repeated, alternating runs showed no difference. Warm or restore the same compile cache before each run,
  alternate A and B, and repeat each setup several times. A sweep with parallel workers, each in its own build copy:
  merge the workers' overlay caches into every copy first, or each worker compiles in the background on its own.
- **Windows power throttling.** Windows throttled hidden-window game runs (efficiency mode, EcoQoS) on one host.
  Opt the process out from the harness (`SetProcessInformation` with `ProcessPowerThrottling`, execution-speed
  throttling off).
- **VSync on in a hidden window** capped runs at 34-35 pictures a second on one host; the same build made 59-60 with it
  off. Measure hidden runs with VSync off, and VSync itself only in a visible window.
- Freeze reports and single long hitches seen only while several game instances run at once are host contention,
  not bugs: rerun the run alone before you log one. This covers timing only. A script step that times out under load
  usually has a race of its own (playtest-loop.md, "A menu step that times out"). To test under contention on purpose without disturbing other
  sessions, run two busy loops and pin them and the game to the same two CPUs (an affinity mask).
- **Name what starves the game before you call it a hang.** Games stood still for 1 to 4 s and wrote freeze reports. Sample
  once a second: idle CPU, the CPU time and state of the game's main thread, and process starts. A main thread that is
  `Ready` (it wants to run and gets no core) while idle CPU is near 0 is a full machine, not a game fault. A list of
  the top programs did not explain it: bursts of 50-100 very short `git` processes a second did, started by an
  editor that watched dozens of repositories, each start scanned by the virus scanner. Log starts with the parent
  process, not only CPU use.
- Headless modes are not real-time measurements: one version's `--headless` used the software rasterizer at about
  a third of real time (pipeline.md, "4. Boot smoke test"); do not read its rate as a slowdown. Measure pacing in a
  visible or hidden window (`--hidden-window`), not headless.
- **A removed startup hold moves "frame after N seconds".** A build that drops a few seconds of startup work
  reaches more frames in the same wall time (170-210 more in 10 s on one port). Never compare the frame reached
  after a fixed time across such builds; anchor to guest frames.

## Test the player's path

Harness shortcuts hide bugs. Before you hand over a performance fix, test what the player does:

- **In-game savestate loads, not only loads at boot.** A 60 fps pacing governor got stuck after loads made from the
  in-game menu or hotkey, and most levels then showed 20 pictures a second. Every test that loaded a savestate at boot
  passed. Test several loads in a row, across levels and discs.
- **A visible window on the player's display.** Hidden and visible windows can pace differently. Ask the user for
  their display (resolution, refresh rate, variable refresh, windowed or fullscreen) and test as close to it as
  you can.
- **The player's settings,** not environment-variable overrides that a player never sets.

## Read a drop before blaming a commit

- **The window length changes the number.** A route that reaches in-level CD streaming includes a stretch where the
  game makes no new frames while the drive reads (about 1.6 s on one level). The same build and route read 54
  pictures a second over a 20 s window and 58.4 over 10 s. Two copies of one perf tool had different built-in
  windows (10 s and 20 s), so a new feature looked like a regression. Put the window in the tool's output, and keep
  one copy of the tool.
- **Split the window.** Report each half (or one read in the middle) and the count of holds by length (how many
  frames were shown for 3, 4, 5... vblanks). A stall shows as one bad half and a few long holds; a steady cost moves
  both halves.
- **Rerun a known result first.** Before you blame a build for a speed change, rerun a test whose result you got
  earlier the same day. On one evening every hidden-window run on a host was held at about 34 pictures a second, the
  old builds too, where the same test had read 60 in the morning. Print the rate of every second, not only the
  lowest: a rate that is the same in every second points at the host, a dip in a few seconds at the game.
  Comparisons made in that same host state still hold when the measure is per second of game.
- **Compare against an older build** on the same route, window and machine state before blaming a commit. Build the
  older commits in detached worktrees (`git worktree add --detach <dir> <commit>`, then initialize the framework's
  submodules there) and bisect. In the case above the build from before the feature read the same over
  10 s windows (58.3-58.4 on both): no regression.
- A stall that the original game has (the drive streaming in a level) is not a port bug: compare with Classic or the
  reference emulator, and leave it unless the user wants a loading change (input-latency-loading.md).

## Report

Per level, setup and run: vblanks a second, pictures a second, skipped in-betweens, input-to-swap percentiles and
frame-period p95 and maximum, and the window length. Several interleaved runs per setup. List the runs you dropped and
why.
