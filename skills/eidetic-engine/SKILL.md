---
name: eidetic-engine
description: Engine knowledge for recompiling the PlayStation 1 Syphon Filter games (Syphon Filter 1, 2 and 3, Eidetic/Bend Studio engine) with PSXRecomp - boot flow and game-state word, overlay slots and FOG level packs, DLF.RFF object handler archives, the lazy object linker, the two-disc swap, self-modifying renderer code, the world/character/object renderers and their packed vertex format, and the hook sites for widescreen, PGXP, 60 fps in-between frames, screen fades, camera collision, draw distance, frame pacing, analog input and fast loading. Includes instruction-template signatures (no game bytes) a script that finds those sites in any of the three games, and a FOG/DLF archive lister. Use together with the ps1-recomp skill whenever the user works on a Syphon Filter port or asks about SF1/SF2/SF3 engine internals, overlays, renderers or enhancement hooks.
license: MIT
compatibility: Builds on the ps1-recomp skill (same repository). Needs the user's own Syphon Filter disc, Python 3 for scripts/find_sites.py, and a PSXRecomp game project.
metadata:
  version: "0.19.2"
  status: draft
---

# Eidetic engine (Syphon Filter 1, 2 and 3)

The three PS1 Syphon Filter games share one engine. This skill is what a complete port of Syphon Filter 3 (USA,
SCUS-94640) learned about that engine, written so the same places can be found in SF1 and SF2. It sits on top of
the general `ps1-recomp` skill: read that skill's `SKILL.md` first for the pipeline, ground rules and testing loop.
This skill only adds what is specific to this engine.

The skill gives **no game addresses**: every game and region puts the code elsewhere, and addresses come from the
disc. Find a site by its pattern (`scripts/find_sites.py` prints the address and instruction word in your own
file), confirm it by its role in a live run, then register the hook on that exact instruction word. Keep the
addresses in the game project's own notes.

## Status per game

| Game | Boot EXE (USA) | State of knowledge |
|---|---|---|
| Syphon Filter 3 | SCUS_946.40 | Full port: every site here observed and used. |
| Syphon Filter 2 | SCUS_944.51 (disc 1), SCUS_944.92 (disc 2, byte-identical boot EXE) | Ported from SF3 and playtested: PGXP, widescreen up to 21:9 (two-player split screen included), character geometry, near clip, 60 fps in-betweens, analog stick, the enhanced look (filtering, presets, movie filter, remapping), fast loading, camera collision, whole-scene depth buffer, full models at distance, right-stick camera, mouse aim (every SF3 parity feature); all 21 campaign levels pass an automated smoke on both discs, and a human playtest passed the natural disc swap, every disc-2 level, campaign carry-over and the ending; scripted routes passed the level-end outros, the ending movie and all 20 arenas. Two releases shipped as build kits. A flicker sweep of all 21 levels against Beetle found three 60 fps-only bugs, and the playtester a fourth (MOSCOW snow stepping), all fixed. Game-state values, overlay and FOG layout, DLF handler archive, self-modifying renderer and disc swap observed. 53 of 60 SF3 site patterns match in the boot EXE (same code, shifted), and four patterns written from the SF2 port (backdrop and quad-half sites) match in both games; the world renderer stores vertices unpacked and has an older off-screen test and facing branch (SF2-form patterns). See [references/signatures.md](references/signatures.md) and [references/enhancement-sites.md](references/enhancement-sites.md#porting-sf3-modules-to-sf2). |
| Syphon Filter 1 | SCUS_942.40 (v1.1, one disc) | Ported with the same feature set as SF2 and released as build kits; playable from start to finish, and all 20 campaign levels pass an automated smoke. Of 68 signatures, 37 match its boot EXE, 28 are missing and 3 are ambiguous: the camera code differs (4 of 6 camera-collision sites missing), and some renderer sites need an SF1 form. Few of its findings are written down here yet: look for "SF1" in the references. |

Treat any SF1/SF2 statement in this skill as inferred until you observe it in that game, unless it says "observed".

## First steps on a new Syphon Filter port

1. Follow `ps1-recomp` phases 1-4 (probe, loader, generate, smoke boot).
2. Map the overlays before generating. In SF2 and SF3 the overlay arena is a zero hole **inside** the boot EXE's
   text, so the framework's overlay-region floor must be set to the arena start, or overlay code runs interpreted
   (in SF2 the floor took interpreted dispatches from 559M to 1.5k). Then lower it to 0x10000 as SF3 does, so the
   self-modified renderer and the copied GTE routine also run native. Read
   [references/engine-map.md](references/engine-map.md).
3. Run `scripts/find_sites.py` on the boot EXE (and on overlays with `--raw --load`) to get candidate addresses
   for every known site. Confirm each one before you hook it.
4. Find the game-state word and the level-load state early. Smoke tests, fast loading and many gates key off them.
5. Expect self-modifying code in the world renderer. Plan for a runtime-patch profile (see engine-map).
6. After the all-levels smoke, build the all-levels save library (ps1-recomp `references/playtest-loop.md`): one
   save per campaign level at its first gameplay frame after the briefing, plus title and menu. The same
   pending-level write that starts a level by script makes the saves (engine-map, "Disc change"). Count the
   levels from the game's own level-name table, and leave out arenas and multiplayer maps unless the user asks.
   SF2 needed 21 campaign saves on two discs and two save folders (12-slot limit).
7. Porting a feature from a finished port of another game in the series: read ps1-recomp
   `references/sibling-ports.md`, then this skill's SF2 notes in
   [references/enhancement-sites.md](references/enhancement-sites.md#porting-sf3-modules-to-sf2). Find every site
   with `scripts/find_sites.py`; read the code where a pattern has no hit before porting that hook.

## Where to read

| Task | Read |
|---|---|
| Boot, main loop, game-state word, overlays, FOG packs, slot entries, lazy linker, DLF handler code, self-modifying code, disc change, level end and ending, arenas | [references/engine-map.md](references/engine-map.md) |
| How the engine transforms, packs, culls, subdivides and draws (world, characters, objects, particles, fades, HUD) | [references/renderer.md](references/renderer.md) |
| Hook sites per enhancement: widescreen, PGXP, 60 fps, fades, camera collision, draw distance, pacing, input, loading | [references/enhancement-sites.md](references/enhancement-sites.md) |
| Finding the sites in SF1/SF2 or another region; the pattern format; what matched in SF2 | [references/signatures.md](references/signatures.md) |
| "Bugs" that are the original game's own behaviour: check before fixing | [references/original-behaviour.md](references/original-behaviour.md) |

## Engine habits to keep in mind

Most bugs in the SF3 port came from one of these. Each change you make to the data must change every decision
that reads it.

1. **It assumes a 4:3 screen everywhere.** Many separate on-screen tests use fixed numbers (200, 195, 192, the
   half-widths passed to object tests). Widescreen means finding every one of them.
2. **It draws in order, with no depth buffer.** Triangles go into coarse depth buckets. Objects in one bucket can
   swap, and a depth buffer breaks scenes built around the order.
3. **SF3 packs a projected world corner into one word**: 11 bits of x, 11 of y, 10 of depth (SZ >> 3). Depth
   wraps past SZ 8191. PGXP and 60 fps identity must follow values through that packing. SF2 still stores plain
   SXY words for world vertices.
4. **Its decisions run on rounded or clamped numbers.** Back-face (NCLIP), size and off-screen tests read whole
   pixels and saturated GTE results. A corner behind the camera, or at exactly half the projection distance,
   gets clamped coordinates that fool every one of them.
5. **It runs at 20 fps with fixed-step logic.** Camera and game logic update once per game frame (3 vblanks). A
   lower vblank count speeds the whole game up; it does not give smoother motion.
6. **It draws at a centred offset** (192,120 in SF3), so full-screen quads span about -192..192 x -120..120.
   Screen-space tests that assume a top-left origin miss them.

## Bundled files

| File | Purpose |
|---|---|
| `scripts/find_sites.py` | Search a PS-X EXE or a raw overlay for the engine's hook-site patterns; prints each site's address and instruction word, or MISSING/AMBIGUOUS. Run with `--help`. |
| `scripts/sf_archives.py` | List or extract FOG pack members and list a DLF.RFF's handler directory. Use a fresh extraction folder. The script checks extents and refuses duplicate output names and existing files before writing. Run with `--help`. |
| `assets/signatures.json` | The patterns: id, area, role, instruction templates (mnemonics with `*` wildcards, no game bytes), site offset, expected count, whether it matched in SF2. |

## Not covered yet

SF1's own signature forms and most of its port's findings; DLF base across independent load routes; audio and XA streaming in this engine; multiplayer beyond
arena selection, start and the split-screen layout.
