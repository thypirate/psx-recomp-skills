# Camera collision, draw distance and level of detail

## Camera collision

Many PS1 follow cameras pass through walls and show building interiors. Before adding collision, confirm it is the
original behaviour (same spot on Beetle or the Classic build), then:

**Find the camera.** Locate the final camera transform the renderer uses each frame (rotation + eye), the place it is
copied into the render node, and the game's camera objects (pivot/target, desired position, spring step). Back-solve
once to check: the world translation the GTE gets should equal `-R * eye`. Note the game's frame rate for camera
updates (often every 2-3 vblanks).

**Find the geometry.** The game's own collision lists are built for the player, usually only faces near the player
(an axis box around the actor). A trailing camera is often outside that box, so walls arrive late. Collect wall
polygons from the renderer itself (a hook after each world polygon is transformed, before culling) near the
pivot-to-eye segment, plus scenery drawn by other renderers (objects: their world positions via the inverse of the
camera matrix; note the GTE rotation rows may be scaled with the projection folded in). Cache faces briefly; clear the
cache when the pivot jumps (a cut or a teleport).

**Exact geometry beats margins.**

- Count a wall only when the pivot-to-eye segment really crosses it. "Got a bit closer to any face" pulls the camera
  into the player's head beside side walls; a slack margin past a wall's edge creates phantom walls at corners.
- Hard limit: the first real crossing; then back off in small steps until the camera is a margin clear of every real
  wall triangle (edges included).
- Skip floors and flat ceilings by normal (nearly horizontal faces only); slopes and rock are walls.
- Skip what the player carries (a held weapon drawn as a separate object can look like a wall); check the holder or
  owner field when an object is drawn. Skip polygons very close to the pivot (the player's own model).
- **Keep a minimum distance from the pivot.** "First real crossing" alone can put the camera inside the player's
  head: backing into a wall or walking past a tree trunk pulled the view to 0-24 units from the pivot on a sibling
  port, with the player not drawn at all. Find the distance where the back of the head fills the screen but the near
  plane does not cut it (48 units there) and never come nearer unless the game's own camera already is. A wall nearer
  than that cannot be cleared: ease the view to the minimum, do not clamp to it. Clamping jumped the view in one
  update (318 to 48 units), and ignoring such walls made the view flick in and out when the game's camera swung past
  them. Leave predictions of such walls out too.

**Pacing and feel.** The hard limit applies instantly; everything else eases.

- Predict walls a couple of updates ahead from pivot/eye motion, but cap how far a prediction may pull in (for
  example to half the current wall distance), drop predictions that do not arrive, and never let a prediction start
  the pull-in too early.
- With no wall in the way, follow the game's camera exactly (the game camera bobs while walking; holding then
  stepping out reads as stutter).
- Never back the view out while the game's own eye is moving in, and hold while it moves out: in-out-in reversals
  read as flicker, especially with 60 fps in-betweens.
- Measure with traces of every camera update (distance shown, game distance, wall limit), not with screen optical
  flow: flow trackers fail on fast turns.
- A wall-driven pumping of the game's own camera (pull in at a wall, spring back) is original behaviour; a
  "steady" option can hold the pulled-in distance briefly. Removing the spring entirely made turns worse on one port.

**The game's own near rule for characters.** If the followed character vanishes as a whole (not cut by the near
plane) with collision on, look for a per-object rule in the draw loop before blaming the near plane: some games fade
or hide a model whose origin depth falls below a constant. One engine drew a character see-through below one depth
and not at all below a smaller one. On one port collision on an unclearable wall put the eye just inside the hide
depth, so the player vanished where the original still drew them. Find the threshold with a debug knob that sets the
camera distance and scan it (drawn at one unit, gone at the next). Then keep the view far enough out that the
followed character stays drawn wherever the game's own eye would draw it, never farther out than the game's eye.

- Positions read at a hook in the middle of the frame can be one or two game frames old (on that port the model one
  frame, the pivot two). Do not extrapolate them: bracket them, so the rule holds for every candidate position
  (stale and current), and check the result against the RAM at frame end.
- A floor that protects the original look must rise at once and come back slowly (a few units per update), or it
  flickers in the 60 fps in-betweens.
- Keep the look too, not only the drawing: where the game's own eye draws the character solid, keep it above the
  see-through threshold; elsewhere above the hide threshold. The cost is a slightly farther view on some updates,
  never past the game's eye.
- To check such a rule, pair each per-frame game value (the near value the draw loop computes) with the camera
  update it was drawn with: sample every vblank and keep the last sample before the next camera update. The first
  vblank after an update still shows the previous draw.

The near plane will cut walls the camera now sits against: near clipping (widescreen.md) and 60 fps in-betweens must
handle those polygons, or collision trades one bug for another.

## Orbit camera on the right stick

- Check first whether the game already reads the right stick (some read both sticks for movement). If it does, the
  orbit camera is opt-in and the default stays the original controls.
- Hide the stick from the game by centring the game's *decoded* copy before game logic reads it; give the camera
  the raw packet.
- Hook the camera update after the game computes its fresh eye and before its own wall test, so the stock collision
  clamps the rotated eye for free. Rotate eye and look direction together: rotating only the eye missed the pivot by
  79 degrees on one port, because the stock look target sits far ahead. Clamp the pitch offset, not the absolute
  elevation.
- Take the stick only when the orbit will use it. One eligibility check (the camera follows the controlled
  character, the eye is where expected, distances in range) shared by the input hook and the camera hook; otherwise
  the stick goes dead. Hand control back within one game frame on aim, pause, state change, transition or a
  scripted camera; ease out only on a plain release.
- A camera that jumps must tell the 60 fps in-between renderer (smooth-motion-60fps.md, camera cuts). Check the
  hook registration results and expose failures through a debug command.

## Draw distance and fog

- The far limit is usually tied to the fog: fully fogged polygons are dropped, and the game puts its far limit past
  the fog end. Raising the far limit alone changes nothing; move the fog end out and the far limit with it.
- Watch the packed depth: if depth is stored in a few bits of a packed word, it wraps past its maximum, and the
  ordering-table index is bounded by it. Stay below the wrap, or clamp.
- Room/cell visibility may also have a far test; objects often have caller-given far limits.
- Ask the user before offering a longer draw distance at all. It shows scenery the original never showed, so a
  port that aims to feel like the original may not want it, even as an option. One port shipped Far, Farther and
  Maximum and then removed all three, keeping only the level-of-detail fix below (it removes a flaw of the original
  and changes nothing else in the level).
- **Three separate limits.** Raising one alone may change 0 pixels: (1) the walk or visibility length (track
  segments ahead), (2) the streamed-geometry cache that must hold the extra pieces (rebalance pieces ahead against
  pieces behind), (3) the ordering-table depth cut (OTZ past the table length is dropped). Halving the GTE's
  average-Z scale factors (ZSF3/ZSF4) doubles the depth that fits, at the cost of coarser near sorting. On one racer
  the depth cut was the real limit; with it halved, 18 segments ahead and 5 behind (was 10 and 10) about doubled what
  was drawn with no slowdown, and the user chose it as the default after a playtest.
- **On another racer five limits moved together:** the depth limit with its fade, the draw buffer, the ordering table, the
  cell list of the visibility walk, and the fog (the result of the fog setup is cut to 16 bits, so near and far have a
  largest usable pair). Cars, objects, lamps, shadows and parts had their own fixed limits, and the modelled CPU and GPU
  time had to grow too. Larger buffers went into the 8 MB mode's added memory.
  - **Allocate the added memory with the option off too,** or savestates load only with the setting they were made with.
  - **Find every link into the ordering table by its pattern:** load the table entry, store it in the packet, store the
    packet's address in the entry, with **any** offset and not only 0. Then prove it with `wtrace` on the words behind
    the table. One missed link wrote past the enlarged range into the sound library's counters, and the symptom was a slow
    game far from the cause.
  - **A guard that stops queueing is not enough:** cells already queued still draw. The guard must end the list and leave a
    reserve for what is drawn after it (cars, effects, HUD).
  - **Measure the gain with moments from the middle of a lap.** At the start line the camera often looks down and nothing
    changes. Try a larger step too: there twice and four times the added distance showed nothing more.
  - `psx_mod_write_gpu_draw_memory` writes a block of packet words into the added memory in one call, much cheaper than
    word by word.
- **Walks that start at the camera's cell.** A flood fill over a level grid often checks each neighbour against the grid's
  edges but not the first cell. A mod that moves the camera, or a car above the track, can start the walk outside the
  grid. One game then drew from wild table values and overwrote its own code. Check the first cell, and treat lookups
  outside the grid as empty.
- **Watch for writes into game code.** While a script drives whole laps, keep a write trace over the code range
  (`wtrace_range`). It finds such faults long before the game stops.
- Removing a shipped option: keep the package, feature and option ids so the player's saved settings still load,
  and change only the names shown in the menu. Keep the old test-run override (environment variable) in RAM gates
  or A/B scripts that still run base builds which have the option, pinned to the original value.

## Level of detail

- Far characters may swap to a simpler model per draw (a "far model" pointer in the type record, chosen by depth;
  often disabled while aiming). Forcing the full model is a one-instruction hook.
- Check the primitive buffer: PS1 games often write draw commands without an overflow check. Measure peak use with
  the bigger models in the busiest scenes and add a guard (fall back to the simple model for a while when a frame
  came within a margin of the end).
  - Find which drawers check for room. On one engine scenery, objects and subdivision stop at a limit below the
    buffer end, while characters never check; a heavier frame then loses scenery polygons before it overflows.
  - Characters may be drawn first in a frame, so the room left when one is drawn says little. Sample the work
    pointer every vblank instead: a frame's packets stay put while the game waits for its vblank, so the largest use
    seen in one buffer before the game switches buffers is that frame's total.
  - Fall back with hysteresis, not frame by frame and not on a plain hold timer. A plain hold (60 vblanks on two
    ports) flipped every hold period in a scene that sat at the threshold: on one port distant guards switched model
    every 1-3 s. Remember the expensive models' cost when the guard trips (the extra use measured over the frames
    around the trip), and switch back only after the hold and when the last frame's use plus that cost fits a band
    inside the trip line. Size the band from the frame-to-frame swing with a still camera, not from one model.
  - For a "model pops" report, log the guard's per-draw choice counters (full against simple, trips, switches) as
    one line every few frames before looking at pictures.
  - Measure the busiest frames on every level, standing and moving, with and without the feature. A sibling game
    may run much closer to the end: one game peaked at about two thirds with full models, its sibling at 94% in
    one opening scene (90% without them), where the fallback then trips briefly.
- **More full models than the heap allows.** A game may keep a fixed number of model copies per frame (one racer:
  one full and three simple car models for one player, and a fifth car in view was not drawn). With the framework's
  8 MB RAM mode, swap the game's bump-heap pointer into the upper 6 MB around each extra copy, and decide at draw
  time from RAM (copy pointer at or above 0x80200000), not from a host flag, so savestates stay consistent.
- **Full models at a distance expose culling errors.** The simple model hid integer NCLIP mistakes: far full-model
  cars showed black bars (inner faces through the body). Precise culling (PGXP NCLIP on exact positions) fixed it.
- **Forcing the full model can skip a branch.** The low-model branch may hold more than the model choice, for example
  the close-up setup for cars near the camera (pgxp-geometry.md, "Models torn open beside the camera"). Read the
  whole branch before you jump over it.
- **The simple model may drop parts.** On one racer the simple car had no separate wheels, and a flag set in that branch
  skipped them. Forcing only the model pointer gives cars without wheels.
- **Look at every reader of the simple model's pointer.** Menus and car-select rooms can have their own, so a full-detail
  option that works in races still shows simple cars there. A hook can draw the full model with the game's own routine
  (hook-sites.md, "Calling the game's own code from a hook").
- Full models cost draw buffer, modelled GPU time and CPU time. Measure all three on every level, with every car in view.
- **Other cameras may have their own lists.** An attract demo or replay camera can build its own list of visible
  segments: check that each draw-distance hook fires there too.
- Not every distant flicker is LOD: check whether the model actually has a far version before blaming the swap.
