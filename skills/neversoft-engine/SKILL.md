---
name: neversoft-engine
description: Engine knowledge for recompiling and enhancing the PS1 game Spider-Man (Neversoft, 2000) - the CD.HED/CD.WAD archive, the relocatable code modules and their resident list, trigger files, the elapsed-time level loop, the renderer, the hook sites for real 60 fps, widescreen, steady geometry, view distance, full models, right-stick camera, animation blending and cutscenes, and the game's own quirks that look like port bugs. Ships instruction-template signatures without game bytes, a script that finds the sites in the user's own EXE, and a script that lists, extracts and relocates archive members. Use this skill whenever the user works on a Spider-Man (PS1) PSXRecomp project or another PS1 game that seems to share this engine, together with the general ps1-recomp skill, even if they do not name the skill.
license: MIT
compatibility: Use with the ps1-recomp skill and a PSXRecomp game project. Scripts need Python 3 and the user's own disc files.
metadata:
  version: "0.1.0"
  status: draft
---

# Spider-Man (Neversoft) engine

Use this on top of the general `ps1-recomp` skill: read that skill's `SKILL.md` first for the pipeline, ground rules
and testing loop. This skill only adds what is specific to this game.

The skill gives **no game addresses**: other regions and revisions put the code elsewhere, and addresses come from the
disc. Find a site by its pattern (`scripts/find_sites.py` prints the address and instruction word in your own file),
confirm it by its role in a live run, then register the hook on that exact word. Keep the addresses in the game
project's own notes.

## Status

| Disc | State of knowledge |
|---|---|
| USA (SLUS-00875) | Released port: 60 fps logic, widescreen, steady geometry, view distance, full models, right-stick camera, animation blending, cutscene options, stick in menus, all playtested. All 100 signatures match. |
| Other regions | Not tried. |
| Other games on this engine | Not tried. Scan first; every hit is a lead. |

## First steps on a new port

1. Follow `ps1-recomp` phases 1-4. The boot EXE is not packed, so the first build runs far on its own.
2. List the archive with `scripts/cd_wad.py` and declare the code modules to the AOT pipeline
   (`indexed_relocated_members`, engine-map.md, "Code modules"). Without them all enemy and level code is interpreted.
3. Survey the module placements on every level **before** the savestate library: each placement is its own native copy.
4. Run `scripts/find_sites.py` on the boot EXE. Confirm each hit before hooking it.
5. Use the game's own level-select cheat to make the library: all levels, training stages, menus, one state per boss.

## Where to read

| Task | Read |
|---|---|
| Archive, code modules, level loop, clocks, trigger files, pads, movies and sound | [references/engine-map.md](references/engine-map.md) |
| 60 fps: what counts elapsed time, what counts passes, and the fix for each | [references/frame-rate.md](references/frame-rate.md) |
| Widescreen, geometry, view distance, models, camera, poses, cutscenes, menus | [references/enhancement-sites.md](references/enhancement-sites.md) |
| The pattern format, running the scanner, what each signature marks | [references/signatures.md](references/signatures.md) |
| "Bugs" that are the original game's own behaviour: check before fixing | [references/original-behaviour.md](references/original-behaviour.md) |

## Engine habits to keep in mind

1. **Code moves.** Enemy, boss and level code is in modules at heap addresses. A hook on a fixed module address works on
   one route only. Hook the EXE routines they call, or find the module through the resident list.
2. **Each object measures its own time.** The game is a variable-step game with a floor of 2 vblanks per pass. Many
   small things still count passes. That mix is the whole 60 fps job.
3. **The visible limit is a world frustum**, built in RAM and loaded into the GTE light and colour matrices. Widening the
   projection alone leaves black sides.
4. **Drawing data feeds the game.** The shared pose buffer and the letterbox height are read by game logic. Put back what
   you change for the picture.
5. **Large near polygons are cut in 3D** into a grid, one GTE command per point, and the points are packed.

## Bundled files

| File | Purpose |
|---|---|
| `scripts/cd_wad.py` | List, extract and check the archive; write a code module as it is in RAM at a given base. Run with `--help`. |
| `scripts/find_sites.py` | Search the boot EXE for the hook-site patterns; prints address and instruction word, or MISSING/AMBIGUOUS. |
| `assets/signatures.json` | The patterns: id, area, role, instruction templates (mnemonics with `*`, no game bytes), site offset, count. |

## Not covered yet

Other regions; the memory card format; the mesh and texture formats inside the archive; full GTE tracking at 60 fps on
a slow PC.

## Credits

[spider-man-decomp](https://github.com/SomeoneIsWorking/spider-man-decomp) by SomeoneIsWorking (MIT) gave names for many
functions. [SpideyPS1recomp](https://github.com/GTTeancum/SpideyPS1recomp) by GTTeancum was read for leads only; no code
was taken from it. The port runs on [PSXRecomp](https://github.com/mstan/psxrecomp) by mstan.
