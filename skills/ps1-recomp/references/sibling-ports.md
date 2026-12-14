# Porting features to a sibling game on the same engine

When one game's port is finished and another game on the same engine starts (a sequel, a prequel), most
enhancements can be ported instead of rebuilt. One project ported widescreen, PGXP, a character-geometry fix, near
clipping, 60 fps in-between frames and an analog-stick fix from a finished port to its engine sibling, one feature
per branch. This file is what made that work and what still differed. Read hook-sites.md first.

## Find each site by its pattern, not its address

- Code moves between games, regions and revisions. Take the reference port's site list, describe each site as an
  instruction pattern (3-8 instructions around it; branch and jump targets, address halves and registers that differ
  wildcarded) and search the new game's boot EXE and overlays. An engine-specific skill may already ship such
  patterns.
- Check every pattern against the reference game too: it must hit there exactly once. The patterns that hit in both
  games, and the ones that do not, are the map of what changed.
- Register every hook on the exact instruction word found in the new game, so another disc or revision fails closed
  instead of patching the wrong code. In each ported module's header comment, put the reference game's address next
  to the new one.
- A pattern with no hit is a design difference, not a search failure. Read the new game's code there before porting
  the hook. Examples from one sibling: the facing test had no spare instruction between the GTE read and the branch
  (the reference port hooked that instruction), so the branch itself was hooked; a per-vertex off-screen test read a
  bound that the renderer computed per call into the scratchpad instead of testing a constant, so the hook moved to
  the store of that bound.
- A hit is still a lead. Confirm each one in a live run (the hook's counter fires in the right game state) before
  trusting it. Then run the module on every level (playtest-loop.md, "All-levels save library").

## Re-derive every data-layout assumption

A ported module carries the reference game's data layouts in its code. Check each one before reuse:

- **Vertex storage.** Packed (bit fields in one word) or plain screen-XY words? If the sibling does not pack, the
  packed-field tracking and the identity mapping through packed caches are not needed. On one sibling the
  framework's PGXP build flavour alone (pgxp-geometry.md) made 74-97% of triangles precise, with no game module.
- **Record strides and source mapping.** One sibling's world renderer wrote 12-byte vertex records (screen XY,
  depth plus an off-screen flag, colour) from 8-byte source vertices, so a record pointer maps to its source as
  `source_base + (ptr - record_base) / 12 * 8`. Its two character renderers used 12-byte and 8-byte records. A
  module that hard-codes the reference game's stride tags the wrong vertices.
- **GTE clamping.** A module that detects "clamped" corners by saturated screen coordinates misses corners whose
  view x or y overflowed IR1/IR2 (16 bits) before the divide. RTPT then stops the screen x at `H * 0x7FFF / SZ`,
  which can be well inside a wide screen at large depth. One sibling's near-clip port had to add that test. Also
  check for corners just behind the camera with ordinary screen coordinates and depth 0 (widescreen.md).
- **Extra code paths.** One sibling turned some linked quads into the triangle of their second half; the 60 fps
  module needed one more hook there to re-bind that packet's corners.
- **Code outside the hooked renderers.** Effects drawn by level-object code (for example particles projected one
  vertex at a time and repacked on the CPU) carry no identity tags and may lose PGXP precision. Find them from the
  coverage numbers (pgxp-geometry.md) and decide per effect.
- **Shared hook sites.** Two modules on one instruction need the framework's per-mod hooks; check both still fire.

## Re-measure timing and cost

- Measure the frame cadence and the role of each ordering table again (hold length in vblanks, lists per frame,
  which list holds the scene and which the HUD). They may match the reference game exactly.
- The cost may not match. One sibling's frame-build vblank already took 19-21 ms of host time, so the reference
  port's 60 fps module, cheap there, slowed the sibling to 44-58 vblanks a second. Measure before porting a time
  budget (measuring-performance.md, smooth-motion-60fps.md).
- Re-check the reference port's guards and limits, not only its sites. On one sibling the camera-collision rules put
  the view inside the player's head until a minimum distance was added (camera-and-draw-distance.md); the
  full-model fallback had far less primitive-buffer headroom (94% against about two thirds); and the backdrop
  depth mark was guarded by the model type the renderer saved, not by a call's return address (pgxp-geometry.md).

## Feature-parity checklist

Before calling the sibling port done, list every feature from the reference port's README and changelog and check
each one in the sibling. Let the user mark what to port and in which order, and record the gaps in the project
notes. Items that are easy to forget because they are not "big" features:

- rendering defaults of the enhanced look (filtering, dithering, depth test) and colour presets;
- the movie filter, button remapping, analog-stick mode and deadzone;
- each widescreen width the reference offers (16:9, wider, fit to window);
- draw distance, camera collision, right-stick camera, mouse aim, fast loading;
- the 60 fps details as separate checks (screen fades, spinning parts, HUD), not one "60 fps done".

## Framework pin and savestates

- The sibling may start on an older framework pin. A feature that needs the reference port's framework fixes moves
  the pin. A pin move or a build flavour (such as PGXP's) can change the savestate ABI tag or the codegen hash; the
  runtime then refuses every earlier savestate (`abi_tag=<old>(want <new>)` in one version).
- Plan for it before the move. Either stage header-patched copies for the first test round (rewrite only the ABI
  field; the payload stays byte-identical; test copies only, never the player's files, never shipped), or remake the
  all-levels library natively on the new build. A scripted library makes the second cheap. Say in the test kit which
  one it holds. One project used patched copies for a playtest, then swapped in native saves made with the same
  executable.
- A pin move does not always change it. Before remaking a library, make one fresh save on the new build and compare
  its stamp words in the header with an old save, then load an old save. On one bump the stamp stayed the same and
  the old library loaded on both builds. A library that does not load can also be older than the last game-side
  change that moved the stamp: check that before blaming the pin.

## Moving the framework pin

A sibling usually trails the reference port's pin by a number of framework commits. Moving it is its own branch:

- **List the commits between the pins** and what each needs from the game. Some need game-side work with no config
  change: since PSXRecomp `d61044afe` the 60 fps provider must set presentation marks on its in-betweens, or
  post shaders pulse (smooth-motion-60fps.md, "Post-processing masks"). New options (a performance display, side
  fills for 4:3 screens) may need a line in the game's manifest or option list.
- **A framework fix made for one sibling reaches the others.** Before bumping a sibling's pin past a framework fix
  made for another game on the engine (split-screen widescreen, toolchain setup), check whether the sibling has the
  same bug, and say in its changelog what the bump fixes there. On one bump the sibling's two-player split screen
  stopped at the 4:3 edge in wide views on main; the bump filled the right half, and the changelog had to say so.
- **Do not port every game-side rule with it.** A rule the reference provider has for its own host may misfire on
  the sibling; measure first (smooth-motion-60fps.md, "Do not skip on one late-clock signal").
- **RAM equivalence across the move** (ram-equivalence.md): expect small differences where interrupts land, with
  game state equal. Classify them before calling the move unfaithful.
- **Pace before and after** on the same routes (measuring-performance.md). On one bump every level read the same or
  faster.
- Rebase the branch on the current main before committing; update the README and changelog with what players see.

## Branches

Port one feature per branch, in the order the user chose. Branch each from the previous one when they touch the same
files (the hook-site list in the game config, the build's source list). The pull requests then stack; merge them as
multi-agent.md, "Stacked pull requests", describes. Two branches that each add hook sites to one list conflict at the
second merge: combine both lists.
