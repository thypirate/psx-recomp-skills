# Hook sites per enhancement

What one released port hooked and what it learned. Read the matching ps1-recomp reference first. Signature ids are in
backticks. 60 fps is in frame-rate.md.

## Widescreen

The order in which black areas went away:

1. **World frustum.** `frustum_build` makes the side planes from half the view width and loads them into the GTE light and colour
   matrices for the world test. Widen the half width at `frustum_side_planes_a`, `_b` and `_c`. This is the main limit.
2. **Meshes.** `mesh_object_fold`, `mesh_object_fold_scratch` and `mesh_polygon_fold` AND packed vertex words. Clear the side
   bits of points that are inside the wide view.
3. **World vertices.** `world_clip_box`: five transforms read the clip box into registers. Move the two x limits there.
4. **Grid points** of cut polygons carry the clip bits in the packed word: `grid_point_store`.
5. **2D parts:** `letterbox_bars` and `letterbox_bar_step`, `screen_wipe_join`, `pause_tint_face`, `menu_box`, `menu_strip`.
6. **Stills.** The end-of-level picture and the game-over page read back only the 4:3 part. After `exit_tint_copied`,
   `exit_tint_done` and `game_over_copied`, repeat the work for the side parts; `game_over_loop` draws the still.

With all of this the 34 levels were clean at 16:9 and 21:9. Two sets end inside the picture at 21:9 (an arena's floor and right
wall). At 21:9 the heaviest level fell a little below 60 on the test PC: the cost is the extra geometry, not the pixels.

## Cutscenes

- The bar height is also the game's "a scene is on" sign. Aiming sets it too, so check who set it.
- **Bars off:** at `letterbox_bar_step`, give the draw area its height back and make the bar zero rows high. Leave the stored bar
  height alone, scripts read it. The game already draws the scene behind the bars. In a wide view also shrink the stored angle
  (`cutscene_camera_angle`) to keep the framing. Two level openings show the end of their set without bars: keep them there.
- **No control in scenes:** the original gives control back up to 20 vblanks before some scenes end. Renew the input lock at
  `input_lock_read` while the scene's bars are up. Let the skip button through, and always give control back after a time limit.
- A smaller angle raises the projection distance. The GTE cannot project a floor nearer than half of it, so the floor's edge
  shows.

## Steady geometry

- Position lookup alone (PGXP memory mode) finds an exact place for less than 8 % of the corners, because the renderer packs.
  Full CPU tracking works, but costs about twice the CPU time at 60 fps.
- The released default is a **light mode** with own hooks, about 3 % more CPU: read the exact projection at the
  `world_vertex_store` sites and in the mesh transform, give it to the finished packets, and take both visibility decisions
  (`face_visibility_world`, `face_visibility_mesh_a`, `_b`) on exact corners.
- `grid_split`: large near polygons become a grid of points, each projected with one command, clamped at the screen edge and
  packed. Keep the exact place beside the packed word, and mark clamped points: they must stay rounded.
  `grid_packet_scratch` has the finished pieces.
- Correct textures at an angle need the depth of each corner too. That is the job of the full mode.

## View distance

- The fog end is the far plane, the fog start drives the shading. Hook the **reads** (`fog_end_read`, `fog_start_read_a` to
  `_c`), not `fog_setter`: a savestate holds the stored values, and scripts ease them.
- Move the start and keep the length of the fade, so far things still melt into the fog.
- 1.5 times is safe. At 2 times the sky of one level turned black and speed at 60 fps fell. The end is a signed 16-bit GTE value:
  cap it, or a level draws nothing. If the original end is already near the cap, leave it.

## Full models

- Each body part has a chain of meshes with a distance per step in the mesh header. If any mesh of
  the chain would be drawn at this depth, make the first compare at `part_mesh_distance` choose the full one. If none would, leave
  the compare alone, so the draw distance stays the same. Only 16 of 34 levels have characters with a chain.

## Right-stick camera

- Hook the entry of `camera_follow_mode`. The camera keeps a yaw and a pitch of its own; the stick turns them, and the game does
  the rest: wall test, easing, swing view.
- The pitch is never changed by the game, so 0 is its own view: ease back to 0 when the stick is let go.
- The game adds its own elevation to the pitch. Keep the **sum** below straight overhead, or the yaw jumps by half a turn. Where the
  view is already low, use a shorter range upwards, or the floor covers the picture.
- Multiply the turn by the camera's own elapsed time, so the speed is the same at 30 and 60.
- `camera_boss_mode` turns the yaw to the boss, then runs the same routine: leave the yaw alone while a boss is set.
- `camera_timed_turn` can turn the camera behind the hero: stop it while the stick is used.

## Blend between animations

- The game starts a new animation at once. At `character_draw_pose`, pose and place are final: keep the last drawn pose per
  object and fade from it to the new one over a few vblanks.
- Mix each bone relative to its parent, so limbs keep their length. Mix the root bone in the world, because some changes move the
  object and the root together.
- **Put the shared pose buffer back at `character_draw_end`.** The game reads bone places from it after the draw. Without
  that a boss dropped the hero through the floor on one level.

## Menus

- The general menu object (`general_menu_update`) reads "held" bytes, the main menu's module reads the pad data. For the left
  stick in menus, set the first and change the raw buffer before `pad_update` when the caller is the menu module.
