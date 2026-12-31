# Input, latency, VSync and loading

Framework docs: `docs/CONTROLLER_MODE.md`, `docs/NATIVE_PERIPHERALS.md`, `docs/PLAYER_SETTINGS.md`,
`docs/LOAD_TIME_ZERO.md` (read its prior-attempt ledger before trying anything for loads), `docs/disc-speed.md`,
`docs/HOST_WALL_TIME_RINGS.md`, `docs/RENDER_THREAD.md`.

## Controllers

- A DualShock powers up in **digital** mode. Many games read analog sticks only if the pad is already analog and never
  switch it themselves; then the stick acts as an 8-way D-pad. Lock the emulated pad to analog (controller mode config)
  if the game supports analog; check the pad mode the game sees (`pad_status`).
  Test the stick at the very start of a level with a fresh process: on one port a playtester found the stick dead
  there, though automated runs (which send D-pad input) never showed it. In the version used here the fix was
  config only (a `[controller]` block: analog default mode, locked).
- Use a radial deadzone (around 20% fixed stick drift on common pads) applied to sticks and to any stick-to-D-pad fold.
  A 10% default let a worn stick that rests just off centre walk the player.
- Map full physical travel to the full PS1 range; a mapping that reaches only ~70% makes characters walk instead of run.
- Button masks are active low (`0xFFFF` = nothing pressed). In the debug protocol `set_input` took buttons as a hex
  string and stayed in effect until `clear_input` in the version used here; check yours.
- Some games already use the right stick for something (moving the character); a right-stick camera mod then fights
  the game. Check with the mod off first.
- Connected physical pads feed input into hidden or headless test runs on some platforms. Block them in automated
  runs (SDL hints: disallow background joystick events and disable the joystick backends; see playtest-loop.md).

- **Per-type control layouts.** A game may reload its whole control table when the pad's device type changes,
  and for analog types the table holds stick byte indexes instead of button masks. Probe each pad type live (debug
  `press` with a pad type and stick values) and read the table again. In the version used here the debug server
  selected only digital, DualShock and JogCon, not neGcon, so a game's neGcon path stayed code-only.
- **Analog pedals for a racer.** If the game already drives with DualShock analog (left stick steers, right stick
  up/down for throttle and brake), present a DualShock and map the host triggers onto that right-stick axis with a
  title pad transform (`psx_mod_set_pad_transform`), only while a host gamepad drives the pad. The game's own
  handling, including its smaller steering angle at speed, stays; buttons keep full throttle and brake. Small dead
  zones (about 10% on the triggers) keep the rest position at zero. Keep "original" (plain digital pad) as an
  option. The default controller map also sends the triggers as L2 and R2: drop those bits while a trigger is a pedal,
  or every brake press also changes the camera or the gear.

- **Read the game's analog path before you change it:** dead zone, number of steps, and what its ghost or replay format can
  hold. One racer stores one byte per step (steering and one pedal). A transform that produces combinations outside that
  format makes ghosts drift. Test the transform, the recorder and the player together over all inputs.
- **The D-pad may be dead in analog mode.** For a step in which only the D-pad steers, set that pad back to digital in the
  game's own flag, after the game's pad reader has run.
- **Or keep the pad digital and answer "analog" for one part.** Some games ask "is this pad analog?" at each use, and
  then ignore the D-pad and buttons. Leave the pad digital, answer yes only at the question for steering or pedals,
  feed the stick to the game's own curve routine, and put back the button bits that the analog path skips. The control
  used last stays in charge.
- **Shortcuts against game buttons.** A game that acts when Select goes **down** also changes the view on Select + L3.
  Hold the press back and send it on release, or not at all after a shortcut.
- **Which buffer?** The interrupt fills a raw pad buffer and the game reads its own copy. Change the one the game
  reads, after it was copied.
- **Multitap.** More than two players needs three settings: the player count, `MAX_PLAYERS` of 5 or more in the CMake (below
  that the multitap is compiled out, without a message), and `multitap_port`. The tap is plugged in whenever the
  player count asks for it, even with one pad, and made its pads plain digital. Choose the port so that player 1 stays off
  the tap and keeps analog and vibration. `multitap_analog` is off at run time unless the config or a plugin sets it, although
  its documented default says otherwise. Decide all this before you make a savestate library: the pad layout is part of a
  state. Then test with as many pads as the game allows, and with one.
- **Vibration behind a multitap** is not carried by the framework in the version used. Let the game compute its motor values
  and send them with `psx_mod_set_host_rumble`.
- **Test input for several pads.** `set_input` on the host layer is a virtual gamepad with triggers for player 1 only. For
  the others use controller sources in a test build. In port 2 a pad made by a debug press unplugs when the press ends, and
  many games pause on a missing pad: a rate measured then reads 0. Keep one long empty press running.
- **After any change to pad handling,** load the whole savestate library once as a keyboard-only player and check that each
  scene runs on. On one port 27 of 64 states loaded with a dead pad, because the state was saved while the pad was in its
  config mode (fixed on the fork thypirate/psxrecomp).

- **Mouse aim** (opt-in mod on one port, later ported to its sibling game; the framework side is on the fork
  thypirate/psxrecomp, branch `main`): add the mouse's motion to the game's own aim angles at the
  places the game updates them (one for aiming, one for walking), once per game update. Carry the leftover fraction
  so rounding loses no motion; drop motion older than a few game frames (8 on that port), so a stall never becomes a
  jump. A mode switch that takes the game a few frames (pressing the aim button: about 5 frames of walking code still
  running) must hold the motion for the first aiming update instead of dropping it: a flick right after the press
  arrived at about 60% before that fix. Save motion not yet applied in savestates (an optional mod snapshot
  provider; it kept the savestate stamp, playtest-loop.md "Savestates"). Keep it off by default. Gate a test on the
  aim code being called, not on the game's aim-mode word: on the sibling port some level openings set the walking
  mode before the aim code first ran.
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
- A state value used by more than one thing (one game used the same asynchronous-overlay-load state before the
  level-intro movie and when opening the pause menu) can be told apart by what sits under it on the game's own state
  stack. Read the stack in both cases before keying the predicate on it.
- **Expect a small gain.** On a sibling port the same rules took a new-game load from 7.2 s to about 6.4 s (432 guest
  frames both ways). All of it came from the black, silent waits before the briefing (a data load and an overlay
  load before the intro movie, about 0.4 s each). The briefing plays sound from about its 18th frame, so the silence
  rule below held the turbo off for the whole briefing read; a level retry was held off the same way. Turbo frames
  were host-bound (about 75 a second). Report the gain per load type, and say so if it is small, rather than
  loosening the sound rule.
- **In-level streaming is a separate decision.** Some games read the disc during play (a stall of about 1.6 s in one
  level, where the game makes no new frames). Speeding that up changes how the level feels; treat it as its own
  feature, ask the user, and keep it out of the mission-load predicate.
- **Present on the wall clock during host turbo.** A turbo that presented one in every N guest frames made a loading
  bar move in jumps (6-9 pictures in a 2.8 s load, gaps of 340-650 ms). Presenting once per wall-clock frame period
  instead, and letting presented turbo frames skip the wall pacer, showed every game frame of the bar with no longer
  load (fork thypirate/psxrecomp, branch `main`, at the time of writing). Headless runs may return
  before the present path, so an equivalence gate cannot see this change; test it with a window.
- **A title predicate does not bypass the silence rule.** One racer plays a faint loop through its whole track
  loading screen (peak about -18 dBFS once the menu music fades), so with a correct load predicate not one frame
  counted as silent and the load took as long as before. In that framework version an uncapped multiplier (0) also
  left the host audio sink off; a capped one (8) is the safer title choice. The user dropped fast loading rather
  than cut that sound short: ask before changing the gate.
- **Turbo and sound.** Running the host fast does not change guest audio (the SPU output per guest frame was identical
  with and without turbo), but the host's audio sink drops what plays during turbo. One game started its briefing
  music while the drive was still busy, so the speed-up swallowed the music's start and it jumped in late and quiet.
  Fix that kept the original feel: start a requested speed-up only after about 500 ms of silence (queued output
  included), and keep audible output queued instead of discarding it (the fork branch above has it). That load
  then took about as long as at normal speed (4.2 s, against 2.9-3.5 s with the old turbo), which the user accepted. A host-side fade was tried and dropped because the user wanted the original behaviour: ask
  the user which they want before shaping audio. Earlier turbo-vs-normal audio differences on that port came from
  wall-clock button presses in the test, not from turbo.
