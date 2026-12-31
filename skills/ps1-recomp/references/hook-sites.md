# Finding hook sites in a new game

Almost every enhancement needs the same map of the renderer: where vertices are transformed, where screen
positions are stored and packed, where polygons are culled, cut and linked into the ordering table, and where the
frame waits. This recipe finds those places in any PS1 3D game. Framework docs for the hook mechanisms:
`docs/MOD_PACKAGES.md` (guarded instruction callbacks, immediate selectors, bounded patches),
`docs/MOD_FUNCTION_REPLACEMENTS.md`, `docs/MOD_MEMORY_ADDRESSES.md`, `docs/WIDESCREEN.md` (cull sites),
`docs/FUNCTION_DISCOVERY.md` (`--scan-widescreen`).

## The recipe

1. **Find each renderer from its GTE result stores.** Search the code for `swc2` of the screen-XY registers (SXY0-2,
   GTE data registers 12-14) after `RTPT` / `RTPS` (and `mfc2` reads of them). Each distinct store site is a
   transform path: world geometry, characters (often a flat and a Gouraud twin), objects/props, particles, 2D.
   Count them; a whole-EXE scan tells you when you have them all.
2. **Look for screen-size immediates near them** for cull and bias sites: half-widths and heights (160, 120),
   200/0xC8, 195/0xC3 and similar margins, 320/240/256, 0x200/0xF0, the draw offset the game uses. Many are call
   arguments (screen sizes passed to setup functions), not tests; confirm each by its use (a `slt`/`sub` + branch).
   Example from one game (Syphon Filter 3, USA): of 16 `addiu a3,zero,0xc8` in the boot EXE, one was a real test
   (right after the world renderer's RTPT loop, setting an off-screen bit when |SX| - 200 > 0); the other 15 were
   screen-size arguments.
3. **Trace who writes a primitive.** Arm a write trace (`wtrace`) on the packet/ordering-table buffer or one packet
   you see on screen; the PCs that write its XY words are the sites that build it. Faster and surer than reading.
4. **Function boundaries**: an entry is the instruction after a `jr ra` and its delay slot, usually `addiu sp,sp,-N`.
5. **Register each hook on the exact instruction word** (address + expected word), so a different disc revision or
   overlay fails loudly instead of patching the wrong bytes. Overlay code needs a guard per variant.
6. **Store the byte pattern, not only the address** in your notes: the instruction words around the site. The same
   engine's other games (or other regions) can then be searched for the pattern.

## What to map, and why

| Site | Needed by | Notes |
|---|---|---|
| Vertex transform (RTPT/RTPS) | PGXP, 60 fps identity, camera collision geometry | RTPT triples are not always triangles; polygons are often assembled later from indices |
| Screen-XY packing | PGXP, widescreen | games pack x, y and depth into one word (for example 11+11+10 bits); depth may wrap |
| Per-vertex off-screen flags | widescreen | a `|SX| > constant` test setting a flag bit |
| Polygon cull tests | widescreen, PGXP | all-vertices-off-one-side, NCLIP back-face, "too small" keep tests, OT range |
| Object/section/room tests | widescreen, draw distance | origin-vs-half-width tests, often duplicated in several functions |
| Near-polygon subdivision | PGXP, 60 fps, near clip | a deferred, often recursive pass that cuts big near polygons on screen |
| Packet link into the OT | PGXP projection records, 60 fps tagging | the point where a primitive is complete |
| Camera matrix and eye | camera collision, 60 fps | the final transform the renderer uses each frame |
| Far limit / fog word | draw distance | far limit is often derived from the fog end |
| Frame wait | 60 fps, latency | the end-of-frame VSync wait and its vblank count |
| Pad read | input | analog mode, deadzone, button masks (active low) |
| Load state | fast loading | a state word that is set only while a level loads |

## Recording what you found

For each site keep: address, instruction word(s), the function and its role, how you confirmed it (trace, live
`write_ram` experiment, A/B screenshots), and the game state where it runs. A live experiment is often the fastest
confirmation: change one immediate with `write_ram` while the game runs and watch the screen (for example,
widening one cull constant filled the empty widescreen margins immediately, which proved that site was a cull).

## Pitfalls

- Copies: engines often have the same test in two or three functions (world, characters, objects). Fixing one
  leaves the bug in the others. Search for the pattern once you know it.
- Scratchpad buffers: renderers often keep transformed vertices in the 1 KB scratchpad (`0x1F800000`); polygons
  read them back by offset. Two parts of a model can write different scratchpad copies of "the same" vertex.
- Code that is patched at run time or lives in an overlay needs its own guards per variant.
- A hook shared by several mods at one site must be allowed by the framework (hooks per mod id); check before adding.
- Each new hook site may change the savestate compatibility stamp. In a later framework version new hook sites
  kept it; read the header of a fresh save before you remake a library (playtest-loop.md, "Savestates").
- Plugin hooks fire only at the sites the config lists (`mod_instruction_sites` under `[recompiler]`), even with
  `PSX_FORCE_INTERP` running everything in the interpreter. A probe hook at a new place needs the site added and a
  `generate`; until then it silently never runs. The same silence follows a hook registered under the package name
  instead of the plugin id, and a hook moved to a new address without the config. Count the calls of every new hook.
- Two plugins on one instruction run in the order their packages activate. A hook that adds primitives to a list must
  run before one that walks the list: put it on an earlier instruction. A package that needs another (8 MB RAM) may
  activate before it: check the mode per frame, not at activation.
- A game may draw with its stack in the scratchpad, next to live matrices. Adding a level to a recursive splitter
  there overwrites them: switch to the main stack for the extra level.
- The 16-bit offset of a load or store is sign-extended (made-up example: `lui a0,0x8016` + `lw a0,0x9000(a0)` as
  raw bits reads `0x80159000`, not `0x80169000`). Reading the offset as unsigned once sent one port to a word inside
  overlay code; always add the signed offset to the `lui` value.
- A hook inside a main loop that never returns did not fire after a savestate load on one port (cause unknown). Hook a
  function the loop calls instead, and test every hook right after a load.

- **A default that is silently off.** In a mod manifest write `default = "true"`, as a string. A bare `true` was read
  as "false" in the version used, so the feature was off for every player without saved settings. Test a start without
  saved settings.
- **Label ids** (`:label`) work for overrides only. A filter hook registered with one never runs, without a message.
- `fn_filter` ranges leave out their upper end: for one function use `lo = f, hi = f + 4`.

## Calling the game's own code from a hook

`psx_mod_call_guest` runs a game function from a hook, for example to draw a model with the game's own renderer. Lower
`$sp` first so that its stack arguments do not land on the caller's, save and restore the GTE registers, and pass
parameters in a record the game does not use at that moment.

## Replacing a hot routine with native code

When one drawing routine takes most of the host's time (measuring-performance.md, "Find the hot guest function"), a C
version can write the same packets. Prove that it is the same:

- A check build keeps the native routine's writes apart, lets the game draw, and compares every word at the next call.
- For the finished build, hash each completed draw buffer by the game's own clock in the old and the new build, on every
  level. Start a fresh process for each state: several loads in one run vary. Some scenes have two start variants; compare
  the same variant.
- Keep a switch that runs the game's own routine.
- A hook on a branch the game can patch at run time (a self-patch table that flips `bltz` to `bgez`, for example)
  matches only the variant you registered; the other runs the stock code. Decide whether that is what you want, and
  count both.
