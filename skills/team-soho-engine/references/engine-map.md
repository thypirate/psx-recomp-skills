# Engine map: loader, packed code, state, pacing, controllers

Everything here was observed on the USA disc unless marked "inferred". Signature ids (`find_sites.py`) are in
backticks; data words are described by how to find them, never by address.

## Boot and packed code

- `SYSTEM.CNF` boots a small loader EXE loaded high in RAM (`loader_decompressor`, `loader_sector_unpack_call`).
  It reads the game EXE (`SRC/CAR.EXE`), unpacks it sector by sector to the load address in that file's PS-X EXE
  header, and jumps to its entry. The loader holds no game logic.
- **Format** (`scripts/pc_unpack.py` documents and decodes it): a little-endian u32 decoded size at the payload
  start, then 2048-byte sectors, each one independent LZ stream (the first starts after the size word). A flag byte,
  most significant bit first: 0 = literal byte; 1 = a big-endian word w, where 0xFFFF ends the stream, otherwise
  copy `(w >> 11) + 3` bytes from `(w & 0x7FF) + 1` back. The game EXE file is a 0x800-byte PS-X EXE header plus
  that payload; the two overlays are payload only.
- The loader decodes each sector as it arrives from the drive, so a whole-file LZ decoder fails on these files.
- **Three code files, all packed:** the game EXE, the front end (`SRC/MENU.BIN`) and the race (`SRC/GAME.BIN`).
  The other non-media files are three small data files (one per phase, strings and variables) and the rest is
  sound, textures, models, track data and movies. No code is loaded per track.
- **The game EXE carries a second copy of the decompressor** (`game_decompressor`), called only from the file
  loader path, to unpack the overlays.
- **Copy loop with a computed jump.** Both decompressor copies copy a match by jumping into an unrolled byte-copy
  table (`jr t8`, t8 = table end - 16 x length, length 3..34): 32 targets per copy. The static pass finds none of
  them; seed all of them for the game EXE's copy (and the loader's, if its code runs natively), or the unpack runs
  interpreted at every load. A kernel interrupt callback reached through a pointer needed a seed too.
- **Feeding the recompiler:** declare the three files to the AOT overlay pipeline as per-sector LZ sources with
  their load addresses and the SHA-256 of each decoded image (ps1-recomp `references/overlays.md`, "A loader boot
  EXE and packed game code"). Before that, the run report showed about 1.1 million interpreted calls to the
  language menu; after, 28 with the retail BIOS.
- Verify decoded images against RAM after the load (Beetle or the port): the game EXE matched apart from the
  boot-time FntPrint patch (below).

## File loader and overlay slot

- One file loader (`file_loader`, arguments name and destination) loads every file. A size word with bit 31 set
  marks a file stored unpacked. List its callers and read their name arguments: only the overlay loads are code;
  the others load textures, a colour table, a stream image and the start-up data file.
- **One slot for both overlays.** The front end and the race load to the address in a slot pointer word that the
  game EXE's data initialises (read it from the overlay loads' destination argument). The slot starts in the
  game EXE's zero padding, a little before its image ends; the phase's small data file loads right after the
  slot's end.
- **Overlay id byte:** the loaders set it after the overlay's entry call returns: 1 = front end, 2 = race. Find
  it from the store after each overlay's entry call. It is the cleanest top-level state; widescreen and every
  race-only hook gate on it.
- No code runs outside the three images (no segment misses, no unknown dispatch, no dirty blocks in a boot-to-race
  run).

## Game state

The top level is a loop over phases: load the front end and run it, load the race and run it, and so on. There is
no single state word; the overlay id is the top state, and each overlay has its own:

- **Menu screen** (signed 16-bit word in the front end's BSS, valid only while it is resident): 28 language,
  0 main menu, 9 one player, 16 game type, 18 choose character, 13 track select. Found by the RAM-diff recipe in
  ps1-recomp `references/investigation.md` ("Engine research recipes").
- **Race phase** (signed byte in the race overlay): 1 countdown, 0 racing, -1 race over. In a two-player race it
  stayed at 1 through the race (inferred: kept per player there).
- **Race tick** (u32): +1 per race update, 30 per second.
- **Race result** (byte): 0 quit to menus, 1 restart, 2 finished in a qualifying place, 3 time up, 4 finished not
  qualified. It keeps its value through the menus, so it is no live phase.
- **Settings block** (named by the debug format strings the game kept): demo flag, player count (1 or 2), game
  mode (championship 2, attract demo 0), track. Track ids: Stuttgart 0, Alpine 1, Japan 2, USA 3; the long and
  interactive versions use the same id and differ only by their place in the menu list.
- **Per-car control block** (one per car): steering (centre 0x800), throttle and brake (0-255 each).

## Menus

- **Hidden track sets.** The long and interactive versions are locked. A byte counting unlocked track sets (3 =
  all) gates the list entries; setting it at the main menu unlocks everything for a save library. Say so in the
  library README: the saves carry the unlock.
- **Two players** appears on the main menu only while a pad is connected in port 2.
- **Attract demo.** After about 1,500 idle frames at the language menu a demo race starts (demo flag 1, mode 0),
  shot with TV-style cameras through another draw path (far view does not apply there).
- **Retry.** After "time up / game over", Cross on the end menu restarts the race without leaving the race overlay.
- **Practice races end by time:** a blind drive reaches "time up" in 25-45 s; time trial and two players have no
  time limit.

## Pacing

- **Menus: 60 fps.** The front end's frame end (`menu_frame_end`) uses the library VSync (`library_vsync`) and waits
  1 vblank.
- **Races: 30 fps, fixed step.** The race uses the game's own VSync copy (`game_vsync_wait`), which waits the count
  in a race interval word. Its only writer is race init, which stores 2 (`race_vsync_interval_store`). The race
  logic advances one step per drawn frame and ignores the elapsed time the wait returns. Inferred: a frame over
  2 vblanks slows the game down rather than skipping.
- **Race frame end** (`race_frame_end`): flush the debug text, wait for drawing, game VSync, swap the display and
  draw environments, then send the next ordering table (`drawotag_dma_call`). A 16-bit word holds the current
  buffer index (read it from the frame end's swap). The next frame's list reaches the GPU in the same vblank as the
  swap, so both frames of a hold are complete at the repeat vblank: in-betweens add no input lag.
- `race_frame` in the race overlay is the race's frame function (update, `race_draw`, frame end).

## Self-modifying code

The only run-time change to code: at boot, `fntprint_stubber` writes `jr ra; nop` over the start of PsyQ FntPrint
(`fntprint_entry`; another function stores its address as the debug print target, which is PsyQ SetDumpFnt). The
race calls it every frame, so the stub's two instructions run interpreted (about 460 calls in a short session) unless
the patched form is also compiled. RAM against the decoded images at menus, race start, mid-race and the demo
showed no other code change: the other differences are tables and data.

## Controllers

- The game uses the old BIOS pad functions: `pad_init_call` passes two 42-byte buffers (one per port). Each port's
  device type is kept; a change calls `pad_type_remap`, which reloads that port's whole mapping table. Any type other
  than digital, DualShock analog, analog joystick and neGcon counts as not connected.
- **Digital default:** Cross accelerates, Square brakes, Left/Right steer, R1 shifts up, L1 or R2 down; automatic
  gearbox by default. Circle, Triangle, Up, Down and L2 are mapped too (roles not checked). Digital steering builds
  up gradually and returns to centre when released.
- **DualShock analog:** left stick left/right steers (linear, no dead zone); right stick up is throttle, down is
  brake, partial travel gives partial pedal, with a dead zone around the centre. The maximum steering angle shrinks
  with speed for every controller.
- **neGcon** (from the code only: the debug server cannot select it): calibration screens in the menu ("twist to
  max left" and so on), steering about 4x faster than a stick, the analog L button shifts down.
