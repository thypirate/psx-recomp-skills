# Packaging and releasing

Framework docs: `docs/RELEASING_A_TITLE.md` (the framework's release command and `packaging/release.toml`),
`docs/GAME_PROJECT_SETUP.md` ("Bundled releases", "Bundled release checklist", "Zip contents smoke test"),
`docs/ORIGINAL_DISC_POLICY.md`, `docs/PROVENANCE.md`, `docs/SETUP_BIOS_ASSETS.md`. Prefer the framework's shared
release tooling; the notes below are what a game repo still has to decide.

## What a release is

Three models; which one the project uses is the user's call (see legal.md):

1. **Build kit** (what one port settled on): the release holds the project source, the framework, a toolchain
   recipe and a setup launcher, but no recompiled game code. The player picks their own disc and the kit
   generates and builds the game on their machine. This is the only model in which the published files hold none of
   the game's code: an executable compiled from `generated/` *is* the game's code in another form.
2. **Prebuilt executable** made on a machine with the user's disc; generated code reaches players compiled in. One
   port shipped this way first, then withdrew it for the reason above.
3. The framework scaffold's bundled model: commit `generated/` and let CI build from it.

This file assumes generated code stays local (1 or 2). Ad-hoc test zips for a playtester can still hold an
executable; keep them local and private.

## Build kits

- Ship the framework's setup host as the launcher: the runtime with no game C, the open-source BIOS only, and the
  setup wizard. The player double-clicks it, picks the `.cue` (a BIOS is optional); it runs `generate`, rebuilds
  with the kit's flags into a release folder, and then forwards to the built game on later starts. Build the setup
  host from tracked files only and refuse if `generated/` or retail BIOS C is present; check the build log says so
  (on one framework version: "setup host (no game C" and "BIOS backends linked: OpenBIOS"). Name it so the release
  checks can still refuse the real game executable.
- **Test the kit the way a player builds it** before publishing: a fresh folder outside the repo, no `PSXRECOMP_*`
  or `RETCOMM_*` environment variables (an earlier setup run on a dev PC left a user-level `RETCOMM_*` variable
  that pointed the toolchain folder elsewhere; strip it from the test's environment), an empty compiler cache
  (`CCACHE_DIR` pointing at an empty folder; a warm personal cache made one baseline look 3x faster), then once
  with the CUE only and once with CUE + BIOS. A published kit failed without a BIOS because the static overlay pass
  required the retail BIOS for its BIOS-resident recipes; CI with a stand-in disc did not catch it. Get the user's
  OK on a locally built kit before publishing. When the owner tests only once, build that kit from the complete
  working copy, release docs included, so the commit afterwards is exactly what was tested. A setup wizard that picks
  the disc through the system's file dialog cannot be driven by a script: say so, and have the owner's test go
  through it.
- **Give the test build a player's PATH too**: the system folders only, so a compiler, CMake or Python that only a dev
  PC has cannot hide a missing one. A kit script that opens the file manager at the end can be kept quiet by putting
  a harmless program with that name (`explorer.exe`) first on that test PATH. Run the CUE-only and the CUE + BIOS
  build at the same time, each in its own folder with its own empty compiler cache, to halve the wait.
- **Say what a dev-PC test does not cover.** With the toolchain pack already installed, the first-time download is
  untested; a build through the kit's script does not test the setup window's buttons. Name both in the report, and
  leave an unbuilt, freshly extracted kit for the user's own click-through.
- **Test the kit the CI made, too.** The release workflow's dry run (kits built and checked, nothing published)
  keeps its kits as artifacts, and CI only ever has a stand-in disc. Download the Windows one
  (`gh run download <run> -n <artifact>`), build it from the real disc, boot it and audit it before the publishing
  run. On one port this took about 2 minutes to build, and it checks the parts only CI makes (the setup host and the
  compiler-cache seed from its runner). The Windows check in that workflow built only the emitters, never the game
  code. After any change to the kit's build flags, this local build from the disc is the only proof that the game
  code still compiles with them.
- The packaging script archives `HEAD`. To test uncommitted work, use a throwaway clone with local submodule URLs
  and temporary commits, or archive a tree made from a temporary index, which leaves the real index and history
  alone:
  `GIT_INDEX_FILE=<tmp> git read-tree HEAD; GIT_INDEX_FILE=<tmp> git add -A; tree=$(GIT_INDEX_FILE=<tmp> git write-tree); git archive $tree`.
  Repack the published kit from the commit afterwards. Not every kit step archives `HEAD`: one project's setup-host
  build read the working copy. Finish all kit steps before you edit release docs, or the kit carries the edits.
- **Framework pin bumps:** a packaging script's "allow dirty tree" option may still read the submodule pins from
  `HEAD`, not from the working tree's gitlink. One project's kit for an uncommitted pin bump stopped on the moved
  submodule, and with the "allow moved submodules" option it packed the old framework. Read the pins from the
  temporary-index tree above (`git ls-tree $tree <submodule>`), and check the framework commit inside the kit.
  Check that the game's packaging script has such an option at all before you plan a pin-bump test kit: a sibling
  port's had none, and its test kits needed a small wrapper that archived the temporary-index tree and read the
  pins from it.
- **An "allow dirty tree" kit can pack your own leftovers.** One packaging script also took untracked files that no ignore
  rule covers, so a second output folder next to `dist/` was picked up. Put test output only in ignored folders.
- **A built kit remembers where the disc was.** Building it from a disc in a temporary worktree writes that path into
  its disc settings (`disc.cfg`, also in the build folder). The kit then breaks when the worktree is deleted. Build
  test kits from the main checkout's disc, and search the kits for a worktree's name before you remove it.
- **Check which BIOS a kit build used.** In the version used, the setup window built with the open BIOS unless the
  retail one was picked there or passed with `--bios`. Test both builds, and name the BIOS in the report.
- On Windows, `git archive` with `core.autocrlf=true` wrote CRLF files and a vendor script then failed with
  `curl: (3) URL rejected`: archive with `core.autocrlf=false`.
- `git archive` applies the `.gitattributes` line-ending rules, the working copy may not. Copy kit scripts from
  the archived tree, not from the working copy. Give batch files `*.cmd text eol=crlf`: `cmd.exe` can miss `goto`
  labels in a file with LF endings. Editing a `.cmd` with `sed -i` from Git Bash (msys) or rewriting it as text from
  Python can drop the CRLF endings too: convert it back to CRLF after every scripted edit.
- Agent shells may set `NoDefaultCurrentDirectoryInExePath=1` (seen on Windows). `cmd.exe` then does not run a
  script from the current folder by bare name, and a kit's `call Other.cmd` fails although it works for a player.
  Clear the variable when testing player scripts. A test that starts a kit script through `cmd /c` from
  PowerShell `Start-Process` did not find it by bare name either: give the script's full path.
- **Scripted launcher tests.** A test script that clicks through the setup wizard (handed to it in an environment
  variable) is inherited by the game the setup starts afterwards, which may run the same script on its own launcher
  screen. Make every step harmless there too. If the script quits the launcher when it runs out of steps, end it
  with a long wait so the build is not cut short. Without such a hook, an SDL/ImGui wizard can still be driven
  from outside on Windows: capture the window (`PrintWindow`) to find each control's position, move and click with
  `SetCursorPos` plus `mouse_event`, and type the disc path into the file dialog with `SendKeys` (escape
  parentheses as `{(}` and `{)}`).
- `--headless` skipped the launcher in one framework version, so a headless smoke test with `--bios` and `--disc`
  never touches the launcher's config path (its saved BIOS and disc settings plus the `game.toml` disc roster). To
  test that path, boot headless with neither option.
- While a setup launcher installs its toolchain, do not run tests with the toolchain pack's own Python: it failed
  with "No module named 'encodings'" while the pack was being written. Use another Python for the test scripts.
- To run Generate and rebuild again on a kit that has already built, set the setup host's force-setup variable
  (`<PRODUCT>RECOMP_FORCE_SETUP=1` in one framework version). The wizard then shows the open BIOS again: pick the
  retail BIOS again if the test needs it.
- Tell the player where the game ended up: when the kit's build finishes, open the file manager at the release
  folder with the game executable selected (players did not find it when the launcher only started the game and
  the build script only printed the path).
- **First-build speed** matters to players. One kit went from 263 s to 103 s (116 s with a BIOS) at 16 threads with
  an empty personal cache: ship prebuilt emitters (the framework's staged-emitter set, keyed by a stamp of the
  framework sources) and a compiler-cache seed of the framework objects (about 500 objects, 12 MB). ccache keys on
  source bytes and flags, so build the seed from an extracted kit of the same commit, keep machine-specific
  absolute paths out of compile flags, leave out sources that use `__DATE__`/`__TIME__`, verify with a rebuild from
  a second folder (zero misses), and refuse a seed made for another version. What remains is the retail BIOS C (one
  file of about 70 s) and configure time.
- **Link-time optimisation in a kit** (the framework's opt-in runtime IPO option at the time of writing): add it only
  where the kit brings its own compiler. One port turned it on for the Windows kit only. The Linux kit builds with the
  player's system compiler, and its disc-less CI check never compiles the game code. Put the flag in every place
  that lists the kit's flags, the compiler-cache seed included: a seed built without it misses on every object. The
  seed grows (12 to 21 MB on that port: the objects hold compiler bitcode). Measured on that port: the player's
  first build took 8 s longer (128 s against 120 s), the compiler and linker peaked at about 1 GiB, and the
  executable grew by 0.6 MB. How to measure the gain: measuring-performance.md, "Measure the right thing".

### The shared toolchain pack on Windows

- **What happened.** On one PC the pack's shared `latest` folder, which other builds and sessions use, was emptied
  twice during setup-launcher tests, at the start of the launcher's rebuild. A sandbox repeat left 2 of about 15,700
  files. Builds of other sessions that used the pack in those minutes may have failed.
- **Why.** The rebuild script ran the framework's `ensure-toolchain` step. With the pack already cached, its success
  path still registered the toolchain for the user (`register_toolchain_user_env` in `tools/toolchain_pack.py`),
  and `_set_latest_pointer` replaced `latest`: it deleted the real folder with errors ignored, failed to make a
  symlink (no admin rights), then failed to copy over DLLs that were still open, and swallowed the error. It reached
  a real folder because the Python tool looked for the cache under `~/.local/share/retcomm` before
  `%LOCALAPPDATA%/retcomm` on Windows, while the C setup host looks in `%LOCALAPPDATA%` first. So the first setup
  rebuild copied the whole pack (about 800 MB) into the user folder and pointed the user `Path` and
  `RETCOMM_TOOLCHAIN_DIR` at it, and each later rebuild deleted and copied it again (about 20 s; half-deleted if a
  file was open). The game build itself still worked.
- **The framework fix** (on one fork; check whether your framework version has it): the Python tool uses the same
  cache order as the C host; `_set_latest_pointer` renames the old folder aside, makes the pointer (a symlink, else
  a directory junction, else a copy) and removes the aside folder only after that worked; the self-heal removes
  only links and pointer files, never a real folder; and the Python side honours `PSXRECOMP_TOOLCHAIN_READONLY=1`.
  A game repo gets it by bumping its framework pin, then re-testing the kit (below).
- **A second bug, fixed later on the same fork.** With the first fix the next Generate and rebuild still registered
  the versioned pack folder (`<tag>/bin`), not `latest`, and added it to the user `Path`. Two causes: the pointer
  code compared paths with `Path.resolve()`, which follows the `latest` junction to the versioned folder, and the
  Python tool wrote the resolved (versioned) `bin` folder into the toolchain stamp, so the next deferred rebuild
  started from it. The fix registers only `<cache>/latest`, removes `Path` entries that point at a versioned
  `bin` of the same flavour, keeps every other entry as it was and in order, keeps the registry value kind
  (`REG_SZ` or `REG_EXPAND_SZ`), and writes and broadcasts the change only when something changed.
- **General lessons.**
  - Two implementations of one lookup (here the C host and the Python tool) must search in the same order, or one
    writes where the other never looks.
  - Never delete a folder that may be in use with errors ignored and then rebuild it in place. Rename it aside,
    make the new one, then remove the old one. On Windows without admin rights a directory junction (`mklink /J`)
    works where a symlink fails. A cleanup step removes only the links it made.
  - When something breaks after a step that "succeeded" (a cached run), read that step's success path before
    blaming the probe that failed: here the cached run re-registered the toolchain every time.
  - On Windows, `Path.resolve()` follows junctions. Compare `Path` and registry entries as strings (expand
    variables, then `ntpath.normcase` and `ntpath.normpath`), never through `resolve()`.
- **Testing setup on a dev PC.**
  - Sandboxing `USERPROFILE` and `LOCALAPPDATA` is not enough: the setup's Python writes the user environment
    (`HKCU\Environment`) through `winreg`. Set `PSXRECOMP_TOOLCHAIN_READONLY=1`, or stub `winreg.SetValueEx` with a
    `sitecustomize.py` on `PYTHONPATH`. Export the user `Path` and `RETCOMM_TOOLCHAIN_DIR` before the test and
    restore them after. To test the registration logic itself, let that `sitecustomize.py` fake `OpenKey`,
    `QueryValueEx` and `SetValueEx` from a JSON file: each run can then start from a seeded state (for example the
    leftover entries of the bug above), and the real key is never opened for writing.
  - The framework's C-host toolchain tests reported SKIP, not PASS, unless `RECOMP_UI_ROOT` pointed at the
    recomp-ui checkout. Read the test summary for skips.
  - A sandboxed `USERPROFILE` needs a `Desktop` folder, or the setup wizard's file dialog fails.
  - Watch the pack's file count every 10 s while the setup rebuilds. Counts before and after can miss a wipe that
    is copied back in between.
  - After a test, check that the pack is complete (its compiler, CMake and Python run), not only that the folder
    exists. On a framework without the fix, restore `latest` by copying a versioned copy of the pack into place, not
    with a junction or link to that copy.
  - On a framework with only the first fix, the next Generate and rebuild registered the versioned pack folder
    (second bug above): check the user environment after a test and restore it.

## Porting the release tooling from a sibling port

Copying a finished port's kit scripts, workflows and player texts and renaming the game took one port from nothing to
a tested local kit in one session. What the rename does not do:

- **Rename the long forms first** (file names, serial, product name, environment prefix), then the bare game name. A
  blanket replace also rewrites history and comparisons: "ported from <sibling> 2" became "ported from <this game> 2".
- **Search the result for what belongs to the other game**: its short name, characters, "mission" or "level" wording,
  temporary-folder prefixes, debug port range, the sibling's repository name in `VERSION.txt`. Comments count.
- **Write the player texts again from this game's option manifests and launcher**, not from the sibling's text. Check
  every label you quote against the launcher source. Wrong after a rename on one port: the hotkeys, the look presets,
  "asks for the disc" (this kit copies the dump) and a renderer requirement that only the sibling had.
- **Where the game facts are:** the asset check and the setup launcher needed only new names. The boot
  test and the executable audit hold facts of the game (which word proves the menu, which packed files to compare).
  A disc with audio tracks also needs every track in the kit's copy and check step (cd-audio.md).
- **Read the option descriptions against the code.** One mod description still said two-player stays at 30 fps after
  that feature had gone to 60. Descriptions go stale when a feature grows, and players read them.
- **Give the smoke test this game's own signal.** The sibling's state address means nothing here. A good one is the
  word that names the loaded code file or overlay: "the menu code is loaded" needs no input and is the same with
  every BIOS (pipeline.md, "4. Boot smoke test").
- **Do not inherit its bugs.** Compare each copied script with this skill's version first: the sibling still had a
  version script that skipped commits under merge pull requests ("One VERSION file" below says what replaced it).
- **Scaffold defaults hide in the setup host's config**: the executable name it forwards to, the environment prefix and
  the missing rebuild flags were all wrong there. After a kit build, start the kit's root launcher and check that the
  process that answers is the built game.
- **Before a first release, read the README as a player will.** Write it for the released state (it points at the
  Releases page, which stays empty until the release), and claim only what was tested. "All courses work" was tested;
  a whole championship and memory card saves were not, so the README said nothing about them. A launcher label can
  be built from a format string ("Browse %s" with the noun "Disc"): search for the format, not only the label.
- Changelog "Fixed" entries in a first release are faults of the original game that the port corrects. Faults the
  port itself had during development were never released: leave them out.

## Executable audit

For anything that does ship an executable (test zips, the setup host):

- The framework links a recompiled retail BIOS whenever its generated C sits in the framework's `generated/`. One
  zip shipped that way (63.5 MB instead of 56.2 MB). Refuse any BIOS backend symbol other than the open-source one
  (stripped names too), allow only the open BIOS file and its licence in `bios/`, and treat a jump in executable
  size as a warning.
- Compare every 32-byte run of the executable with the disc's user data (2048 bytes per sector) and with the BIOS
  dumps; skip low-entropy runs (fewer than 12 distinct bytes, short repeating steps). On one port this took about
  45 s with numpy and caught planted 33-byte runs. A fresh worktree has no tools environment and the toolchain pack's
  Python has no numpy: create the project's Python environment with numpy, and make the packaging script name that
  Python explicitly instead of taking whichever comes first on the path, or the audit fails.
- **Packed game code needs its own comparison.** When the disc holds the game's code compressed (overlays.md), the
  executable could contain the whole unpacked game and still share no run with the disc. Unpack the files in memory
  with the project's own recipe, check them against the recipe's hashes, and compare with those bytes as well.
- **Keep a positive control.** "Clean" means nothing until the audit has caught something: plant a few hundred bytes of
  the unpacked code in a random file and check that it is reported with the right source and offset. Repeat after
  every change to the audit.

## One VERSION file

Keep the version in one place: a `VERSION` file at the repository root (one line, `X.Y.Z`, Semantic Versioning). The
build, the kit scripts and the release workflow all read it, and the kit carries it in `VERSION.txt`, with the commit
for test builds. A `fix:` release bumps the patch, `feat:` the minor; a breaking change bumps the major, or the minor
while 0.x.

A release sets it in one commit, `chore: release X.Y.Z`, which changes `VERSION` and gives the changelog section its
number and date. Between releases the file holds the newest released version. Make the workflow refuse to publish a
tag that already exists: that catches a release started without the bump.

**A build folder can hold an old version.** A version once passed with `-D` stays in `CMakeCache.txt` and beats the `VERSION`
file from then on: one main folder reported a version that was weeks and many releases old, while kits built in fresh
folders were right. After a release build, read the version from the built program. Clear the cached value, not the
whole folder.

Do not work the version out from commit subjects. The ports did, with a script, and it had to be overridden by hand
at release after release: it missed commits under merge pull requests, and every project's copy drifted. If a sibling
port still has a `version.sh`, do not copy it.

Before publishing, compare the tree of the merged release commit with the tree you built and tested
(`git rev-parse <commit>^{tree}`). Equal trees: the local kit test still stands, whatever the merge style did to the
commit ids. Different: rebuild the kit and test again.

## Test builds

- Build every candidate from a clean worktree at the commit (uncommitted work must never reach a published build),
  so local experiments cannot leak in. Keep the worktree for incremental builds.
- After building: start the build once to warm up first-start work, run the boot smoke test (muted), package, audit
  (`scripts/audit_release.py`), write a `.sha256`.
- A rolling "test build" (a kit, or a private executable zip if the user allows it) after each push to main (for example from a pre-push hook that runs the builder
  in the background) gets builds to the playtester fast. Upload as a draft first and swap only when the upload
  worked; refuse to build if the main repo pins a framework commit the remote does not have.
- Do not tell people to enable that hook with a plain `git config core.hooksPath <folder>`: where Git has a global hook
  folder, this switches the global hooks off for the clone, a secret check included (multi-agent.md, "Guarding pushes
  to a public repo"). Have them check `git config --global core.hooksPath` first.
- Root the test build in the main checkout (the parent of git's common dir), not in the checkout the hook started
  from. A push from a linked worktree once nested the test tree inside that worktree, which has no disc or BIOS, and
  the nested checkout's submodules took over the worktree's own submodule folders: the build stopped at
  "pathspec ... did not match", and the worktree's framework pointed at the nested tree.
- **Clear git's repository variables before the builder runs git.** Git runs hooks with `GIT_DIR` set when the push
  comes from a linked worktree (the absolute path of that worktree's git dir; a push from the main checkout sets
  none). A builder the hook starts inherits it, and every `git -C <submodule> ...` then acts on the superproject. On
  one project the submodule check fetched into the wrong repository, failed on an uninitialised nested submodule and
  reported a pinned commit that was already on the remote as missing, so no build was made. Start the builder with
  `unset $(git rev-parse --local-env-vars)`. The hook starts the pushing checkout's copy of the builder: keep that
  worktree until the build ends.
- **No fixed debug port in unattended runs.** The runtime may bind its debug port exclusively; with another game on
  the same port, the smoke test's runtime gets no server and the test fails, or talks to the other game and quits
  it. On one project another session's game took the fixed port mid-build. Let the OS pick a free port
  (`scripts/smoke_boot.py` does by default, `--port 0`), and fail at once on an explicit port that already answers.
  Still give every release and test script a `--port` option: an agent briefed with a port range (multi-agent.md)
  must keep its runs inside it, and a script that always picks a random port breaks that policy.
- Name ad-hoc fix zips with the version plus a suffix naming the fix (`0.4.8+camfix`).

## Release

- Refuse uncommitted changes to tracked files and untracked files in source, mod, packaging and shader folders.
- Changelog section for the version becomes the release notes; a plain-words "why" log is a good source.
- **Check the changelog against the commits**, not against memory: list every `fix:` and `feat:` since the last tag
  (`git log --format=%s <last tag>..HEAD`) and look for each one in the section. Commits another session landed are
  the ones most often missing: on one port a player-visible fix from a second session had no entry until the final
  check before publishing.
- **Keep the release commit last.** If a fix lands after the `chore: release X.Y.Z` commit and before publishing, its
  changelog entry belongs in the X.Y.Z section. If the release commit is already pushed, never rewrite it: add a
  second `chore: release X.Y.Z` at the tip with the changelog additions. Then check that `VERSION` says X.Y.Z at the
  commit the release workflow will run on.
- **Check the repository's visibility yourself** (`gh repo view --json visibility`) before you write or rely on "private
  until the first release". One repository was already public while the project notes said private. If it is public,
  check the tracked files and the whole history for disc, BIOS and generated files at once, not on release day.
- A README that links to the new release is merged before the release exists. Publish right after the merge, and check
  that the changelog date is still the publishing day.
- Before starting the release workflow, `git fetch` and check that the remote main tip is the commit whose kit was
  tested, and that every submodule commit it pins exists on its remote.
- A recorded pins file (framework commits written into the release for players to see) can be wrong without
  failing: one project's recording script wrote `<missing>` for a submodule that was not initialised, and nothing
  checked it. Run the matching verify script (or compare the file with `git submodule status --recursive`) before
  every release.
- Publish zip + `.sha256`; let a CI workflow download the asset, verify the checksum and audit the contents again.
- Ship third-party licence notices for everything compiled in (the framework keeps them in its runtime licences
  folder) and the framework's licence.

## Zip audit

Refuse a package that contains: disc images (`.bin/.cue/.iso/.img/.chd/.ccd/.sub`), memory cards and savestates
(`.mcr/.mcd/.pst`), replays, any BIOS other than an allowed open one, generated source, disc-extracted files, evidence
bundles, private project notes (scratchpad, plan, why, handoff) and account files (auth or token files, keys,
`.env`, a local agent settings file).

The protection is packaging from an allowlist: the kit script takes only committed files (`git archive` of the
repository and its submodules) plus named extras such as the launcher and licences. `scripts/audit_release.py`
checks the result independently, on a folder, zip or tar.gz:

- `--manifest FILE` is the allowlist check: glob patterns, one per line, and every file in the package must match
  one. Write it from what the kit script means to ship, not from one package's listing.
- Package regular files and directories only. The audit refuses links, special entries, absolute paths, parent
  components and repeated filenames after path normalization. These checks also apply with `--no-content`.
  Otherwise a link or duplicate can change what a player extracts without appearing in the manifest check.
- The built-in deny list applies even to manifest matches. It catches generated game C by name wherever a copy step
  put it (`*_full_NN.c` shards, `*_dispatch.c`, `overlays_static*.c`, sources named after the PS-EXE), the project's
  own `generated/`, `disc/`, `analysis/`, `saves/` folders at the kit root, and the notes and account files above.
  Deeper folders with those names are third-party sources and pass.
- The framework's own OpenBIOS files need explicit `--allow` patterns: `--allow '(^|/)bios/openbios\.bin$'
  --allow '(^|/)generated/openbios_'`. With these two, the release kits of five ports (Windows for all five, Linux
  and macOS for one) passed unchanged. Before the deny list was narrowed, one port's Windows kit drew 49 false
  refusals (BIOS config files, a disassembler's `analysis/` sources, a test ROM's `disc/` folder).
- In Git Bash, run the audit with `MSYS_NO_PATHCONV=1` (or from PowerShell or `cmd`). Otherwise MSYS rewrites an
  argument such as `'(^|/)bios/openbios\.bin$'` as a path, the allow does nothing, and the audit refuses OpenBIOS.
- The contents check reads every file, binaries too (`--no-content` turns it off). It refuses a file that starts
  with a `PS-X EXE` header whatever its name, a GitHub token (`ghp_`, `github_pat_` and the like) anywhere, and a
  local path with the packager's own user name (taken from the environment and the home folder; add others with
  `--user-name`). Name rules missed all three in an eval: an extension-less game executable, a token inside a
  helper script, a config file with the packager's disc path. An open-source test executable needs an `--allow`.
  Other people's names in vendored files (test binaries, upstream docs) are not refused.
- A local path with someone else's name, in a file at most one folder below the project root (the launcher,
  tools and settings folders), prints a `WARN:` line but does not change the exit code: a teammate's or an old
  machine's settings file left in the kit. Read each warned file before publishing; `--allow` silences one.
  Deeper files are not reported (framework docs and vendored tests hold their authors' paths). On the local kits
  of five ports the warning fired only on the planted eval file.
- **Build release kits in CI.** A kit built on a developer machine carries the user name: the setup launcher
  holds its local temp path, and a copied compiler cache holds preprocessed files with full source paths. Local
  test kits of five ports all had it in the launcher; the published, CI-built kits of four ports had none. The
  contents check refuses such a kit.

**List every picture in the kit.** The framework's source tree carries README screenshots and launcher art, and a kit that
copies the tree ships them: kits of several ports held pictures of other games and console logos. Allow pictures by
name and refuse the rest.

A clean audit says the package matched the rules, not that the packaging script is right: test the script itself
with a planted file (a `plan.md` at the root, a `*_full_01.c` in `src/`) and check that it refuses to package.

## CI pitfalls seen

- An apostrophe inside a single-quoted YAML string broke a workflow: validate workflow YAML locally (for example with
  PyYAML) before pushing.
- A relative `--out-dir` used after a `cd` pointed somewhere else: make paths absolute first.
- A `bash -e` test step that expects a failure ends at the first failure: capture exit codes explicitly.
- Publishing a draft release can fire both "published" and "edited" events; filter on the type you mean.
- A release created by a workflow with its own token triggers no other workflow: start the release check by hand.
- **No free macOS runner.** Hosted macOS jobs were cancelled after about 15 minutes without a machine. Rerun only the
  failed job (`gh run rerun <run> --failed`), a few times with pauses: the built kits stay, and one port got a machine on
  the first repeat. A check that never ran may be skipped only if the user says so. A check that ran and failed may not.
- A job that never ran in CI (a new kit or cache step merged without checks) is untested: watch it on the first
  release run.
- Windows PowerShell 5.1 with `$ErrorActionPreference = 'Stop'` treats a native tool's stderr output as fatal.
- Artifact globs: the publish job downloaded every artifact matching `kit-*`, and a helper artifact named
  `kit-cache-...` landed beside the kits ("unexpected files in dist"). Give helper artifacts names no download glob
  matches.
- Two allow-lists drift: the verify step refused a folder the publish audit allowed on purpose (an open BIOS and its
  licence). Keep one list, or check both when the kit's contents change.
- A tool that configure found through hints may not be on the runner's PATH (bare `ccache` failed on the Windows
  runner). Read the path configure chose (for example `CCACHE_PROGRAM` in `CMakeCache.txt`), with PATH as fallback.
- Write a carriage return in a script as the escape `'\r'`, not a literal character an editor or line-ending
  conversion can drop.
- In Git Bash, `git show <rev>:.github/...` can fail with "ambiguous argument" and a `\` in the path: MSYS rewrites the
  argument. Set `MSYS_NO_PATHCONV=1` for that command, or export the tree with `git archive`.
  Do not `export` it: a shell that keeps it breaks other commands with `/c/...` paths (`git -C /c/...` fails, and a scan
  script reported itself incomplete). Unset it at the start of scripts that take such paths.
- Line endings: keep shell scripts LF (`.gitattributes`); Windows checkouts with autocrlf can otherwise break them.

## Windows packaging notes

- The executable should import only system DLLs (check), or ship the ones it needs.
- `zip` may be missing in Git Bash; fall back to 7-Zip and test the archive. Test with `unzip -t` when present,
  else `7z t`, and stop with a message when neither exists: GitHub's Windows runner had 7-Zip but no `unzip`, so a
  release job failed (`unzip: command not found`, exit 127) on a script that passed locally, where Git Bash had it.
  Before relying on a tool in a release job, check the runner image has it.
- High-DPI: windows sized in physical pixels look small at 150-200% scaling; decide with the user whether it matters.

## README art and the app icon

Ship no publisher artwork at all: no official logo, no cover or box art, not even a piece cut from them, in the
repository (README images included) or in any release. Recomp catalog sites refuse to list a project that ships
them; one port was refused because its app icon was one numeral keyed out of the official logo (its icon script and
`ICON_SOURCE.md` said so). Three sibling ports had followed this file's earlier advice (logo glyph icon, store cover
in the README) and all three had to replace their art and release again.

- **Launcher**: no box art. Pass no `LAUNCHER_BOXART` in the game's CMake, and `--no-fetch-boxart` to the scaffold;
  the launcher draws its placeholder. Players can drop their own image in `<build dir>/artwork/<SERIAL>/`; a file
  with `front` in its name is shown first. Say so in the README and in `assets/ICON_SOURCE.md`.
- **README**: a screenshot of the port itself once it runs (default look, composed window output, a recognisable
  level); a screenshot of the running port was not flagged by the same review. Before that, show the app icon or
  nothing. To take it: a copy of the current build with no saved settings file (so the look is the default), a
  windowed run (not headless: `present_shot` needs a present surface) that loads the level's library save with
  `PSX_LOAD_SLOT`, muted and pads blocked, then `present_shot` to an absolute path about 600 frames after the load
  (past the opening camera and the on-screen hints); poll `present_shot_seq` until it moves and `wrote` is 1.
  Record level, look, size and method in `ICON_SOURCE.md`. When the README's picture changes, re-read its status
  text too: one README showed gameplay above "does not build or boot yet".
- **App icon** (`APP_ICON` in the CMake game macro; also the window and AppImage icon): your own drawing.
  `scripts/make_icon.py` draws one from plain shapes and reads no image: a seven-segment glyph (the port's numeral)
  in a targeting reticle on a dark rounded square with a glow and a thin rim. Commit its outputs and record the
  command line in `assets/ICON_SOURCE.md`. If a port has a bespoke icon script, check that it reads no image.
  A motif other than a numeral needs its own drawing code; the script's export part (sizes, `.ico`, preview) can be reused.
- Check the preview of every size on a dark and a light strip: at 16-24 px the script drops the reticle and draws a
  bigger, bolder glyph.
- **Replacing old art**: change the files, say why in `ICON_SOURCE.md` and the changelog, release again, and remove
  the old kits from earlier releases (they still ship the old art). Old files stay in git history; rewriting it is
  the user's call.
