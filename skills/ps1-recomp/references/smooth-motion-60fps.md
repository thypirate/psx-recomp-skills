# 60 fps from in-between frames

Many PS1 3D games run their logic at 20 or 30 fps and hold each picture for 2-3 vblanks. Three ways to get 60:

- **Change the frame wait.** Find the end-of-frame wait (`while VSync(-1) < last + N`). If the game logic is fixed-step
  per game frame (check: walk for 2 s at N=3 and N=2 and compare the distance), lowering N speeds up the whole game.
  It is not a frame-rate unlock. Only engines with delta-time logic survive this; measure before trying.
- **Let the game draw the in-betweens itself.** If the logic counts elapsed vblanks, the main loop can run once more with a
  halfway state and a logic count of zero, and the state is put back afterwards. No triangle tags, no pairing, and it
  works with every renderer. Check this first: [smooth-motion-replay.md](smooth-motion-replay.md).
- **Draw in-between frames from recorded geometry** (the rest of this file, used on several ports): keep the game at its rate
  and render extra pictures between two game frames it has already made, with every vertex moved partway. On the source port this added no game
  latency: the game already shows each frame a few vblanks after building it, and the in-betweens fill that gap.
  Verify the timing for your game (when the OT is submitted, when the buffer flips). Framework docs: `docs/FRAME_RATE.md`, `docs/FRAME_GENERATION.md`,
  `docs/RENDER_PASSES.md` (older crossfade/render-pass interpolation was retired upstream; check what your version
  offers before building your own provider).

## Identity: which vertex is which

Interpolation needs the same vertex in both frames. Screen positions alone are ambiguous. Tag at the transform:

- Tag each vertex where the game transforms it (world: room + local coordinates; characters: instance + vertex data
  address; objects: instance + model + coordinates), with its exact projection.
- Follow the tag to the packet: the game's packed caches break PGXP-style provenance, so map cache address -> tag
  where vertices are packed, and packet word address -> tag where packets are completed. Then walk the ordering
  table and look up each primitive's words.
- Keep tags alive until the GPU consumes the packets; effects that re-send last frames' packets (thermal or motion
  trails) reach the GPU after the frame ends.
- Rooms or models drawn twice per frame need the instance in the key.
- Aim for ~90% of vertex words tagged and ~97% matched to the previous frame; log the ambiguous ones.
- **Static per-buffer packets.** Before designing tags, check whether renderers own fixed packet arrays per mesh
  and buffer (address = base + count x buffer x size). One racer drew almost every 3D face from such slots: the
  packet address normalised to buffer 0 is then the identity, with no per-frame tagging for those meshes.
- **Name the drawn thing.** A source tag needs an instance that names what is drawn (object or car record, call
  site, loop index), not the model pointer: shared models, part loops and renderers without an entry hook gave
  colliding keys and wrong pairs (one wheel's corner paired with another wheel's, one driver's with another's).
- **Hook every store.** A hook-site generator that walks a function must not stop at the first `jr ra` (early
  returns), nor classify a GTE store by the nearest GTE command above it (branches): use the store pattern. Diff the
  generated list against a whole-image scan of every `swc2` screen-XY store. One port's generator had missed 70 of
  160 stores; car bodies, drivers and roadside sprites bent in every in-between.
- **Keep the buffer index out of the key.** Some renderers take the display buffer as an argument. An instance key
  built from the arguments then never matches the frame before (tyre marks blinked), or matches only every second
  frame. Key by the record, and add something that changes when a record is reused (the point where a mark began).
- **Billboards need more than their own corners.** A tree or bush drawn around its projected foot has local corners
  that hold only its size, and one renderer call may draw a whole list. Two trees of one size then share a key, and
  an in-between stretches a tree from one place to the other: a one-frame spike across the screen. Add the object's
  record to the key.
- **Read projections without PGXP if you can.** A build flavour that changes the savestate layout (PGXP) makes the
  whole save library unusable; rebuilding the projection from GTE state at the hook avoids that.

## Pitfalls (each one cost a bug on a real port)

- **Draw what the GPU draws.** In-betweens must use the position the game frame really drew (snapped, welded or
  clamped), the same texture filter, the same dithering, the same colour depth and the same rule for which
  primitives are filtered. If the game frame and the in-between differ in any rule, the screen alternates at the game
  rate. Read these settings from the renderer, not from an environment variable a player never sets (and make test
  tools run with the player's settings, or they will hide exactly this).
- **Draw lines as the renderer draws them, not by the PS1 rule.** The game frames come from the framework's
  hardware renderer, and that renderer may not rasterise like the console: one GL backend drew a GPU line above 1x
  as a float quad through the two end pixels' centres, half a pixel longer at each end and half a pixel to each
  side, and at 1x with GL_LINES and a per-scale sample shift. The in-between drew each line as an integer quad from
  the first end to one past the last. On a diagonal that quad has another slope, so thin HUD lines (a radar pointer,
  a hint's leader line) landed on other pixels in every in-between and shimmered at 20 Hz; axis-aligned lines
  matched, which hid it. Read the backend's line code and copy its shape. Keep the integer corners for pairing and
  identity, and carry separate float corners for drawing, so the matching logic does not change while the pixels
  do. Paired lines then move between the two frames' exact shapes. The 1x path (GL_LINES) is not covered by a quad.
- **Colour depth.** PS1 colours are 5 bits per channel: a full-screen additive glow of 7/255 rounds to 0 and adds
  nothing on hardware. Round in-between colours to 5 bits.
- **No partner.** Geometry entering view has no old position; geometry leaving view exists only in the old frame.
  For static level geometry, fit one map from new to old screen positions per frame pair (P3 is linear in view
  space) and use it for entering pieces; draw leaving pieces in their own place in the draw order, not as an underlay
  the scene covers.
- **Re-subdivided geometry.** The game cuts near polygons anew each frame. Corners new this frame need their old
  position rebuilt from their parents (same midpoint rule), and a corner shared by two paths must be interpolated the
  same way (homogeneous) in both, or seams open.
- **Texture with the GPU's depth, not the in-between's z.** An in-between can put every corner in the right place
  and still flicker: the GPU weights a perspective-correct texture by each packet word's own depth (the GTE SZ or
  its PGXP value), not by the projection z the in-between moves the corner with. The two differ on corners the
  game builds on the CPU. A subdivision corner left at the game's screen midpoint keeps the depth the game's
  arithmetic carried, often one parent's (294 where the mix of both parents was 214), and PGXP's CPU mode passes it
  on. On one port that made a near ground slab and the corners of the 16:9 margin show another part of their
  texture in two of three presents. Fix: per corner, multiply the z behind the in-between's reciprocal z by native
  depth / in-between z, blended from the older frame's copy of the triangle to the newer one's. That one ratio fixed
  both bugs; two fix agents had each written it, and merging both would have applied it twice. Before you suspect
  clipping or the widescreen rule, dump the GPU's per-word depth and the in-between z for each corner.
- **Behind-camera triangles.** Clip in-betweens at the camera plane and at the screen edges, like the GPU's
  projective path does; clipping only at the plane lets Gouraud colour from a far off-screen corner darken the visible
  part. Draw triangles the GPU would reject as oversize the same way the GPU does.
- **Off-screen corners and a clamped motion field.** Corners the game makes when it clips a polygon against the
  camera have no old position, so a motion field built from on-screen samples moves them. A field that clamps to its
  edge cell gives a corner far off screen the motion of the screen edge: on one port such a corner moved +11,+3 px
  while its neighbours on the same wall moved +104,+33. The wall bent only in the in-betweens (a crease, a light
  wedge, a notch at the screen edge) and looked like flicker. Fix: for corners outside the field's grid, take the
  motion of the nearest few corners outside the grid that do have an old position (one port: the 4 nearest,
  weighted 1/(d^2+1)); keep the field inside the grid. A/B over every level: game frames unchanged.
- **Zero-area and culling decisions** must be taken on the in-between's positions, not the game frame's welded or
  integer ones (a sliver of zero area in the game frame has area in between). Draw triangles of both frames that face
  the camera at the in-between moment (swinging legs).
- **Rotating parts** (rotors, wheels): a per-vertex straight-line lerp cuts the chord of the circle and makes a slab.
  Fit a rigid rotation per draw call (Horn's method, camera space) and turn by alpha x angle; hold a spinning part
  that is right at the camera at the newer frame.
- **Wheels too fast to pair.** A wheel that turns near 180 degrees per game frame cannot be paired at all: the rim
  collapses into a sliver at the hub and the wheel looks faint at 60 fps. Leave its corners unpaired and place the
  newer wheel with its own car body: fit the body's rigid motion (R, t) from its paired corners, take each newer
  wheel corner back by R^T(v - t) and move it forward by alpha. The screen motion field is no substitute: in a chase
  view it is the ground's, and the tyres slid under the body.
- **Particles and sprites** have no stable vertices: identify each by address + life (a function override that only
  records and declines), so they move, grow and fade through in-betweens. A sprite that ends between two game
  frames fades out at its old place in the draw order, anchored to the next triangle both frames share. Count list
  positions from each frame's scene list, never by list number: the number of lists before the scene can change
  from one frame to the next (5, then 3 on one port). There no triangle matched, the anchor fell on a later list,
  and a fire sprite hidden behind a wall flashed over the player for one present. To check, turn sprites off in the
  in-betweens (the flash goes), then list the ending sprites and their anchors with a debug command.
- **HUD and text**: untagged glyphs pair with the nearest identical glyph; when a digit changes it slides from a
  neighbouring slot. Treat "different image at exactly the same place" as a switch, not a move.
- **Count lists from the scene list in every match across frames**, not only for sprite anchors: the pairing of
  untagged screen-space pieces (HUD, screen-space particles such as snow), fade overlays and anything else that
  needs "same list" in both frames. On one port a level sometimes sent an extra list after the frame-end entry, a
  VRAM copy and no triangles, and it counted as the next frame's first list. Matched by list number, only about 20%
  of the untagged scene pieces found a partner (98% in a sister level): the snow fell at the game rate while the
  camera moved smoothly. Store each primitive's list as an offset from its frame's scene list and compare that.
  A low pair ratio for untagged scene pieces and HUD in one level, against its neighbours, gives it away.
- **Layered effects** (reticles, trails): pair whole layers with the matching older layer.
- **VRAM copies after the draws.** In-betweens sample a VRAM snapshot taken at the frame's end, but the GPU drew
  each polygon from VRAM as it was at that point of the lists. Any later copy in the same frame that overwrites
  texels or a CLUT a polygon already sampled breaks it. Shared texture slots: a game that copies each character's
  face into one slot before drawing it makes the in-between read the last character's face; point each polygon at
  the copy's source, or snapshot per draw. Texture scrolls: animated fire or water shifted one column per step by
  VRAM copies at the end of the scene list. The frame-end snapshot then holds the next step, and on one port the
  animation stepped back once per scroll, at 60 fps only. Fix: at the list-DMA hook, if a list holds a copy that
  overwrites texels or a CLUT an earlier polygon of the frame sampled, take a second snapshot before that list
  reaches the GPU. Texture those polygons from it, unless a copy between that snapshot and the polygon writes the
  same area. Copies at the start of the lists, before any polygon samples them, are harmless. Give the early
  snapshot its own debug switch.
- **Static level geometry needs the world flag.** Without it the camera fit has no samples, and nothing carries
  geometry that leaves the view: black wedges at the screen edges in the in-betweens.
- **A HUD drawn through the GTE** (rev-counter needles, rings) must stay out of tagging, pairing and the motion
  field. Check in-betweens against game frames for the HUD, not only the 3D scene.
- **Find both ends of the 2D packet pool.** A HUD range taken from a race was too short for the attract demo, whose
  logo uses more 2D packets. The logo's last piece was HUD in one display buffer and scenery in the other, so it
  jumped sideways in every second in-between. Take the range from the pool's own limits, not from the packets
  seen in one scene. Move full-screen wipe rectangles with the scene, not with the HUD.
- **CLUT uploads inside the draw list** are common in racers (palette animation). Refusing such a frame dropped
  every in-between on those tracks; accept uploads outside the draw area.
- **Where in-between additions go.** When the HUD sits in the same list as the scene, "append after the scene
  list" lands on top of the HUD, and "before the first HUD primitive" breaks when the game draws some HUD packets
  first (an ordering-table rank at the far end). Anchor at the end of the last scene primitive.
- **A black hairline along a quad's diagonal** means the quad's two triangles took different paths (one paired, one
  not). Pair 2D quads by packet address, not per triangle by look.
- **Games that never clear the framebuffer** rely on stale pixels in holes of the scene (under the sky when the
  camera rolls, past the near ground). An in-between drawn on a cleared target shows black there. Draw the older
  frame's finished image (from the VRAM snapshot) as a backdrop first, and in native widescreen extend it into the
  margins too (one port repeated the image's outermost columns); otherwise a rolling car flickers black wedges.
- **Oversize at the in-between's own position.** The GPU drops a primitive too large on screen; the game frame then
  shows nothing there. Decide that from the in-between's own corners: one racer flashed a pole beside the track
  over half the screen for one present. When PGXP draws such a primitive in the game frame from its 3D corners
  (skipping the size limit), the in-between must keep it too, or it flickers. Follow the renderer's rule.
- **2D screens** (title, menus, memory card): skip in-betweens when neither frame has projected 3D.
- **Camera cuts and teleports**: interpolating across a cut draws a swoop through the level. Detect cuts (eye jump
  over a threshold, or a large change in orientation) and show the newer frame unblended. A mod that moves the
  camera itself (an orbit camera handing back on pause) must signal the cut explicitly: triangle matching still
  pairs most of the scene and blends a torn frame (22,400 flagged pixels vs about 600). One port's fix: the mod
  bumps a handoff counter; the scene capture records it when capture *starts* (input and camera run before the
  frame ends); a different counter between the two paired scenes means no in-between. Camera mods that move the
  view in and out (collision) must not reverse direction between game frames, or the in-betweens show it as flicker.
- **Cuts in racers.** A cut keeps most static track vertices on both sides, so a "too few matched vertices" test
  never fires. Measure the camera's rotation per frame from the fitted map and call more than about 30 degrees a cut
  (driving and orbit close-ups turned 0-5, a crash about 10, real cuts 72 and 99). A cut between two side-on
  close-ups of different cars turns nothing: during the intro only, also call it a cut when every car on screen
  jumps more than about 60 px (orbit moves stayed under 28, that cut jumped 154). Keep that test out of racing,
  where a car passing the bumper camera jumps 69-109 px.
- **Fades and night-vision steps** are often the game's own uneven 20 Hz steps; check with 60 fps off.
- **Spinning parts cut near the camera.** When the game subdivides a rotor blade near the camera at each game
  frame's angle, turning the cut pieces makes wedges. Record each original polygon before the game cuts it; in the
  in-betweens turn the original corners, clip them at the near plane and the viewport yourself, and draw the polygon
  once with its original texture coordinates, colours and texture page. Hold the newer frame only when no original
  was recorded.
- **Draws into the buffer on screen.** Some effects are drawn into the buffer being shown, at the start of the next
  frame's lists. One scope drew a black box there, then redrew the shown frame's scene, see-through and clipped to
  the box. On hardware the box stays for the whole hold. In-betweens built only from the newer buffer left it out,
  so the box showed on one present in three. After each in-between, redraw the newer frame's primitives that land
  on the shown buffer, in list order. Select them by draw area: an area inside the shown display region. A rectangle
  whose draw area spans all of VRAM needs a corner test instead. Draw them with no depth test, because their
  projected depth loses to the in-between's own copy of the same walls. Primitives the game writes straight to the
  GPU port belong here too. A redrawn copy of the shown scene must also move with the in-between, or the box trails
  the scene around it at the game rate. The copy resends the older frame's own packets, so match each copied
  triangle to the older frame's triangle by packet address and corner words. Then take the in-between corners of
  that triangle's partner in the newer frame. Vertex tags did not work: by the time the copy was walked, the newer
  frame had replaced most of the older packets' tags.
- **Walk display lists as the DMA does.** A next address with bit 23 set ends the list. Any other address wraps into
  the 2 MB of RAM. One game linked packets it built on the stack through a RAM mirror address. A walker that stopped
  at addresses past 2 MB never recorded the scene redrawn into the scope box. To find chains a walker misses,
  compare the list starts it saw with a GP0 dump. The dump shows each packet's wrapped source address.
- **Pick the frame's buffer from display-wide draw areas.** Choosing the area with the most triangles breaks once a
  small area redraws the scene: it holds about as many triangles as the main pass. Count only areas at least as
  wide as a display.
- **A zoomed view can be a window inside the frame.** One sniper scope draws the dark frame first (232 triangles)
  and then the zoomed scene in its own draw area inside it (1,251 triangles). The recorder took the area with the
  most triangles for the frame, so two pictures in three showed the zoomed view alone, stretched over the screen, with
  no scope, HUD or surround. Treat a draw area that lies inside the frame's area as a second view of that frame: keep
  both, give the window its own tags and camera map (as for split screen below), and interpolate its clip rectangle
  so it opens and closes smoothly. Check that no window is found on levels without one. Test every zoom weapon with
  60 fps on: the all-levels smoke never raises a scope.
- **Lists sent after the scene can hold projected triangles.** A rule that only lists without projected triangles
  may follow the scene dropped one level's full-screen fog layer from two pictures in three. The player saw a
  flicker; measure mean brightness per present with 60 fps on and off. Accept such a list by its draw area, and treat
  its triangles as part of the frame when they carry no tag.
- **Split screen has one draw area per half.** Each half of a two-player screen is its own draw area, half a
  display wide. A scene recorder that keys scenes by draw-area corner and keeps one area per frame drops the other
  half; one port's in-betweens lost the right half that way. Keep every area that tiles the displayed frame, pair
  each with its own area in the next frame, and do not apply the display-width rule above to the halves.
  Both halves usually draw the same rooms and characters through two cameras, with the same instance pointers, so
  identity tags collide across halves. One port's in-betweens paired a corner of the left half with its twin from
  the right half's camera and drew a black wedge of missing near ground (16:9 first, then also seen at 4:3). Fix:
  give every triangle its view (the draw area's clip rectangle: full, left, right), mix the view into the tags in
  split screen, let corners the renderer did not draw itself (subdivision pieces) take the view of the renderer call
  that made them, and fit the camera map for entering geometry per view.
  A top/bottom split on a racer had the same fault: spikes over the second player's car at the start. Set the view
  at the first call of each view and mix it into every instance key, also for cars, wheels and effects. Fit one
  camera per view, take the larger turn of the two for the cut test, and compare scenery only within one view.
  Count ambiguous corners, accepted fits and guessed corners before and after: 99 to 0, 45% to 100%, and 21,671
  to 757 on that port.
- **Dropping geometry is safe only against both frames.** An in-between position is a straight mix of the older and
  the newer one, so a piece out of view now can still show in between. Drop it only when all its corners are beyond
  the same side of the view in both frames, with a margin of a few pixels. Test in homogeneous coordinates
  (x < left * z), where a corner behind the camera also counts correctly.
- **Reproduce an in-between bug deterministically.** Savestate, an input route that starts at the load, a
  `present_shot` burst at a fixed vblank after the load, then a corner dump of the bad in-between. Probe one wrong
  pixel: list the older and newer corners of the triangles that cover it. On the split-screen wedge the older
  corners sat far right at large depth (the other half's camera) and the newer ones near and off the left edge.
- **Post-processing masks.** Some post shaders change only pixels marked as 3D, for example by a stencil bit. Such
  a shader needs the marks from the in-between's own draws. One port reused the game frame's marks. A 2D scope
  reticle was then sharpened wherever the older frame had 3D beneath it, and pulsed at the game rate. Mark each
  in-between triangle by the native renderer's rule. A 3D polygon sets the mark. A textured or large see-through 2D
  wash keeps it. Any other 2D primitive clears it.
  Since PSXRecomp `d61044afe` the runtime itself reads each in-between's marks from the provider: the provider sets
  the `PSX_PRESENTATION_MARK_*` flags on every primitive it emits. A provider written for an older pin sets none,
  so every in-between counts as all 2D and a post shader that uses the 3D mask pulses at the game rate (20 Hz on a
  20 fps game). The framework bump changes no config, so nothing fails at build time: when you move a game past that
  commit, add the mark rule to every in-between emit site in the same change, and compare a post-shader scene
  against the old pin.
- **Bind every texture slot the shader declares.** In-betweens that reuse the game frame's shader must bind a
  texture to every sampler it has, used or not. One port left an unused HD-texture slot empty: Windows and Linux
  drivers said nothing, a macOS driver warned and substituted a zero texture. A per-draw sampler audit found about
  119,000 such draws in under a minute (the audit is on the fork thypirate/psxrecomp, branch
  `main`, as `gl_sampler_audit`).

## Latency and pacing

- Presenting every vblank exposes the driver's frame queue: with VSync, drivers may queue 2-3 frames. Limit frames
  in flight (fence after each swap) and measure aim/shoot feel against 60 fps off.
- Measure cost per in-between (build + submit) and watch for swap-bound pacing on weak GPUs. Measure the way
  measuring-performance.md describes; most early pacing numbers on one port were wrong for a reason listed there.
- **Find out whether emulation has slack before budgeting.** If emulation already fills most of each vblank in heavy
  scenes, any in-between work on the emulation thread slows the game, however cheap the presentation is. The
  framework's render thread (`[video] render_thread`, `docs/RENDER_THREAD.md`) builds and presents the in-betweens
  beside emulation: in one heavy level 59.4 vblanks a second with it, 50.0 without, with identical RAM, game frames
  and in-between images. Two frames in flight (its default) gave the same input-to-swap latency as one.

### Cost of the pairing itself

A profile of one port's busiest scene (a two-player race start) gave these, none of which changed the picture:

- Medians by full sort took 5% of the time. A selection (quickselect) gives the same value. Test it against the
  sort on random input, with many equal values.
- A hash that scatters neighbouring packet words over a table of several MB makes every lookup a cache miss (4%).
  Hash the address of a group of 16 words and keep the words of a group together.
- Clearing large tables every frame costs more than using them. Give each entry a generation number instead.
- Look up a triangle's older twin once, not once per corner.

### A governor that skips in-betweens

Keep a safety net for slow PCs: skip in-betweens while the game cannot keep its speed, never the game frames.

- **Measure lateness as a rate over seconds.** Compare the time of the newest few vblanks with the time of the same
  number of vblanks about two seconds earlier, minus the nominal periods. A game that keeps up slips 0 however its
  frames jitter, because the runtime's pacer pays back each late vblank.
- **Do not read instant lateness.** At full speed, vblank times jitter 10-45 ms around the schedule. A governor timed
  at present time on the render thread, and one that kept pacer debt per vblank, both read that jitter as lateness
  and skipped most in-betweens: 20 pictures a second at full game speed.
- **React only to a lasting shortfall.** Limits of 30/60 ms of slip skipped 5-15% of in-betweens at full speed for
  nothing; 100 ms (about 5% of two seconds) for the second in-between of a hold and 150 ms for the first did not.
- **Never step back.** If the second in-between of a hold is skipped after the first was drawn, show the first one
  again, not the older game frame. A governor that flips between drawn and skipped in-betweens is itself visible as
  ground jitter.
- **Reset it on savestate restore** and after a stall the pacer forgives, as the runtime's pacer resets. A governor
  that was not reset stayed stuck after in-game savestate loads; loads at boot never showed it.
- Give it an off switch (environment variable and debug command) and counters (drawn, skipped, slip) for A/B runs.
- **Do not skip on one late-clock signal.** The runtime's late clock reports how often a present repeats
  (`repeated == 2` in one version). On a busy host at full speed it fired anywhere from 0 to almost 1,000 times in
  20 s at 60 vblanks a second. A provider that skips an in-between whenever it fires drops in-betweens in healthy
  runs. When porting a provider from a sibling game that has such a rule, measure how often the signal fires on
  the new game first; one port left the rule out and kept only the rate-based governor above.

## A second renderer

In-betweens that work with one renderer (OpenGL) prove nothing about another (Vulkan), even when the game frames match.

- **Read the drawn counter per renderer and per aspect ratio.** One port drew 0 in-betweens on Vulkan and looked like the
  original game, so no picture test failed. The renderer asked for an in-between only when one already existed, so
  the first was never made, and the widescreen path never asked at all.
- **Expect older faults behind the first one.** Once in-betweens appeared, they alternated with game frames that this
  renderer drew wrongly (walls beside the camera missing, a split-screen view over the divider). Compare its game frames
  with the first renderer's before you judge the in-betweens.
- **"Drawn" is not "smooth".** After the fix every requested in-between was drawn in the test runs, but at default
  settings on a quiet PC the heaviest scenes showed only 1-50% of them, against 99-100% on OpenGL. The changelog
  already said "now works" and had to be corrected. Measure the share shown, in heavy scenes, before you write the entry.

## Testing

- **Headless runs have no presenter.** With `--headless` (one framework version) nothing is presented, so no
  in-betweens are drawn and the provider's pair counters stay at 0. Run 60 fps checks with `--hidden-window`.
- **Is an effect stepping at the game rate?** Hold the camera still and measure how much the effect's region
  changes on each present. A region that changes only on the first in-between of each hold, and not at all on the
  other two, moves at the game rate (20 Hz on a 20 fps game): the in-betweens do not carry it.
- **Find the corners that bend.** A debug dump per in-between of every drawn corner (polygon, corner, emit path,
  where its old position came from, old and final position) shows which source moved a corner against its
  neighbours. Compare frames of a run with the fix switched off and on, one switch per fix.
- **Stepped captures and lateness.** Advancing the game one vblank at a time can mark every other vblank as late,
  so the provider holds the game frame instead of drawing in-betweens, and the capture shows a cadence the player
  never sees. Turn the late-present rule off for stepped runs (on the fork thypirate/psxrecomp, branch
  `main`: `PSX_LATE_PRESENT=0`) and check the cadence trace reads game frame, in-between 1,
  in-between 2. The game's own in-between governor reads the same stepping as a slow host: on one port, paused-step
  `present_shot` captures showed in-betweens only with the provider's governor switched off (its environment
  variable). Give the governor an off switch for that reason too. Real-time captures meet it as well: after a
  savestate load the governor holds in-betweens back for a while, so switch it off before you measure 60 fps
  flicker. Record the vblank span of each burst: a governor that drops to one present per hold (3 vblanks) changes
  what a per-present metric counts.
- **Does an animation step back?** Crop the animated region on every present, label each crop by the first
  animation frame it matches, and count presents whose label is older than the previous present's. To prove which
  VRAM snapshot an in-between samples, force its blend factor to 1 and compare the region's mean per present.
- **A constant count on every in-between is a shape mismatch.** If a region differs by 0 pixels between game
  frames and by the same count on in-between 1 and in-between 2 (33 and 33, 63 and 63), the in-betweens draw that
  primitive with another shape, not at another position. Look at how they rasterise it, not at interpolation.
- **Interpolated flicker escapes a flip counter.** Colour blending in the in-betweens turns an on/off flash into a
  ramp (a one-game-frame flash became 21, 28, 35, 41, 35, 28, 21: the same total light, full brightness for one
  vblank instead of three). A "returning flip" metric under-counts such a ramp at 60 fps. Measure game frames only,
  or by frame kind, before you conclude that 60 fps hides or softens a flicker. The ramp itself may be a deliberate
  trade (one port kept it because it stopped walls flickering); name the switch that gives the hard step.
- **Real-time 60 fps timing on a loaded host.** The late-present rule can hold back nearly every in-between on a
  busy machine (47-58 vblanks a second), even with no capture running. Run timing and flash measurements with it off
  (`PSX_LATE_PRESENT=0` on the fork) and check the cadence trace shows no held presents.
- **What is the game's own.** Render the same frames with the original look (vertex correction off, nearest
  filtering, no post shader, 60 fps off). A wedge or notch that is there too belongs to the game; leave it.

Burst-capture presented frames (`present_shot` burst) from a savestate with a held input, label frame kinds (a
corner marker in debug builds: game frame vs in-between 1/2), and run `scripts/flash_detect.py`. Use frame-exact
starts (N vblanks after the load) so runs compare 1:1. A capture tool can itself deliver frames out of order; drop
whole-frame outliers before counting. The detector orders files by the last number in the name: burst files named
with a frame-kind suffix after the index (`..._f0`) sort by that suffix, so rename them to `f_NNNN` first. Two
bursts with a hidden window can start in different phases of the hold: compare A against B by frame kind (game frame
with game frame, in-between 1 with in-between 1), not by index, and mask the host's on-screen display (a toast with
the wall time changes in every run) with `--ignore`.

- **Same-moment check.** Force the blend factor to 0 and compare each in-between against the older game frame in
  the VRAM snapshot: it separates producer bugs from ordinary motion differences.
- **Dumps make frames late.** Scenario dumps written inside the render path delay frames, and the governor then
  skips in-betweens because of the dump. Judge skip counts from runs without dumps.
- **Short recordings hide in-betweens.** A player's screen recording often repeats pictures (about 30 distinct a
  second at "60 fps"), so it cannot show which presents are in-betweens. Ask for a 60 fps recording with no
  dropped or doubled frames, the track and the camera view, and a savestate just before the moment.
- **Reproduce with content behind the effect.** A black box over a dark sky looks the same with or without the bug.
  The same box over lit ground showed it at once. Use the player's exact spot, or ask for a savestate there.
- **Know which present you captured.** Screenshots taken asynchronously in real time drop most samples. Paused
  single-stepping adds "late" presents that real time does not have. Record the in-between plugin's counters after
  each step (drawn, skipped, late). Their deltas tell an in-between from a game frame.
- **A test folder needs everything the player's folder has.** One copy lacked the BIOS module cache, so it booted
  another BIOS and every savestate load failed. Copy a complete, working folder and replace only the executable.
