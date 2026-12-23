# RecompLauncher profile and store page

RecompLauncher (recomplauncher.com) lists recomp ports and installs them for players. A port needs two things there:
a profile file in the repository, and a store page filled in on the site's submit form. Whenever you make or change
the profile, also deliver the store page material: **4 screenshots, a one-line summary, a description, and the
feature checklist**. Hand them to the user to paste; you do not submit the form.

## The profile: recomplauncher.json

At the repository root, committed (add a `.gitignore` exception if `*.json` is ignored). Keep it simple:

- `inputs`: one entry for the disc (`role: "game"`), with a label that says which dump to pick (`.cue` with its
  `.bin`, or `.chd`), the serial in `check.ids`, and the known good dump's size and CRC32 in `dumps`, taken from the
  game project's own identity config (the same values the build checks). Multi-disc games ask for disc 1 only when
  the build finds the other discs next to it.
- `start`: the setup launcher on Windows and the kit's play script elsewhere, with `--disc {input:game}`. If the
  framework and the kit have a prepare step (build without starting the game), add it the same way.
- `saves`: the memory card glob, inside the install folder.

Test it with a local build kit the way a player starts it. RecompLauncher itself may stay untested: say so.

## Check every claim against the code first

The README feature list is the obvious source for the store text, and it can say more than the build does. Before
reusing a line, read the feature's code and its option package (manifest option texts, choices and defaults):

- **Player count and mode limits.** Features that need spare RAM or a single view often work in one-player races
  only (far view, full models). Say "in one-player races" when the code says so.
- **Exact choices.** List what the launcher offers. "16:9 or 21:9" is wrong when the choices are 4:3, 16:9 and
  "Fit to window (up to 21:9)": 21:9 then needs an ultrawide window.
- **Renderer and RAM limits.** In-between frames may need the OpenGL renderer; wide two-player may need the 8 MB
  RAM mode. Say so when it is not the default.
- **Framework features.** Internal resolution (up to 4K and beyond), texture packs, netplay and remapping come from
  the framework and the launcher, not the game's code. Tick or claim one only if this port's build has it on
  (netplay can be off in the game's CMake) and it was tested here.

Fix the README in the same change when its wording is wrong (own branch, own PR).

## Test what you claim: high resolution with 60 fps

If the page says 4K, run it. Measure the in-between frames, not only the window's frame rate:

- Use the build a player gets (a local kit build), copied to a scratch folder; leave the original alone.
- One process per resolution. Load a race savestate from the all-levels library, wait until the race runs, hold
  the throttle through the debug server's host input layer, set the resolution live with `video_set`
  (`internal_resolution` in lines, 2160 for 4K) and check `applied_internal_resolution` and `video_info`.
- Reset the Smooth Motion module's counters, wait 15 s, read them: in-betweens drawn against in-betweens due (a
  camera cut skips one by design). Read `perf` too (frames per second, p95/p99, hitches). Read the race tick and
  phase at the start and end of the window: a race that ended during it (a menu, a results orbit) measures nothing.
- Run the same tracks at the default resolution as the baseline, and rerun any outlier: a single dip that the
  rerun does not show is host load, not the resolution.
- A held throttle with no steering crashes into a wall within seconds and can end the race (checkpoint timer).
  Measure and take pictures in the first 15-20 s after the start.

## The 4 screenshots

- **What**: four different tracks or levels, in play, with the HUD, at the default look and the port's main
  features on (widescreen, high resolution). Different light (day, night, snow) makes a better set.
- **No publisher art**: no title logo, no attract-demo screen with the logo, no loading screen with the logo, no
  developer or publisher splash. Catalog sites refuse them (see "README art and the app icon" in
  [packaging-release.md](packaging-release.md)).
- **How**: a windowed run (not headless), `present_shot` to an absolute path, then poll `present_shot_seq` until
  it moves and `wrote` is 1. `present_shot` is the composed, aspect-correct window output; `screenshot_hires` is
  the raw internal surface at the native aspect, stretched and without the wide margins: not for a store page.
- **Size**: the window size is the picture size. Make the window as large as the user's screen allows (a settings
  file next to a scratch copy of the exe can set the width); say that the game drew at 4K inside a smaller window
  when the screen is smaller than 4K. Recompress the PNGs (uncompressed captures are ~10 MB each).
- Look at every picture before you hand it over: a race that ended shows a menu, a crashed car faces the camera.
- Save them in a durable folder outside the repository and give the user the full path.

## Summary, description and feature checklist

Write for players browsing the store, not for developers.

- **One-line summary**: the game (platform, region), "rebuilt as a native PC game", the three or four biggest
  features, and "Bring your own disc." No framework jargon.
- **Description**: one line per feature, `Name: what the player sees`, using the checked wording above. Add a
  closing line when it is true: every feature can be switched back to the original in the launcher.
- **Feature checklist** (the form's "What it has" boxes): tick only what this build does and you checked. Notes
  from one port: local multiplayer and split screen (two-player); widescreen; ultrawide (fit to window up to 21:9);
  4K (tested); 60 fps (in-betweens); controller support. Leave off: co-op (a versus split screen is not co-op), 120
  fps and up or unlocked frame rate (capped at 60), online play (netplay off in the build), texture packs (none
  exist), mod support (built-in option packages are not player mods), HDR, DLSS/FSR, gyro, cheats. "Keyboard and
  mouse" is half true when only the keyboard plays: tell the user.
- **What players need**: their own copy of the game (and a BIOS, if the build needs one).
- **Achievements**: "Not yet" unless the port has them; ask the user.
