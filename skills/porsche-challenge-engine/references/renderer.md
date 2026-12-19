# Renderer: how a race frame is drawn

Observed on the USA disc in a race frame capture (debug-tools build, 504 draws) and in the decompiled renderers.
Signature ids are in backticks.

## Frame and buffers

- 512x240, two buffers, swapped every race frame (30 fps). The menus use the same layout, 2D only, and upload 4 to
  32 images to VRAM every frame.
- `race_draw` draws far to near: sky gradient quad, four background panorama quads, far scenery, track, near ground,
  cars and objects, then the HUD (all 2D, last: position, time, checkpoint and laps on top; mini map bottom left;
  rev counter and gear bottom right, the needle drawn through the GTE).
- All 3D surfaces are flat-shaded textured or lit Gouraud; the only colour gradient is the sky. One blend mode
  (half transparency), mostly on the HUD.
- The game never clears the framebuffer. When the camera rolls, a band under the sky stays undrawn and shows the
  previous picture.
- Mirror mode flips screen x right after each vertex store (x' = 511 - x): hooks must read positions after the
  flip.

## Static packets per buffer

Almost every 3D face owns a fixed packet per display buffer:

    packet(face i, buffer b) = list base + (b x count + i) x primitive size

A mesh record holds four primitive lists, each {count, vertices, packet base}. The same face sits at a fixed
address in each buffer, so the packet address normalised to buffer 0 identifies it across frames. The buffer index
is passed into each renderer.

| Renderer | Signature | Lists and notes |
|---|---|---|
| Track view pass | `track_view` | Builds the visible segment list (walk along the track graph, `segment_walk`), then draws each segment (`segment_draw`). Start of each race view: the place to set per-view state. |
| Track meshes | `track_mesh_near_a`, `track_mesh_near_b`, `track_mesh_far_a`, `track_mesh_far_b` | F3 (0x14 bytes), F4 (0x18), FT3 (0x20), FT4 (0x28). Each segment has a near and a far version of two lists. Each player has its own packets. |
| Segment extra mesh | `segment_extra_mesh` | First stores go to a scratch area, then static packets. |
| Near-plane clipper | `near_plane_clipper` | Cuts far-renderer FT4 faces near or across the camera plane into FT3 pieces from a bump pool: the only per-frame track packets. Tag the pieces by their parent face. |
| Car draw | `car_draw` | Per car: model level, then body, parts, wheels, lights, driver. |
| Car body | `car_body` | G3 (0x1C), G4 (0x24), GT3 (0x28), GT4 (0x34), lit with the GTE colour commands. |
| Car parts | `car_part_a`, `car_part_b`, `car_part_c` | Same list scheme (wheels, shadow, lights among them; which is which was not pinned down). |
| Driver | `driver` | A 9-part model, drawn for every drawn car; no distant version. |
| Hills and far scenery | `hills` | Mesh lists with the same scheme; also shapes the sky's bottom edge. |
| Sky | `sky` | Draw environment and a gradient quad from prebuilt packets per view and buffer, then the hills. |
| Segment props | `segment_props` | Packets in a fixed table, one slot per segment and buffer. |
| Roadside sprites and objects | `roadside_sprites` | FT4 packets in an array per buffer. |
| Weather | `weather` | Rain or snow: one packet per particle and buffer, one vertex each; positions random-walk every update. |

All the projected-vertex stores of these renderers are `swc2` screen-XY stores. Scan the whole decoded image for
them and diff against your hook list (ps1-recomp `references/smooth-motion-60fps.md`, "Hook every store"): one
port's first list missed 70 of 160.

## Track data and depth

- The visible segment list has 30 entries; the walk length is the segment's own view length (2..12 on the four
  tracks), capped at 10 for one player and 4 for two.
- Segments draw only from a 24-slot decompression cache, filled one segment per frame from an unpack list that
  covers 10 segments in each direction (`unpack_list_walk`, `segment_cache_lookup`, `segment_cache_fill`).
- Every polygon whose ordering-table index (average depth >> 2) reaches the table length is dropped. With the
  average-Z scale factors InitGeom sets (`init_geom_zsf`), that cuts the scene near depth 32,000, though the GTE
  saturates only at 65,535. This cut, not the walk, limits how far the game draws.
- Geometry is drawn far past the screen edges (x from about -800 to 1023 on a 512 screen), but several renderers
  keep a polygon only if a corner lies within the 4:3 screen (enhancement-sites, "Widescreen").

## Car models

- A car model's packets are fixed per buffer, so one model copy draws one car per frame. At track load the game
  copies its two templates (full and low) into per-frame slots (`car_slot_alloc`, `car_slot_count`,
  `car_slot_copy_call`, `car_template_copy`), 4 slots per level, from its bump heap (`bump_heap_alloc`).
- The copy count per level is the per-frame cap: one player 1 full + 3 low, two players 2 + 2. The car draw takes
  each car's requested level (by distance), falls back to low when full slots run out, and skips the car when low
  slots run out too: with 5 or more cars in view, one is not drawn (`car_level_fallback`, `car_level_cap`).
- The time trial ghost uses its own fixed slot, made translucent (`ghost_translucent`).
- Lights and some parts are skipped beyond 2000 units (distance squared against 4,000,000, `car_part_distance`),
  wheels beyond about 3162 units (10,000,000, `car_wheel_distance`).
- The car draw culls faces with NCLIP on whole-pixel screen positions. At the distances where the game draws the
  low model this never shows; full models that far show inner faces through the body as black bars.

## Near ground and tyre marks

- Two near renderers hand ground quads close to the camera to a recursive splitter (two levels, each into four pieces,
  plus triangles along the edges). It takes its packets from two pools per frame, shared by both views: 700 quads and
  160 triangles. Once a pool is full, every further piece is dropped.
- A quad with no corner on screen is dropped when its corners' outcodes agree. A corner behind the camera adds no bit,
  so the quad under the car can count as "all on one side" and leave a gap in the road. Pieces that still cross the
  camera plane after two levels are dropped too.
- The splitter tests a piece against the sides of the view, not above or below it, and splits pieces behind the camera
  again. At a two-player start about 4 pieces in 10 were built for nothing.
- The race draws with its stack in the scratchpad, next to a live matrix stack: there is no room for a third level.
- Tyre marks are flat quads in their own records. A piece with one end nearer than H / 2 is left out whole. The
  renderer's argument is the display buffer, not the mark.

## Cars beside the camera

- For a car at the low level nearer than 200 units, or the view's own car, the game sets a close-up flag and draws with the
  matrix and H halved, so faces survive to half the distance. A car at the full level never gets the flag.
- The driver's headrest is a semi-transparent quad, drawn after the head.

## 2D packets and the race opening

- All 2D packets (HUD, demo logo, text) come from one pool that ends where the sky's packets begin. The attract demo
  fills almost all of it, a race much less.
- The race opens in a window that grows from the left edge: black rectangles above, below and to the right. Each
  frame's rectangle is computed from the other buffer's packet.
- The loading screen is a 4:3 picture drawn while the race code is already resident, with race phase 0 and tick 0.
  "Restart race" passes through the same state for about 2 s.
- The logo screens at the start fade by drawing the screen over itself, darker, every frame.
- Hills out of view keep their old packets, one set per buffer. Only the ordering table tells which were drawn.

## Two players

A top/bottom split: one draw area per half (rows 0-119 and 120-239, offset y 120 for the bottom half; the second
buffer 240 rows lower). The draw environments are rebuilt every frame after the sky's AddPrim and are stable when
the ordering table is sent. The scene is drawn once per view; each player has its own track packets. The black
line between the views is not a drawn bar: it is where each draw area ends and the near polygons stop. Both views draw
every car and character through the same calls and records.
