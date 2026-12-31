# Widescreen (Hor+)

Goal: show more on the sides at the same vertical view, keep 4:3 unchanged, keep HUD, menus, movies and 2D screens
4:3 (or deliberately placed). Framework docs: `docs/WIDESCREEN.md` (config reference, cull sites, packed-SXY rejects,
known issues), `docs/NATIVE-WIDE-PROJECTION.md`, `docs/PROJECTION_SCALE.md`, `docs/ADAPTIVE_SCREEN_MASKS.md`,
`docs/FUNCTION_DISCOVERY.md` (`--scan-widescreen` finds candidate sites).

## How it works

The framework widens the projection (or the GTE screen mapping) and the title tells it the display aspect and which
game modes are 3D gameplay. Everything else is finding the game's own assumptions that the screen is 4:3. The
widened margin shows geometry the 4:3 game never had to draw correctly, so every 4:3 decision becomes visible.

## Order of work

1. Turn it on with the framework's generic path and play: menus/movies/briefings stay 4:3 if the title marks
   gameplay correctly (a game-mode detector). Black areas, missing walls and objects popping at the sides are what
   is left to find.
   Config notes: a native-wide 3D title without per-primitive tags needs `[widescreen] gte_game_mode = true` even
   when `gameplay_state_addr` gates gameplay, or the 2D-scene classifier pillarboxes it. `psx_ws_x_margin()` stays
   non-zero whenever widescreen is configured, also in scenes presented 4:3: never read margin 0 as "4:3 scene".
2. Find **every** 4:3 screen-bounds test (hook-sites.md, steps 1-3) and widen it by the extra margin, only while a
   wide view is active, so 4:3 runs the original comparison:
   - per-vertex "off screen" flags set from `|SX| > constant`;
   - "all vertices off the same side" polygon culls;
   - section/room/object origin tests (`|SX| < halfwidth`), often in several copies with different callers and
     constants passed as arguments;
   - small-triangle keep tests (`|SX| < 195`-style) in character renderers: characters vanish at the edge;
   - the size test that decides whether a near polygon gets subdivided: if its x bounds stay 4:3, near walls in the
     margin stay unsplit and show black wedges.
   - one test for both edges: a bias is added first, then one `sltiu` against the biased width. A search for `slt` with
     the screen width misses it;
   - fixed-size work lists in the visibility code. A wider view queues more cells or objects: log the list's fill level
     and the draw buffer's on every level at the widest view.
   Before you widen an object's "on screen" flag, find its readers. On one racer the computer cars' logic read the
   flag that the drawing code set. The cars in the margin were drawn with the flag left as in 4:3.
3. Check full-screen effects: fades, flashes, glare and letterbox bars are often quads drawn in draw-offset
   coordinates (for example -192..192 around an offset of 192,120). A test on raw words misses them; test in screen
   space. Opaque full-width bars (cutscene letterbox, a photo-mode frame) need extending across the wide screen.
   When the game builds these quads itself, moving the corners in the finished packet is simpler than tagging them for
   the framework's wide edges, and it also works for textured quads, which the tags refused in the version used.
4. Decide on the HUD: centred 4:3 HUD is safe. Moving HUD elements to the wide corners by heuristics tends to move
   world shapes too (rejected on two ports). Do it only with the HUD's own draw calls identified.
5. Test on every level type, both edges, turning and backing into walls, at 16:9 first.
6. **Measure the pace at the widest view,** in vblanks per logic step, with the 60 fps option off too. More pixels and
   objects cost modelled GPU time, and a game with fixed steps then runs slower. On one racer 21:9 took 3 vblanks
   instead of 2 in most steps on two courses; pictures showed nothing. Half the modelled GPU time fixed it.

**Rain and snow.** Screen-space drops that leave the 4:3 window are often put back at a random place at once. Do not widen
that window: the same number of drops thins out the middle, and the random number sequence changes. Take over a drop
that leaves through a side into a list of your own, let it fall on until it leaves the wide picture, and draw it with the
game's own packet. The game's drops and its random numbers then stay as they are.

### Where the view limits hide

- **A frustum in the GTE's light or colour matrix.** Some engines build side planes in RAM, load them as a light
  matrix and test corners with a light command. No screen width appears anywhere. Widen the planes where they are
  built.
- **One view rectangle per view.** Engines with rooms and portals often start from one rectangle. Widen it before the
  world draw and put it back after it: room choice, portal clipping and objects follow, and the HUD stays.
- **A test whose result is also a mark.** `sltiu` against the screen width can set the value that is stored as "off to
  the left / right". Changing only the limit then gives a corner inside the left margin the mark "right", and whole
  faces are dropped. Hook the place and set both.
- **Tests for new corners.** Code that splits near faces repeats the side test for each new corner, often in many
  copies.
- **The game's own "none" value.** To make the game load or build something again, write the value it uses itself. One
  game skips only -1 and used a -2 as an index.

### When the picture falls back to 4:3

- **Loading between two scenes:** nothing is drawn, and the held picture changes its shape.
  `psx_mod_set_retained_scene_predicate` keeps the shape. Give it a clear end, or menus come out wide.
- **MDEC used inside the world** (painted hills, video walls) looks like a movie to the framework:
  `psx_mod_set_world_scene_uses_mdec`.
- **Still pictures read back from VRAM** (pause, results) can hold only the 4:3 part.

## Near-camera geometry revealed by the margin

The worst widescreen bugs are polygons with a vertex behind or beside the camera:

- The PS1 has no near clipping. A vertex behind the camera (or at depth <= H/2, where the GTE divide overflows)
  gets a **clamped** screen position. Every screen-space decision on that polygon (NCLIP facing, quad-half NCLIP,
  size/subdivide, all-off-one-side) then reads the wrong shape and drops or mis-cuts it. At 4:3 those polygons are
  mostly off screen; the margin shows the hole.
- Fix pattern: when a polygon has a vertex behind the camera (or saturated), take the winding from the homogeneous
  projections (the determinant of x, y, z) instead of the clamped screen positions, keep the polygon whole, and let
  the GPU's near clip (homogeneous clipping in the renderer, fed with true projections via PGXP) draw it. Count the
  boundary case `z == H/2` as behind.
- Near-clip subdivision: check each new corner on its own; skipping a whole piece because one corner lacks a saved
  projection leaves sub-pixel cracks.
- **Not every near corner is clamped.** A corner just behind the camera can keep ordinary-looking screen
  coordinates and get depth 0. A near-clip fix that looks only for saturated coordinates misses it, and the game's
  facing test drops the wall. Also treat a corner with depth 0 whose true view depth is negative as near, in every
  wide view (16:9 too). Draw such a polygon from its 3D corners, clipped at the camera; if no projection is
  available, drop the packet rather than draw it from its wrong screen words.
- Corners far to the side can be clamped before the divide: RTPT saturates the view x/y (IR1/IR2, 16 bits), so the
  screen x stops at `H * 0x7FFF / SZ`, which can lie inside a wide screen at large depth. Count those as clamped too.
- **Fill gaps from behind.** A wall that the game drops can be drawn with its true corners in the **farthest** usable
  slot of the ordering table. It then shows only where nothing else was drawn. In its own slot such a wall covered
  half the picture on one port; from behind it filled 5 to 24 % at 21:9 and covered nothing. Marks set on such a
  packet stay with its memory: clear them before the game uses that memory again.
- **Split screen.** A widened side bound that assumes a full-width viewport (for example a per-vertex X bound the
  renderer computes from the projection distance) can be wrong for a half-width one. Test every split-screen mode
  in each width, both halves, and 4:3 too.
- **Split screen and native-wide targets.** The framework's native-wide rendering gave a wide render target only
  to draw areas at a frame base or at the displayed buffer. A vertical split draws the right half into the back
  buffer at +W/2 (half the 4:3 width), which is neither, so that half got no wide target; and a full-width wide
  scissor let the left half spill into the right margin. On one port the right half cut models at a vertical line
  while the floor went on. The fix, in the framework: map each half's draw area to its frame (only while the
  vertical split is on) and stop each half's wide scissor at the split line. Then check each half at 4:3, 16:9
  and the widest mode, and that the HUD and menus did not move.

- **The wide margin shows scenes you did not think of.** Check these on every game, in both display buffers:
  - A loading screen drawn after the race or level code is already loaded counts as gameplay, and is shown wide with
    old pictures in the margins. "Code loaded, tick 0" also holds for "restart", where the wide view must stay: tell
    the two apart by where the game came from.
  - Opening wipes, irises and letterbox bars stop at the 4:3 edge. When you stretch such a packet, check who reads it:
    one game computes the next frame's wipe from its own packet, so it needs its original values back there.
- **Stale packets in a search.** Code that looks through a game's packet pool (for example for the hill line at the
  wide edge) also finds packets of objects that were not drawn this frame, one set per display buffer. The result
  changes from buffer to buffer, and a sky built on it flickers. Follow this frame's ordering-table links and use
  only the packets you meet there.
- **A moved gradient corner needs a new colour.** When you move the corners of a gradient (sky) quad, give each the
  colour the original gradient has at that place, or the whole sky changes brightness with the corner. Keep the
  original colours in guest memory, so a savestate holds both. In-betweens must mix colour and position together.
- **A widened edge must not uncover anything.** With a frame that is never cleared, a band the new shape leaves open
  shows old pixels, different per buffer. Only ever extend past the original line.
- **Near-ground pools.** Games that split the ground near the camera take the pieces from a small fixed pool, and
  drop every piece once it is full. A wide view or a second player fills it: one view showed sky in place of the
  ground around the car. Count the peak use per frame before and after widening. With the 8 MB RAM mode, move the
  pool up there with more room. Then drop pieces that are out of view, before they are split again: that is where
  the time goes (see smooth-motion-60fps.md, "Dropping geometry is safe only against both frames").

- **Top/bottom split line.** On one racer the black line between the two views is no drawn bar: it is where each
  view's draw area ends and the game's own near polygons stop. In the margins the scene ran through it. Shrinking
  each draw area by one row blackened the margins but showed stale pixels in the 4:3 part. Fix: when the finished
  list is sent, link two black quads of one row into it, one per view, drawn last in that view, and mark them to
  reach the wide edges. Do it before any hook that records the list, or the line is missing from the in-betweens.

## Limits to accept

- Room/portal visibility is decided for a 4:3 view in many engines: rooms outside that view do not exist for the
  frame, so a much wider view sees into nothing. Before you accept that limit, rule out near corners first: one port
  capped widescreen at 16:9 for a black wedge on a staircase that turned out to be a depth-0 corner (above). With
  that fixed, it offered a "fit to window" width up to 21:9, with small gaps at one edge in two levels still open.
  Widening the visibility pass itself is engine work.
- 2D backdrops of finite width fall back to 4:3 (see the framework doc).
- Measure progress with a dark-pixel count on fixed routes at the wide edges, but check what the dark pixels are: a
  dark doorway is content, not a hole.
