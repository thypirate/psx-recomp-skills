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

## Seeds that point into the arena

First-pass seeds are direct-JAL targets of the boot EXE. Targets inside the zero-filled arena are calls into
overlays; compiled as boot-EXE functions they would be zeros. Check after `generate` whether they were excluded or
emitted. If emitted, they are dead weight guarded by byte checks (the dispatcher compares the function's bytes with
the image before running native code), not wrong code, but they bloat the build: prefer declaring the overlay so
they become roots of the right image.

## Coverage

Play from the title into real gameplay (a scripted input route or a savestate) and read the dispatch counters
(`overlay_loader_status`: native vs interpreted) and the run report the runtime writes on exit. Then list
interpreted PCs by region (BIOS kernel, EXE text, overlay arena) and the hottest ones: the run report's
`interp_detail` has per-address counts by place (see `docs/RUN_REPORT_INTERP_DETAIL.md` if your version has it).
Overlay code counted as place "text" means the floor is wrong (section above).

Typical causes of interpreted code, and fixes:

| Cause | How it shows | Fix |
|---|---|---|
| Overlay arena inside the EXE text range | overlay PCs counted as EXE text, text guard blocks native code | lower the overlay-region floor (above) |
| Overlay or level module not declared | interpreted PCs inside the arena / slot | declare the image and its entries |
| Entry points unknown | runtime overlay compiles each session | declare entries found in play or from tables |
| **Self-modifying code** | a function in the EXE fails its text guard forever after some frame | find the writer (`wtrace` on the code word), declare the patched variant (runtime-patch / profile image of the patched bytes) so both variants compile |
| Small runtime-written stubs (lazy linkers, trampolines) | a few interpreted dispatches per second | correct and usually negligible; a recompiler gap if it decodes past the stub into data |
| Recompiler cannot translate an instruction | `TODO`-style markers counted by the generated-code audit | fix the recompiler; a stub with more "unsupported" instructions than it has instructions means the walk ran into data |
| BIOS kernel code | interpreted PCs in kernel RAM | usually framework scope |

Lowering the overlay-region floor further, so more EXE text counts as overlay, can also let self-modified code
compile; check the cold LLE BIOS boot afterwards each time.

Measure interpreted instruction counts per session before and after; a port went from about 29,000 interpreted
dispatches in one level to about a hundred by declaring its level code. Whether the interpreter costs frame rate is a
separate measurement: compare at equal settings.
