# Packaging and releasing

Framework docs: `docs/RELEASING_A_TITLE.md` (the framework's release command and `packaging/release.toml`),
`docs/GAME_PROJECT_SETUP.md` ("Bundled releases", "Bundled release checklist", "Zip contents smoke test"),
`docs/ORIGINAL_DISC_POLICY.md`, `docs/PROVENANCE.md`, `docs/SETUP_BIOS_ASSETS.md`. Prefer the framework's shared
release tooling; the notes below are what a game repo still has to decide.

## What a release is

A build of the recompiled game, made on a machine that has the user's disc and BIOS (generated code never leaves that
machine except compiled into the executable). CI cannot build it, because it never has the disc; CI can check what
was published. Players bring their own disc (and a BIOS, or use a bundled open-source BIOS if the framework ships
one and the game boots with it).

The framework's scaffold offers the other model: commit `generated/` and let CI build releases from it. Which one
the project uses is the user's call (see legal.md); this file assumes generated code stays local.

## Versions from commit subjects

Use `scripts/version.sh` (SemVer from `feat:` / `fix:` / `chore:` subjects after the newest `vX.Y.Z` tag; `feat!:` or a
`BREAKING CHANGE:` line bumps major, or minor while 0.x). Tag the commit where the scheme starts. Compile the version
into the build and write it into a `VERSION.txt` in the zip, with the commit for test builds (`--full`).

## Test builds

- Build every candidate from a clean worktree at the commit (uncommitted work must never reach a published build),
  so local experiments cannot leak in. Keep the worktree for incremental builds.
- After building: start the build once to warm up first-start work, run the boot smoke test (muted), package, audit
  (`scripts/audit_release.py`), write a `.sha256`.
- A rolling "test build" pre-release after each push to main (for example from a pre-push hook that runs the builder
  in the background) gets builds to the playtester fast. Upload as a draft first and swap only when the upload
  worked; refuse to build if the main repo pins a framework commit the remote does not have.
- Name ad-hoc fix zips with the version plus a suffix naming the fix (`0.4.8+camfix`).

## Release

- Refuse uncommitted changes to tracked files and untracked files in source, mod, packaging and shader folders.
- Changelog section for the version becomes the release notes; a plain-words "why" log is a good source.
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
- Line endings: keep shell scripts LF (`.gitattributes`); Windows checkouts with autocrlf can otherwise break them.

## Windows packaging notes

- The executable should import only system DLLs (check), or ship the ones it needs.
- `zip` may be missing in Git Bash; fall back to 7-Zip and test the archive (`unzip -t`).
- High-DPI: windows sized in physical pixels look small at 150-200% scaling; decide with the user whether it matters.
