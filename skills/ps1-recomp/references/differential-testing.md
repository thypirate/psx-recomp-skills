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
- Beetle picks its BIOS by file name and region; without the expected name it may silently boot its own OpenBIOS.
  Copy the user's BIOS under the name it expects into a gitignored folder, and check its log for the BIOS hash.
- Some protocol details differ: Beetle may ignore `quit` (stop the process you started, by its PID), its `ping`
  may carry different fields, write-trace entries may lack the old value or report BIOS writes as KSEG1 addresses.
  Note these in the project's instructions as you find them.

## Levels of comparison

1. **State sequence** (cheap, robust): the same state-based input rules on both (for example "press Cross every
   4 s while state = title"), log the game-state word over time. Both should pass through the same states in the
   same order. Time differences of seconds are expected at this level.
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
  repeatable. Upstream may not have one; the fork https://github.com/thypirate/psxrecomp (branch `feat/input-schedule`) added it as `PSX_INPUT_SCHEDULE`. If yours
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

## Things Beetle cannot do for you

- It cannot play the native runtime's replay files. To compare a late scene, make a route from a memory-card save
  (copy the card to both sides) plus an input schedule, or compare against a real-hardware video.
- Visual enhancement bugs (PGXP, widescreen, 60 fps) have no Beetle counterpart; compare against the native
  build's own Classic mode instead, then Beetle for the base behaviour.

## Same game, two builds: determinism and the equivalence gate

Beetle tells you whether the port matches the console. A cheaper question comes up after every fix: does the new
build play the game exactly like the old one? Answer it with the native runtime alone.

**1. Prove determinism first.** Run one build several times on the same frame-anchored input schedule and compare a
per-frame fingerprint from the debug server (one framework version had a `frame_fingerprint` ring: hashes and
counts of RAM, scratchpad and device-register writes, plus guest cycles; it works in Release builds with the debug
server on). On one port 3 sequential and 3 parallel runs matched over about 6,100 frames. Traps found on the way:

- Give every run its own fresh, empty memory-card folder. With a full card the title asked "not enough space,
  continue?" with No preselected, the scripted Cross picked No, and the probe still reported "identical" because
  only boot and title were compared. Always assert a checkpoint (gameplay state reached), not only equal
  fingerprints; fail fast when the guest frame stops for a minute or game entry is not reached in time.
- A cold and a warm run-time compile cache diverged a few frames after game entry (compiled code charged different
  memory timing than the interpreter; see investigation.md, "Framework fixes"). Until that is fixed, rerun any pair
  where the build's cache grew.

**2. The gate.** Run BASE and NEW on the same schedules and compare:

- Same game-entry frame: compare writes in order from power-on. Different entry frame: compare frame by frame from
  game entry. A locate mode that reruns with recording and names the first differing write (address, value, PC,
  return address) turns a failure into a lead. Exit codes: identical, differs, run failed.
- Pin the options in two profiles: *faithful* (every enhancement off) and *shipped* (player defaults, where gameplay
  options may cause expected differences). Run each build from a private staged copy with one common options file,
  so a build folder's own settings file cannot leak in.
- Compare the memory-card images after shutdown too: a deliberate one-byte fault in card saving matched all 3,100
  frame fingerprints and was caught only by the card diff.
- Add checkpoints that read RAM (`ram8|ram16|ram32@addr = value`) at points of the route (health after damage, an
  item after a pickup). Heap object addresses belong to one fixture savestate, not to the game. Routes are brittle
  (a turn of 12-15 frames reached a pickup; 10, 11 and 16+ missed): record the frame counts in the schedule header.
  An input schedule that carries analog axes (`frame pad [hold [lx ly rx ry]]`, axes 0-255 with 128 at centre)
  needs the same parser in both builds.
- Prove the gate with controls: a host-only change (60 fps in-betweens) must pass; a gameplay change (a camera wall
  margin) must fail and the locate mode must name the code; a debugger write on NEW only must be caught at the next
  checkpoint.
- Savestates carry the codegen hash and an ABI tag. A runtime change that alters either refuses older fixtures:
  re-save fixtures into a new folder per runtime, keep the old ones apart, and report a refusal as a result.
- Hook-site coverage from Release traces sees only dispatch targets and block leaders: 47 of 68 hook sites showed
  no hit on one port, including one whose effect the gate did detect. Report "no hit" as unconfirmed, not unreached.
- Cost: 11 scenarios took 6-11 minutes per profile with BASE and NEW in parallel. The gate proves equivalence for
  those inputs only; console fidelity still needs Beetle.
