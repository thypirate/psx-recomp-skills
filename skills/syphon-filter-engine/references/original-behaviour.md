# Looks like a port bug, but the original does it

Each of these was reported as a bug during the SF3 port and turned out to be the PS1 game's own behaviour. Check a
report against Classic (all enhancements off), 60 fps off, 4:3 and the Beetle PSX reference before you spend time
on it. If the original does it, record it and leave it unless the user asks for an enhancement.

| Report | What the game does | Enhancement possible? |
|---|---|---|
| Corridor camera pumps in and out when turning | The game's own follow camera, wall-driven (distance 351 -> 111 -> 351 every ~1.8 s in the Senate corridor). | A Steady option that holds the pulled-in distance. Removing the springs made it worse. |
| Night-vision / infrared fade steps unevenly | The game fades in uneven 20 Hz steps. | Smooth fades in 60 fps in-betweens (option). |
| Pistol sinks into the thigh and pops | Coarse OT depth buckets: gun and thigh share buckets, order is luck. | A depth test for characters and held objects only. |
| ATF agent's hat cuts through the face | The face is nearer the camera than the cap brim in the model. | Left as is. |
| Far ground shimmers (convoy, South Africa) | No mipmaps on the PS1. | Mipmaps and anisotropic filtering made SF3 worse (blockier far floors, more flicker); only supersampling cut shimmer, at a high cost. |
| Hotel painting warps as you move | The game subdivides it on screen with in-between texture points. | Left as is (the user's call in SF3). |
| Painting ledge bends, frame edge tears with the camera at the wall | Near subdivision from clamped points. | Was left as is. The ports now draw near polygons whole when geometry correction is on (enhancement-sites.md, "Near walls drawn whole"); this painting itself was not re-checked. |
| Missing subtitles in some cutscenes | Same on Beetle. | No. |
| Lian fades out when the camera is close | The game's own near fade (and hide, nearer still) in the character draw loop ([renderer.md](renderer.md#character-renderers)). | No; but camera collision must not push her into the hide range (enhancement-sites.md, "Keep the followed character drawn"). |
| Texture of the painting scene breaks for 1-2 game frames | Seen in every build including 4:3 Classic. | Not investigated. |
| Blue lines on the SF2 title screen | Open question: not yet compared with Beetle. | Check first. |
| SF2: black frames when a level restarts after death (Gulag) | The game's own fade (confirmed in a playtest). | No. |
| SF2: seam along a ceiling light (Airbase) | Also with 60 fps off; native. | Not investigated. |
| SF2: squares (a patchwork) in the COLO sky at high resolution | The sky mesh's quads map their texture at very different texel densities. Same in native Classic, with depth off too. | Left as is (the user's call). |
| SF2: MOSCOW2 frame rate dips for about 1.6 s in one area | The game streams from the disc in the level and makes no new frames meanwhile. Same on a build from before the newest features; a 20 s pace window that includes it reads about 54 pictures a second, 10 s windows 58.4. | A separate loading decision, not part of fast mission loads. |
| SF2: floor flicker under the player in COLO | The snow terrain's affine, whole-pixel triangles swim and pop as the camera moves. Beetle shows the same: per-frame flash series of the port (Classic, native) and Beetle on the first-slope route correlate at 0.82 with the same worst frames, and no port feature changes the flash rate. The player confirmed clips of it matched what they saw. | No (closed as original). |
| SF2: an arena that is a checkerboard marble void with floating blocks | The arena's own design. Port Classic matches Beetle within edge lines and dither (0.0-0.9% of pixels differ by more than 3 steps at 5 bits). | No. |
| SF2: a hole in the ground with a sharp diagonal edge, rock texture showing, at the COLO start (bottom right) | A near cliff face (a textured rock quad) sits topmost in the ordering table and is drawn over the snow drift. Beetle with the camera matched (eye within 2 units, heading within 0.3 degrees) draws the same patch; an ordering-table walk in Beetle's RAM gives the same quad on top; the port shows it under the interpreter too. An earlier Beetle run that matched only the player's position drew snow there and misled the check. | No (closed as original). |
| SF2: Lian's handgun floats above her fist (MOSCOW fire escape) | The model's own gap of 0.4-0.8 PS1 pixels, which the PS1 floors to the same row. Beetle, Classic and Character Geometry > Original show it touching; sub-pixel rendering shows the gap. | Left as is (the user's call); a fix would move the held object's corners. The platform flicker reported with it was a port bug (enhancement-sites.md, 60 fps "Particles"). |

## SF2 flicker sweep: what the original does

A sweep of all 21 campaign levels (four static views each, port at 60 fps and at 20 fps, Beetle with the camera
matched; method in ps1-recomp `references/playtest-loop.md`, "A flicker sweep over every level") found:

- **Original, also on Beetle**: the LABS2 alarm, the MOSCOW police lights and snow, the DISCO lights, and a LABS1
  vent that animates by itself (it changes with in-betweens off too).
- **No flicker beyond those**: AIRBASE, BRIDGE, AIRBASEX, CHINBOSS, MOSCOW3, GULAG, GULAG2, SLUMS, SLUMS2, COLO.
- **Port bugs, all 60 fps only**: the WRECK fire wall, the WRECK ground slab near the camera, and the 16:9 margin
  corners in DARKMUSE and HWAY. All three are fixed (enhancement-sites.md, "60 fps in-between frames").
- **Port bug, found later by the playtester**: MOSCOW's snow falling in 20 Hz steps with 60 fps on. It was once
  listed here as the original's; it was a list-numbering bug in the in-between pairing and is fixed (same section,
  "Moscow snow"). SLUMS's rain still steps at 20 Hz in the in-betweens, a known limitation (same section).
- **Leave out of a static-view metric (SF2)**: the COLO opening camera slide, MOSCOW2 (its idle view failed), the
  TRAIN levels (moving train), the DISCO lights and the LABS2 alarm. COLO, GARAGE, TRAIN, TRAIN2, MOSCOW2 and some
  DISCO and LABS2 views were not matched in Beetle.
- **A later full sweep (SF2 release build, all 21 levels played about 150 s by script, 20 arenas at 4:3, 16:9 and
  21:9)**: no crash or hang; camera and player matched Beetle exactly at the capture points (collision off) except
  WRECK. Original, not bugs: dark frames at the AIRBASE cell door (Beetle too); flash-detector hits from camera
  shake, gunfire and rotors (animation, no A-B-A); back-steps in CHINBOSS and GULAG2 (cutscene camera sweeps).
  Port bugs it found: the two-player wedge and Lian hidden by camera collision (both fixed, enhancement-sites.md).
- **WRECK's parachute opening** (a port difference, fixed) started about 7 game frames early on the port. Cause:
  the opening voice line (XA) gates the intro, and the framework's drive model gave seeks no travel time, so the
  line started about 0.5 s early.
  A framework fix that models the seek time brought the line within a vblank of Beetle and the landing spot is now
  the same everywhere. The first movement still reads about 4 level frames later by the counter: the level-start
  frames take 2 vblanks on the port and 3 on Beetle, so the port counts more level frames before the line ends
  (engine-map.md, "XA voice lines"; enhancement-sites.md, "Frame pacing").
  Compare such openings where the player lands, not at a fixed level frame, and use cold boots: a savestate load
  hides drive timing.

## SF3 sweeps after v1.0: what the original does

Two sweeps of the released SF3 over all 19 campaign levels, against Beetle with the camera matched: one for flicker,
snow, fog and water, one for lighting and shadows (same method; ps1-recomp `references/playtest-loop.md`, "A flicker
sweep over every level", item 7).

- **Original, also on Beetle**: the AFRICA2 mine lights and the MCAVES cave lights flicker in bursts, alternating
  every game frame; the AFRICA1 red beacon blinks 20 game frames on, 20 off (account for its phase in a static
  compare); muzzle-flash light flickers the floor in LONDON3 and the SENATE2 subway.
- **Same as Beetle**: vertex lighting, dark areas and overall brightness on every level; blob shadows under the
  feet; SNOWCAMP snow speed (smooth at 60 fps); the distance fog, which fades to black; the static LONDON2 dock water.
- **Port bug, 60 fps only**: thin diagonal HUD lines (the radar pointer, a hint's leader line) shimmered at 20 Hz.
  Fixed (enhancement-sites.md, 60 fps "HUD lines").
- **Player options, not bugs**: dithering "Off (true colour)" and accurate blending off read brighter than the
  console; perspective-correct texturing shows other texels on the big RIDGE floor (about 10% darker there); the
  colour presets other than Off shift colour by design; with 60 fps colour blending on, one-frame flashes ramp
  over the in-betweens (same total light).
- **Hard to measure from the level starts**: scripted openings (AFRICA2, LONDON3, AFGHAN1, AFGHAN3, TRIAGE2, SENATE2)
  overwrite position and heading writes; opening firefights (JUNGLE3, AFRICA2, LONDON3, AFGHAN1, AFGHAN3, SENATE2)
  bring muzzle-flash light and deaths; in AFGHAN3 the idle player is killed about 25 s after the load. There, load
  the save fresh for each view instead of chaining views: the camera still matches and each capture ends before the
  player dies. AFGHAN3 measured that way had no port-only flicker; its 20 fps flags were enemy tracers and sparks,
  the same on Beetle.
- **Weather and water in SF3**: no rain at all. No level pack ships the rain object handler; the EXE only keeps its
  name in the handler-name table, which proves nothing. Snow ships only in SNOWCAMP. No level showed texture,
  palette or scroll animation in VRAM (where SF2 scrolls its sewer water), and the LONDON2 harbour water was static
  at every surveyed point. Not surveyed: JUNGLE, JUNGLE3, MCAVES, the SENATE fountain, LONDON1's ship exterior.
- **Find weather per level from the packs**, not by walking: list each level pack's object-handler archive
  ([engine-map.md](engine-map.md)). An effect handler that no level ships is absent from the game.
- **Level-start saves can still have intro scenes pending**: wait until the player camera has been active for about
  2 s before any capture or position write.
- **Teleporting the player**: the position lives in many RAM copies (tens of 32-bit copies and a few 16-bit ones)
  that feed each other every frame; writing one is undone within 1-10 frames. Pause at a vblank, find every
  (x, y, z) triple equal to the current position, write them all at once (some copies keep y negated), then resume.
  Standing in deep water is not stable (the player sinks or falls), so it makes no usable spot save.
