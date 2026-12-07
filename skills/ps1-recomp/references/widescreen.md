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
2. Find **every** 4:3 screen-bounds test (hook-sites.md, steps 1-3) and widen it by the extra margin, only while a
   wide view is active, so 4:3 runs the original comparison:
   - per-vertex "off screen" flags set from `|SX| > constant`;
   - "all vertices off the same side" polygon culls;
   - section/room/object origin tests (`|SX| < halfwidth`), often in several copies with different callers and
     constants passed as arguments;
   - small-triangle keep tests (`|SX| < 195`-style) in character renderers: characters vanish at the edge;
   - the size test that decides whether a near polygon gets subdivided: if its x bounds stay 4:3, near walls in the
     margin stay unsplit and show black wedges.
3. Check full-screen effects: fades, flashes, glare and letterbox bars are often quads drawn in draw-offset
   coordinates (for example -192..192 around an offset of 192,120). A test on raw words misses them; test in screen
   space. Opaque full-width bars (cutscene letterbox, a photo-mode frame) need extending across the wide screen.
4. Decide on the HUD: centred 4:3 HUD is safe. Moving HUD elements to the wide corners by heuristics tends to move
   world shapes too (rejected on two ports). Do it only with the HUD's own draw calls identified.
5. Test on every level type, both edges, turning and backing into walls, at 16:9 first.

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

## Limits to accept

- Room/portal visibility is decided for a 4:3 view in many engines: rooms outside that view do not exist for the
  frame, so a much wider view sees into nothing. 16:9 rarely shows it; 21:9 often does. Shipping 16:9 only is a
  reasonable outcome; widening the visibility pass is engine work.
- 2D backdrops of finite width fall back to 4:3 (see the framework doc).
- Measure progress with a dark-pixel count on fixed routes at the wide edges, but check what the dark pixels are: a
  dark doorway is content, not a hole.
