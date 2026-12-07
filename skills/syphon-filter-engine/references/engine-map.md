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
  (`game_state_read`). SF2: found by signature at a different `gp` offset than SF3; values not observed yet. A
  nearby SF2 global that changes every frame is a double-buffer pointer, not the state.
- `$gp` differs between SF2 and SF3, but the fog, far-limit and pacing globals sit at the same `gp` offsets.
- **Level index**: the level loader indexes a level table (wraps past 0x26 to 0; SF2 bound
  0x2B, 43 levels), picks a
  directory by index range, mounts `\FOG<n>\<LEVEL>.FOG;1`, loads INIT, then opens files under `\<LEVEL>\`.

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
  Level code probably comes from `\FOG\%s.FOG` archives (`\%s\%s.BIN;1`); not checked. No TITLE2; adds
  `\MPLAYER\MPTITLE.HOG`.
- **Overlay header**: u32 ID + 9 zero words, content from +0x28. Code does not always start at +0x28 (some level
  overlays have data first). SF3 IDs: INIT 0, MENU 7, MENU2 8, MOVIE 9, TITLE2 0xB, TITLE 0xC, GENERIC 0xD,
  ARENA1 0xE, AFRICA1 0xF, AFRICA2 0x10, JUNGLE3 0x11. Some IDs match the game-state value the overlay serves.
- **Overlay-region floor**: because the arena is inside the EXE text range, the framework treats overlay code as
  EXE text by default, fails the text guard and interprets it. Set the floor to the arena start.

## Level packs (.FOG)

- Container: a header of two u32 (a fixed tag, then the total sector count), then 18 entries of 28 bytes from
  offset 0x10: `{char name[20] (padded with a filler byte); u32 start_sector; u32 sector_count}`, 2048-byte
  sectors; an empty entry is 0,0.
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

## Lazy object linker

- Level object handlers (lights, glass, doors, ...) are bound lazily. An object registry in the EXE's data
  holds records: `[4-instruction stub][handler ptr][flag][name]`, names such as
  `OBJ_LIT`, `OBJ_GLSS`.
- Stub: `lui t0,*; ori t0,*; jalr a1,t0; nop` jumps to a trampoline at the start of the EXE's text, which jumps to a
  resolver. The resolver reads the record at `a1+8`, binds the handler (level object code loaded over EXE text),
  sets the flag.
- The stubs and trampoline run interpreted in the port; the cost is negligible. Do not fight them.

## Self-modifying code

- During gameplay the engine writes `nop` over one `jalr` inside the world renderer (SF3: a `jalr t0,t1`
  early in the function; signatures `smc_nop_writer` and `smc_patched_jalr`). From then on the renderer no longer
  matches the EXE image, fails the text guard and runs interpreted (~680,000 instructions per lobby visit).
- Fix: compile the patched variant through the framework's runtime-patch profile (a profile image of the patched
  function range plus a variant guard on its checksum). Check whether SF1/SF2 do the same: arm a write trace on
  the renderer's text during gameplay.

## Disc and drive behaviour

- The briefing screen is the level load (state 1); its bar is the real progress.
- The engine dislikes a faster emulated CD drive: at 2x-4x the load gets slower, at 6x and above it hangs on the
  briefing. Speed up loading by running the host faster during the load state instead
  ([enhancement-sites.md](enhancement-sites.md#fast-loading)).
- After a seek the drive must report standing by, not reading: SF3's intro movie and title menu broke when the
  drive model said "reading" right after a seek (a framework fix, but this engine exposes it).
