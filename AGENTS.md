# AGENTS.md

Entry point for coding agents that do not load Agent Skills automatically.

## What is here

- `skills/ps1-recomp/`: an [Agent Skills](https://agentskills.io) skill for recompiling PlayStation 1 games with
  [PSXRecomp](https://github.com/mstan/psxrecomp): the pipeline from a disc the user owns to a released build,
  finding hook sites for enhancements (widescreen, PGXP, 60 fps, camera collision, ...), testing with a human
  playtester, and working with several agents.
- `skills/eidetic-engine/`: engine knowledge and hook-site signatures for the PS1 Syphon Filter games
  (SF1, SF2, SF3), used on top of `ps1-recomp`.
- `skills/team-soho-engine/`: engine knowledge, a packed-code decoder and hook-site signatures for the PS1
  racing game Porsche Challenge, used on top of `ps1-recomp`.
- `skills/neversoft-engine/`: engine knowledge, an archive tool and hook-site signatures for the PS1 game Spider-Man
  (2000), used on top of `ps1-recomp`.

## If you are working on a PS1 recomp project

Read `skills/ps1-recomp/SKILL.md` first. It is short and says which file in `skills/ps1-recomp/references/` to read
for the task at hand; read only those. Scripts are in `skills/ps1-recomp/scripts/` (run them with `--help` first). For
a Syphon Filter game, also read `skills/eidetic-engine/SKILL.md`; for Porsche Challenge,
`skills/team-soho-engine/SKILL.md`; for Spider-Man, `skills/neversoft-engine/SKILL.md`. The game project's own
instruction files and the framework's `psxrecomp/CLAUDE.md` take precedence over this skill.

## If you are editing this repository

- Follow the Agent Skills specification: `SKILL.md` frontmatter `name` matches the folder (lowercase, hyphens,
  1-64 chars), `description` says what the skill does and when to use it (max 1024 chars), body under 500 lines,
  detail in one-topic reference files linked directly from `SKILL.md`.
- Validate each skill with `skills-ref validate skills/<name>` (see README).
- Tool-neutral wording: describe actions ("search the code", "run a shell command"), not one agent's tool names.
- Never add disc-derived data (instruction words, byte patterns or hex dumps of game code included: describe code
  with mnemonics), BIOS files, decompiled or generated game code, game assets, evidence bundles, runtime dumps, or
  personal data (names, emails, local paths). No game addresses either (code, data or `$gp` offsets): name
  the site by role or signature id and let the scripts find it in the user's own disc.
- Scripts take every game-specific value as a parameter and must at least pass `python -m py_compile` / `bash -n`.
- Commit subjects: `feat: ...`, `fix: ...`, `chore: ...`.
