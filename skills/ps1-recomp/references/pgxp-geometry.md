# PGXP: sub-pixel geometry and perspective-correct textures

The PS1 rounds every projected vertex to a whole pixel and draws textures affine. PGXP keeps each vertex's exact
projection alongside the integer one, so the GPU can draw at precise positions (no wobble) and with perspective
(no texture swim). Framework docs: `docs/ENHANCEMENTS.md` (section G1: how it works, validation, measured
regressions and what reference implementations do), `docs/config_schema.md` (packed-coordinate options),
`docs/STABLE_TEXTURE_FILTERING.md`.

## Measure coverage first

Use the runtime's geometry-correction statistics (`geom_correction` at the time of writing) with a hi-res capture
(`screenshot_hires`; the plain screenshot is native VRAM and blind to PGXP). Report the share of precise triangles
per scene, and which triangles are native or mixed. Mixed triangles (some vertices precise, some not) crack meshes;
partial coverage can look worse than none.

- **Try the framework's PGXP build flavour first.** On another game the correction options gave 0.6% without it and 95-99%
  with it. The default runtime flavour can drop the precise value where a
  renderer stores projected XY and reloads it (`swc2` then `lwc2`), or copies a corner with plain `lw`/`sw`. The
  PGXP hook flavour (at the time of writing an argument to the game runtime's CMake function) keeps it. On one game
  that alone took precise triangles from 0.3-2% to 74-97% across seven scenes, with no game module. The flavour
  changes the savestate ABI tag, so older savestates are refused (sibling-ports.md, "Framework pin and savestates").
  If the states hold no data of the flavour, converting the tag in a copy of the library can work: prove it with equal
  logic traces on old and new builds before you use the copy.
- **Attribute what is left.** Split the non-precise share by what it is (effects, letterbox bars, HUD). In one
  scene snow was 67% of it, letterbox bars 20% and HUD 6%; world, characters and objects were already all precise.
- **Values split and rebuilt on the CPU.** Effects projected one vertex at a time (RTPS), then split into halves and
  repacked with CPU arithmetic, lose precision in the basic mode. PGXP's CPU mode (`pgxp_cpu_mode`, tier 2) carries
  it through add, subtract, shift and merge: that scene went from 79% to 96% precise. Check guest RAM identity on
  every level with it on and off, and look for side effects (radar blips also moved off the pixel grid).
- **Effects on finished screen points.** Water ripple or heat haze adds an offset to the projected x after the GTE. The
  stored value no longer matches the exact one, so whole levels fall back to native (27-75% precise against 95-99% on the
  same game's other levels). Hook the store: take the exact place, add the same offset without rounding, store the
  matching whole pixel. Marks set on the stored point were lost when the pixel differed and the game copied the point with
  `lw`/`sw`.
- **Measure per level.** The levels with a special effect stand out in a table, not by eye.

## A light mode: name the copies yourself

Full tracking of loads and stores is the largest cost of PGXP. On two ports it took 60 to 77 % more CPU time in play.
Both now tell PGXP only about the places where the game copies a corner, for 2 to 12 %, and let the full tracking run
in menus.

1. List the copies from the disassembly with a script: GTE to table, table to packet, table back to the GTE. One
   engine needed 4 hooks, another about 100.
2. Compare with full tracking on fixed scenes: share of exact triangles, and the pictures.
3. Log real scenes for a corner that reaches the GPU without an entry.

Rules that each came from a visible fault:

- **A move into a GTE register makes PGXP forget the exact corner.** Where the game loads corners back for an area
  test (NCLIP), hand over the exact ones right at that instruction.
- **Leave clamped and oversized polygons rounded:** a corner at the screen limit, or a side longer than the GPU
  accepts (1023 x 511). With exact corners a polygon that the console drops was drawn, as a beam over the whole
  picture.
- **New corners of split walls** belong at the middle weighted by depth, on the game's own edge line.
- Texture levels and anisotropic filtering need the depth of a corner. They do nothing on polygons that PGXP does not
  follow.

## Packed vertex formats

PGXP follows exact values through moves, loads/stores and 16-bit halves. Many engines pack a projected vertex into
one 32-bit word with bit fields (for example x in 11 bits, y in 11 bits, depth in the top 10) and unpack it per
triangle with shifts and masks. Plain half-word tracking loses the exact value there (one port: 7% precise).
Tracking fields at any bit offset through `sll/srl/sra`, `and/or/xor`, `andi/ori` restored it (95%). Pitfalls found:

- An exact zero half produced by masking (`andi 0x7FF`) can crowd out the real field when OR-ed: let an exact
  integer half yield its slot to a sub-pixel field, and track depth per slot.
- Validate with a predictor: find which packed values lose precision (for example `(packed >> 16) & 0x7FF == 0`)
  and check the loss rate before and after.
- Write a unit test with a non-integer vertex (for example 10.5, 7.25) through the pack/unpack sequence.

## Characters made of parts

Models are often rigid parts (head, face plate, torso) transformed separately. On the PS1 their shared edges meet
because both round to the same pixel; at exact positions they miss by a fraction and open slivers.

- A weld (snap a precise vertex onto an earlier one at the same integer pixel) closes most, but on small distant
  models it joins unrelated vertices and the shape changes as the model drifts across pixel boundaries. Weld only
  when the triangle's longest precise edge is a few pixels or more, and only vertices at the same depth.
- Stitching by distance cannot tell which corners belong together (jaw pulled into neck); a real stitch needs the
  part structure from the renderer.
- The hole that remained on one port was the **back-face cull on integer positions**: thin triangles edge-on on the
  integer grid but front-facing at exact positions were culled, while their neighbours were drawn corrected. Running
  the cull on precise positions (an opt-in the framework offers to mods) closed every hole.
- **On world walls the exact cull can also open holes.** It replaces the whole-pixel sign in both directions, so it
  also drops nearly edge-on walls that the integer test keeps. One port showed a black slit between a tunnel wall and
  its ceiling that grew for about 16 frames, vanished and came back. Never drop a world face the integer test keeps:
  draw it if either sign says front. A quad needs more care when the game tests only its first triangle and drops
  the whole quad on it: a near quad is slightly bent at exact positions, so test the second triangle too and draw
  the half that faces the camera. Use the same rule in the 60 fps in-betweens.
- **Both sides of a shared corner must use the same source.** Where one path keeps the polygon for the near clip
  with corners you projected yourself from integer view coordinates, and its neighbour uses the GTE's exact result,
  the corner lands a fraction of a pixel apart and a dotted seam shows. Take the GTE's exact vertex for every corner
  in front of the camera; use your own projection only for corners behind it.
- Keep depth even when you snap a vertex to its PS1 pixel, or perspective texturing turns affine on those triangles.
- If any per-frame "forget this word" or "mark depth" calls are added at store sites, cover every store site of
  that renderer (a whole-EXE scan of the `swc2` sites tells you when you have them all).

## Depth buffer

The PS1 has no depth buffer; games sort triangles into coarse ordering-table buckets and rely on that order. A
global depth buffer breaks scenes built around it (a far sky polygon wins over a near one drawn later) and makes
coplanar decals and bodies on floors fight. A selective depth test (only characters and what they hold, against
each other) fixes in-model sorting errors such as a gun inside a leg, without touching scenery and HUD. Keep it
optional; check each "clipping" report against Classic first (the bucket sort causes some in the original).

Whole-scene depth fails in a specific way worth knowing: engines link sky and backdrop packets into the first
ordering-table bucket, give them a depth nearer than the world drawn later, and write depth. Later walls then fail
the depth test, so the sky covers interiors and black wedges cross alleys (5 of 18 missions on one port). Blanket
rules (ignore opaque, push far, exempt the HUD, a larger tolerance) did not fix it. Mark backdrops where they are
emitted, or treat that bucket as painter-ordered only after proving it at every mission start. With that done,
whole-scene depth can be a default of the enhanced look: one port turned it on after (1) an observer that is always
loaded (not only when 60 fps is on) marked the backdrop at its guarded emit sites, so it draws in the game's own
order; (2) 60 fps in-between frames recorded the validated GTE SZ of ordinary projected triangles and left the marked
backdrop out of the depth test; (3) a survey of every mission (54 on/off pairs over 18 missions) found no new sky,
HUD, text or effect occlusion (the largest differences were foliage edges); (4) the equivalence gate showed both
profiles identical before and after. Keep the classic look on the original draw order, and keep a switch to turn
depth off. A/B depth changes with `screenshot_hires` (native `screenshot` cannot see PGXP) from the same
savestate and frame, count pixels that differ by more than 16 levels, and attribute a pixel through its
ordering-table bucket plus submission order (the GPU packet ring may exist only in debug builds). Frame-rate samples
of 4 s were noise (depth on measured faster than off): use 20 s or more, three runs, mean and p95.

Marking the backdrop on a second game of the same engine showed what the guard needs:

- **Mark at the link sites.** Hook the instructions that link a finished packet into the ordering table, and mark
  that packet's corners painter order (drawn in the game's order, no depth test or write), from the always-loaded
  observer described above, not from the 60 fps module (which may share the link sites). Code that later rewrites a
  linked packet (for example turning a quad into the triangle of its second half) moves the corner words: mark them
  again at their new place.
- **Guard so only the backdrop is marked.** A return-address guard works only if the backdrop has a call of its
  own; count the direct calls of the renderer first (one game had a single call for every world model). Otherwise
  use the renderer's own state: the model type it saved (often in the scratchpad) when it chose the far bucket for
  the backdrop, plus the bucket index of the link.
  Check every primitive kind: on one game quads first got the slot one past the far bucket and the renderer clamped
  it back, so test the entry the link really writes (after the clamp), not the index computed earlier.
- **Prove that the mark fires.** One guard compared the return-address register with the backdrop's call site, but
  inner calls had overwritten that register by the time the packets were linked, so it never matched and nothing
  reported it. A black band across one level was then taken for the game's own draw distance, and a whole
  longer-draw-distance feature was built before the software renderer, and the depth buffer switched off, showed no
  band. Count marks per level and fail the check on zero. Set a flag at the call and clear it after the call returns
  instead of reading the register. Before you call missing scenery "original", look at it once with the depth buffer
  off.
- **Validate on every level.** One screenshot pair per level, depth on vs off, from the same savestate and frame.
  Expect small residuals: world-vs-world crossings of a few pixels and character feet sinking a few pixels into the
  floor (not noticeable in play on that port). Fix anything larger. Check that Classic and depth-off pictures match
  the previous build exactly, and that the RAM gate (ram-equivalence.md) still passes.

Near the camera the depth buffer may not apply at all: one framework version left every triangle with a corner
nearer than a threshold (`PSX_PGXP_DEPTH_NEAR`, 1024) in painter order. In a racer's close-up intro, cars and
drivers then kept the game's coarse sort, and another car's mirrored number plate drew over a wheel. Fix: mark the
vertex stores of the car and driver renderers for selective depth (`psx_mod_pgxp_mark_depth`, turned on with
`psx_mod_set_selective_depth`) while their depth is under a limit, so they sort by real depth at any distance. Keep
it behind the car-detail option, so "original" keeps the game's order.

See-through parts are a separate case. A cutout such as a headrest can be a semi-transparent polygon, drawn after the
head in front of it, and a depth test for opaque polygons only leaves it on top. Test marked see-through polygons
too, but let them write no depth (on the fork thypirate/psxrecomp: `psx_mod_set_selective_depth(2)`). Do not mark the
car's shadow on the ground: it broke into slivers.

## Models torn open beside the camera

The GTE flags a corner nearer than half the projection distance H, and renderers leave out every face that has one.
A car passing the camera then misses a door or a wing for a few frames. The original does this too.

- **Look for the game's own close-up path first.** One racer halves the matrix and H for near cars, so that faces
  survive to half the distance, but only on the branch of the low model. Forcing the full model skipped it and tore
  the car open. Take the game's own test on your branch too.
- **Closing the rest:** just before the transform, move a too-near corner straight forward to the limit, if the face
  has another corner in front. All faces that share the corner get the same point, so the body stays closed.
- **Not while the camera is inside the model's outline.** An intro camera that flies through a car then sees the
  faces the game leaves out, as large dark shapes. Find the camera in the model's axes by inverting the GTE matrix.
  Its rows can have different scales (the first two carry the screen's shape): divide each by its own squared length.
- Long flat pieces on the ground (tyre marks) are better cut at the near depth than moved.

## Subdivided near polygons

Games cut big near polygons into pieces on screen, placing new corners at screen midpoints (sometimes with a
one-pixel nudge). Perspective does not put the midpoint there, so straight edges bend at each cut. Placing new
corners where perspective puts them (within a few pixels of the game's choice), and giving every piece projection
records, keeps paintings and walls straight. The game re-subdivides every frame, which matters for 60 fps.

**Better: do not cut them at all.** With perspective-correct texturing there is no reason left to cut, and the
placement rule leaves corners behind: with an 8-pixel limit, 14,010 of 72,657 new corners on one route stayed at the
game's place, and walls still bent. Three ports of one engine now draw the polygon whole when geometry correction is on:

- First check in the disassembly that the cutters only halve texture coordinates and colours and run no GTE
  lighting or depth-cue command; then keeping the polygon whole loses no shading.
- Include polygons with a corner squashed onto the screen edge by the GTE's clamp. Cut, their pieces start from the
  clamped corner and do not meet: a wall beside the camera broke into offset slabs for two game frames. Give such
  corners their unclamped position and let the GPU clip.
- The 60 fps code must not call such a triangle empty. Two corners far past the edge clamp to the same packet word,
  so a zero-area test on packet words drops the triangle and leaves a black wedge in the in-betweens only. Test the
  real positions.
- Keep the game's own cutting in the classic look, where textures are still affine. Put whole and
  whole-when-clamped behind separate switches for A/B runs. Check every level for holes and dark flashes.

## The player's switch

The launcher had no row for geometry correction in the version used. Ship a small mod package of your own that calls
`pgxp_mod_request`, and set `[video] pgxp_mod_only = true`; that package is then the player's switch. Without it only the
config files can turn the correction off.

## Look and checks

- **Headless runs have no PGXP depth buffer.** Compare pictures with the real renderer in a hidden window.
- **Replay one kept savestate per variant.** Two separate runs drift apart, and the difference is then not the option's.
  Assert that the state loaded before you take the picture.
- **Precise culling and the depth buffer are separate choices.** Test each on every level of this game instead of switching
  them on by habit. One port kept culling (it removed dark inner faces) and left depth off (0.001% of the picture on
  average, and a cost at the widest view).
- At high internal resolution the PS1 dithering pattern becomes a visible checkerboard: use fine (scaled) dithering.
  Dithering applies to texture-modulated polygons; the GPU does not dither axis-aligned rectangle primitives, so
  drawing a textured quad as a rectangle changes its look.
- Sharpening post shaders make small faces and far textures sparkle; keep them light and 3D-only (HUD untouched).
- Things that look like PGXP bugs but are original: texture shimmer without mipmaps, animation quantisation,
  ordering-table swaps. Check Classic.
- **Gaps the PS1 rounded away.** Exact positions show the model as it was built. On one port a held handgun floated
  0.4-0.8 PS1 pixels above the fist: the PS1 floors both to the same row, so they touch on hardware, on Beetle and
  with vertex snapping on. Compare the exact and the integer positions of both parts before calling it a bug. The
  user left it as the original; a real fix would move the held object's corners in the game module.
