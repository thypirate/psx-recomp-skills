# Renderer: how the engine draws a frame

Addresses are SF3 USA examples. Find the same code in another game with `scripts/find_sites.py`, then confirm.

## Frame structure

- One game frame = 3 vblanks (20 fps). The end-of-frame function waits on `VSync(-1)` until a vblank count is
  reached ([enhancement-sites.md](enhancement-sites.md#frame-pacing)), then the game builds the next frame.
- The game submits **6 ordering tables** per frame into the back buffer (a library DMA start call, `a0` = list
  head). The picture is shown 3 vblanks later. Double buffers at y 0 and 240; main draw offset y 120 / 360.
- **Hold cadence and list roles** (observed in SF2 and SF3, every level): the frame-end function waits for its
  minimum of 3 vblanks. In the vblank after the second repeated present the game builds the next frame and sends its
  six lists to the hidden buffer; that frame is shown one hold later. So at both repeated presents of a hold, the
  frame on screen and the next one are complete: in-betweens at 1/3 and 2/3 add no latency. List order: the clears,
  then the scene (world, characters, objects, shadows), then HUD lines and panels, then the HUD font (the scene and
  HUD lists are numbered 3, 4 and 5 in both ports' debug output). Holds are always 3 vblanks
  in gameplay; 2 or 4 around cutscene skips, longer at death. Find the scene list per frame; do not hard-code it.
  The number of lists before the scene can change from one frame to the next (SF2, MOSCOW start: the scene was
  list 5, then 3), so never compare list numbers across two frames; count from each frame's scene list.
  Why (SF2, observed): in some frames the game sends one or two extra lists after the frame-end function's entry,
  each a VRAM copy and no triangles (a 16x64 copy), and they count as the next frame's first lists. Seen in MOSCOW,
  WRECK, DISCO and LABS1. Count from the scene list everywhere two frames' primitives are matched (sprite anchors,
  untagged screen-space pieces, HUD, fades). A low pair ratio for untagged scene pieces and HUD in one level gives
  it away (MOSCOW about 20%, MOSCOW2 98%).
- **Draw offset is centred: (192,120).** Primitives use coordinates around 0, so a full-screen quad spans about
  -192..192 x -120..120. Fades, cutscene letterbox bars and the glare tile are such quads.
- **SF2 two-player split screen** (observed in the arenas): a vertical split of the 384-wide frame. The GTE screen
  offset OFX is 0; each half has its own draw offset at its centre, (96,120) and (288,120), and its own draw area,
  x 0..191 and 192..383, both in the same buffer. The per-vertex off-screen bound reads 256. The game clears the
  whole frame with one fill; there are no per-half fills.
- **SF2 ordering tables** (observed): the main ordering table is a pair of tables of 2048 entries, one per buffer, found
  through one pointer struct. A walk starts at the table's last entry (a table cleared in reverse order).
  The backdrop links into slot 2046 ([Backdrop](#backdrop-sky-skyline-mountains)).
- **Primitive buffer**: one work pointer (`world_fog_primbuf_copy` prints its address), per-buffer bases, a per-level size (SF3 Mine
  111,952 bytes, Rainforest 99,880, Dublin 107,672). Characters are drawn with **no overflow check**. Anything that
  makes frames heavier (full models, extra geometry) needs a guard on measured use.
  In SF2 (observed in the code and at run time) the world, object and subdivision renderers stop at a limit a few KB
  below the buffer end, and the game's own low-room check is the same as SF3's; characters still do not check.
  Characters are drawn first in a frame (at least 89% of the buffer was free when one was drawn, 10 levels), so a
  heavy frame loses scenery polygons before it overflows. SF2 also runs closer to the end: its busiest frame, the
  COLO opening, used 90% with the original models and 94% with full models; LABS2 87%; every other level 80% or less.
  SF3's busiest scenes used about two thirds with full models.

## Packed projected vertex

The world renderer stores each projected corner as one word:
`x & 0x7FF | (y & 0x7FF) << 11 | (SZ >> 3) << 22`. Before NCLIP it rebuilds the SXY registers from that word
(`mtc2 t4,gte12/13/14`). Depth has 10 bits: it **wraps past SZ 8191** (no clamp), and the OT index is bounded by
that field. PGXP must follow exact positions through the `andi 0x7FF` / shift / or arithmetic, or "smooth"
geometry covers almost nothing (SF3: 6.8% of triangles before, 95.5% after teaching PGXP these fields).

SF2 does not pack (observed in its EXE and at run time): it stores SXY with `swc2` into 12-byte vertex records and
loads them with `lwc2` before NCLIP, and its off-screen test reads a bound from the scratchpad instead of a constant
([signatures.md](signatures.md#results-on-syphon-filter-2-usa-scus_94451)). SF1 is unchecked.

SF2 world vertex records (observed): +0 SXY (GTE-saturated, -1024..1023), +4 SZ with bit 16 set when `|SX|` is over
the bound, +8 colour. The sources are 8 bytes each (VXY, VZ), transformed three at a time, so a record pointer maps
to its source vertex as `source_base + (ptr - record_base) / 12 * 8`. Polygons index records by byte offset. The bound
is stored once per renderer call: x half-width `H * 192 / 38` (or the caller's size instead of 192), capped at 0x3FF,
and y `H * 120 / 38`, as one scratchpad word (`world_offscreen_bound_store`); the per-vertex test is its only reader.
SF3 builds the same word but tests its vertices against the constant 200. SF2's two character renderers keep 12-byte
(SXY, SZ, colour) and 8-byte (SXY, SZ) records in the scratchpad.

## World renderer (rooms, scenery)

`world_renderer_entry`, one function, the hottest in the game.

1. Per cell: corner depth `SZ < far limit` (far limit = a global x 1.375) and on screen, else the cell is skipped.
2. Vertex arrays are transformed 3 at a time with RTPT (0x18 bytes per 3 vertices, world coordinates, render y).
   RTPT triples are **not** triangles.
3. After the RTPT loop each vertex is packed (format above) and gets an **off-screen flag** from
   `|SX| - 200 > 0` (`addiu a3,zero,0xc8` + test). This is the main widescreen bias site.
4. Polygons are assembled later from indices into the packed cache, SXY rebuilt per triangle, NCLIP back-face
   test, a size test, then linked into the OT. An OT overflow test (`slti 0x1001`) drops polygons past the end.
5. Fully fogged polygons are dropped; the fog word sets where that happens.
6. Big polygons near the camera are queued for a **deferred, recursive subdivision pass**: quads (2x2)
   and triangles (`subdiv_entry`, two hits). New corners go at screen-space midpoints (with a 1-pixel
   nudge), and the pass recurses into its own sub-packets. The game re-subdivides every frame, so sub-pieces have
   no stable identity; the source packet is dropped (`sb zero,3(a0)`).
7. A world-polygon hook point exists after transform and before culling (`world_poly_hook`, a `beqz t3`): every
   world polygon passes it. Used to collect walls near the camera for camera collision. In SF2 use the flag-sum drop
   (`world_flag_sum_drop_var`) instead: it comes earlier, before polygons that are all off screen are dropped
   ([signatures.md](signatures.md#which-signatures-the-sf2-camera-collision-hooks)).

### Backdrop (sky, skyline, mountains)

The backdrop is a world model of its own type, drawn by the world renderer. The model loop tests the type before the
renderer call (`backdrop_model_test`); the renderer saves the type's low byte in the scratchpad at its start
(`backdrop_type_save`) and, for the backdrop type, links every packet into the **far** OT bucket
(`backdrop_far_bucket`; quads take the slot one past it and are clamped back), so it draws first. Its depth is
nearer than the world drawn after it: the PS1 painter order hides that, a depth buffer does not. Observed in SF2
(depth-buffer port); in SF3 the same code matches and SF3's port marks the backdrop at the same link sites
([enhancement-sites.md](enhancement-sites.md#sub-pixel-geometry-pgxp-and-near-clip)). In both boot EXEs a scan finds
only one direct call of `world_renderer_entry`, so the call's return address alone cannot tell the backdrop from other
world models (overlays not checked).

## Character renderers

- One dispatcher draws every character (`character_dispatch`, `a0` = model, `a3` = entity). Bit 0 of the model's
  word 0 picks the **Gouraud twin** (`char_gouraud_entry`) or the **flat** renderer (`char_flat_entry`). The twins have the
  same structure; every hook needs both.
- Per body part: `lwc2 VXY0-2` from the part's vertex list, RTPT, then SXY of each vertex stored into a **shared
  transformed-vertex buffer in the scratchpad** (`0x1F800000 + offset`); the Gouraud twin interleaves SXY and
  depth. A polygon loop then loads SXY0-2 from that buffer by offsets from the polygon record, runs NCLIP and
  writes the packet.
- Characters are rigid parts (15 per character in SF3: head, face plate, torso, limbs ...). On the PS1 their
  edges meet because all corners round to the same pixels; with exact positions they miss by a fraction (face
  slivers). The real cause of the slivers in SF3 was NCLIP on whole pixels skipping very thin triangles; run the
  back-face test on exact positions.
- Small-triangle keep test: a triangle is kept only if `|SX| < 0xC3` (195), after an area test (`MAC0 < 0x41`).
  In both twins. A widescreen site.
- **Shared face texture slot**: before drawing a character the game copies its face texture into one VRAM slot
  (SF3 x 896, y 0). Anything that draws later from VRAM (60 fps in-betweens) must use its own copy per face.
- **Near fade and hide** (observed in SF2; in SF3 the see-through line is observed, the hide line inferred): the
  character draw loop compares three quarters of the model origin's depth with two small constants. Below the
  larger one the character is drawn see-through (Lian's fade when the camera is close), below the smaller one not at
  all. The draw loop keeps that near value for the character, and the renderer sets the semi-transparency bit on its
  packets while the value lies between the two constants. A camera mod that moves the eye in must respect both
  lines: in origin depth (SZ) each line sits at four thirds of its constant, plus a couple of units for rounding
  ([enhancement-sites.md](enhancement-sites.md#camera-collision)).
- Far characters swap to a simpler model by depth (type record: full model at +0x20, simple at +0x24); the swap
  is off while aiming. See [enhancement-sites.md](enhancement-sites.md#draw-distance-fog-and-level-of-detail).

## Object renderer (props, held items)

- A second renderer (`object_renderer_entry`) draws objects and translucent effect polygons. Three copies of a
  section/object **origin test** (half-widths 200, 240, 205 passed by callers) decide whether an object is
  drawn.
- **Held guns** are drawn by the object renderer after all characters, into the owner's OT entry (object `+0x18`
  = owner). Their order against the owner's thigh is bucket luck (the "pistol in the leg").

## Effects and 2D

- **Fades**: one full-screen flat, untextured, semi-transparent quad (subtractive) whose grey steps once per game
  frame, in uneven steps. Night vision / infrared switching on and cutscene fades use it. Steps are
  uneven in the original.
- **Night vision / thermal trail**: the character renderer's flat path builds the silhouette, and the game
  re-sends the packets of the last few frames as trail layers (newest green/cyan, older blue). Layers are past
  frames, not copies of one silhouette.
- **Glare**: a full-screen additive TILE (semi-transparency mode 1) whose colour grows near lamps but
  stays very faint. In 15-bit colour, 7/255 rounds to 0, so faint glare adds nothing on the PS1; keep 5-bit rounding
  in anything that redraws it.
- **Fire/particles**: libgs `GsSortSprite` rotated sprites (become quads), static 32x32 texture, additive; each
  particle record has a life counter (SF3 `+0x26`). A fire can burn behind a wall that hides it: only the draw
  order keeps it out of sight (SF2, the burning car at the MOSCOW start).
- **Scrolling textures** (SF2, observed): a column-rotate routine animates a texture page with VRAM copies at the
  end of the scene list, after the polygons that sample it: one 63x256 copy shifts the page by one halfword column,
  then twelve 1x64 copies wrap the columns round. WRECK's fire wall scrolls every other game frame, SLUMS2's sewer
  water every game frame. WRECK also has a small 16x64 copy at the start of the lists, before any polygon samples
  it. Anything that draws later from VRAM (60 fps in-betweens) must sample the page as it was before the scroll.
- **Snow** (SF2 Moscow levels, observed): a level object whose handler code comes from the level's DLF archive. It
  projects each flake with RTPS outside the hooked renderers and splits and repacks the result on the CPU. It needs
  PGXP's CPU mode to stay precise and carries no 60 fps identity tag. The flakes reach the GPU as small flat
  see-through triangles in the scene list, drawn in screen space, so in-betweens pair them like other untagged
  screen-space pieces (same look, nearest within 48 px) and they fall smoothly at 60 fps once lists are counted from
  the scene list ("Frame structure" above); their fall steps at 20 Hz only in the original.
- **Rain and bullet tracers** (SF2 SLUMS rain, MOSCOW2 tracers, observed): untagged screen-space Gouraud lines. Each
  line's head-to-tail vector is about the drop's motion over one game frame. The drops fall at the right speed (one
  step per 3-vblank hold).
- **Aiming reticle**: drawn as layers, the current one plus fading copies of the last few frames.
- **Rifle scope box** (SF3, observed): at the start of each game frame the game draws into the buffer on screen. It
  draws a black rectangle at the screen centre, then sets the draw area to that box. Then it resubmits the shown
  frame's scene packets with the semi-transparent bit set (half blend), linked through a packet built on the stack
  at a RAM mirror address. So the box is black over sky and a dim copy of the scene over lit ground (the game's own
  draws; Beetle showed the same black box over a dark view). A small red dot is written straight to the GPU port on some frames and blinks in the original too.
  In-betweens must redraw all of it (smooth-motion-60fps.md, "Draws into the buffer on screen").
- **Sniper scope** (SF1, observed): the frame holds two scenes. The game draws the dark surround over the full frame
  area, then sets a smaller draw area inside it and draws the zoomed scene there, with most of the frame's triangles.
- **Silenced sniper reticle** (SF3, observed): thin rotating 2D lines. A post shader that reused the game frame's
  3D mask made them pulse at 20 Hz; in-betweens need their own marks.
- **Cutscene letterbox**: two opaque black quads (SF3 -192..192 x -120..-70 and 70..120).
- **HUD text** (ammo, ARMOR, countdown clock) is glowing see-through sprites, drawn in a fixed font (clock glyphs
  5x8, 7 pixels apart). Post-processing masks that treat "semi-transparent" as 3D will touch the HUD.
- **Movies**: 24-bit 512x240 MDEC frames (picture letterboxed to 160 lines) for cutscenes; the title background
  is 15-bit MDEC uploaded in 20 strips of 16x240, with the menu drawn on top.
