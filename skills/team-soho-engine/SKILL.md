---
name: team-soho-engine
description: Engine knowledge for recompiling the PlayStation 1 racing game Porsche Challenge (SCEE Team Soho, 1997) with PSXRecomp - the boot loader and sector-chunked LZ packed game code (with a decoder script), the menu and race overlays in one slot, game state, 30 fps fixed-step race pacing, self-modifying FntPrint stub, controllers (digital, DualShock analog, neGcon), the renderer's static double-buffered packets (track meshes, cars, driver, sky, hills, props, weather, near-plane clipper), and the hook sites for 60 fps in-between frames, widescreen, PGXP and close-up sorting, view distance, full car models, analog pedals and look settings. Includes instruction-template signatures (no game bytes) and a script that finds those sites in a decoded image. Use together with the ps1-recomp skill whenever the user works on a Porsche Challenge port or asks about that game's engine, packed code, renderers or enhancement hooks.
license: MIT
compatibility: Builds on the ps1-recomp skill (same repository). Needs the user's own Porsche Challenge disc, Python 3 for the scripts, and a PSXRecomp game project. Decoding the packed code into the build needs a framework with a per-sector LZ overlay source (the fork thypirate/psxrecomp, branch main, has one).
metadata:
  version: "0.3.2"
  status: draft
---

# Team Soho engine (Porsche Challenge)

This skill is what a port of Porsche Challenge (USA, SCUS-94187) learned about the game's engine. It sits on top of
the general `ps1-recomp` skill: read that skill's `SKILL.md` first for the pipeline, ground rules and testing loop.
This skill only adds what is specific to this game.

The skill gives **no game addresses**: other regions and revisions put the code elsewhere, and addresses come from
the disc. Find a site by its pattern (`scripts/find_sites.py` prints the address and instruction word in your own
file), confirm it by its role in a live run, then register the hook on that exact instruction word. Keep the
addresses in the game project's own notes.

## Status

| Disc | State of knowledge |
|---|---|
| USA (SCUS-94187) | Full port to a playable build with 60 fps in-between frames, widescreen, PGXP, far view, full car models, analog pedals and look settings, all playtested. Every site here observed in that port; all 61 signatures match. |
| Europe, Japan | Not tried. Expect the same engine; decode, scan and confirm everything. |

## First steps on a new Porsche Challenge port

1. Follow `ps1-recomp` phases 1-4 (probe, loader, generate, smoke boot). The smoke boot passes even though
   almost every game instruction runs interpreted: the boot EXE is only a loader.
2. Decode the three packed files with `scripts/pc_unpack.py` and confirm the images against RAM after their load
   (engine-map, "Packed code"). Declare them to the AOT overlay pipeline with a hash per decoded image; seed the
   computed-jump targets of the decompressor's copy loop.
3. Run `scripts/find_sites.py` on the boot loader and on each decoded image. Confirm each hit before hooking it.
4. Find the overlay id byte, the menu screen word and the race phase byte early (engine-map, "Game state"):
   smoke tests, save scripts and every enhancement gate key off them.
5. Build the save library: all tracks and versions per track, the main menu, a championship race, a two-player
   race (ps1-recomp `references/playtest-loop.md`). Unlock the hidden track sets first (engine-map, "Menus").
6. Before a release: the boot smoke test passes when the overlay id says the front end is loaded (no input needed, with
   the retail BIOS and with OpenBIOS), and the executable audit must compare with the three unpacked images too, as
   the disc holds that code only compressed (ps1-recomp `references/packaging-release.md`, "Executable audit").

## Where to read

| Task | Read |
|---|---|
| Boot loader, packed code, overlays, game state, menus, pacing, self-modifying code, controllers | [references/engine-map.md](references/engine-map.md) |
| How the race draws: static packets per buffer, track, cars, driver, sky and hills, props, weather, clipper, HUD, two players | [references/renderer.md](references/renderer.md) |
| Hook sites per enhancement: 60 fps, widescreen, PGXP and close-up sorting, view distance, car models, analog pedals, look | [references/enhancement-sites.md](references/enhancement-sites.md) |
| The pattern format, running the scanner, what each signature marks | [references/signatures.md](references/signatures.md) |
| "Bugs" that are the original game's own behaviour: check before fixing | [references/original-behaviour.md](references/original-behaviour.md) |

## Engine habits to keep in mind

1. **All game code is packed.** Nothing but the loader is plain on the disc; the code you hook exists only in the
   decoded images.
2. **One slot, two overlays.** The front end and the race load into the same slot, so menu and race addresses
   overlap. Gate every hook on the overlay id.
3. **Races run 30 fps with fixed-step logic.** One update per drawn frame and no time scaling: waiting fewer
   vblanks speeds the game up. Menus run at 60 fps.
4. **Every 3D face owns a fixed packet per display buffer.** Identity across frames is the packet address, not
   a per-frame tag. Only the near-plane clipper and the weather build packets that move.
5. **It assumes a 512-wide 4:3 screen** in several screen-x keep tests, the sky quad and the hill line.
6. **It never clears the framebuffer.** Holes in the scene show the previous picture, a different one per buffer.
7. **Near ground is split from small pools.** Pieces are dropped without notice once a pool is full.

## Bundled files

| File | Purpose |
|---|---|
| `scripts/pc_unpack.py` | Decode a packed file (the game EXE with `--exe`, or an overlay) into a RAM image for analysis. Stops on a truncated header or a stream that exceeds the declared output size. Run with `--help`. |
| `scripts/find_sites.py` | Search the boot loader or a decoded image for the engine's hook-site patterns; prints each site's address and instruction word, or MISSING/AMBIGUOUS. Run with `--help`. |
| `assets/signatures.json` | The patterns: id, area, image, role, instruction templates (mnemonics with `*` wildcards, no game bytes), site offset, expected count. |

## Not covered yet

Other regions; replays, results screens and championship progress beyond the first race; signatures for the sites
found after the first version (described by role in the references: road splitter, tyre marks, close-up test, race
start wipe, 2D packet pool); neGcon tested live; how the intro movie reaches VRAM (the movie filter does
not see it); fast loading (the track load is not silent, and the user kept the original).
