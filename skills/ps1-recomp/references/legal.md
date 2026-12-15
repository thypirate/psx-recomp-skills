# Legal and safety

This is practical guidance, not legal advice. When in doubt, ask the user and leave the risky thing out.

## What never goes into git or a release

- Disc images and anything extracted from them: files, overlays, movies, audio, textures, level data, upscaled or
  re-encoded versions of them.
- BIOS images (retail BIOS files are copyrighted firmware). Players supply their own; a bundled open-source BIOS is
  fine if its licence allows.
- `generated/` (recompiled game code) and any decompiled or disassembled game code, including evidence bundles from
  analysis tools and long listings pasted into docs or issues.
- Runtime dumps (RAM, VRAM, traces), savestates, memory cards and replays: they contain game data.
- Local notes that quote any of the above.
- Publisher artwork: official logos, cover or box art, or a piece cut from them (an app icon keyed out of the
  logo counts), in the README too. Recomp catalog sites refuse projects that ship it. Draw your own icon
  (packaging-release.md, "README art and the app icon").

The framework's own project scaffold commits `generated/` (its bundled-release model, so CI can build without the
disc). That is a choice for the user to make knowingly, not a default to inherit: ask, and if they keep generated
code local, add `/generated/` to `.gitignore` before the first `generate`.

Keep these in gitignored folders from the first commit. If something slips into history, stop and tell the user: a
history rewrite (and asking any host to purge caches) is their call.

Short facts about the game (an address, a size, a hash, a one-line description of what a routine does) in notes are
normal research practice; copying the bytes is not.

## Players bring their own

- The release never contains game data. A prebuilt recompiled executable is the game's code in compiled form;
  a build kit (source, framework and a setup launcher that generates and builds from the player's disc on their
  machine) avoids that, and one port moved to kits only for this reason. Ask the user which model they want
  (packaging-release.md). Either way the game asks for the player's disc (and BIOS) and checks the disc identity
  (`docs/ORIGINAL_DISC_POLICY.md`).
- Do not link to or help find disc images or BIOS downloads. Do not circumvent DRM (for example encrypted re-release
  packages for newer consoles).
- Bug reports from players: screenshots and clips are fine; saves, dumps and disc files are not to be shared publicly.

## The framework licence

PSXRecomp is under the PolyForm Noncommercial License 1.0.0 (check the `LICENSE` in the version you use). Builds and
forks are for non-commercial use; keep its licence and notices in every distributed copy, together with third-party
notices for everything compiled in. A game repo's own code can have its own licence, but the distributed build is
bound by the framework's terms.

## Other people's work

- Credit other ports and tools you learned from; do not copy their code without a compatible licence.
- Do not post issues, pull requests or comments to other people's repositories without the user's approval.
- Disclose AI assistance if the user wants it stated (many projects add a line to the README).
