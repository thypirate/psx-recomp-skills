# Finding the sites: signatures

`assets/signatures.json` holds instruction templates for 100 engine sites, written from the USA disc (SLUS-00875). It holds no
game bytes and no addresses: only instruction descriptions with wildcards. `scripts/find_sites.py` searches a file for them; run
it with `--help` for the template syntax (the same as the `eidetic-engine` scanner's).

```bash
python3 -I scripts/find_sites.py <extracted>/SLUS_008.75
python3 -I scripts/find_sites.py <extracted>/SLUS_008.75 --area widescreen --dis 6
```

On the USA disc every signature reports OK. All sites are in the boot EXE. For code in a module, relocate it first
(`cd_wad.py --module NAME --base ADDR --out FILE`) and write your own signatures.

## Writing the patterns

A script made each pattern from a known site: it starts at the site (`site_offset` is the site's byte offset from the pattern
start) and grows until it matches exactly `expect_count` times, with at least six instructions in most cases. Wildcarded: jump and
branch targets, address halves, gp-relative offsets, and constants that are game data. Kept: mnemonics, registers, stack and
structure offsets.

## Confirming a hit

A match is a candidate. Disassemble around it (`--dis N`), check its role against the table, then watch it run at the moment the
role says. Register the hook on the address and instruction word that the scanner printed from your own file. In another
region expect shifted code; a MISSING site needs reading the code, not a looser pattern.

## The sites

| Id | Area | Count | Confidence | Role |
|---|---|---|---|---|
| `module_loader` | modules | 1 | high | Entry of the code-module loader (name): hashes the name, walks the resident list, allocates, reads the image, relocates it and calls its first instruction. |
| `module_name_hash` | modules | 1 | high | Entry of the name hash used for modules (CRC-32 without the final inversion; its table is built at run time). |
| `module_relocator` | modules | 1 | high | Entry of the relocator: applies the .rel records (word, high half, low half, jump) to an image linked at base 0. |
| `module_unload` | modules | 1 | medium | Entry of the unload by hash: calls the module's shutdown, frees the image and unlinks the node. |
| `module_spawn_actor` | modules | 1 | medium | Entry of the spawn helper (module name, export index): finds the resident module and calls that export. |
| `trigger_level_pass` | triggers | 1 | medium | Entry of the trigger-file pass at level load: spawns the records whose flag byte says 'at load'. |
| `trigger_activate` | triggers | 1 | medium | Entry of the record activator (record index): spawns an actor or sends the event to the linked records. |
| `level_loop` | pacing | 1 | high | Entry of the level loop: one update pass, then the waits, then the swap. |
| `level_wait_first` | pacing | 1 | high | Level loop: call of the vblank wait that runs only if the pass took less than one vblank. |
| `level_wait_second` | pacing | 1 | high | Level loop: call of the vblank wait that always runs. With the first it makes the 2-vblank minimum (30 fps). |
| `pass_counters_add` | pacing | 1 | high | The add of the pass counter that module code reads; its twin counter goes up right after it. |
| `vblank_wait` | pacing | 1 | high | Entry of the busy wait (n): returns when the total vblank count has gone up by n. |
| `object_tick` | pacing | 1 | high | Entry of the per-object clock: elapsed vblanks since the object's last tick, at most 6. |
| `object_update` | pacing | 1 | high | Entry of the generic object update: tick, animation step, handler. |
| `animation_step` | pacing | 1 | high | Entry of the animation step (object). |
| `animation_step_add` | pacing | 1 | high | Animation step: the step of this pass is ready in a register, before it is added to the frame. |
| `random_number` | pacing | 1 | high | Entry of the random number routine (n). |
| `hero_movement` | pacing | 1 | high | Entry of the hero's normal movement. |
| `hero_step_ready` | pacing | 1 | high | Hero movement: this pass's step is on the stack, before it is applied. |
| `hero_velocity_saved` | pacing | 1 | high | Hero movement: the velocity was just written back from the step. |
| `hero_wall_feeler` | pacing | 1 | high | Hero movement: the state test in front of the wall feeler, which turns by a random step per pass. |
| `hero_fall_step` | pacing | 1 | high | Hero movement: the fall step of this pass is ready. |
| `hero_movement_exit` | pacing | 1 | high | The common exit of the hero's movement. |
| `wall_movement` | pacing | 1 | high | Entry of the separate movement routine used while the hero is on a wall. |
| `wall_step_ready` | pacing | 1 | high | Wall movement: this pass's step is on the stack. |
| `jump_last_rise` | pacing | 1 | high | Jump: the last, partial pass of the rise. Sets the jump height. |
| `aim_ramp` | pacing | 1 | high | Aiming: the stick ramp after its per-pass add, before the store. |
| `input_lock_set` | pacing | 1 | high | The store of the input lock (vblanks) set by scripts and player code. |
| `player_input` | pacing | 1 | high | Entry of the player's input routine: clears the buttons while the lock runs. |
| `input_lock_read` | cutscene | 1 | high | Player input: the read of the lock. The scene test for 'no control during cutscenes' goes here. |
| `vector_add` | pacing | 1 | high | Entry of the vector add. Movement calls it for the acceleration. |
| `vector_friction` | pacing | 1 | high | Entry of the vector friction (subtracts a shifted part of each axis). |
| `vector_cut` | pacing | 1 | high | Entry of the vector cut (small components become zero). |
| `module_movement` | pacing | 1 | high | Entry of the movement of module objects (enemies). |
| `module_movement_dt` | pacing | 1 | high | Module movement: the movement dt of this call is on the stack. |
| `render_transform` | pacing | 1 | high | Entry of the routine that writes an object's render matrix and translation. |
| `script_object_a` | pacing | 1 | high | Entry of the first scripted-object handler (emitters and props): some waits count calls, others dt. |
| `script_object_b` | pacing | 1 | high | Entry of the second scripted-object handler: waits and turns per call. |
| `slide_controller` | pacing | 1 | high | Entry of the 'slide toward a goal' controller (attack lunges). |
| `slide_dt` | pacing | 1 | high | Slide controller: the target's dt is in a register. |
| `pickup_handler` | pacing | 1 | high | Entry of the pickup handler. |
| `pickup_lifetime` | pacing | 1 | high | Pickup: the store of the lifetime after its per-call decrement. |
| `pickup_fade` | pacing | 1 | high | Pickup: the fade-in value after its per-call decrement. |
| `pickup_motion` | pacing | 1 | high | Entry of the pickup's spin, fall and floor check. |
| `effect_list_update` | pacing | 1 | high | Entry of the walk that updates one effect list (first element). |
| `beam_update` | pacing | 1 | medium | Entry of the electric beam effect's update. |
| `strip_effect_step` | pacing | 1 | high | Entry of the strip effect's step, called by an object outside the effect lists. |
| `camera_update` | camera | 1 | high | Entry of the camera's main routine. |
| `camera_slerp` | camera | 1 | high | Entry of the quaternion slerp. The camera calls it with a fixed share per pass. |
| `camera_target_ease` | camera | 1 | high | Camera: the eased target point of this pass is ready. |
| `camera_distance_half` | camera | 1 | high | Camera: the store of the distance after an ease by one half. |
| `camera_distance_eighth` | camera | 1 | high | Camera: the store of the distance after an ease by one eighth. |
| `camera_shake_decay` | camera | 3 | high | Camera: the stores of the three shake amplitudes after their per-pass decay (x, y, z). |
| `camera_follow_mode` | camera | 1 | high | Entry of the normal follow-camera mode (camera object): builds the view from the stored yaw and pitch. Right-stick control goes here. |
| `camera_boss_mode` | camera | 1 | high | Entry of the boss-lock modes: they turn the yaw toward the boss first. |
| `camera_timed_turn` | camera | 1 | medium | Entry of the routine that sets the camera yaw, at once or as a timed turn. |
| `cutscene_camera_angle` | cutscene | 1 | high | The store of the cutscene camera's view angle. |
| `pose_source` | poses | 1 | high | Entry of the pose source (object): returns the matrices of an angle, keyed or stored pose. |
| `pose_stored` | poses | 1 | high | Pose source: the branch for models with stored matrices. |
| `pose_cache_check` | poses | 1 | high | Pose source: the check whether the angle pose of this frame is already built. |
| `pose_built` | poses | 1 | high | Pose source: the angle pose is built. |
| `pose_exit` | poses | 1 | high | Pose source: the exit, with the pose in v0. |
| `pose_key_weight` | poses | 1 | high | Keyed poses: the divide that gives the weight between two key poses. |
| `character_draw_pose` | poses | 1 | high | Articulated character draw: pose and position are final. The place for a blend between animations. |
| `character_draw_end` | poses | 1 | high | Articulated character draw: its only exit. Put a changed shared pose back here. |
| `character_draw_scope` | geometry | 1 | high | Entry of the character draw. |
| `part_mesh_distance` | detail | 1 | high | Character draw: the first distance compare of a body part (which mesh of the chain). |
| `fog_setter` | draw_distance | 1 | high | Entry of the fog setter (frames to ease, start, length). |
| `fog_end_read` | draw_distance | 1 | high | View set-up: just after the read of the fog end, which is also the far plane. |
| `fog_start_read_a` | draw_distance | 1 | high | First of three places just after a read of the fog start. |
| `fog_start_read_b` | draw_distance | 1 | high | Second place just after a read of the fog start. |
| `fog_start_read_c` | draw_distance | 1 | high | Third place just after a read of the fog start. |
| `frustum_build` | widescreen | 1 | high | Entry of the view set-up that builds the world frustum's planes from the view width. |
| `frustum_side_planes_a` | widescreen | 1 | high | View set-up: the half width is in a register for the side planes (first of three). |
| `frustum_side_planes_b` | widescreen | 1 | high | The same, second place. |
| `frustum_side_planes_c` | widescreen | 1 | high | The same, third place. |
| `mesh_object_fold` | widescreen | 2 | high | Mesh transforms: the AND of all vertex words that drops a whole object (two of three). |
| `mesh_object_fold_scratch` | widescreen | 1 | high | The same in the transform that writes to the scratchpad. |
| `mesh_polygon_fold` | widescreen | 1 | high | Mesh drawer: the AND of the four vertex words that drops one polygon. |
| `world_clip_box` | widescreen | 5 | high | World vertex transforms: the view's clip box limits are in two registers (five transforms). |
| `grid_split` | geometry | 1 | high | Entry of the routine that cuts a large near polygon into a grid and projects each point. |
| `grid_point_store` | widescreen | 1 | high | Grid: the store of a point's packed screen word. The word also holds the clip bits. |
| `letterbox_bars` | cutscene | 1 | high | Entry of the per-frame bar routine: sets the draw area and draws the two bars. |
| `letterbox_bar_step` | cutscene | 1 | high | The step after each bar's packet. |
| `screen_wipe_join` | widescreen | 1 | high | Screen wipe: its four quads around the shrinking box are ready. |
| `pause_tint_face` | widescreen | 1 | high | Pause tint: one face of the mirrored emblem mesh is ready. |
| `menu_box` | widescreen | 1 | high | Entry of the menu box draw (x, width). |
| `menu_strip` | widescreen | 1 | high | Entry of the menu strip draw (x, width). |
| `exit_tint` | widescreen | 1 | high | Entry of the level-end tint: reads the picture back from VRAM and recolours it row by row. |
| `exit_tint_copied` | widescreen | 1 | high | Level-end tint: the picture was copied to the other frame buffer. |
| `exit_tint_done` | widescreen | 1 | high | Level-end tint: the recoloured picture is complete. |
| `game_over_copied` | widescreen | 1 | high | Game over: the still was copied once more. |
| `game_over_loop` | widescreen | 1 | high | Game over: the loop that draws only the menu over the still. |
| `world_vertex_store` | geometry | 3 | high | World transforms: the projected vertex was stored (three transforms). |
| `face_visibility_world` | geometry | 1 | high | World faces: the sign of the area is about to be tested. |
| `face_visibility_mesh_a` | geometry | 1 | high | Mesh faces: the first visibility branch. |
| `face_visibility_mesh_b` | geometry | 1 | high | Mesh faces: the second visibility branch. |
| `grid_packet_scratch` | geometry | 4 | high | Grid: a finished piece's packet (four of the eight builders). |
| `pad_update` | input | 1 | high | Entry of the pad routine: copies the raw pad buffer, then builds the button bytes. Change the raw buffer, not the bytes. |
| `general_menu_update` | input | 1 | high | Entry of the general menu object's update (held-direction repeat). |
