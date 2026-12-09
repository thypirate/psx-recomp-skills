# 60 fps from in-between frames

Many PS1 3D games run their logic at 20 or 30 fps and hold each picture for 2-3 vblanks. Two ways to get 60:

- **Change the frame wait.** Find the end-of-frame wait (`while VSync(-1) < last + N`). If the game logic is fixed-step
  per game frame (check: walk for 2 s at N=3 and N=2 and compare the distance), lowering N speeds up the whole game.
  It is not a frame-rate unlock. Only engines with delta-time logic survive this; measure before trying.
- **Draw in-between frames** (the method that worked): keep the game at its rate and render extra pictures between
  two game frames it has already made, with every vertex moved partway. On the source port this added no game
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

## Pitfalls (each one cost a bug on a real port)

- **Draw what the GPU draws.** In-betweens must use the position the game frame really drew (snapped, welded or
  clamped), the same texture filter, the same dithering, the same colour depth and the same rule for which
  primitives are filtered. If the game frame and the in-between differ in any rule, the screen alternates at the game
  rate. Read these settings from the renderer, not from an environment variable a player never sets (and make test
  tools run with the player's settings, or they will hide exactly this).
- **Colour depth.** PS1 colours are 5 bits per channel: a full-screen additive glow of 7/255 rounds to 0 and adds
  nothing on hardware. Round in-between colours to 5 bits.
- **No partner.** Geometry entering view has no old position; geometry leaving view exists only in the old frame.
  For static level geometry, fit one map from new to old screen positions per frame pair (P3 is linear in view
  space) and use it for entering pieces; draw leaving pieces in their own place in the draw order, not as an underlay
  the scene covers.
- **Re-subdivided geometry.** The game cuts near polygons anew each frame. Corners new this frame need their old
  position rebuilt from their parents (same midpoint rule), and a corner shared by two paths must be interpolated the
  same way (homogeneous) in both, or seams open.
- **Behind-camera triangles.** Clip in-betweens at the camera plane and at the screen edges, like the GPU's
  projective path does; clipping only at the plane lets Gouraud colour from a far off-screen corner darken the visible
  part. Draw triangles the GPU would reject as oversize the same way the GPU does.
- **Zero-area and culling decisions** must be taken on the in-between's positions, not the game frame's welded or
  integer ones (a sliver of zero area in the game frame has area in between). Draw triangles of both frames that face
  the camera at the in-between moment (swinging legs).
- **Rotating parts** (rotors, wheels): a per-vertex straight-line lerp cuts the chord of the circle and makes a slab.
  Fit a rigid rotation per draw call (Horn's method, camera space) and turn by alpha x angle; hold a spinning part
  that is right at the camera at the newer frame.
- **Particles and sprites** have no stable vertices: identify each by address + life (a function override that only
  records and declines), so they move, grow and fade through in-betweens.
- **HUD and text**: untagged glyphs pair with the nearest identical glyph; when a digit changes it slides from a
  neighbouring slot. Treat "different image at exactly the same place" as a switch, not a move.
- **Layered effects** (reticles, trails): pair whole layers with the matching older layer.
- **Shared texture slots**: a game that copies each character's face into one VRAM slot before drawing it makes the
  in-between read the last character's face; snapshot per draw.
- **2D screens** (title, menus, memory card): skip in-betweens when neither frame has projected 3D.
- **Camera cuts and teleports**: interpolating across a cut draws a swoop through the level. Detect cuts (eye jump
  over a threshold, or a large change in orientation) and show the newer frame unblended. A mod that moves the
  camera itself (an orbit camera handing back on pause) must signal the cut explicitly: triangle matching still
  pairs most of the scene and blends a torn frame (22,400 flagged pixels vs about 600). One port's fix: the mod
  bumps a handoff counter; the scene capture records it when capture *starts* (input and camera run before the
  frame ends); a different counter between the two paired scenes means no in-between. Camera mods that move the
  view in and out (collision) must not reverse direction between game frames, or the in-betweens show it as flicker.
- **Fades and night-vision steps** are often the game's own uneven 20 Hz steps; check with 60 fps off.

## Latency and pacing

- Presenting every vblank exposes the driver's frame queue: with VSync, drivers may queue 2-3 frames. Limit frames
  in flight (fence after each swap) and measure aim/shoot feel against 60 fps off.
- Measure cost per in-between (build + submit) and watch for swap-bound pacing on weak GPUs.

## Testing

Burst-capture presented frames (`present_shot` burst) from a savestate with a held input, label frame kinds (a
corner marker in debug builds: game frame vs in-between 1/2), and run `scripts/flash_detect.py`. Use frame-exact
starts (N vblanks after the load) so runs compare 1:1. A capture tool can itself deliver frames out of order; drop
whole-frame outliers before counting.
