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
  OK on a locally built kit before publishing.
- The packaging script archives `HEAD`. To test uncommitted work, use a throwaway clone with local submodule URLs
  and temporary commits, or archive a tree made from a temporary index, which leaves the real index and history
  alone:
  `GIT_INDEX_FILE=<tmp> git read-tree HEAD; GIT_INDEX_FILE=<tmp> git add -A; tree=$(GIT_INDEX_FILE=<tmp> git write-tree); git archive $tree`.
  Repack the published kit from the commit afterwards. Not every kit step archives `HEAD`: one project's setup-host
  build read the working copy. Finish all kit steps before you edit release docs, or the kit carries the edits.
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
- While a setup launcher installs its toolchain, do not run tests with the toolchain pack's own Python: it failed
  with "No module named 'encodings'" while the pack was being written. Use another Python for the test scripts.
- **Check the shared toolchain pack after each setup-launcher test on a dev PC.** On one PC the pack's shared
  `latest` folder, which other builds and sessions use, was emptied twice during setup-launcher tests. Both times
  it happened at the start of the launcher's rebuild, not at the disc check. Builds of other sessions that used the
  pack in those minutes may have failed. The cause was not settled. After such a test, check that the pack is
  complete (its compiler, CMake and Python run), not only that the folder exists. Restore it by copying a versioned
  copy of the pack into place, not with a junction or link to that copy.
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

## Executable audit

For anything that does ship an executable (test zips, the setup host):

- The framework links a recompiled retail BIOS whenever its generated C sits in the framework's `generated/`. One
  zip shipped that way (63.5 MB instead of 56.2 MB). Refuse any BIOS backend symbol other than the open-source one
  (stripped names too), allow only the open BIOS file and its licence in `bios/`, and treat a jump in executable
  size as a warning.
- Compare every 32-byte run of the executable with the disc's user data (2048 bytes per sector) and with the BIOS
  dumps; skip low-entropy runs (fewer than 12 distinct bytes, short repeating steps). On one port this took about
  45 s with numpy and caught planted 33-byte runs. A fresh worktree has no tools environment: create the project's
  Python environment with numpy before running the packaging script, or the audit fails.

## Versions from commit subjects

Use `scripts/version.sh` (SemVer from `feat:` / `fix:` / `chore:` subjects after the newest `vX.Y.Z` tag; `feat!:` or a
`BREAKING CHANGE:` line bumps major, or minor while 0.x). Tag the commit where the scheme starts. Compile the version
into the build and write it into a `VERSION.txt` in the zip, with the commit for test builds (`--full`).

The script counts every non-merge commit after the tag, parents before children (`git log --topo-order`). An older
copy walked `--first-parent --no-merges`. That works where pull requests are rebase-merged, but where they land as
merge commits the first-parent line holds only the merges, `--no-merges` drops them all, and nothing counts: one
port's script still printed 0.1.0 after three `fix:` commits, which blocked a release until it was fixed. A
version-pinning line in a merged release commit was skipped the same way. If a project carries its own copy, check it
against a merge commit before the first release.

## Test builds

- Build every candidate from a clean worktree at the commit (uncommitted work must never reach a published build),
  so local experiments cannot leak in. Keep the worktree for incremental builds.
- After building: start the build once to warm up first-start work, run the boot smoke test (muted), package, audit
  (`scripts/audit_release.py`), write a `.sha256`.
- A rolling "test build" (a kit, or a private executable zip if the user allows it) after each push to main (for example from a pre-push hook that runs the builder
  in the background) gets builds to the playtester fast. Upload as a draft first and swap only when the upload
  worked; refuse to build if the main repo pins a framework commit the remote does not have.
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
- Name ad-hoc fix zips with the version plus a suffix naming the fix (`0.4.8+camfix`).

## Release

- Refuse uncommitted changes to tracked files and untracked files in source, mod, packaging and shader folders.
- Changelog section for the version becomes the release notes; a plain-words "why" log is a good source.
- **Check the changelog against the commits**, not against memory: list every `fix:` and `feat:` since the last tag
  (`git log --format=%s <last tag>..HEAD`) and look for each one in the section. Commits another session landed are
  the ones most often missing: on one port a player-visible fix from a second session had no entry until the final
  check before publishing.
- **Keep the release commit last.** A fix that lands after the `chore: release X.Y.Z` commit counts on from it (one
  port reached X.Y.3 that way). If the release commit is already pushed, never rewrite it: add a second
  `chore: release X.Y.Z` at the tip with the changelog additions and a `Version-Set: X.Y.Z` line (or whatever
  pins the version), then check the version script prints X.Y.Z at the commit the release workflow will run on.
- Before starting the release workflow, `git fetch` and check that the remote main tip is the commit whose kit was
  tested, and that every submodule commit it pins exists on its remote.
- Publish zip + `.sha256`; let a CI workflow download the asset, verify the checksum and audit the contents again.
- Ship third-party licence notices for everything compiled in (the framework keeps them in its runtime licences
  folder) and the framework's licence.

## Zip audit

Refuse a package that contains: disc images (`.bin/.cue/.iso/.img/.chd/.ccd/.sub`), memory cards and savestates
(`.mcr/.mcd/.pst`), replays, any BIOS other than an allowed open one, generated source, disc-extracted files, evidence
bundles, scratch notes. `scripts/audit_release.py` does this with an allowlist.

## CI pitfalls seen

- An apostrophe inside a single-quoted YAML string broke a workflow: validate workflow YAML locally (for example with
  PyYAML) before pushing.
- A relative `--out-dir` used after a `cd` pointed somewhere else: make paths absolute first.
- A `bash -e` test step that expects a failure ends at the first failure: capture exit codes explicitly.
- Publishing a draft release can fire both "published" and "edited" events; filter on the type you mean.
- A release created by a workflow with its own token triggers no other workflow: start the release check by hand.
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
- Line endings: keep shell scripts LF (`.gitattributes`); Windows checkouts with autocrlf can otherwise break them.

## Windows packaging notes

- The executable should import only system DLLs (check), or ship the ones it needs.
- `zip` may be missing in Git Bash; fall back to 7-Zip and test the archive. Test with `unzip -t` when present,
  else `7z t`, and stop with a message when neither exists: GitHub's Windows runner had 7-Zip but no `unzip`, so a
  release job failed (`unzip: command not found`, exit 127) on a script that passed locally, where Git Bash had it.
  Before relying on a tool in a release job, check the runner image has it.
- High-DPI: windows sized in physical pixels look small at 150-200% scaling; decide with the user whether it matters.
