# AGENTS.md

Entry point for coding agents that do not load Agent Skills automatically.

## What is here

- `skills/ps1-recomp/`: an [Agent Skills](https://agentskills.io) skill for recompiling PlayStation 1 games with
  [PSXRecomp](https://github.com/mstan/psxrecomp): the pipeline from a disc the user owns to a released build,
  finding hook sites for enhancements (widescreen, PGXP, 60 fps, camera collision, ...), testing with a human
  playtester, and working with several agents.
- `NOTES-for-sf-skill.md`: working notes for a planned Syphon Filter engine skill. Not instructions.

## If you are working on a PS1 recomp project

Read `skills/ps1-recomp/SKILL.md` first. It is short and says which file in `skills/ps1-recomp/references/` to read
for the task at hand; read only those. Scripts are in `skills/ps1-recomp/scripts/` (run them with `--help` first).
The game project's own instruction files and the framework's `psxrecomp/CLAUDE.md` take precedence over this skill.

## If you are editing this repository

- Follow the Agent Skills specification: `SKILL.md` frontmatter `name` matches the folder (lowercase, hyphens,
  1-64 chars), `description` says what the skill does and when to use it (max 1024 chars), body under 500 lines,
  detail in one-topic reference files linked directly from `SKILL.md`.
- Validate with `skills-ref validate skills/ps1-recomp` (see README).
- Tool-neutral wording: describe actions ("search the code", "run a shell command"), not one agent's tool names.
- Never add disc-derived data, BIOS files, decompiled or generated game code, game assets, evidence bundles, runtime
  dumps, or personal data (names, emails, local paths). Game addresses only as small examples labelled with the game.
- Scripts take every game-specific value as a parameter and must at least pass `python -m py_compile` / `bash -n`.
- Commit subjects: `feat: ...`, `fix: ...`, `chore: ...`.
