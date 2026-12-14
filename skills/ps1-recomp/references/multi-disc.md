# Multi-disc games

Many late PS1 games ship on two to four discs. The boot EXE and the shared overlays are often the same file on
every disc; the levels are split between them, and the game asks for the next disc at a fixed point in the
campaign. This file covers finding that point, testing the swap on the port, and building native code for each
disc. Framework docs: `docs/config_schema.md` (`[game].discs`), `docs/TCP_COMMANDS.md` (disc commands),
`docs/AOT_SHARDING.md` (`disc_set`). Names below are from the version used when this was written; check them.

## Compare the discs first

- Extract every disc (`scripts/extract_disc.py`) and compare the manifests by hash. Typically the boot EXEs, the
  loose overlays and the shared archives are byte-identical, and only level archives differ. Record which files
  are shared: it decides how many AOT profiles you need and which findings carry over without re-checking.
- Each disc usually has its own serial and boot EXE name even when the EXE bytes match. The project identity uses
  the first disc; checks against the other disc's files use that disc's names.

## Find the disc-change logic

- Search the EXE and overlays for the prompt strings ("insert disc", "wrong disc", "checking"); follow their users
  to the prompt routine.
- Expect three pieces, each in its own place:
  - a **required-disc rule**, usually a condition on the level number (in one game: "levels from N up, except a few
    special ones, need disc 2");
  - a **current-disc variable** in RAM, with an "unknown" value (often negative) set when the lid opens;
  - an **identity check**: the game looks for a file that exists only on one disc (a root-folder file named after
    the disc) after the lid closes.
- Expect two entry paths. A **gate** on the normal route (after the last level of a disc, in a title or menu state)
  polls for the right disc by itself. An **in-game recovery** path runs only when the current-disc variable says
  "unknown"; it may push its own game state while it waits and pop it afterwards.
- Log where in the campaign the prompt appears (which level's outro, before which level's archive mounts). The
  playtester needs it, and so does the fast-loading code if it keys off game states.

## Test the swap on the port

- Give the runtime the ordered disc list (`[game].discs` in `game.toml`; the framework's `update_disc_set.py`
  verifies the images and writes it). `--disc` still picks the image mounted at start.
- Debug commands (one-based positions): `disc_select` with no argument reports the roster and the current disc
  (each entry's `sectors` field, the image size divided by 2352, also tells which image is mounted),
  `disc_select n` mounts disc n through a lid open/close cycle, `cd_reinsert` cycles the lid on the current disc,
  `disc_tray_log` lists the host's tray actions.
- The host's mounted disc and the game's current-disc variable are separate. In one game a tray change during idle
  gameplay did not set the variable to "unknown"; the in-game recovery only started after a probe wrote the
  unknown value by hand. The title gate needed no such help. Record which path you tested and how; a hand-written
  RAM value is a test aid, not proof that the natural route works.
- A complete test: the gate rejects the wrong disc (screenshot of the wrong-disc message), accepts the right one,
  the next level's code in RAM matches the file from the new disc, and gameplay advances for several hundred
  frames. Then the recovery path the same way.
- With a disc roster set, the runtime may look up savestates per disc (a disc tag in the file name). A savestate
  made before the roster existed may need copying under the per-disc name. Check the file names the runtime
  actually opens before concluding a state "does not load". In the version used here the files were
  `state_<id>_discN_slotNN` in one folder per BIOS setup: each disc has its own copy of every slot number, the
  mounted disc's file wins, and an empty slot can load the other disc's state and mount that disc by itself.
  The same version's Windows build warned that saves "predate per-disc naming" when they did not: it counted every
  `state_*.pst` file, per-disc names included. Check the file names before acting on that warning.

- The disc roster lives in the staged config in the build folder. In the version used here the post-build step
  re-staged `game.toml` and wiped the roster: re-run the roster script after every rebuild, or later-disc savestates
  fail to load. Such a failed load was still acknowledged as ok by the load command: read the savestate status
  (`last_ok` in one version) after every scripted load. Without a roster `disc_select` replies that no multi-disc
  roster is registered; test copies of a build need the roster too.
- Before blaming something on one disc (a guard image, a per-disc file), extract the boot EXEs of all discs and
  compare their hashes. In one game both discs' boot EXEs were byte-identical; a fix branch for a "disc 2 boot EXE"
  cause had been made before that check and was thrown away.

## Reach a later disc's levels without playing through

Playing to the end of disc 1 for every test is too slow. Find the variable that holds the *requested* level at a
point where one routine then derives everything else from it (level number, archive name, disc requirement), and
write the target level there from a savestate made just before that point. In one game this was the pending-level
value read by the title state's gate: writing a disc-2 level there made the game itself ask for disc 2, mount the
level and set its live level number. Writing the live level number in the middle of gameplay instead leaves the
other state stale. Note in the log that the route was shortened this way.

## Build kits for a multi-disc game

A build kit (packaging-release.md) generates the game from the player's own discs. With two or more discs:

- **Generate from the boot disc only** when every disc carries the same boot EXE (compare the hashes first). The
  later discs are not recompiled; the kit checks them and lists them.
- **Check each later disc against a recorded identity** (a small per-disc file in the kit with sizes and hashes of
  the image or of a few files) before using it. One kit's rule, chosen by the user: a wrong disc stops the build and
  leaves `game.toml` untouched; a missing disc asks the player, then builds with a warning that the game will stop
  at the disc change. Ask the user which rule they want.
- **Write the disc set into the kit's `game.toml` before the rebuild** (the framework's `update_disc_set.py`). The
  rebuild copies `game.toml` next to the executable; a roster written after it is lost or must be written twice.
- **The framework's setup wizard** (in the version used here) offered one disc slot per disc only when `game.toml`
  already listed two or more `[game].discs`; otherwise it showed one slot and never hashed the later disc. A game
  can make its own wizard multi-disc without a framework change: after `psxrecomp_codegen_host_apply`, set the
  game's own disc list, a multi-disc save hook (store the picks) and a prepare hook (run the disc check before
  Generate). Check your framework version first; the wizard's text may still say every disc is required.
- The wizard's UI library (recomp-ui) matched a picked file to a wizard row by file stem. A placeholder row name
  that equals a real disc file's stem (for example the plain disc name) is matched to that file instead of the
  row the player picked for; give placeholder rows a suffix no disc file has (one kit used " (with its .bin)").
  In one framework version the two-disc wizard rows showed the picked paths TOML-escaped (doubled backslashes on
  Windows). That is only cosmetic: the build used the right files.
- **Which disc the launcher selects at start** is the host's choice in the version used here: the first roster disc,
  unless the player's `settings.toml` remembers another. The launcher UI only follows it (its own "unset" value never
  comes from the host). A different default needs a host-side key in `game.toml`, which is a framework change. Do
  not ship a `settings.toml` to set it: it looks like a player's choice, is lost on a settings reset, and the setup
  host copies the kit's `settings.toml` into the built game only when the game has none yet. One user kept disc 1
  as the default for that reason (disc 2 is one click away).
- A non-wizard path (a `.cmd` / `.sh` build script) needs the same checks. Test both paths with: the right later
  disc, a wrong one (expect a stop), none (expect the question), and the BIOS present and absent. Then boot each
  disc in the built game and switch discs once. The switch needs no play to the end of disc 1: write a later-disc
  level ("Reach a later disc's levels" above), answer the game's prompt with `disc_select`, and check the new
  level's briefing and the current-disc variable.

## Native code for each disc

- If the AOT profile format cannot say "this member comes from disc 2" (in the version used here, `disc_set`
  accepts any listed disc and extracts the *whole* inventory from the disc it was given), write one profile per
  disc. Shared files can sit in both; disc-specific level archives sit in their own disc's profile.
- Run the framework's `extract` action against each disc on its own. It checks sources, bounds and entry
  inventories and reports image and recipe counts; record the counts. A recipe more than images can be a BIOS
  helper the extractor adds; say so in the log.
- A release that is native on all discs combines the recipes built per disc. Plan it with the framework docs; ask
  the framework maintainers if the format has changed.
