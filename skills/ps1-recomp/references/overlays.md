# Overlays, coverage and code that appears at run time

The PS1 has 2 MB of RAM, so most 3D games load code in pieces: title, menus, per-level code, sometimes per-level
object code. A static recompiler only sees the boot EXE unless you tell it about the rest. Framework docs:
`docs/AOT_SHARDING.md`, `docs/AOT_OVERLAY_PLAN.md`, `docs/COMPILING_OVERLAYS.md`, `docs/FUNCTION_DISCOVERY.md`,
`docs/OVERLAY_XREF.md`, `docs/SEGMENT_AWARE_CODE.md`, `docs/config_schema.md`.

## Find the overlays

- List code-looking files on the disc (`.OVL`, `.BIN`, `.EXE`, `.DAT` in a code folder) and look inside archives:
  level packs often carry their own code module. If an archive format is unknown, read the loader that opens it;
  a small directory header (name, start sector, sector count) is common.
- Many overlays have **no header**. A small integer in the first word (an ID, a version) tells you nothing about the
  load address. Never guess it.
- Look in the boot EXE for a hole of zero bytes inside the text image: that is often the reserved overlay arena (the
  EXE ships it empty, overlays are read into it). BSS ending exactly where the arena starts is a good sign.
- Archives that the loader mounts as a virtual folder often fall back to the plain ISO search when a name is not in
  the archive. The same overlay can then come from the archive copy or the loose file; compare the two by hash
  before deciding which one the profile extracts. Archive tables often store sector *allocations*, not exact
  lengths: the member is padded with a filler byte to the sector boundary and its exact size may be unknown.
- Some games embed a small archive of overlay copies inside the boot EXE and check it before the CD. Look for a
  second copy of an overlay's first bytes inside the EXE.
- Check a container parser before trusting its listing: its member extents should cover the archive's sectors
  with no gaps or overlaps, extracted members should match the loose files' hashes where both exist, and it should
  reject a bad header, a truncated file and an extent past the end (test it with made-up inputs).

## A loader boot EXE and packed game code

Some games boot a small loader that unpacks the real game EXE and its overlays from compressed files. The smoke test
still passes (the loader works, the interpreter runs the unpacked code), so check for this before generating:

- **Is the boot EXE the game?** Signs of a loader: a small EXE loaded high in RAM, a single EXE path string in it,
  and large code-named files that look random. Entropy per file (a few lines of Python over 4 KB blocks) tells
  packed files (close to 8 bits per byte) from plain code and data.
- **Find the decompressor before guessing a format.** Follow the loader's file-read path to the unpack call; look
  for the end-marker compare and the caller's stride. One game compressed every 2048-byte CD sector as its own
  stream (the caller advanced 0x800 per sector); a whole-file decoder failed on it in confusing ways.
- **Verify the decoder against RAM.** Read the unpacked image from Beetle (or from the port after the load) and
  compare. Compare by contiguous runs of differing bytes: a run inside a function prologue is code patched at run
  time (investigation.md, "Engine research recipes"); runs in tables or past the code are data.
- **Get the images to the recompiler from the player's disc.** Never commit decoded images. Options, best first:
  1. A declarative decoder in the AOT overlay pipeline: each packed file, its load address and the SHA-256 of the
     decoded image, so a wrong decode stops the build. The fork thypirate/psxrecomp, branch
     `main`, has one for per-sector LZ files (the `sector_lz_files` source method, listed in
     `docs/AOT_SHARDING.md`); another format needs a small decoder of its own there, with unit tests.
  2. Headless materialization (run the game's own loader at build time): the framework's long-term plan, most
     general, several days of framework work.
  3. RAM captures after play: fine for analysis, useless for a build kit.
- **Measure the gap and the fix.** The run report's `overlay_loader.disp_interp` against `disp_native`, and
  `interp_detail.per_address.hottest` (PC, place, `last_caller_ra`), before and after. On one game the unpacked code
  ran fully interpreted (about 1.1 million interpreted calls to the first menu) until its images were declared;
  afterwards 28.
- **Computed jumps into unrolled copy loops.** A hand-written decompressor often copies a match by jumping into an
  unrolled byte-copy table (`jr reg`, reg = table end - stride * length). The static pass finds none of the
  targets: read the arithmetic and seed every one (32 per copy of the routine on one game, where the loader and the
  game EXE each had a copy). The tell: interpreted hot spots at a fixed stride, all called from one function.
- **A slot at or past the EXE's end.** The overlay slot may start in the EXE's zero padding or after its BSS.
  `scripts/psxexe_to_elf.py --overlay` grows the image up to such a slot (and still refuses to overwrite non-zero
  bytes).

## Find load addresses from the loader

1. Find the file-open calls (BIOS/libcd file functions, or the game's own sector reader) and the path strings they use.
2. Follow the destination argument: usually a `lui`/`addiu` pair building a constant, or a global set after a previous
   load ("first free byte" pointer).
3. Cross-check with independent evidence before trusting it:
   - Fixed-address `jal`s from the boot EXE into the arena land inside the overlay the load map predicts, at an
     instruction that follows a `jr ra` (+ delay slot) in the overlay file, often an `addiu sp,sp,-N` prologue.
   - Hard-coded end pointers equal base + file size.
   - Overlays loaded back-to-back end exactly where the next region starts.
   - Base scoring: an overlay's own `jal`s are absolute, so at the right base nearly all of them land on function
     starts (a prologue, or the word after `jr ra` + delay slot). `scripts/mips_xref.py bases <overlay>` votes and
     scores candidates; the right base scores near 100%, wrong ones far lower. It found every base of two games'
     overlay sets in seconds. Still inference: confirm with the loader's code and a runtime read.
4. Record the result as O only after a runtime check: arm a write trace on the arena, or read RAM after the load and
   compare with the file bytes.

- **List every caller of the file loader.** Read the file-name argument of each call: it answers "what loads
  code?" faster than playing, and the destination pointers give each slot's bounds. On one game every file went
  through one loader function and only three of its callers loaded code; the rest loaded textures and data.

The same address range is often reused (title code, then level code, in one slot). The runtime must pick native
code by content, so every overlay image is declared with its load address and guarded by its bytes.

## Arena inside the boot EXE text: set the overlay-region floor early

The runtime treats RAM from the overlay-region floor upwards as overlay space; below it, code counts as boot EXE
text. The floor defaults to the end of the boot EXE's text. When the EXE ships the arena as a zero hole *inside* its
text range, every overlay loaded there is classed as EXE text, fails the text guard and runs interpreted.

- Set `[runtime] overlay_region_floor` to the arena's first page (check the key in `docs/config_schema.md`). Try it
  first with the environment override (`PSX_OVERLAY_REGION_FLOOR`, no rebuild), compare `overlay_loader_status` and
  the run report's `interp_detail` before and after, then check the cold LLE BIOS boot (the BIOS shell runs from RAM
  low in the address space, so a floor set too low can break it).
- On one game this was the single most important setting: interpreted dispatches fell from about 559 million to
  about 1,500 in a comparable run, and the run got faster; HLE and cold LLE boots both still reached the title.
- If changing only where code runs (native vs interpreted) shifts the game's frame timeline, that is a framework
  finding (cycle accounting should match), not game behaviour. Log it as open and check against Beetle.

## Declare them

- Declaring overlays is not needed for the first boot smoke test (undeclared overlays run interpreted or are
  compiled at run time); it matters for coverage and releases.
- Declare each overlay image at its fixed address (`fixed_address_files` / AOT profile images, in the version used
  here an `aot/overlays.json` profile read by `generate`; see `docs/AOT_SHARDING.md`), with entry points you have
  evidence for, and enable cross-image call roots when the EXE calls into them.
- Add **checks** on the loader itself: the instruction words that build each destination, and data tables the loader
  reads. A different disc revision then fails the check instead of compiling the wrong bytes.
- Level modules inside archives: extract them in the AOT pipeline from the archive, at the slot address.
- Entry points not seen in play can sometimes be read from a table the loader or an init overlay keeps (one per
  level); others are found by watching the game run (coverage below). Declare what you find so the build guarantees
  it, rather than relying on runtime discovery by luck.
- Function pointers kept in globals (`$gp`-relative tables, callbacks) make static seeds incomplete. Expect runtime
  discovery and capture it.

### Modules that the game relocates

Some games keep code modules in an archive, linked at base 0 with a list of places to fix, and load them into the
heap. The AOT pipeline compiles one native copy per **placement** (methods `counted_relocated_members`,
`indexed_relocated_members`); a placement that is not listed runs interpreted, and still works.

- **Survey the placements** with the game's own list of loaded modules: poll it and name each image. Compare with the
  disc file relocated to that base by **best match**: an image read right after its entry appears is half loaded, a
  later one has changed data.
- The base repeats for one route and moves between routes. Cover every level, training, demos and sub-areas, then run
  the survey twice.
- Check the list against the level data, which often names its modules. A named module that you never saw is a gap.
- Declare the entries that the loader calls directly (`entry_offsets`, `entry_pointer_offsets`).
- Hook the EXE routines that modules call, not a module address: that is right on one route only.

### Settings that stop the build, or stay silent

- `expected_records` counts **all** recipes, those for the BIOS too.
- A profile with `static_output` needs `GAME_OVERLAY_STATIC_C` in the game's CMake call, or nothing links it.
- **`runtime_patches`** (method `fixed_address_extents`) is for code that changes itself in the same way every time:
  give address, old word, new word and reason. The compiler then makes the patched version. On one port start-up code
  changed two instructions of the hottest GTE routine, and this one entry took 79 % of the interpreted instructions
  on one level away (no gain in speed was measured). Leave code that gets **different** words each time to the
  interpreter.
- The run folder needs the matching `overlay_toolchain/` and `psxrecomp_codegen_include/` with every new exe.
  Otherwise the log says "OVERLAY CACHE HASH MISMATCH" and all code compiled at run time is interpreted.
- An old overlay cache can hide a missing entry. Test coverage once with an empty cache.

## Seeds that point into the arena

First-pass seeds are direct-JAL targets of the boot EXE. Targets inside the zero-filled arena are calls into
overlays; compiled as boot-EXE functions they would be zeros. Check after `generate` whether they were excluded or
emitted. If emitted, they are dead weight guarded by byte checks (the dispatcher compares the function's bytes with
the image before running native code), not wrong code, but they bloat the build: prefer declaring the overlay so
they become roots of the right image.

## Code outside the arena

Not all run-time code arrives through the overlay loader. Two kinds seen on real ports:

- **Code copied into a zero hole of the EXE text.** The game copies a small routine (in one game a short GTE helper)
  from one place in the EXE into a range the EXE ships as zeros. The static compile of that range is of zeros, so
  it fails the text guard and runs interpreted every call. It shows as a hot interpreted PC whose bytes on disc
  are all zero. Find the copy with a write trace on the hole, then declare the copied bytes as an image at that
  address (it is served only when the overlay-region floor is below it; check the cold LLE boot after lowering).
- **Object or script code read into the heap.** Level archives can carry per-object handler code that the game
  reads into a heap allocation and calls through a name lookup (often via a lazy-link stub). Before planning
  relocations, test whether the code is relocated at all:
  - Compare the handler *code payloads* in RAM with the file bytes, using the directory to find them. A word count
    over the whole allocation mixes in data, fix-ups of data tables and storage reused after the load, and can make
    unrelocated code look relocated. On one port an early report claimed relocation from such a count; the payload
    comparison then showed one changed word in about 5,000, a data word after the last return.
  - Position-independent handler code (calls into the EXE by absolute address, calls inside the handler by
    PC-relative branch-and-link) needs no relocation stream.
  - Load the same level twice by the same route and once by another level: the base can repeat for one level and
    differ between levels.
  - If the base moves and the format has no relocation records, the AOT relocation methods (which need a tagged
    fix-up stream; see `docs/AOT_SHARDING.md`) do not fit. Use the runtime compile cache for that code, and prove
    it works (Coverage below). Fixed-placement AOT images are possible only after the base, the code bounds and the
    callable entries are proven on several independent load routes.

## Coverage

Play from the title into real gameplay (a scripted input route or a savestate) and read the dispatch counters
(`overlay_loader_status`: native vs interpreted) and the run report the runtime writes on exit. Then list
interpreted PCs by region (BIOS kernel, EXE text, overlay arena) and the hottest ones: the run report's
`interp_detail` has per-address counts by place (see `docs/RUN_REPORT_INTERP_DETAIL.md` if your version has it).
Overlay code counted as place "text" means the floor is wrong (section above).

- **Make sure it is real gameplay.** Menus left idle often start an attract demo that looks like live play (on one
  port, combat started from the player-count menu while the main state word still read "menu"). Follow the real
  route (New Game, player count, briefing, any mission movie) and confirm it with a state word that changes on
  entering the level and a screenshot with the in-game HUD. Record the route as frame:button pairs so the next run
  repeats it.
- **Report gameplay counters, not whole-run totals.** The run report's totals include boot, menus and movies.
  Read `overlay_loader_status` at two moments inside verified gameplay and report the difference (native and
  interpreted dispatches over that frame interval) next to the totals, with the frame range and whether the
  runtime compile cache was warm.
- **Run it warm before calling code "never compiled".** The run report counts interpreted code from game entry,
  including a level's first visit before background compilation lands. On one port heap handler code ran
  interpreted for about 25-55 s on each level's first visit and near-native on the next. Rerun with the cache warm.
- Lines such as "excluded: OBSERVED_PC_ONLY" or "BRANCH_TARGET_ONLY" in one framework version were the
  classifier's listing of executed PCs, not failures. `unit_valid 0` next to a hot PC meant no usable cache unit
  at its last interpreted hit.

Typical causes of interpreted code, and fixes:

| Cause | How it shows | Fix |
|---|---|---|
| Overlay arena inside the EXE text range | overlay PCs counted as EXE text, text guard blocks native code | lower the overlay-region floor (above) |
| Overlay or level module not declared | interpreted PCs inside the arena / slot | declare the image and its entries |
| Entry points unknown | runtime overlay compiles each session | declare entries found in play or from tables |
| **Self-modifying code** | a function in the EXE fails its text guard forever after some frame | find the writer (`wtrace` on the code word), declare the patched variant (runtime-patch / profile image of the patched bytes) so both variants compile |
| Small runtime-written stubs (lazy linkers, trampolines) | a few interpreted dispatches per second | correct and usually negligible; a recompiler gap if it decodes past the stub into data |
| Recompiler cannot translate an instruction | `TODO`-style markers counted by the generated-code audit | fix the recompiler; a stub with more "unsupported" instructions than it has instructions means the walk ran into data |
| Handler set only as a pointer (timer, callback) | one EXE function, at a steady rate per frame | seed it |
| Jump into a row of stores (unrolled clear loop) | a few neighbouring PCs in one function | seed every store of the row |
| Switch not recognised: an instruction of the case set-up fills the delay slot of the bounds branch | some cases of one switch interpreted, the rest native | recompiler: accept that order; check the hot PCs against the known forms first |
| BIOS kernel code | interpreted PCs in kernel RAM | usually framework scope |
| Code copied into a zero hole of the EXE | hot interpreted PC whose disc bytes are zeros | declare the copied bytes as an image there; floor below it |
| Handler code in a heap allocation | hot interpreted PCs in the heap, one object can dominate | runtime compile cache, proven per PC (below) |

Lowering the overlay-region floor further, so more EXE text counts as overlay, can also let self-modified code
compile; check the cold LLE BIOS boot afterwards each time. On one port, lowering the floor to just above the BIOS
area let both the self-modified renderer and the copied routine run native: interpreted instructions in 10,000
gameplay frames fell from about 34 million to about 15 million, the rest being heap handler code and lazy stubs.

Reading what is left:

- **Racing games: blind driving covers a track.** A loop that holds accelerate and swings the steering reaches the
  race's own end (time up) and the retry menu on every track. Modes without a time limit (time trial, two players)
  need a frame cap. Results screens, replays and championship progress still need a human.
- **Read leftovers by caller.** `interp_detail.per_address.hottest` with `last_caller_ra`, across all runs: on one
  game every leftover was a two-instruction BIOS stub called from one overlay's memory-card code, not worth a fix.
- **Count from a second run after a rebuild.** The runtime compile cache is keyed by the code-generation hash, so the
  first run after a rebuild interprets run-time installed code until it is compiled again (about 25,000 interpreted
  calls on one game; 36 on the next run).

### Proving that a hot PC runs native

A session total such as "10 units compiled, 0 failed" does not show that a particular hot PC has native code. The
runtime cache lookup is separate from the text guard: it needs a usable candidate whose checksum matches the live
bytes at that PC, or it falls back to the interpreter. To prove one:

1. Run a **control** with automatic run-time compilation turned off, from a savestate, for a fixed number of frames;
   record the interpreted hits and instructions at the PC (the dirty-RAM / interpreter statistics).
2. Build a cache unit from an execution capture that covers the PC, stage it, and repeat the same run with
   automatic compilation still off. The overlay status should show a loaded candidate at the PC with expected
   checksum equal to live checksum, and the PC should leave the interpreter counts.
3. With automatic compilation on, a second process can gain extra units built in the first, which mixes up the
   comparison. Keep it off until the added unit alone explains the change.

Measure interpreted instruction counts per session before and after; a port went from about 29,000 interpreted
dispatches in one level to about a hundred by declaring its level code. Whether the interpreter costs frame rate is a
separate measurement: compare at equal settings. With the cache warm and an idle pad, compare process CPU time per
vblank between the default run and one with native overlay code and automatic compilation off
(`PSX_OVERLAY_NATIVE_OFF=1 PSX_OVERLAY_AUTOCOMPILE_OFF=1` in one framework version). On one port first-visit
interpretation cost about 0.4 ms of CPU per vblank.

Whether compiled and interpreted code leave the same RAM is a third question: run the same save both ways and
compare, with at least three runs of each (ram-equivalence.md, "Frame offset"). A gap found by a shadow or verify
harness may come from the harness itself (investigation.md, "Framework fixes").

### Every level, automated

Before a playtester sees the game, run every level once by script. One port covered 21 levels on two discs with one
harness:

- Route per level: load a title or menu savestate, press through to the level-select point, write the requested-level
  variable there (see multi-disc.md, "Reach a later disc's levels"), wait for the briefing or load state with the
  target level, press on, then run 3,000 guest frames with a neutral pad.
- Anchor the frame count at the first write of the gameplay state after that press. A write of the same value just
  before the briefing fooled two pilot runs. After the state change, clear the input override and read the pad at
  entry and at the end to prove it was neutral.
- Record per level: frames to the briefing and to gameplay, the state trace, a freeze check, interpreted blocks and
  instructions with the top PCs per region, overlay RAM compared with the disc file, screenshots at the briefing and
  at the end, and whether the process was still alive.
- Keep runs comparable: restore the same hash-checked compile cache before every process (one A/B was reversed for a
  level because one side's cache already held that level's handler code), run at most two game processes at once,
  and never quote fps from overlapping headless runs as performance.
- Put the end screenshots on one contact sheet per disc and look at them.

Triage the flags before calling anything a failure:

- Flag only interpreted PCs outside known heap handler code and lazy stubs, with at least 2 hits or 100
  instructions. Code that runs once per level (a renderer patcher) shows one hit everywhere; keep it in the
  receipts, not as a flag.
- Overlay RAM that differs from the disc file by a few words, already at the briefing and stable afterwards, is
  data the game writes into its own overlay, not code corruption.
- Interpreter fallback on a disc without an AOT profile is expected; measure the first native frame and the late
  interpreted instructions instead.
- A black end frame can be a death-and-reload fade (an idle pad lets the player die): read the state trace, run
  past the end point, and let the playtester confirm.
- A stall at level select can be the harness: if the game reads the requested level once on entry and again each
  frame, a late write leaves the prompt unarmed. Write it before the screen that reads it.
