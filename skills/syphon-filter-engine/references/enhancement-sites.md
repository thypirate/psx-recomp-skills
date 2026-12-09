# Enhancement hook sites

What each enhancement needed in the SF3 port, which engine code it hooks, and the traps found. No game addresses
here: names in `code` like `world_offscreen_bias` are signature ids; `scripts/find_sites.py` prints each one's
address in your own disc. Confirm before hooking. The general method
for each topic is in the `ps1-recomp` skill's references (named per section).

## Widescreen

General method: `ps1-recomp` `references/widescreen.md`. Widen **every** 4:3 test by the extra margin; 4:3 must
stay unchanged.

| Test | Signature | Note |
|---|---|---|
| Per-vertex off-screen flag, `|SX| - 200 > 0` | `world_offscreen_bias` (`addiu a3,zero,0xc8` after the RTPT loop) | Of 16 `addiu a3,zero,0xc8` in the EXE, only this one is a test; the rest are screen-size arguments. |
| Section/object origin test | `origin_test`, 3 copies (`sub t2,t2,a1`) | Callers pass half-widths 200/240/205; also a per-cell corner test. |
| Character small-triangle keep, `|SX| < 0xC3` | `char_small_tri_keep`, flat renderer and Gouraud twin | Without it characters vanish in the margin. |
| Size/subdivide x bounds +-192 | `size_bound_right` (bgtz) / `size_bound_left` (bltz) | Narrow bounds leave near walls in the margin unsplit: black wedges. |
| Facing (NCLIP) and quad-half tests | `world_facing_test`, world renderer | Fooled by clamped corners (behind the camera or far past the edge): take the winding from the true 3D corners and keep such quads whole for the GPU near clip. |
| Full-screen quads (fades, glare, photo frame) | draw offset 192,120 | Test full-screen quads in screen space (with the offset), not only in raw coordinates. Continue the photo-view black frame across the wide screen. Letterbox bars: extend opaque full-width bars. |

- SF2 differs: its per-vertex off-screen bound is a scratchpad halfword computed at renderer start from
  `addiu t1,zero,0xC0`; widen that. The SF3 same-side and facing test sites do not exist in SF2.
- **21:9 is not viable.** The engine picks which rooms to draw for a 4:3 view; a much wider view sees into rooms
  that are never drawn (holes behind stairwell walls). 16:9 rarely shows it.
- Kabul-alley "stripes": walls passing beside the camera were dropped when one corner went behind the camera
  (all-off-one-side cull plus clamping). The fix is a real near clip, below.

## Sub-pixel geometry (PGXP) and near clip

General method: `ps1-recomp` `references/pgxp-geometry.md`.

- Teach PGXP the packed vertex fields ([renderer.md](renderer.md#packed-projected-vertex)): x from `andi 0x7FF`,
  y from the shifted field, depth `SZ >> 3`.
- Characters: run NCLIP on exact positions ("precise culling"); welds and snapping to PS1 pixels only treat
  symptoms. Keep the depth when snapping, or perspective-correct textures warp.
- **Near clip**: keep polygons with a corner behind the camera and give each corner its homogeneous position so
  the GPU clips them. A corner at **exactly** `SZ = H/2` must count as behind the camera too: the GTE divide
  overflows when `H >= 2*SZ` (a `<` instead of `<=` gave a one-frame black wedge).
- Subdivision midpoints: put new corners where perspective puts them, if within about 8 pixels of the game's
  screen midpoint; otherwise keep the game's point.
- Depth buffer: leave it off for scenery (the game relies on draw order; a big far sky polygon wins inside the
  cargo plane). A depth test for characters and what they hold only fixes the pistol-in-the-leg.
  Why whole-scene depth fails (observed in 3 SF3 missions, inferred for 2 more): the engine links sky and backdrop
  packets into ordering-table rank 1, which draws first, at a depth (about 1,100-1,250) nearer than world geometry
  drawn later (about 1,580-1,810). The sky then covers interiors and black wedges cross alleys in 5 of 18 missions,
  and whole-scene mode also displaced the character-only mode. Mark backdrops at their emitter, or prove rank 1 is
  painter-ordered at every mission start, before offering whole-scene depth. SF3 then made whole-scene depth the
  default of its enhanced look: the backdrop is marked at three guarded sites in the title-time background emitter,
  by an observer that stays loaded with 60 fps off, and in-between frames exclude it from the depth test (method in
  `ps1-recomp` `references/pgxp-geometry.md`). Find SF1/SF2's backdrop emitter the same way before turning it on.

## 60 fps in-between frames

General method: `ps1-recomp` `references/smooth-motion-60fps.md`. Almost every bug is a corner with no partner in
the other frame, or an in-between that draws differently from the game frame.

- **Identity**: PGXP source tokens do not survive the packed cache words. Tag at the transform instead: world
  (key room + local coordinates), characters (instance + vertex data address, both twins), objects (instance +
  model + coordinates), with the exact GTE projection.
- **Actors** key on (model `a0`, instance `a3`) at the character dispatcher: stable over 1,130 actor-frames in
  SF3; new keys appear only on camera cuts.
- **Subdivided pieces**: label each piece from its source polygon; rebuild a new corner's older position from its
  parents with the same midpoint rule; interpolate corners shared by the main and far paths the same way.
- **Geometry entering view**: level geometry is static, so one camera map turns any old position into a new one.
  Draw pieces leaving the view underneath, in their own place in the draw order.
- **Face slot**: retarget polygons whose texels a later same-frame VRAM copy overwrites (one face copy each).
- **Layers** (night-vision trail, reticle): pair whole layers by age/shape, not single lines.
- **Particles**: key each sprite by its record address and life counter, so it moves, grows and fades.
- **Fades**: the full-screen flat semi-transparent overlay gets a colour blended between the older and newer game
  frame at the in-between position (1/3, 2/3); pair overlays by order so night vision's additive green is not
  blended from the wrong one. Make it an option (Auto: smooth, original steps in Classic).
- **HUD glyphs**: a glyph drawn exactly where the older frame drew a different glyph of the same font is a change,
  not a move. Otherwise a changed countdown digit slides in from the same digit two slots away.
- **Colour**: round in-between colours to 5 bits per channel like the PS1 (faint glare 7/255 must add nothing).
- **Screen-edge clip**: in-betweens must cut behind-camera triangles at the screen edges as the game frame does,
  or Gouraud colour from a far off-screen corner darkens the wall in two of every three pictures.
- **Camera mod handoffs** (orbit camera released on pause or R1): triangle matching passes them as "no cut". The
  mod bumps a handoff counter, the scene capture records it at the first ordering-table capture of the frame, and
  a changed counter between the paired scenes skips the in-between. Peak torn pixels 22,000+ -> about 1,100.
- Rotors turn about 60 degrees per game frame: fit each spinning part as a rigid body and rotate it; a straight
  per-vertex lerp makes a grey slab.

## Camera collision

General method: `ps1-recomp` `references/camera-and-draw-distance.md`.

- **Final camera transform** (a global block): 3x3 int16 rotation + eye int32 x,y,z at +0x14 (game space,
  y negative up). Built per frame, then copied into the render node. Hook the copy (`camera_transform_call`, eye
  at `s1+0x14`): world translation = -R * eye there.
- Do not correct the early eye: later game code overwrites it (`camera_eye_write_a`, `camera_eye_write_b`) and a
  copy-back makes render positions alternate.
- Camera objects: a list of 0x144-byte records, several of which write a shared eye block each frame (modes,
  spline). The look-at follow object holds the target pointer, a head-height position and a direction; desired
  position, a spring step and orientation are separate functions.
- The engine's own per-actor face lists only include world polygons with a vertex inside an axis box around the
  actor (half-size from a global). Big walls with far corners are missing, so walls the trailing camera hits
  arrive late. Collect walls near the camera from the world-polygon hook instead; also collect objects from the
  object renderer, but skip objects carried by an actor (holder field), or a held rifle becomes a wall.
- **The corridor pumping is original**: turning in a corridor, the game's own camera distance goes in and out
  (351 -> 111 -> 351 every ~1.8 s), wall-driven. A "firm camera" that removes the springs made turns worse (yaw
  ramps then dead stops). Offer a Steady option that holds the pulled-in distance briefly instead.
- **Pacing rules** that ended the in-out flicker: pull in by even steps that arrive with the wall, never past half
  the current wall distance; never back the view out while the game's eye moves in; hold while the game's eye
  moves out; drop predictions after two updates with no wall coming; follow the game's eye exactly when no wall is
  in the way (it bobs with the steps).
- **Right-stick orbit camera** (shipped as opt-in in SF3; general method in `ps1-recomp`
  `references/camera-and-draw-distance.md`): the stock analog control reads both right-stick axes for movement, so
  the default stays original. Centre only the game's decoded copy of the stick, in the pad decode, before game
  logic reads it. The camera update runs: copy the previous transform, compute a fresh eye and direction, then a
  shake pass that ends in the wall test. Rotate eye and direction together right after the eye compute, so the
  stock wall test clamps the rotated eye. Hand back on aim, pause, state change, transition or a scripted camera
  mode (the camera objects' mode field), and signal the in-between renderer at each handoff.

## Draw distance, fog and level of detail

- Far limit = a global x 1.375 (`world_far_limit`, hook after the multiply).
  The **fog word** (`fog_setter` prints its address: low half = start, high half = shift, `0x3FFF` = no fog) is set together with
  the far value by the section setup; fully fogged polygons are dropped. The far limit is always past the fog end.
  To see further, move the fog out and raise the far limit with it, staying below SZ 8191 (packed depth wraps).
  The OT overflow test drops polygons past the end: clamp instead.
- Objects have caller-given far limits (the origin tests).
- **Full models at distance**: the model-choice site (`far_model_select`, a `sw v1,*(sp)`) stores the chosen model;
  force the full model there. Guard the primitive buffer: if the last frame came within 16 KB of the end, use the
  simple models for a second. Peak use with full models was about two thirds in the busiest SF3 scenes.

## Frame pacing

- End-of-frame wait (`frame_end_entry`, `frame_vsync_wait`): `while VSync(-1) < last_stamp + vblanks_per_frame`
  (two `$gp`-relative globals), then stamps `last_stamp`.
  `vblanks_per_frame` = 3 from the EXE's initial data and is never written: 20 fps. Menus take another branch (wait 2).
- Logic is fixed-step per game frame: a count of 2 makes the game run 1.5x fast. 60 fps means in-between frames,
  not a lower count.

## Input

- The DualShock boots digital and the game never switches it to analog, so the stick acts as an 8-way D-pad.
  Lock the emulated pad in analog mode; add a deadzone (20% against drift) and map full stick travel to the full
  range (a full push otherwise reached about 72%, so the character walked instead of ran).
- Button masks (active low): L1 `0xFBFF` = manual aim, R1 `0xF7FF` = lock-on, Start `0xFFF7`. Square fires,
  Circle crouches.

## Fast loading

- A faster emulated CD drive breaks this engine (see [engine-map.md](engine-map.md#disc-and-drive-behaviour)).
- Instead, run the host as fast as possible while `state == 1 && CD busy` (framework load predicate). SF3 Tokyo
  briefing: 6.1 s -> 4.6 s, and the game sees exactly the same frames. The briefing text typing (state 0) stays
  at normal speed. A generic "CD busy" speed-up misses this load because the drive plays music meanwhile.
