# Input, latency, VSync and loading

Framework docs: `docs/CONTROLLER_MODE.md`, `docs/NATIVE_PERIPHERALS.md`, `docs/PLAYER_SETTINGS.md`,
`docs/LOAD_TIME_ZERO.md` (read its prior-attempt ledger before trying anything for loads), `docs/disc-speed.md`,
`docs/HOST_WALL_TIME_RINGS.md`, `docs/RENDER_THREAD.md`.

## Controllers

- A DualShock powers up in **digital** mode. Many games read analog sticks only if the pad is already analog and never
  switch it themselves; then the stick acts as an 8-way D-pad. Lock the emulated pad to analog (controller mode config)
  if the game supports analog; check the pad mode the game sees (`pad_status`).
- Use a radial deadzone (around 20% fixed stick drift on common pads) applied to sticks and to any stick-to-D-pad fold.
- Map full physical travel to the full PS1 range; a mapping that reaches only ~70% makes characters walk instead of run.
- Button masks are active low (`0xFFFF` = nothing pressed). In the debug protocol `set_input` took buttons as a hex
  string and stayed in effect until `clear_input` in the version used here; check yours.
- Some games already use the right stick for something (moving the character); a right-stick camera mod then fights
  the game. Check with the mod off first.
- Connected physical pads feed input into hidden or headless test runs on some platforms. Block them in automated
  runs (SDL hints: disallow background joystick events and disable the joystick backends; see playtest-loop.md).

- Button remapping UI: synthetic key events do not update SDL's held-key snapshot, so test remaps with an SDL
  virtual gamepad and a keyboard-state fixture against the production input objects, and assert the active-low pad
  word. Keep ImGui widget IDs stable (changing labels lose focus). On a controller, a tap binds and a
  hold-and-release cancels. Warn when a binding overlaps a runtime shortcut, chords included.

## Latency and VSync

- Model the pipeline before tuning: emulate frame N, pace to wall clock, re-read the pad late (low-latency input),
  present N. The fresh pad state lands in N+1, so pad-to-swap lag is about one frame period plus the time blocked in
  the swap. Measure with the runtime's latency ring and video info (`latency`, `video_info`).
- Driver VSync plus the runtime's own pacer can miss vblanks and add a swap block of several ms. On one port VSync off
  with the runtime pacer held exactly 60 fps with ~7 ms less lag (cost: possible tearing; adaptive or VRR modes exist).
- Presenting every vblank (60 fps in-betweens) exposes the driver's frame queue (2-3 frames on some Windows GL
  drivers): limit frames in flight.
- Hidden and visible windows can pace differently; confirm with a visible window. Compare at equal internal
  resolution.

## Loading

- A faster emulated CD drive is not free: many games time streaming, audio or state machines against the drive.
  On one port 2x/4x drive speed made loads slower and 6x+ hung the load. Test every load type before shipping.
- Host turbo during loads (run the emulated machine as fast as the host can while a load is in progress, guest timing
  unchanged) is safe because the game sees the same frames. The generic load detector may miss loads that play
  audio from the disc meanwhile; a game-specific predicate (a state word that is set only while loading, plus CD busy)
  covers them. Measure wall time and guest frames before and after; guest frames must not change.
- Phases inside a "load" (text typing animation, the actual read) may need separate signals; a state shared with
  gameplay cannot be accelerated blindly.
