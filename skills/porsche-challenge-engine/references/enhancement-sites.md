# Hook sites per enhancement

What one complete port hooked, and what it learned. Read the matching ps1-recomp reference first for the general
method; this file adds where it lives in this engine. Signature ids are in backticks. Each feature was an option
with "original" kept one click away; the user chose the defaults after a playtest.

## 60 fps in-between frames

The race is 30 fps with fixed-step logic, so 60 fps means drawing one in-between per game frame from the game's own
geometry (ps1-recomp `references/smooth-motion-60fps.md`).

- **Capture point:** `drawotag_dma_call` (and `drawotagenv_dma_call`): the frame's ordering table is complete.
- **Identity:** a hook at each renderer entry (`track_mesh_*`, `segment_extra_mesh`, `car_body`, `car_part_*`,
  `driver`, `hills`, `segment_props`, `roadside_sprites`, `weather`) records list base, count, primitive size and
  buffer, so any packet address maps to (mesh, face). Hook every screen-XY store of those renderers too (about 160
  on the USA disc) so each corner carries its exact projection.
- **Instances:** cars share models and draw parts in loops. Key car pieces by the car record, the call site in
  `car_draw` and the loop index, not the model pointer; pair driver parts only with the same model from the frame
  before. Without that, one wheel paired with another and one driver with another.
- **Clipper pieces** (`near_plane_clipper`) take their parent face's identity plus a piece index; **weather**
  particles their index.
- **Wheels** turn up to about half a turn per game frame: pairing their corners collapses the rim into a sliver
  (faint wheels). Leave them unpaired and move the newer wheel with its own car's body (a rigid fit of the body's
  paired corners); the screen motion field is the ground's in a chase view and slides the tyres under the body.
- **Shadow:** pair it with its own car, not the ground.
- **Camera cuts:** above about 30 degrees of camera rotation between frames is a cut. In the race intro, also a cut
  when every car on screen jumps more than about 60 px (only while the race phase is countdown); one side-on
  close-up cut to another without turning.
- **Never-cleared buffer:** draw the older frame's image under each in-between, and into the widescreen margins
  (repeat its edge columns), or a rolled car flickers black wedges.
- **Oversize polygons:** decide at the in-between's own corners, the way the renderer decides (flag poles close to
  the camera flashed over half the screen, or flickered when PGXP kept them in the game frame).
- **HUD:** the rev needle goes through the GTE: keep it out of tagging and the motion field. Anchor additions at the
  end of the last scene primitive (some HUD is linked first). CLUT uploads in the list are palette animation: accept
  them.
- **Two players:** the list goes out through the plain DrawOTag call, not the one with a draw environment. Map the lower
  view's draw area to its buffer, put the view in every key, and fit one camera per view. Without the view, one car is
  paired across both cameras (spikes over player 2's car).
- **Keys that were too weak:** roadside trees (add the corner record), tyre marks (record, start point and corner number; the
  renderer's argument is the buffer index), and the 2D pool's upper end (the demo's logo).
- **Results on the USA disc:** in-betweens drawn on 95-100% of repeated frames on all 12 tracks, the championship
  race and time trial, at most about 10 ms each; RAM identical with 60 fps on and off when halted at the same frame.

## Widescreen

- `[widescreen] gameplay_state_addr` = the overlay id byte, value 2 (race); `gte_game_mode = true`. Menus and
  movies stay 4:3.
- **Screen-x keep tests** to widen while a wide view is active (keep -m..512+m, m = the revealed margin; at 4:3 the
  original test): `track_face_x_keep` (20 sites: 4 corners in each of five track renderers, keep if any corner is in
  -32..543), `clip_outcode_x` (8 near-clip outcodes, corner inside 0..512), `weather_x_keep`,
  `segment_extra_x_keep`. Without them poles, signs and barriers lost pieces in the margins.
- **Sky:** the gradient quad covers only the 4:3 width: widen its corners at `sky_quad_one_player` (and
  `sky_quad_two_player`). Its bottom edge follows the hill line; at `hills_exit` work out the real hill height at
  each new edge the way the game does, or a dipping hill leaves a gap under the sky. The panorama and hills widen by
  themselves (they go through the GTE).
- **HUD** stays centred 4:3.
- **Thin light streaks** at the edges with the camera close to scenery disappeared with PGXP.
- **Sky, two traps:** search the hill line only among hills linked in this frame, and give a moved corner the colour the
  gradient has at its place. Without both, the sky flickers on tracks with hills at the wide edges.
- **Two players:** the views widen and the sky fills, but the black line between them stops at the 4:3 edges. Link two
  black one-row quads into the finished list, one per view, marked to reach the wide edges.
- **Loading screen and opening wipe:** show the load 4:3 and clear the margins, but keep "restart race" wide. Stretch the
  wipe's right rectangle to the wide edge, and give the game its own values back when it reads the packet.
- **Splitter pools:** move them to the 8 MB RAM with more room (peaks seen: 1,035 quads and 1,372 triangles), and drop
  pieces out of view in both this frame and the last. The larger pools alone cost 13% CPU at a two-player start; with
  that drop and a cheaper pairing it was 5%.

## PGXP and close-up sorting

- Sub-pixel geometry, perspective-correct textures and the depth buffer, as in ps1-recomp
  `references/pgxp-geometry.md`. Precise triangles went from about 2% to 99.6-99.8% on four tracks; game RAM is the
  same with PGXP on and off. The PGXP build flavour changes the savestate layout: remake the save library.
- **Close-up sorting:** the framework left triangles near the camera out of the depth test, so in the intro
  close-ups cars and drivers kept the game's coarse sort (another car's number plate over a wheel, a headrest over
  the driver's face). Mark the vertex stores of the car renderers and `driver` for selective depth while their
  depth is under about 2048; this joins the car-detail option.
- **Precise culling** (PGXP NCLIP on exact positions) for cars: needed once full models are drawn far away.

## View distance ("far")

- Walk length: at `segment_walk_start` the walk length is in a saved register; raise it (18 for one player; keep
  the list under its 30 entries with a guard at 28). Two players keep the original.
- Cache balance: at `unpack_list_start` unpack more segments ahead and fewer behind (5 instead of 10), so the 24-slot
  cache holds the longer view.
- Depth: halve ZSF3 and ZSF4 at the start of each race view (`track_view`), so the ordering table holds twice the
  depth. This was the real limit: the walk alone changed nothing on screen.
- Drawn segments went from 8-10 to 17-20 with no slowdown (every frame still 2 vblanks). The race start can come one
  frame earlier, so scripted test drives play out differently; speed and handling are unchanged.

## Car detail ("full")

- Lift the distance compares at `car_part_distance` and `car_wheel_distance`: every drawn car keeps wheels and
  lights.
- **Every car with the full model** needs the framework's 8 MB RAM mode. At `car_slot_alloc` / `car_slot_count`
  make 8 full-model slots (running on into the low level's slots) and no low ones; around each `car_slot_copy_call`
  swap the game's bump-heap pointer to the RAM above 2 MB. At `car_level_fallback` / `car_level_cap` let the full
  level's cap follow the slots that hold a full copy. Decide from the slots in RAM, not a host flag, so a savestate
  from either setting draws correctly. Leave the ghost's fixed slot alone.
- With full models far away, turn on precise culling (above), or black bars cross distant cars.
- Saves made in 8 MB mode load only in 8 MB mode: keep a separate save library.

## Analog pedals

The game already drives with DualShock analog (engine-map, "Controllers"). A title pad transform presents a
DualShock while a host gamepad drives the pad: right trigger throttle and left trigger brake on the right-stick
axis, left stick steers, buttons and D-pad still work, small dead zones (about 10% on the triggers). "Original"
keeps the plain digital pad. No new handling: the game's own speed-dependent steering limit stays.

## Look

Stable texture filtering, fine dithering and a light sharpen/contrast post shader masked to 3D changed 10-34% of the
picture on the four tracks with the HUD unchanged. The movie filter did nothing: the intro movie does not reach the
framework's tagged movie path (open).

## Fast loading: not done

The track load (about 6.4 s of a loading panel) plays a faint sound throughout, so the framework's silence rule
holds host turbo off for every frame. The user kept the original load rather than cut that sound short.
