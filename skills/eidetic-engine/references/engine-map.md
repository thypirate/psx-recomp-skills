# Engine map: boot, state, overlays, level packs

This file gives no game addresses: find each place in your own disc with `scripts/find_sites.py`, a
disassembler and debug-server traces. Facts are from SF3 USA (SCUS-94640) unless marked. "Observed" means seen in a running game (debug-server trace or
RAM read); "inferred" means read from code only.

## Boot and main loop

- The boot EXE entry is the Sony SDK startup stub. It zeroes BSS, sets `$gp`, the stack and the heap, then calls
  the game's main. In SF3 BSS ends exactly where the overlay arena begins.
  Many engine globals are `$gp`-relative: note `$gp` first, then read globals as `gp+offset`.
- The **main loop** never returns. Outer loop: on a transition flag (a global next to the state word) it
  either re-enters from a fixed state or calls session init (which loads INIT). Inner loop, while the flag is 0:
  bump a frame counter, run per-frame work, then `switch` on the game-state word.
- **Game-state word** (a `$gp`-relative global; observed). SF3 values seen: 0 = gameplay (also the briefing text
  typing before the load starts), 1 = level load (briefing screen while the CD reads), 3, 4 = title (loads TITLE/TITLE2 + MOVIE), 7 = menu (MENU/MENU2), 0xB / 0xC = full-screen 512x240 modes. Learn
  the sequence on the reference emulator with a write trace from boot (the same PCs write the same values in the
  same order on Beetle and on the port). `scripts/find_sites.py` prints the word's address in your EXE
  (`game_state_read`). SF2 (observed, write trace from boot): 0 = gameplay and in-engine cutscenes, 1 = level load, 2 = teardown,
  3 = in-game movie, 4 = title subsystem (TITLE keeps its own sub-state word: init, legal and intro movie, title,
  attract demo, player-count menu, leaving), 7 = pause menu, 8 = briefing, 9 = asynchronous overlay load,
  0xB = level outro (pushed at a level's end; see Level end), 0xC = level-intro movie, 0xD = waiting for a disc
  change (pushed and popped on a state stack). Other values occur in code only. The only writer is one setter
  routine; a byte next to the word is the transition flag. A nearby SF2 global that changes every frame is a
  double-buffer pointer, not the state.
- The state word is a push/pop stack in SF3 too (observed: one writer, called from a push and a pop path). SF3 new
  game, observed: 4 (title) -> 6 -> 4 -> 0 (menu) -> 0xC/9 (movie) -> 3 (load) -> 0xC -> 0 -> 2 -> 0 -> 1 -> 8
  (briefing) -> 0 (gameplay). Some levels have no briefing page; state 8 then passes by itself. The intro movie
  ignores Cross for its first ~200 frames. A scripted power-on route to SF3 gameplay: once the word reads 4, press
  Cross (8 frames) every 2 s until it reads 0; 10-11 presses reach Tokyo gameplay at about 23-27 s headless.
- **Frame counters** (SF2, observed): besides a vblank counter, a level-frame counter steps once per game frame
  (every 3 vblanks). Key scripted presses to it on the port and on Beetle for frame-exact comparisons
  (`ps1-recomp` `references/differential-testing.md`). Up skips the opening scenes of some SF2 levels (HWAY,
  CHINBOSS, GULAG, LABS2). The level-frame counter can start again mid-route: on the SF2 AIRBASE route it restarted
  after a detection fail. Key captures on such routes to the count of recorded samples, not to the counter.
- `$gp` differs between SF2 and SF3, but the fog, far-limit and pacing globals sit at the same `gp` offsets.
- **Level index**: the level loader indexes a level table (wraps past 0x26 to 0; SF2 bound
  0x2B, 43 levels), picks a
  directory by index range, mounts `\FOG<n>\<LEVEL>.FOG;1`, loads INIT, then opens files under `\<LEVEL>\`.
  SF2 (inferred from code, level 0 observed): one folder, `\FOG\<name>.FOG;1`, from a 43-entry name table; IDs
  0-20 are the campaign, 21-22 bonus movie packs, 23-42 multiplayer arenas (the loader sets an arena flag for
  those). The current level number is a halfword the loader writes; a separate *pending* level value feeds it from
  the title (see Disc change).
- SF3 pending level for a new game (observed): TITLE zeroes a pending-level word on the title Cross, and the level
  loader reads it about 6 frames later. Holding it at N while the state is the title starts level N; that is how
  SF3's all-levels savestate library was made. The second title overlay reads a different word (not used by One
  Player). Find the word from the loader call in TITLE (a `lui`/`lw` pair right before the level-index call;
  the `lw` offset is sign-extended).

## Overlays

The boot EXE file contains a large all-zero region inside its text range: the overlay arena. Overlays load whole,
at fixed addresses, with no relocation.

- **Proof of load addresses**: overlay end pointers hard-coded in the loader equal `base + file size`, and
  overlays that load back to back end exactly where the next one starts. Use both checks; do not guess bases.
- **Layout (SF3)**: a staging region at the arena start (MOVIE, MENU, MENU2), then a title/level slot (TITLE,
  TITLE2, then the per-level overlay), then INIT. The slot is reused: the same addresses hold
  different code over time, so native code must be selected by content (byte guards per overlay).
- **Layout (SF2, observed at the title)**: `\BIN\%s;1` files; MOVIE and MENU share a staging base, then TITLE,
  then INIT (TITLE ends at the INIT base; INIT ends exactly at the end of the zero arena). Loader helpers: a sync
  `load(name, dest, flag)` and an async `load(name, callback)` with a fixed destination and size limit.
  No TITLE2; adds `\MPLAYER\MPTITLE.HOG`.
- **SF2 level code** (observed for the first level: RAM matched the pack member byte for byte, and the debug
  server's CD sector history showed those sectors read): each level's `<LEVEL>.OVL` is a member of its FOG, loaded
  whole into the title/level slot (the same slot as TITLE). There are 22 distinct level overlays; all arena packs
  carry one identical arena overlay, and the bonus movie packs reuse a campaign level's overlay.
- The shared overlays (MOVIE, MENU, TITLE, INIT) are repeated in every SF2 pack, byte-identical to the loose `\BIN\`
  files on both discs. The file resolver looks in the mounted FOG first and falls back to the ISO search, so both
  copies can be what loads.
- SF2's boot EXE embeds a small archive (XLOAD.HOG) with copies of INIT, MOVIE and TITLE; during the intro the
  synchronous loader checks this in-memory copy before the CD. Declare overlay images by content, not by source.
- **Overlay header**: u32 ID + 9 zero words, content from +0x28. Code does not always start at +0x28 (some level
  overlays have data first). SF3 IDs: INIT 0, MENU 7, MENU2 8, MOVIE 9, TITLE2 0xB, TITLE 0xC, GENERIC 0xD,
  ARENA1 0xE, AFRICA1 0xF, AFRICA2 0x10, JUNGLE3 0x11. Some IDs match the game-state value the overlay serves.
- **Overlay-region floor**: because the arena is inside the EXE text range, the framework treats overlay code as
  EXE text by default, fails the text guard and interprets it. Set the floor to the arena start.

## Level packs (.FOG)

- Container: a header of four u32 (a fixed tag, the end of the indexed area in sectors including the header
  sector, two words that are zero on disc), then 28-byte entries from offset 0x10:
  `{char name[20] (padded with a filler byte); u32 start_sector; u32 sector_count}`, 2048-byte sectors; a named
  entry with 0,0 is an absent member. SF3 packs have 18 named entries, SF2 packs 17 (no TITLE2); SF2's reader scans
  20 slots. The extents cover the indexed area with no gaps; sizes are sector allocations, so exact member
  lengths are unknown unless a loose copy exists. `scripts/sf_archives.py fog` lists and extracts members and
  checks all of this (it parsed all SF2 and SF3 packs).
- At mount the loader reads the header sector, copies the table into RAM and writes the pack's disc LBA into the
  first zero word of the copy. A member's disc LBA = pack LBA + start sector.
- A FOG holds the level's resource files (`SLF/VLF/DLF.RFF`, `*.HOG`, `<LEVEL>.BIN/.DAT`) and its code overlay.
- Files opened under `\<LEVEL>\` do not exist on the disc: the loader mounts the FOG as a virtual folder and
  later opens resolve inside it. Extract FOG contents for analysis; ISO tools alone will not find them.
- **Per-level code overlays** (SF3): names come from a table in INIT; loaded whole into the title/level slot.
  GENERIC serves most missions (body `jr ra`); JUNGLE3, AFRICA1, AFRICA2 and ARENA1 carry real code. Identical
  copies sit in several FOGs.

## Slot entry points

- The boot EXE calls into the slot at fixed addresses (SF3: 141 references, several `jal`s to one entry). Each
  target is preceded by `jr ra` in the overlay that owns it. Valid entries differ per level overlay.
- Entries not seen in play are listed in INIT's **per-level hook table**: read it to declare
  every entry, instead of waiting for a playtest to hit each mission.
- SF2 adds a table of object-handler pointers in the EXE whose entries point into the slot (called through
  `jalr`); they are candidates only where the target instruction in that level's overlay looks like a function
  entry. One fixed slot address starts a function in several different level overlays.

## Lazy object linker

- Level object handlers (lights, glass, doors, ...) are bound lazily. An object registry in the EXE's data
  holds records: `[4-instruction stub][handler ptr][flag][name]`, names such as
  `OBJ_LIT`, `OBJ_GLSS`.
- Stub: `lui t0,*; ori t0,*; jalr a1,t0; nop` jumps to a trampoline at the start of the EXE's text, which jumps to a
  resolver. The resolver reads the record at `a1+8`, binds the handler (level object code loaded over EXE text),
  sets the flag.
- The stubs and trampoline run interpreted in the port; the cost is negligible. Do not fight them.
- SF2 (observed): record = stub, handler pointer at +0x10, flag at +0x14, name from +0x18; the resolver adds the
  `.BNR` suffix and looks the name up in the level's DLF.RFF handler directory (below). The handler code is in the
  heap, not over EXE text.

## Object handler archive (DLF.RFF)

Each level's `DLF.RFF` carries the object handler code (`OBJ_*.BNR` members) plus level data. SF2, observed:

- INIT opens `\<LEVEL>\DLF.RFF` through the FOG resolver, allocates it from the top of the heap and reads it whole.
  It copies the 0xB8-byte header to `base + header[0x2C]`, writes the allocation base into the copy at +0x30 and
  keeps the copy's address in a global: read that global, then `copy + 0x30`, to get the live base.
- Handler directory at `header[0x6C]` (size `header[0x70]`): id, count N, offset-table offset, name-table offset,
  payload offset (all relative to the directory); N+1 payload-relative offsets, N names. `scripts/sf_archives.py
  dlf` lists it; SF3's files parse the same way (static only).
- **No relocation.** The handler code in RAM equals the file bytes (one changed word in about 5,000, a data word
  after a handler's last return). Handlers call the EXE by absolute address and each other by PC-relative
  branch-and-link. Data tables (the embedded level BIN, world cells) are fixed up field by field; code is not.
- The base repeats for one level loaded twice by the same route and differs between levels. Not yet checked
  across independent routes (restart, arena).
- Cost: in the first level one weather handler alone was about 60% of all interpreted instructions. A runtime cache
  unit built from an execution capture took it out of the interpreter (candidate checksum matched live bytes).
  Use the runtime cache for this code; the framework's AOT relocation methods need fix-up streams DLF does not have.
- First visits: SF2's handler code runs interpreted on a level's first visit until background compilation lands
  (about 25-55 s in the levels measured, about 0.4 ms of CPU per vblank in one), and near-native from the second
  visit on. A run report from a first visit overstates the interpreted share; rerun warm.

## Self-modifying code

- During gameplay the engine writes `nop` over one `jalr` inside the world renderer (SF3: a `jalr t0,t1`
  early in the function; signatures `smc_nop_writer` and `smc_patched_jalr`). From then on the renderer no longer
  matches the EXE image, fails the text guard and runs interpreted (~680,000 instructions per lobby visit).
- Fix: compile the patched variant through the framework's runtime-patch profile (a profile image of the patched
  function range plus a variant guard on its checksum). SF2 does the same (observed): the nop is written on the
  first world-renderer call of each level. A table next to the writer looks like patch data but has no reader.
  SF1: arm a write trace on the renderer's text during gameplay.
- **Copied GTE routine** (SF2 observed; SF3 has the same copy code, unchecked at run time): early in a level the
  engine copies a short GTE routine from one place in the EXE into a zero-filled hole further up the text. The
  static compile of the hole is of zeros, so every call runs interpreted. Declare the copied bytes as an image at
  the hole.
- In SF2 both only run native with the overlay-region floor at 0x10000 (as in SF3), not at the arena start: in
  10,000 gameplay frames interpreted instructions fell from about 34 million to about 15 million, the rest being
  DLF handlers and lazy stubs. Needs a framework version that applies the floor at game entry, or the cold LLE BIOS
  boot breaks.

## Disc change (SF2)

Observed on the port with the framework's disc roster (see the ps1-recomp skill, `references/multi-disc.md`):

- Disc 1 holds the first eight campaign levels, the disc-1 bonus movie pack and all arenas; the rest need disc 2.
  The required-disc rule is a condition on the level number, used in two places.
- A signed byte holds the current disc (0, 1, or negative for unknown). The prompt routine looks for a root-folder
  file that only the right disc has, then sets the byte and clears the mounted FOG.
- **Gate**: after the last disc-1 mission's outro the level number advances, TITLE copies it to the pending level
  value and enters a sub-state that polls for the right disc before the next FOG mounts. It rejected disc 1 and
  accepted disc 2 on its own. A human playtest confirmed the natural route: the disc-1 outro, the swap, and the
  weapons, health and mission flow carried over to disc 2.
- Both discs' boot EXEs are byte-identical (observed by hash), so one recompiled EXE serves both.
- **In-game recovery**: the main loop pushes state 0xD only when the current-disc byte is negative. A tray change
  alone during idle gameplay did not make it negative; the test wrote the unknown value by hand, then the game
  showed the prompt, rejected disc 1 and resumed after disc 2.
- Shortcut to a disc-2 level: from a savestate before One Player, press through to the gate sub-state and write
  the level number into the pending value there; TITLE passes it to the pack loader, which derives the level, pack
  and disc requirement from it. Writing a different same-disc level there worked the same way.
- **Testing a kit's disc change** without playing to WRECK (the last disc-1 level): on TITLE, write DARKMUSE (the
  first disc-2 level) into the pending level; the gate asks for disc 2. Answer with `disc_select 2`, then check that
  the DARKMUSE briefing comes up and the current-disc byte reads 1 (disc 2). One release candidate's kit passed this
  on both build paths (setup launcher and build script).
- Disc 2's overlays need their own AOT profile (13 campaign overlays plus the shared files; `extract` passed).
- All-levels smoke (SF2, both discs, method in the ps1-recomp skill, `references/overlays.md`): the flags that
  were not failures were run-time data words in the level overlay (1-30 words in 8 levels, stable from the briefing
  on), interpreter fallback in the level slot on disc 2 without its AOT profile (native after +177 to +1,282
  frames), and a black end frame from an idle-death reload (picture back by +3,150). To start a disc-2 level by
  script, open the disc-2 prompt with any known disc-2 level first, change the pending level while the prompt
  waits, then answer it with `disc_select`. TITLE clears the pending value as it enters the load sub-state and
  decides about the prompt on that same frame, so a write even one frame later leaves the prompt unarmed. Pause the
  guest and step it frame by frame into the sub-state, then write (8 of 8 prompts, against 1 of 5 by polling;
  `ps1-recomp` `references/playtest-loop.md`, "A menu step that times out").
- TITLE's sub-state word (SF2, observed) is 0 on the "New Game" screen, and also 0 before the overlay starts the
  legal screen and intro movie (3). A script must see 3 before it trusts 0. Order on a cold boot: 0 (not ready), 3,
  0 (title), 0xA (One/Two Player), 0xB (load, with the disc prompt).
- The natural route never enters the disc-change state: the swap happens at TITLE's gate. With disc 1 put back at
  the gate, the current-disc byte reads unknown and the prompt stays up until disc 2 is in.

## Level end, outro and ending (SF2)

Observed on the port with scripted routes (find the words in your own build; no addresses here):

- **Level end**: the player reaches the level's exit object (one entity type). Its handler calls an objective
  check (every objective done, the player alive). When it passes, the game pushes the outro state. The outro state
  plays the level's outro movie from a per-level outro table, then its pop advances the level number and goes
  back to TITLE, which mounts the next level (or opens the disc gate after the last disc-1 level).
- **Last level**: uses a different transition plus a flags word instead of the outro push, then returns to the
  title and plays the ending movie (the credits are inside it).
- **Testing a level end without playing it**: from a gameplay savestate, set the objective flags and push the outro
  state onto the state stack (state word, stack entry and stack depth together). The game then runs the save prompt,
  the outro, TITLE and the next level as on the natural route. Say in the report that the end was shortcut.
- **Testing any movie**: overwrite the per-level intro-movie table entry of the next level with the movie's id
  before the level loads; the intro state then plays that movie in full.
- Outro and ending movies ran to the end on the port (about 12,000-12,800 frames each); disc-2 levels showed only
  first-visit compile lag of the DLF handlers.

## Multiplayer arenas

- SF2: the arena menu (TITLE sub-state, two players) keeps the selection in a pending byte; the arena's level id is
  that byte plus the first arena id (arenas follow the campaign and the bonus movie packs in the level table). The
  menu's preview follows the byte at once, so writing it is a quick way to pick an arena by script.
- SF2 start: P1 Start, then P2 Start, then the load state, then the briefing state, then gameplay. A scripted route
  from a title save: Right, Cross (two-player menu), write the pending byte, tap pad 2 once, P1 Start, P2 Start
  (state 1, then 8), then Cross until the state word reads 0.
- After a savestate load, pad 2 needs one press before the game counts it as connected.
- SF3 has a two-player vertical split screen too (observed): from a title save, Right, Cross (Two Player), a setup
  screen, Start on pad 1 and on pad 2 (a debug-server press on port 2), the briefing (state 8, an arena level id
  past the campaign), then Cross. The framework's split-screen fix made for SF2 widened SF3's right half as well
  (before it, the right player's view stopped at the 4:3 edge in wide views).
- All 20 arenas loaded and ran about 2,000 frames each on the port. One arena is a checkerboard marble void with
  floating blocks; it matched Beetle (see original-behaviour.md).

## Disc and drive behaviour

- The briefing screen is the level load (state 1 in SF3; in SF2 the briefing is state 8 and the load state 1); its
  bar is the real progress.
- The engine dislikes a faster emulated CD drive: at 2x-4x the load gets slower, at 6x and above it hangs on the
  briefing. Speed up loading by running the host faster during the load state instead
  ([enhancement-sites.md](enhancement-sites.md#fast-loading)).
- After a seek the drive must report standing by, not reading: SF3's intro movie and title menu broke when the
  drive model said "reading" right after a seek (a framework fix, but this engine exposes it).
- **XA voice lines** (SF2, observed): the end of a line is counted, not timed. The game's CD ready callback steps a
  `$gp`-relative counter once per data or null sector and sends `Pause` once the count passes an end value kept in
  another global. Find it from the `Pause` at a line's end in the CD command log: the PC that sends it is in the
  callback, and a write trace on the counter it compares confirms it. Some level openings (WRECK, COLO) start with
  a voice line that gates the scripted intro, so the drive's seek time moves the whole opening: a drive model with
  no seek travel time started WRECK's line about 0.5 s early (`ps1-recomp` `references/differential-testing.md`,
  "Seek time"). Compare the counter per vblank against Beetle.
