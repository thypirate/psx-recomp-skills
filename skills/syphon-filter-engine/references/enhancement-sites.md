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

- SF2 differs: its per-vertex off-screen bound is a scratchpad word stored at renderer start
  (`world_offscreen_bound_store`); widen its low half there, keeping the game's 0x3FF cap. The SF3 same-side and
  facing test sites do not exist in SF2 (see "Porting SF3 modules to SF2" below).
- **21:9 works with a better near clip.** SF3 first capped widescreen at 16:9 for a black wedge on the Tokyo hotel
  stairs, read as rooms never drawn for a wider view. The real cause: a wall corner just behind the camera kept
  in-range screen x/y and packed a zero depth, so the near-clip fix (which looked for saturated corners) missed it and
  the game's facing test dropped the wall. Recovering every zero-depth corner with negative view depth (any wide
  view, 16:9 too) fixed it; SF3 then offered "fit to window" up to 21:9. Small gaps at the left edge in two levels
  stay open, so room visibility may still limit very wide views.
- **SF2 up to 21:9 and split screen.** SF2 offers the same "fit to window" up to 21:9 (all 21 campaign levels and
  the ending checked at 4:3, 16:9 and 21:9 with no wedges; 16:9 pictures equal the earlier 16:9 build). Its
  two-player arenas split the screen vertically ([renderer.md](renderer.md#frame-structure)); the wide halves needed
  framework work, not game hooks: map the right half's draw area to its frame, and clip each half at the split line
  (`ps1-recomp` `references/widescreen.md`, "Split screen and native-wide targets"). The in-betweens had to keep both
  halves' draw areas too. All 5 arenas checked: both halves right at 4:3, 16:9 and 21:9.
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
  screen midpoint; otherwise keep the game's point. All three ports have since gone further and keep the polygon
  whole (next item); the placement rule stays for pieces that are still cut.
- **Near walls drawn whole** (SF1, SF2 and SF3, observed and shipped). The quad and triangle cutters run no GTE
  command in any of the three games (only `mtc2`/`mfc2` scratch use and `lwc2` for the size test) and halve
  texture coordinates and colours per channel, so a whole polygon loses no shading. With geometry correction on, the
  polygon skips the deferred pass, clamped ones included: pieces on a 20 s route went from 25,236 to 0 in SF2's GULAG
  and from 920 to 0 in SF3's Tokyo lobby, with no holes. In SF1 the clamped polygons had to be whole too, or a window
  wall beside the camera broke into slabs. The in-betweens' zero-area test must then skip clamped triangles (black
  wedge at a wall top in SF3). Method: `ps1-recomp` `references/pgxp-geometry.md`, "Subdivided near polygons".
- **Wall flicker in SF3** (observed, fixed): exact culling dropped nearly edge-on tunnel walls in Costa Rica that the
  integer test keeps; the game drops a quad on its first triangle's facing test, which removed bent near quads (the
  black wedge at a wall foot); and near-clip corners projected from integer view coordinates left a dotted seam in
  the Tokyo corridor. Rules in `ps1-recomp` `references/pgxp-geometry.md`, "Characters made of parts" (the items on
  world walls and on shared corners). SF1 and SF2 not checked for the same three.
- Depth buffer: leave it off for scenery (the game relies on draw order; a big far sky polygon wins inside the
  cargo plane). A depth test for characters and what they hold only fixes the pistol-in-the-leg.
  Why whole-scene depth fails (observed in 3 SF3 missions, inferred for 2 more): the engine links sky and backdrop
  packets into ordering-table rank 1, which draws first, at a depth (about 1,100-1,250) nearer than world geometry
  drawn later (about 1,580-1,810). The sky then covers interiors and black wedges cross alleys in 5 of 18 missions,
  and whole-scene mode also displaced the character-only mode. Mark backdrops at their emitter, or prove rank 1 is
  painter-ordered at every mission start, before offering whole-scene depth. SF3 then made whole-scene depth the
  default of its enhanced look: the backdrop is marked painter order at the world renderer's three link sites
  (`world_tri_link`, both `world_quad_link`), by an observer loaded from the title on that stays loaded with 60 fps
  off, and in-between frames exclude it from the depth test (method in `ps1-recomp` `references/pgxp-geometry.md`).
  SF3 first guarded the marks on the renderer call's return address plus the far bucket. That guard never matched,
  because inner calls overwrite the register first, and the depth-tested hills backdrop hid the ground in TRIAGE as a
  black band. SF3 now sets a flag at the backdrop's call and clears it after the call (observed, playtested).
- **SF2 depth buffer** (ported, on by default, playtested). Same backdrop scheme
  ([renderer.md](renderer.md#backdrop-sky-skyline-mountains)): with depth alone the backdrop covered the level (an
  AIRBASE corridor end wall showed the night skyline; a COLO mountainside and a HWAY cliff turned into sky). The marks
  sit at the same three link sites plus `world_quad_half` (a quad turned into a triangle moves its corner words; mark
  them again). Guard: the model-type byte the renderer saved (`backdrop_type_save`) is the backdrop type, and the OT
  entry is the far bucket, which also covers quads clamped back from the slot past it. Results: the AIRBASE wall went
  from 74,383 sky pixels to 0; all 21 scenes on vs off showed no new sky, HUD, text, fade or muzzle-flash occlusion;
  Classic and depth-off pictures matched the previous build exactly; RAM matched at 99 of 99 checkpoints. Known:
  character feet can sink a few pixels into the floor. For SF1, try the type-byte guard first: its sites match in SF2
  and SF3. In SF1 (observed) `backdrop_type_save` matches; `backdrop_model_test`, `backdrop_far_bucket` and
  `world_quad_half` do not, but the logic is the same (type byte, far bucket, quads clamped back one slot), and SF1
  has no quad-half relink to mark again.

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
- **Scrolling textures** (SF2 WRECK fire wall, SLUMS2 sewer water; [renderer.md](renderer.md#effects-and-2d)):
  the scroll copies come after the polygons and have no earlier copy to retarget to. Sampled from the frame-end
  snapshot, the fire wall stepped back one animation step once per scroll, at 60 fps only. Fix: a second VRAM
  snapshot at the DMA start of the list that holds the scroll, used by the polygons the scroll overwrites
  (`ps1-recomp` `references/smooth-motion-60fps.md`, "VRAM copies after the draws"). Back-steps 9-10 per window
  went to 0; 19 of 21 levels drew pixel-identical in-betweens (only the two scrolling ones changed).
- **Layers** (night-vision trail, reticle): pair whole layers by age/shape, not single lines.
- **SF1 sniper scope** (observed, fixed): the zoomed view is a second draw area inside the dark frame
  ([renderer.md](renderer.md#effects-and-2d)); keep it as a window of that frame. On CHURCH2 the scope went from 20 of
  60 right pictures to 90 of 90, and all 20 levels' start pictures stayed the same. SF2's recorder still picks the
  frame by triangle count, and its scope was not checked.
- **SF1 PARK fog** (observed, fixed): the green haze is a list sent after the scene, whose triangles carry projected
  corners. It was left out of the in-betweens, so the park flickered from dim to bright.
- **Particles**: key each sprite by its record address and life counter, so it moves, grows and fades. An ending
  sprite fades out anchored to the next triangle both frames share: compare that triangle's list counted from each
  frame's scene list ([renderer.md](renderer.md#frame-structure)). Compared by list number, the anchor fell after the
  scene, and the MOSCOW car fire flashed over Lian and her platform through the wall that hides it (16 flashes in a
  short walk, 0 after). Check such a flash with effect sprites off in the in-betweens, then list the ending sprites
  and their anchors. The same-look and fade pairing had the same weakness (next bullet).
- **Moscow snow and other untagged screen-space pieces** (SF2): the flakes, the HUD and other untagged pieces pair
  with a same-looking piece of the older frame in the same list. MOSCOW sometimes sends an extra VRAM-copy-only list
  ([renderer.md](renderer.md#frame-structure)), so compared by list number only about 20% of the flakes found a
  partner (MOSCOW2 98%) and MOSCOW's snow fell at 20 Hz while MOSCOW2's fell smoothly. Fix: store each primitive's
  list as an offset from its frame's scene list (set once the frame's scene list is known) and compare offsets in
  the same-look, old-partner and fade pairing. MOSCOW untagged scene pieces paired 99.1% after, HUD 99.4%; game
  frames at 20 fps, RAM and the savestate stamp stayed the same, and WRECK, DISCO and LABS1 in-betweens matched more
  shadow and HUD pieces. A playtester found it, not the flicker sweep: it steps, it does not flash.
- **Rain and tracers stay at 20 Hz in the in-betweens** (SF2, known limitation): rain drops and bullet tracers are
  untagged screen-space Gouraud lines ([renderer.md](renderer.md#effects-and-2d)). Pairing them like other untagged
  pieces (nearest same-looking line within 48 px) left 80-90% of SLUMS's drops unpaired, and some paired drops slid
  to a neighbour's place. One approach: pair each new head with an old head about one trail vector back, since a
  line's head-to-tail vector is its motion per game frame. A trial paired about 90% of the drops, and moved MOSCOW2's
  tracers in the in-betweens too. It was not kept (the user's call): the rain stays as in the original, at 20 Hz.
- **Subdivision corners near the camera** carry their own packet depth: the midpoint placement (PGXP section
  above) leaves a corner at the game's screen midpoint when the perspective point is more than about 8 pixels away
  (beside the camera, past the screen edge), and under PGXP's CPU mode that corner keeps the depth the game's
  arithmetic carried, not the mix of its parents. The GPU textures with that depth, the in-betweens textured with
  their own z: the WRECK ground slab near the camera and the 16:9 and 21:9 margin corners in DARKMUSE and HWAY
  flickered at 20 Hz. One per-corner ratio (native depth / in-between z, blended between the frames) fixed all
  three (59 flips to 0 on WRECK, 60 and 55 to 0 at 16:9); the widescreen widen rule was not the cause. A faint
  seam on the WRECK slab stays in the game frames at 20 fps too; it would need a framework change.
- **Fades**: the full-screen flat semi-transparent overlay gets a colour blended between the older and newer game
  frame at the in-between position (1/3, 2/3); pair overlays by order so night vision's additive green is not
  blended from the wrong one. Make it an option (Auto: smooth, original steps in Classic).
- **HUD lines** (SF3): the radar pointer and the hint leader lines (a "JUMP" hint) are plain GP0 line packets, so
  any change to how the in-betweens draw lines shows there first. The in-between drew them as an integer quad with
  another slope than the renderer's line, and the diagonals shimmered at 20 Hz at 60 fps (33 and 63 pixels on each
  in-between, 0 between game frames). Drawing them with the renderer's own line shape (`ps1-recomp`
  `references/smooth-motion-60fps.md`, "Draw lines as the renderer draws them") took both to 0; the turning radar
  pointer moves smoothly. Quick test spots: the first level's radar with the player still, then turning, and the
  first South Africa mission's jump hint, from the all-levels save library.
- **Flash colour blending** (SF3): in-between colours blend between game frames, which also stops the subway walls
  flickering. A one-game-frame flash becomes a ramp over the in-betweens with the same total light; a debug switch
  gives the hard step. Kept as is.
- **HUD glyphs**: a glyph drawn exactly where the older frame drew a different glyph of the same font is a change,
  not a move. Otherwise a changed countdown digit slides in from the same digit two slots away.
- **Colour**: round in-between colours to 5 bits per channel like the PS1 (faint glare 7/255 must add nothing).
- **Screen-edge clip**: in-betweens must cut behind-camera triangles at the screen edges as the game frame does,
  or Gouraud colour from a far off-screen corner darkens the wall in two of every three pictures.
- **Camera mod handoffs** (orbit camera released on pause or R1): triangle matching passes them as "no cut". The
  mod bumps a handoff counter, the scene capture records it at the first ordering-table capture of the frame, and
  a changed counter between the paired scenes skips the in-between. Peak torn pixels 22,000+ -> about 1,100.
- **Two-player split screen** (SF2 fixed, SF3 open): both halves draw the same rooms through two cameras with the
  same instance pointers ([renderer.md](renderer.md#frame-structure)), so identity tags collide across halves. SF2
  arenas showed a black wedge of missing near ground in the left half's outer strip in the in-betweens only (16:9
  first; later also at 4:3, which a sweep had read as clean), plus dark streaks. Fix: per-view tags and a camera map
  fitted per view (`ps1-recomp` `references/smooth-motion-60fps.md`, "Split screen has one draw area per half"); the
  night-vision trail staging is skipped in two-player. The wedge frames went from 16, 7 and 6 (16:9, 21:9, 4:3) to 0;
  two-player with 60 fps off and one-player in-betweens stayed the same. SF3 also has a vertical split
  ([engine-map.md](engine-map.md#multiplayer-arenas)); its in-betweens sometimes show the right half from the other
  camera without its HUD (none with 60 fps off), probably the same cause, not yet fixed.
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
  Sites, the same in SF3 and SF2 (the SF2 port is the SF3 module with SF2 addresses, playtested): the pad decoder
  hook is the `jal` right after the decoder's 4 stick byte copies (`lbu *,4..7(a1)` stored by `sb *,6..9(s0)`); the
  eye and direction calls of the camera update are `right_stick_a` and `right_stick_b`; the player's record is the
  follow object + 0x8C in both games. Test the handoffs on aim (L1 first person, R1 lock), pause and the death
  camera, and RAM with the option off against main. The hooks did not change SF2's savestate stamp: the level
  library still loaded.
- **SF2 camera collision** (ported with every SF3 rule and the Steady option, playtested). Every hook came from an
  existing signature ([signatures.md](signatures.md#which-signatures-the-sf2-camera-collision-hooks)); the world
  faces come from `world_flag_sum_drop_var`, not `world_poly_hook`. SF2's world records are unpacked: a corner
  record maps back to its source vertex by the 12-to-8 byte stride ([renderer.md](renderer.md#packed-projected-vertex)),
  the same sources the game's own face-list builder stores. World and actor faces use render y, opposite the eye
  transform. SF2 only: the camera keeps at least 48 units from the follow pivot (the player's head). With SF3's rules
  alone, backing into a wall or passing a tree pulled the view to 0-24 units, inside the head. A nearer wall eases the
  view to 48 instead of clamping (clamping jumped 318 to 48 in one update; ignoring the wall flickered in and out).
  Test aids that paid off: a measure-only mode (hooks run, nothing written) and a per-update trace of game distance,
  wall limit and shown distance. With it on, a scripted MOSCOW2 firefight ended differently: the different picture
  moved the 20 fps tick by one vblank, as 16:9 against 4:3 does, and the player's collision face list matched on
  matched ticks (`ps1-recomp` `references/ram-equivalence.md`). Off equals a build without the module (30 of 30
  checkpoints).
- **Keep the followed character drawn** (SF2; the user's rule: draw Lian as the original does, never hide her for
  collision, no fades of our own). A full sweep found Lian missing on AIRBASE with collision on, where Beetle drew
  her head large in front of the camera. Cause: the game's near hide rule
  ([renderer.md](renderer.md#character-renderers)). An unclearable wall held the view at the 48-unit minimum, which
  put her origin depth just inside the hide threshold (scanned: drawn at 49 units, gone at 48). Fix: when the game's
  own eye would draw her, keep the view out far enough that her origin depth stays a margin above the hide threshold
  for every bracketed position guess, capped at the game's eye; the floor rises at once and comes back a few units
  per update (`ps1-recomp` `references/camera-and-draw-distance.md`, "The game's own near rule"). Frames where she
  was hidden but the original drew her went to 0 on DISCO, SLUMS2 and AIRBASEX (15, 19 and 9 before); no A-B-A
  flicker at 60 fps; collision off unchanged.
- **Keep her solid where the original does** (SF2, a later fix): the same floor uses the see-through line wherever
  the game's own eye draws her solid, and the hide line only where it already draws her see-through (both lines in
  [renderer.md](renderer.md#character-renderers)). See-through-where-the-original-is-solid frames went from 38 to 0
  on six routes, none hidden. Cost: the view sits farther out on about 8% of updates (17 units on average, 40 at most,
  never past the game's eye). Check it by pairing the near value with the camera update it was drawn with
  (`ps1-recomp` `references/camera-and-draw-distance.md`). Enemies between eye and player were not tested. SF3's
  camera collision already keeps the see-through line where the game's eye draws the player solid; it has no
  hide-line floor where the original draws them see-through (not tested there).

## Draw distance, fog and level of detail

- Far limit = a global x 1.375 (`world_far_limit`, hook after the multiply).
  The **fog word** (`fog_setter` prints its address: low half = start, high half = shift, `0x3FFF` = no fog) is set together with
  the far value by the section setup; fully fogged polygons are dropped. The far limit is always past the fog end.
  To see further, move the fog out and raise the far limit with it, staying below SZ 8191 (packed depth wraps).
  The OT overflow test drops polygons past the end: clamp instead.
- The fog word is rewritten for each section during a frame: reading it from RAM at a random moment gives several
  values (the area's word most of the time, `0x3FFF` now and then). Read it inside the renderer hook, or take many
  reads and compare their distributions between builds.
- A longer scenery distance changes what the player sees in every level. SF3's port removed its Far / Farther /
  Maximum option to stay faithful and kept only the full-models fix (below), on by default.
- Objects have caller-given far limits (the origin tests).
- **Full models at distance**: the model-choice site (`far_model_select`, a `sw v1,*(sp)`) stores the chosen model;
  force the full model there. Guard the primitive buffer: if the last frame came within 16 KB of the end, use the
  simple models for a second. Peak use with full models was about two thirds in the busiest SF3 scenes.
- **SF2 full models** (ported, playtested; no longer-scenery option, as in SF3). `far_model_select` matched once and
  the draw loop around it is the same code as SF3's, including the depth fades that also read the simpler model
  (left alone in both). The guard samples the work pointer every vblank, because characters are drawn first
  and the room left at the hook says little about the frame's end ([renderer.md](renderer.md#frame-structure),
  primitive buffer). SF2 runs much closer to the end: the COLO opening peaks at 94%. Off equals a build without the
  module (168 of 168 checkpoints); on, the different draw cost can move the 20 fps tick by a vblank, as camera
  collision does.
- **SF2 guard with hysteresis.** The first guard (trip within 16 KB of the end, then simple models for a plain 60
  vblanks) flipped the GULAG guards between full and simple every 1-3 s while the player hung from a catwalk: that
  scene sits at the trip line with full models and well under it with simple ones. A distant character's full model
  costs about 4.5 KB of primitive buffer; a frame's use swings 1.5-3 KB with a still camera, and up to 72 KB at
  camera cuts. The fix trips 8 KB from the end, remembers the full models' extra cost at the trip, and goes back only
  after the hold and when the last frame plus that cost stays 4 KB inside the trip line. GULAG then had no switches,
  24 level saves none, and the COLO opening went from 39 trips to 2 and stayed under the limit. The original draws the
  simple model there steadily. SF3's guard is the same plain hold (inferred to flip the same way at its threshold).

## Frame pacing

- End-of-frame wait (`frame_end_entry`, `frame_vsync_wait`): `while VSync(-1) < last_stamp + vblanks_per_frame`
  (two `$gp`-relative globals), then stamps `last_stamp`.
  `vblanks_per_frame` = 3 from the EXE's initial data and is never written: 20 fps. Menus take another branch (wait 2).
- SF2 level starts (from the code and frame timing): the limiter waits with `VSync(2)` while a `$gp`-relative
  level-start count is between 1 and 11. Whether those first frames finish in 2 vblanks or need 3 depends on the
  emulated CPU and GPU time: on the port they took 2, on Beetle 3. Level starts are therefore timing-sensitive;
  compare a scripted opening after it settles (where the player lands), not at a fixed level frame.
- Logic is fixed-step per game frame: a count of 2 makes the game run 1.5x fast. 60 fps means in-between frames,
  not a lower count.

## Input

- The DualShock boots digital and the game never switches it to analog, so the stick acts as an 8-way D-pad.
  Lock the emulated pad in analog mode; add a deadzone (20% against drift) and map full stick travel to the full
  range (a full push otherwise reached about 72%, so the character walked instead of ran).
- SF2 is the same (observed in a playtest: the stick did nothing at the start of a level). Locked analog plus a 20%
  deadzone fixed it, config only: full tilt runs, half tilt walks, D-pad and buttons unchanged.
- Button masks (active low): L1 `0xFBFF` = manual aim, R1 `0xF7FF` = lock-on, Start `0xFFF7`. Square fires,
  Circle crouches.
- **Mouse aim** (SF3, then SF2 ported from it; opt-in; method in `ps1-recomp` `references/input-latency-loading.md`):
  the game updates its aim angles in two places, one in aiming mode and one while walking. Add mouse motion there once
  per game update. L1 takes about 5 game frames to switch into aiming, with the walking code still running: hold the
  motion for the first aiming update.
  - Both places are in one player aim update, the same 210-instruction function in SF2 and SF3 apart from jump
    targets, one call and the two player-record offsets it loads saved registers from. No signature yet. Find it by
    the run of four loads from `t1` (`lw *,*(t1)`): the run occurs three times in each EXE; keep the one inside the
    function whose only caller passes the player in `a0` and `sp+0x10` in `a1` (`addiu a1,sp,0x10` before the
    `jal`). Hook the first of the four loads (`lw v0,0(t1)`, aiming update; `t1` points at an aim vector on the aim
    update's stack, `sp+0x68` in SF2: word 0 pitch, word 4 yaw, in 4096ths of a turn) and the `lw v0,0x10(sp)` of
    the walking update, which adds the same vector to the heading. A write trace on the aim angles while turning with
    the pad confirms both.
  - Player records: the store right after a 0x2E0-byte allocation writes the player table; entries are 0x55C bytes
    apart in SF2 and 0x594 in SF3, with the actor at player +4 in both. The aim-mode word at player +0x24C reads 1
    during a level opening, 5 walking and 3 aiming with L1. The game zeroes the pitch entering and leaving aim.
  - Some level openings (SF2 TRAIN and LABS1) set the mode word to 5 before the aim update runs at all. Gate a test
    on calls to the aim update (a function trace or the hook firing), not on the mode word.

## Fast loading

- A faster emulated CD drive breaks this engine (see [engine-map.md](engine-map.md#disc-and-drive-behaviour)).
- Instead, run the host as fast as possible while `state == 1 && CD busy` (framework load predicate). SF3 Tokyo
  briefing: 6.1 s -> 4.6 s, and the game sees exactly the same frames. The briefing text typing (state 0) stays
  at normal speed. A generic "CD busy" speed-up misses this load because the drive plays music meanwhile.
- SF3 audio around the briefing load (observed): Cross on the title silences the music itself, the cutscene before
  the briefing is faded out by the game before the load, and the briefing music starts while the drive is still
  busy. A speed-up still running then swallows the music's start. Speed up only after the game has been silent for
  about half a second, and present on the wall clock during the speed-up so the briefing bar moves smoothly
  (`ps1-recomp` `references/input-latency-loading.md`).
- **SF2** (ported, playtested): the same level-load rule (load state and CD busy; a Mission Failed retry reloads in
  the same state, black), plus the asynchronous overlay load that waits, black and silent, before the level-intro
  movie. The pause menu uses that same state to load its overlay; the game's state stack tells them apart (the intro
  movie's state sits under it only in the first case). SF2's drive is not in XA mode during loads, so the framework's
  generic detector also catches the black data load after the title. New game into COLO: 7.2 s to about 6.4 s, the
  same 432 guest frames, RAM identical on and off. The briefing plays sound almost at once, so the silence rule keeps
  the whole briefing read at normal speed. The in-level disc streaming (a stall of about 1.6 s in MOSCOW2) is not
  part of it ([original-behaviour.md](original-behaviour.md)).

## Porting SF3 modules to SF2

SF2's widescreen, character-geometry, near-clip and 60 fps modules are ports of SF3's, and all passed a playtest.
General method: `ps1-recomp` `references/sibling-ports.md`. Every site was found by pattern (`scripts/find_sites.py`
plus reading the code around it) and registered on its exact SF2 instruction word. What differed:

- **PGXP.** SF2 does not pack projected vertices: world and character renderers store whole SXY words and reload them
  with `lwc2` before NCLIP, and the world quad's fourth corner is copied with `lw`/`sw`. The default runtime flavour
  drops PGXP at those reloads; the framework's PGXP hook flavour keeps it (0.3-2% -> 74-97% precise triangles over
  seven levels), with no game module. Snow in the Moscow levels is a level object, projected one vertex at a time
  and repacked on the CPU: PGXP's CPU mode fixed it (79% -> 96% precise there).
- **Character geometry.** The face-plate slivers SF3 had appeared in SF2 once PGXP was on. All of SF3's character
  and object hook words matched SF2 exactly (precise culling, weld, character depth test).
- **Widescreen.** See the SF2 bullet in "Widescreen" above: hook the bound's store, not a constant. The cell bound,
  the three origin tests, the size bounds and both small-triangle keep tests are the same code as SF3. Up to 21:9
  later, split screen included (SF2 bullet in "Widescreen").
- **Near clip.** SF2 has no same-side test: it sums the vertices' off-screen flags and drops a polygon whose vertices
  are all flagged, on either side (`world_flag_sum_drop_var`). Hook that drop and keep a polygon with a corner
  nearer than H/2. The facing test has no spare instruction between the GTE read and the branch, so hook the branch
  itself (`world_facing_branch_var`); the game's self-patch table can rewrite it to `bgez`, and then the stock test
  runs. Detect clamped corners by IR1/IR2 overflow too (`ps1-recomp` `references/widescreen.md`). World vertex records
  are 12 bytes from 8-byte sources ([renderer.md](renderer.md#packed-projected-vertex)). The port fixed streaks on a
  wall pressed against the camera, kinked wall tile lines beside it and a black wedge at the 16:9 right edge.
- **60 fps in-betweens.** Same cadence and list roles as SF3 ([renderer.md](renderer.md#frame-structure)). Tags go into
  the 12-byte world records and the character renderers' 12- and 8-byte records. SF2 turns some linked quads into the
  triangle of their second half: one more hook re-binds that packet. Moscow snow carries no tag (drawn outside the
  hooked renderers): it pairs as untagged screen-space pieces and falls smoothly once lists are counted from the
  scene list ("Moscow snow" bullet in "60 fps in-between frames" above). SF2's
  frame-build vblank already takes 19-21 ms of host time, so in-betweens on the emulation thread slowed heavy levels
  to 44-58 vblanks a second; the render thread plus a governor timed on the two-second vblank rate fixed it
  (`ps1-recomp` `references/smooth-motion-60fps.md`). The port moved the framework pin to SF3's (on the fork thypirate/psxrecomp,
  branch `feat/input-schedule`), which refused all earlier savestates (new overlay ABI).
- **Ported later, each playtested**: the enhanced look's rendering defaults and colour presets, the movie filter
  and button remapping (no game hooks: config, shaders and the framework pin); fast loading, camera collision, the
  whole-scene depth buffer and full models at distance (sections above, "SF2" bullets).
- **Ported last, each playtested**: "fit to window" up to 21:9 with two-player split screen in
  every width ("Widescreen" above), the right-stick camera ("Camera collision" above) and mouse aim ("Input" above;
  same aim update as SF3, found by the SF3 hook words; off, RAM matched the build without it).
- **Parity with SF3**: SF2 now has every SF3 feature on the parity list. The longer scenery distance is left out on
  purpose, as SF3 removed it.
