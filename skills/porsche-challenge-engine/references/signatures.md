# Finding the sites: signatures

`assets/signatures.json` holds instruction templates for 61 engine sites, written from the USA disc
(SCUS-94187). The file holds no game bytes and no addresses: only instruction descriptions with wildcards.
`scripts/find_sites.py` searches a file for them; run it with `--help` for the template syntax (the same as the
`syphon-filter-engine` scanner's, plus `--image`).

## Getting the images

The game code is packed on the disc, so decode it first (output to a gitignored folder; `-I` because the input is
disc data):

```bash
python3 -I scripts/pc_unpack.py <extracted>/SRC/CAR.EXE  analysis/car.img  --exe   # prints the load address
python3 -I scripts/pc_unpack.py <extracted>/SRC/MENU.BIN analysis/menu.img
python3 -I scripts/pc_unpack.py <extracted>/SRC/GAME.BIN analysis/game.img
```

The two overlays load at the slot address. Get it from the game EXE: the overlay loads pass the word that holds it
as the destination of `file_loader`; read that word's initial value in the decoded game EXE (or read RAM after a
load). Then scan each image with the signatures written for it:

```bash
python3 -I scripts/find_sites.py <extracted>/SCUS_941.87 --image boot
python3 -I scripts/find_sites.py analysis/car.img  --raw --load <EXE load address> --image car
python3 -I scripts/find_sites.py analysis/menu.img --raw --load <slot address> --image menu
python3 -I scripts/find_sites.py analysis/game.img --raw --load <slot address> --image game
python3 -I scripts/find_sites.py analysis/car.img  --raw --load <EXE load address> --area widescreen --dis 6
```

On the USA disc every signature reports OK (boot 2, game EXE 57, menu 1, race 1).

## Writing the patterns

Each pattern starts at its site (`site_offset` gives the site's byte offset from the pattern start where it does
not) and grew until it matched exactly `expect_count` times in its image, with at least six instructions. Wildcarded:
jump and branch targets, `lui` halves and the low halves built on them (including a `lui` up to eight instructions
before the pattern, and anything based on `at`), and gp-relative offsets. Kept: mnemonics, registers, stack offsets
and the constants that carry meaning (the screen widths, the distance limits, the end word). Two families are
written by hand: the four-corner screen-x keep test and the near-clip outcode.

## Confirming a hit

A match is a candidate. Before hooking: disassemble around it (`--dis N`), check its role against the table below
and the references, then watch it run in a live game at the moment the role says (a function trace or a hook that
counts). Register the hook on the address and instruction word the scanner printed from your own file. In another
region expect shifted code; a MISSING site needs reading the code, not a looser pattern.

## The sites

| Id | Area | Image | Count | Role |
|---|---|---|---|---|
| `loader_decompressor` | loader | boot | 1 | Entry of the boot loader's LZ decompressor (a0 source, a1 destination). Called once per 2048-byte CD sector: every sector is its own stream. |
| `loader_sector_unpack_call` | loader | boot | 1 | The loader's CD read path calls the decompressor for each sector as it arrives (the first sector skips the unpacked-size word just before). |
| `file_loader` | loader | car | 1 | Entry of the game's one file loader (name, destination). Every code and data file goes through it; its callers name the files. |
| `game_decompressor` | loader | car | 1 | Entry of the game EXE's own copy of the decompressor (unpacks the menu and race overlays). One caller, inside the file loader path. |
| `fntprint_stubber` | loader | car | 1 | Boot code that writes `jr ra; nop` over the start of PsyQ FntPrint (the game's only self-modifying code). |
| `fntprint_entry` | loader | car | 1 | Entry of PsyQ FntPrint as shipped (before the boot patch stubs it). |
| `game_vsync_wait` | pacing | car | 1 | Entry of the game's own VSync copy, used by races. Waits the vblank count from the race interval word (2). |
| `race_vsync_interval_store` | pacing | car | 1 | Race init: the store of the constant 2 into the VSync interval word (its only writer). The race runs at 30 fps with fixed-step logic. |
| `race_frame_end` | pacing | car | 1 | Entry of the race frame end: FntFlush, DrawSync, game VSync, PutDispEnv/PutDrawEnv swap, DrawOTag of the next list. |
| `library_vsync` | pacing | car | 1 | Entry of the PsyQ library VSync, used by the menus (1 vblank per frame, 60 fps). |
| `menu_frame_end` | pacing | menu | 1 | Entry of the menu overlay's frame end (library VSync(0): 60 fps). |
| `pad_init_call` | input | car | 1 | Call of the PsyQ InitPAD wrapper (BIOS InitPad) with two 42-byte pad buffers. |
| `pad_type_remap` | input | car | 1 | Entry of the per-port control remap: called when a port's device type changes; reloads that port's whole mapping table (analog types map stick bytes). |
| `drawotag_dma_call` | renderer | car | 1 | DrawOTag's `jalr v0` into the GPU queue: the frame's ordering table is complete here (in-between capture point). |
| `drawotagenv_dma_call` | renderer | car | 1 | DrawOTagEnv's `jalr v0` into the GPU queue (same role, with a draw environment). |
| `race_draw` | renderer | car | 1 | Entry of the main race draw: track, cars with lighting, driver, objects, weather, then the HUD. |
| `track_view` | renderer | car | 1 | Entry of the per-view track pass (ot, ot length, ?, track, player): builds the visible segment list and draws each segment. Start of each race view. |
| `segment_draw` | renderer | car | 1 | Entry of the per-segment draw (ot, segment record, player, near flag, ot length): picks near or far meshes and the extra mesh. |
| `track_mesh_near_a` | renderer | car | 1 | Entry of a near track mesh renderer: four primitive lists (F3, F4, FT3, FT4), each {count, vertices, packets}, packets fixed per display buffer. |
| `track_mesh_near_b` | renderer | car | 1 | Entry of the second near track mesh renderer (same layout). |
| `track_mesh_far_a` | renderer | car | 1 | Entry of a far track mesh renderer (same layout); near FT4 faces go to the near-plane clipper. |
| `track_mesh_far_b` | renderer | car | 1 | Entry of the second far track mesh renderer. |
| `segment_extra_mesh` | renderer | car | 1 | Entry of the segment extra-mesh renderer (roadside or flat detail). |
| `near_plane_clipper` | renderer | car | 1 | Entry of the near-plane clipper: cuts FT4 faces near or across the camera plane into FT3 pieces from a bump pool (the only per-frame packets). |
| `car_draw` | renderer | car | 1 | Entry of the car draw: picks the model level per car (full or low), falls back when slots run out, then draws body, parts, wheels, lights, driver. |
| `car_body` | renderer | car | 1 | Entry of the car body renderer (ot, ot length, model, ?, car, backface flip): four lit lists (G3, G4, GT3, GT4), packets fixed per display buffer. |
| `car_part_a` | renderer | car | 1 | Entry of a car part renderer (same list scheme as the body). |
| `car_part_b` | renderer | car | 1 | Entry of a car part renderer (same list scheme). |
| `car_part_c` | renderer | car | 1 | Entry of a car part renderer (same list scheme). |
| `driver` | renderer | car | 1 | Entry of the driver (character) renderer: a 9-part model, drawn for every drawn car. |
| `hills` | renderer | car | 1 | Entry of the hills and far-scenery routine (also shapes the sky's bottom edge when its sixth argument is set). |
| `sky` | renderer | car | 1 | Entry of the sky routine: gradient quad and draw environment from prebuilt packets per view and buffer, then the hills. |
| `segment_props` | renderer | car | 1 | Entry of the per-segment prop renderer: packets in a fixed table, slot per segment and buffer. |
| `roadside_sprites` | renderer | car | 1 | Entry of the object/roadside sprite renderer (FT4 packets in an array per buffer). |
| `weather` | renderer | car | 1 | Entry of the rain/snow renderer: one packet per particle and buffer; positions random-walk each update. |
| `race_frame` | renderer | game | 1 | Entry of the race overlay's frame function (update, race draw, frame end). |
| `hills_exit` | widescreen | car | 1 | Hills routine exit (`lw ra`): the hill record and sky packet are still in saved registers; extend the sky edge here. |
| `sky_quad_one_player` | widescreen | car | 1 | One-player sky: the gradient quad is about to be queued; widen its corners here. |
| `sky_quad_two_player` | widescreen | car | 1 | AddPrim call queueing the sky quad for two players (the draw environment for one player). |
| `weather_x_keep` | widescreen | car | 1 | Rain/snow drop screen-x keep test (`sltiu` against 0x201). |
| `segment_extra_x_keep` | widescreen | car | 1 | Segment extra mesh screen-x keep test (offset then `sltiu` against 0x38f). |
| `track_face_x_keep` | widescreen | car | 20 | Track mesh corner screen-x keep test: `addiu x,x,0x20; andi 0xffff; sltiu v0,v0,0x240` (keep if any corner is in -32..543). Four per track mesh renderer. |
| `clip_outcode_x` | widescreen | car | 8 | Near-clip outcode: `sltiu v0,v1,0x201` = corner inside 0..512. Four per far track renderer. |
| `init_geom_zsf` | draw_distance | car | 1 | InitGeom setting ZSF3/ZSF4 (average-Z scale factors). Halving them at each race view doubles the depth the ordering table holds. |
| `segment_walk` | draw_distance | car | 1 | Entry of the forward walk along the track graph that fills the visible segment list. |
| `segment_walk_start` | draw_distance | car | 1 | Walk start: the walk length (segments ahead, capped at 10 for one player, 4 for two) is in s4 here. |
| `segment_walk_step` | draw_distance | car | 1 | Walk step compare against the walk length (s3 against s4). |
| `unpack_list_walk` | draw_distance | car | 1 | Entry of the unpack-list walk: segments to keep unpacked, 10 in both directions. |
| `unpack_list_start` | draw_distance | car | 1 | Unpack-list walk start (s6 = segments to walk); rebalance ahead against behind here. |
| `segment_cache_lookup` | draw_distance | car | 1 | Entry of the decompression-cache search (segment, view): a segment is drawn only if it is in the 24-slot cache. |
| `segment_cache_fill` | draw_distance | car | 1 | Cache fill: unpacks one segment per frame from the unpack list. |
| `car_part_distance` | car_detail | car | 1 | Car draw: distance squared against 4,000,000 (lights and some parts dropped beyond 2000 units). |
| `car_wheel_distance` | car_detail | car | 1 | Car draw: distance squared against 10,000,000 (wheels dropped beyond about 3162 units). |
| `car_level_fallback` | car_detail | car | 1 | Car draw: branch on the requested level (full or low) before the slot-cap test. |
| `car_level_cap` | car_detail | car | 1 | Car draw: compare of slots used against the per-frame cap for that level. |
| `car_slot_alloc` | car_detail | car | 1 | Track load: start of the per-level model slot allocation (copies of the full and low templates). |
| `car_slot_count` | car_detail | car | 1 | Slot allocation loop compare: copies made per level (the per-frame cap). |
| `car_slot_copy_call` | car_detail | car | 1 | Call of the template copy (one model copy from the bump heap per slot). |
| `car_template_copy` | car_detail | car | 1 | Entry of the template copy: copies template slot 0 of a level into slot n. |
| `bump_heap_alloc` | car_detail | car | 1 | Entry of the game's bump-heap allocator (about 20 KB left in a race). |
| `ghost_translucent` | car_detail | car | 1 | Makes the time-trial ghost's fixed model slot translucent. |
