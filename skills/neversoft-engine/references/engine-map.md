# Engine map

Signature ids are in backticks. "Observed" facts come from the USA disc on a working port and, where named, on Beetle.

## Files

| File | Content |
|---|---|
| boot EXE | Engine, player, menus' shared code. Not packed. |
| `CD.HED`, `CD.WAD` | Index and data of one archive, 616 members: models, pictures, trigger files, sound banks, fonts, and 30 code modules (`.bin` with `.rel`). |
| `COMPILED.XA` | All streamed speech and music, 16 interleaved channels. A channel can switch between stereo and mono sectors: decode each sector by its own header. |
| `.STR` files | Movies. |

There is no CD audio. Some music (the title) is SPU only, so silence in an XA check there is normal.

## Code modules

- A module is linked at base 0. Its `.rel` stream has four kinds: word, high half (with an addend), low half, jump.
  `scripts/cd_wad.py` checks and applies them.
- `module_loader` takes a name: it hashes the name, walks the **resident list**, and returns if the module is there. Else
  it allocates from the game heap, reads the image, relocates it (`module_relocator`) and calls the image's first
  instruction with the list node as argument. A node holds the shutdown function, image base, name hash, export table and
  the links.
- The hash (`module_name_hash`) is CRC-32 without the final inversion, so you can name every node from the file list.
- `module_spawn_actor` gets a module's object by export index.
- **The base moves** with the route and the level, but repeats for the same route. PSXRecomp's method
  `indexed_relocated_members` compiles one native copy per placement you list; an unlisted placement runs interpreted. One
  port needs 92 copies for all levels, training and demos.

Placement survey that worked:

1. Poll the resident list while you go through every level by the game's cheat, one process per route.
2. Name each node by its hash. Compare the image with the disc file relocated to that base by **best match**: an image read
   just after the node appears can be half loaded or already changed by its own start-up.
3. Check the result against the disc: each level's trigger file names its modules as plain strings. A module named there and
   not in the survey is a gap.
4. Training stages, attract demos and sub-areas need runs of their own. One sub-area's module was reached only after
   changing the level name in RAM.

A module named after a character is not always that character: some are cameo props that never move.

## Level loop and clocks

- `level_loop`: update pass, then `level_wait_first` (only if the pass took less than a vblank), then
  `level_wait_second` (always), then a wait for the GPU, then the swap. So at least 2 vblanks per pass: 30 fps, and lower
  when a scene is heavy.
- The vblank callback counts two clocks: a **total clock** that always runs and a **game clock** that stops in pause. The
  waits use the first, the game the second.
- `object_tick` gives each object its own elapsed vblanks (game clock now minus its last tick, at most 6; 2 at its first
  tick). `object_update` = tick, animation step, handler.
- Two **pass counters** go up together (`pass_counters_add`). Module code uses one for periodic checks, the HUD and effects
  use the other for blinks and phases.
- Menus have a loop of their own, also 30 passes a second. Movies and loads spin on the clock.

Frame-rate.md says what each of these means for 60 fps.

## Trigger files

- One `.trg` file per level or sub-area: records with a type, links to other records, a flag byte, a place, and command
  streams for scripts. It also names the code modules.
- `trigger_level_pass` runs at level load and spawns an actor only if its flag says so. The rest wait for a script, which calls
  `trigger_activate` with the record's number. Some bosses exist only after that call.
- To test such an actor without playing to it, call the game's own `trigger_activate` from a hook with a guest call.
- Script objects wait in two ways: by elapsed time and by number of calls. See frame-rate.md.

## Pads

- The game switches a DualShock to analog by itself, through the library. Do not force the mode.
- `pad_update` copies the raw buffer to a second one and builds the button bytes from the copy, twice per pass in a level.
  A change to the button bytes is lost at the next call: change the **raw** buffer before it.
- `player_input` clears all buttons while the **input lock** runs (a time in vblanks, set by scripts at `input_lock_set`).

## Movies, menus, stills

- The level-end tint (`exit_tint`) reads the last picture back from VRAM and recolours it row by row. The game-over page
  copies that picture and draws only its menu over it (`game_over_loop`).
