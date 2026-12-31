# Differential testing against the Beetle reference

PSXRecomp runs the recompiled game (`psx-runtime`, default TCP 4370) and the Beetle PSX reference (`psx-beetle`,
default 4380) as two independent processes with the same JSON debug protocol. A tool written against one works
against the other by switching ports. Framework docs: `docs/TCP_COMMANDS.md`, `docs/beetle-macos.md`,
`docs/beetle-linux.md` (and the `docs/beetle_*.patch` hooks), `docs/TESTING.md`, `docs/PARITY_CAMPAIGN.md`.

## Rules

- Two processes, never one with both backends; do not share input in lockstep (they desync and every press lands on
  a different screen). Drive each to its own milestone and compare by querying both ports.
- Do not fall back to another emulator for "what the hardware does". Where Beetle lacks visibility, add a hook.
- Beetle is a reference, not hardware. When native and Beetle differ in a timing model (CD drive, spin-up), don't
  change the framework on Beetle's say-so; real-hardware evidence decides.

## Setting up Beetle

- Build per the framework's Beetle doc for your OS, apply the `beetle_*.patch` hooks, build `psx-beetle`.
- Apply the hook patches in the order the framework doc's loop uses, not alphabetical order. With mingw the
  STATIC_LINKING archive comes out named `.dll`; copy it to the archive name the runtime build expects. A Beetle
  checkout shared by several ports can vanish under one of them: give each port its own patched copy and check the
  link target before building.
- **A missing Beetle checkout stays hidden.** The `psx-beetle` built from it earlier keeps running, and the runtime's
  CMake file only adds the target when `libmednafen_psx.a` exists: without it, configure succeeds and prints one
  status line ("skipping psx-beetle"). On two ports the link had pointed to an empty, then missing folder for two
  weeks. If the target is unknown, check the link first.
- **A second copy from a sibling port** needs no download: clone its Beetle folder locally
  (`git clone -c core.autocrlf=false <sibling copy> <new copy>`), check out the commit the framework doc names, and set
  `origin` back to the public URL. A clone does not carry uncommitted edits, so apply the hook patches again. Take
  them from git (`git -C <framework> show HEAD:docs/<patch> | git -C <new copy> apply -`): on Windows the checked-out
  patch files can have CRLF line ends. Then compare the patched files with the sibling's, ignoring line ends.
- **Save your own Beetle edits as a patch file** outside the Beetle folder, and name the file in the project's notes.
  One port's opt-in switch (report another CD controller version) was an uncommitted edit in the shared checkout. It
  was lost with it, and could be rewritten only because the notes gave the file, the command and the values.
- To run Beetle without a window set `SDL_VIDEODRIVER=dummy` and `SDL_RENDER_DRIVER=software`. With the first alone it
  stopped at start on one port (`SDL_CreateRenderer failed`).
- Beetle picks its BIOS by file name and region; without the expected name it may silently boot its own OpenBIOS.
  Copy the user's BIOS under the name it expects into a gitignored folder, and check its log for the BIOS hash.
- Some protocol details differ: Beetle may ignore `quit` (stop the process you started, by its PID), its `ping`
  may carry different fields, write-trace entries may lack the old value or report BIOS writes as KSEG1 addresses.
  Note these in the project's instructions as you find them.

## Levels of comparison

1. **State sequence** (cheap, robust): the same state-based input rules on both (for example "press Cross every
   4 s while state = title"), log the game-state word over time. Both should pass through the same states in the
   same order. Time differences of seconds are expected at this level.
   Give the native run an empty memory-card folder. The runtime's default folder fills up with saves from test
   runs; on one port the game then stopped on its "memory card full, continue anyway?" prompt, the input rules
   kept pressing Cross on the default "No", and the native run never left the title while Beetle (with its own
   card) reached gameplay. Look at the native screenshots before reading a state-sequence mismatch as a bug.
2. **End-of-run RAM**: code ranges should be identical (allocation-order pointers aside); data, BSS, heap and stack
   differ with timing. Count differing words per region rather than diffing raw.
3. **Frame-locked write traces** (no input): arm write traces on a few state words in the first frames on both, run
   unpaced, dump after N frames. A faithful recompile writes the same values from the same PCs in the same order.
4. **Input-locked** runs: the same pad schedule on both, frames counted from an anchor (below), then compare state
   writes, RAM and screenshots at the same relative frame.

Screenshots: compare at the same relative frame and size. A pixel score between captures of different widths or
moments is noise. Native `screenshot` captures VRAM; capture both the same way.

## Frame-lock at the game EXE entry

Native and Beetle reach the game at different frames because the BIOS shell and CD timing differ (one port measured
power-on to shell entry cycle-exact on both, then the native side reached the game EXE entry about 200 frames
earlier, all from the CD drive model). So:

- Use the game EXE's entry PC (from its header) as the anchor on both sides (a cycle/PC watch, `cyc_watch*`), and
  count every later frame relative to it. Within the game phase the two ran within about 2% on that port.
- A frame-anchored input schedule (a file of `frame mask duration` lines read by both backends) makes routes
  repeatable. Upstream may not have one; the fork https://github.com/thypirate/psxrecomp (branch `main`) added it as `PSX_INPUT_SCHEDULE`. If yours
  lacks it, build it as a framework feature rather than polling `set_input` from a script.
- Expect remaining offsets from menus that accept input only after a movie or a timer: a press can land on a frame
  one side ignores. Schedule presses after the input window opens, or repeat them.

## CD timing differences worth knowing

- The drive's controller version (the `Test` command's date/version reply) can change how the BIOS shell boots
  (an extra ReadTOC on later versions). A reference that reports a later controller than the BIOS's own console
  takes a different path; known intentional differences may already be listed in the framework's trace-diff tool.
- Status bits after a seek matter. A port's intro movie was skipped and the title ignored the pad because the native
  drive model reported "reading" right after a seek; the game took it as the stream starting, retried for about 290
  frames, and gave up in a broken state. The differential CD command log (same commands, same parameters, different
  status) found it; the fix was the faithful standby status in the framework.
- Log the CD command sequence on both sides and diff it before blaming the game code.
- **Seek time.** A drive model whose seeks take no travel time makes data read from far away arrive early. On one
  port a level's opening voice line (XA) started about 0.5 s early and the scripted intro ran ahead with it; Beetle
  delivered the line's first data sector 30 vblanks later. The framework fix models Beetle's `CalcSeekTime`
  distance terms on reads after a `Setloc` (`ReadN`/`ReadS`) and on `SeekL`/`SeekP`. It changes long-seek timing in
  every game on that framework, so run each sibling's equivalence gate at the next pin move.
- **How the game times a stream.** A game may end an XA line by counting the data and null-sector INT1s in its CD
  ready callback and sending `Pause` past an end count, not by an end-of-file flag or a timer. Compare that counter
  per vblank against Beetle, not per game frame: a game frame can take a different number of vblanks on each side.
- **Savestate loads hide drive timing.** A framework's load boost capped CD read delays for 180 vblanks after a
  savestate load on one version, so comparisons from level saves could not show the seek bug. Test drive timing from
  a cold boot.

- **Seek after a pause.** A drive model that answers too fast after `Pause` let one game take the header of the wrong
  sector when a scene was skipped: the wrong scene played and the hero stood in a dark room. A savestate made after
  such a fault looks valid, so check this before you make a library.

## Check XA sound against the disc

You can prove the sound path without a console: take the port's CD input samples and find them in your own decode of
the disc.

1. Get file, channel and sectors from the drive's sector history. Do not guess them.
2. Decode each sector by its own coding byte: a channel can change between stereo and mono.
3. Apply the runtime's resampling rule and the game's CD volume matrix. Without the matrix nothing matches; a constant
   ratio between both sides is the sign.
4. Search for blocks of the capture in the result. The match must be exact.

Not every sound is XA: music can come from the SPU. The fork (thypirate/psxrecomp) resampled XA in a straight line
until PR 36; since then it uses the console's filter.

## Differences of OpenBIOS

A game that works with a retail BIOS can fail with OpenBIOS. Test both before a release: boot, a new game, saving, a
race or level start.

- Its `atoi` and `strtol` read letters after a number as digits. Text tables came out wrong, and one game started
  another race. Fixed in the fork (thypirate/psxrecomp, PR 70); older OpenBIOS savestates are then refused.
- Its pad code waits with short counted loops, which a raised CPU speed ends too early (smooth-motion-replay.md, "When
  to open the fast mode").

## Beetle as an image oracle

- **Frame-exact captures.** Keep one connection open and send each `ping` and `screenshot` as a pair in one write
  (one JSON line each), then read both replies. The `ping` reply stamps the screenshot with its frame. A new
  connection per command lets frames pass between the two. (The native runtime may take only one command per
  connection; check your version.) A side that cannot pause at a chosen frame (the Beetle build on one port):
  capture every frame in real time with its frame number, and pair the two series by frame number afterwards.
- **Per-frame RAM timelines from Beetle.** Its debug server answered about one command per frame in one version.
  For a value per vblank, read one RAM block per poll that holds both the value and a guest vblank counter, and key
  each sample on that counter, not on the poll.
- **Inputs and writes.** The stock `psx-beetle` in the version used here drove pad 1 only and had no RAM write
  command, so a two-player route or a menu shortcut could not run on it. A scratch build that patched two of its
  sources (a pad-2 setter and a byte write) and relinked took about a minute. Keep such a build outside the
  framework tree and say in the report that the oracle was patched. In one version Beetle's `set_input` took the
  buttons as a hex string while its `press` took an integer mask and an exact count of vblanks; check the `ok` field
  of every reply.
- **Exact camera match without steering.** Pause or step the port, and key Beetle's presses to the game's own
  game-frame counter (not the vblank counter, not wall time) read on both sides: the same presses then land on the
  same game frames, and the cameras matched exactly at every capture (with every camera-moving port feature off).
- **Colour.** Beetle's screenshots expand 5-bit colour by a shift (`x << 3`); the port replicates the top bits into
  the low bits. Compare at 5 bits per channel (`>> 3` on both), or every pixel differs by a few steps.
- **Overscan.** Beetle's screenshots carried 8 extra pixels of overscan on each side in the version used here. Crop
  them before comparing with the port's native-resolution capture, then compare at the same size.
- One port matched an odd-looking room this way: 0.0-0.9% of pixels differed by more than 3 steps at 5 bits, all on
  edge lines and dither. The room was the original's design.
- **Brightness and lighting.** Average luma over 16x16 blocks, and keep only blocks whose shapes match on both sides
  (pose and edge noise otherwise dominate). Two questions, two pairs: is the core right? Compare the port's native
  frame with Beetle (one port: mean luma within 0.4/255 and dark-area ratio 0.95-1.01 on every level). What does an
  option do? Compare the port's presented frame with its own native frame at the same pose.
- **Particle speed** (rain, snow, sparks). Track points, not masks: build a histogram of point displacements between
  frames a few game frames apart and subtract a baseline histogram from unrelated frame pairs. Plain mask overlap
  locks onto a shift of (0,0), because static models fill most of the mask. Measure at two lags; one port's snow read
  33-37 px/s in every mode at a 3-frame lag and 33.5-35.7 at a 2-frame lag: the same speed within noise.
- **Texture animation anywhere in a level.** Dump VRAM a few times some frames apart and diff it outside the
  display buffers. Water scrolls, palette cycles and animated textures show there wherever the camera looks. A
  single change right after the load is streaming, not animation.
- **Fog.** Average luma per screen row (bands) at matched camera and compare band by band; then toggle the options
  that could touch it (depth buffer, model detail, aspect, geometry correction) and check the fog colour and fade
  distance do not move.

## Spot compares: match the camera, not the player

The port's savestates do not load in Beetle. To compare one spot (a missing polygon, a hole in the ground), bring
Beetle there yourself:

- Write the player's position into every copy the game keeps (the actor record and any follow or camera copies),
  then steer by position feedback: read the position, press toward the target, repeat. Match headings the same
  way: read the heading back and turn until it is on target. The same turn presses did not give the same heading
  from run to run, and one savestate settled a few degrees apart in two build folders (their overlay caches had
  compiled at different times). Re-read the heading after every load.
- Then match the **camera**, not only the player. Read the eye position and heading the renderer uses on both sides
  and steer until the eye is within a few units and the heading within a fraction of a degree. On one port the
  player stood within 7 units of the port's spot, and Beetle drew snow where the port had a hole. With the eye
  within 2 units and the heading within 0.3 degrees, Beetle drew the same "hole": a near cliff face drawn over the
  snow, the original's own picture. A mismatched camera made a port bug out of original behaviour.
- Switch off every port feature that moves the camera before you match it. A camera-collision mod moved the port's
  eye about 40 units near a wall, so the "same" heading showed another picture. Measure the port with it off.
- A level that opens with scripted movement overwrites position and heading writes. Use a timeline instead: a
  screenshot every N frames with no input on both sides, paired afterwards by camera. Opening firefights spoil
  static views too (muzzle-flash light, deaths, a restart when the idle player is killed): make spot saves later in
  the level, out of enemy view, rather than measuring at the start.
- Read RAM in one full read (all 2 MB) for each snapshot; many small reads can span frames and mix two game states.
- **Walk the ordering table** on both sides to name what covers a pixel. Start at the table's head (for a table
  cleared in reverse order, its last entry) and follow the links as the DMA does (smooth-motion-60fps.md, "Walk
  display lists as the DMA does"), decoding each packet with a GP0 parser. The last primitive drawn over the pixel
  is the topmost one. Same topmost primitive, same slot, on both sides: the picture is the original's.
- If the port seems to drop a polygon, check that it reaches the GPU at all (native VRAM capture) and run the same
  spot with `PSX_FORCE_INTERP`: a recompiler bug goes away there, game behaviour does not.

## Things Beetle cannot do for you

- It cannot play the native runtime's replay files. To compare a late scene, make a route from a memory-card save
  (copy the card to both sides) plus an input schedule, or compare against a real-hardware video.
- Its debug server had no `write_ram` in the version used, so a level that is locked on a new game cannot be reached by
  setting a variable. Build a private copy of the server source with that command, outside the submodule.
- Visual enhancement bugs (PGXP, widescreen, 60 fps) have no Beetle counterpart; compare against the native
  build's own Classic mode instead, then Beetle for the base behaviour. Beetle has no widescreen: judge the wide
  margins at 60 fps against the port at the same width with in-betweens off.

## Same game, two builds: determinism and the equivalence gate

Beetle tells you whether the port matches the console. Whether a new build still plays the game exactly like the old
one (after every fix, enhancement or framework move) is answered with the native runtime alone: see
[ram-equivalence.md](ram-equivalence.md).
