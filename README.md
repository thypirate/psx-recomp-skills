# psx-recomp-skills

Agent skills for recompiling PlayStation 1 games into native PC ports with
[PSXRecomp](https://github.com/mstan/psxrecomp). Built from real ports (Syphon Filter 1, 2 and 3, Porsche Challenge,
Circuit Breakers and Spider-Man). Fresh agents that had only the skill tested `ps1-recomp`. Each skill's version is in
its `SKILL.md` frontmatter.

| Skill | What it covers |
|---|---|
| [`ps1-recomp`](skills/ps1-recomp/SKILL.md) | Disc to playable build (probe, overlays, generate/rebuild, smoke test, coverage, multi-disc swaps, differential testing against Beetle PSX, packaging), finding hook sites for enhancements (widescreen, PGXP, 60 fps in-between frames, camera collision, draw distance, filters, loading, input/latency), a bug-triage loop with a human playtester, and working with several agents. |
| [`eidetic-engine`](skills/eidetic-engine/SKILL.md) | The engine shared by Syphon Filter 1, 2 and 3: boot flow, game-state word, overlay slots and FOG level packs, DLF object handler archives, the lazy object linker, the two-disc swap, self-modifying renderer code, the renderers and their packed vertex format, the hook sites for each enhancement, and the game's own quirks that look like port bugs. Instruction-template signatures (no game bytes) and `find_sites.py` locate the sites in any of the three games; `sf_archives.py` lists FOG and DLF archives. Use it on top of `ps1-recomp`. |
| [`team-soho-engine`](skills/team-soho-engine/SKILL.md) | Porsche Challenge (1997): the boot loader and sector-chunked LZ packed game code (with a decoder), the menu and race overlays in one slot, game state, 30 fps fixed-step race pacing, the renderer's static double-buffered packets, the hook sites for 60 fps, widescreen, PGXP and close-up sorting, view distance, full car models and analog pedals, and the game's own quirks. Signatures (no game bytes) and `find_sites.py` locate the sites in the decoded images. Use it on top of `ps1-recomp`. |
| [`neversoft-engine`](skills/neversoft-engine/SKILL.md) | Spider-Man (2000): the data archive and its relocatable code modules, trigger files, the elapsed-time level loop, the renderer, the hook sites for real 60 fps, widescreen, steady geometry, camera and stick aiming, and the game's own quirks. Signatures and `find_sites.py`, plus `cd_wad.py` to list and check the archive. Use it on top of `ps1-recomp`. |

The skills follow the open [Agent Skills](https://agentskills.io/specification) format: a folder with a `SKILL.md`
(YAML frontmatter + instructions), `references/` loaded on demand and `scripts/`. They contain no game data: you need
your own disc and BIOS, and the PSXRecomp framework under its own licence (PolyForm Noncommercial 1.0.0).

## Install

Get the files:

```bash
git clone https://github.com/thypirate/psx-recomp-skills
```

Engine skills are named after the engine, not the game: `syphon-filter-engine` is now `eidetic-engine`
(0.19.0) and `porsche-challenge-engine` is now `team-soho-engine` (0.3.0). If you copied an old folder,
replace it.

Then copy or symlink `skills/ps1-recomp` (and `skills/eidetic-engine` for a Syphon Filter port,
`skills/team-soho-engine` for Porsche Challenge, `skills/neversoft-engine` for Spider-Man) into the folder your agent
reads skills from. Locations checked against each tool's documentation in December 2026:

| Agent | Personal (all projects) | Per project | Notes |
|---|---|---|---|
| Claude Code | `~/.claude/skills/ps1-recomp/` | `.claude/skills/ps1-recomp/` | Follows the Agent Skills standard. Reads a repo's `AGENTS.md` when there is no `CLAUDE.md`. |
| OpenAI Codex | `~/.agents/skills/ps1-recomp/` | `.agents/skills/ps1-recomp/` (from the working directory up to the repo root) | Follows the standard; may need a restart to see a new skill. Reads `AGENTS.md`. |
| Gemini CLI | `~/.gemini/skills/` or `~/.agents/skills/` | `.gemini/skills/` or `.agents/skills/` | Not yet tested with this repo; reports welcome. Skills are on by default (`skills.enabled`). Reads `GEMINI.md`; add `AGENTS.md` through `context.fileName` in settings. |
| Other agents | - | - | If the agent supports Agent Skills, use its skills folder. Otherwise point it at this repo's `AGENTS.md`, or tell it to read `skills/ps1-recomp/SKILL.md` before working on the project. |

Install commands, flags and the exact behaviour of `.agents/skills` paths change often; check your tool's current
docs if a skill does not show up.

## Scripts

`skills/ps1-recomp/scripts/` holds small, game-independent tools (disc extraction, EXE/overlay to ELF, boot smoke
test, a small MIPS cross-reference and overlay-base scorer, one-frame flash detector, RAM checkpoints for
build-to-build identity, release audit). Python 3; `flash_detect.py` needs
numpy and Pillow. Run each with `--help`.

## Validate

CI runs these on every push and pull request (`.github/workflows/check.yml`):

```bash
python tools/lint_public.py   # no game data, no personal data
python -m venv .venv
.venv/bin/pip install "git+https://github.com/agentskills/agentskills#subdirectory=skills-ref"   # Windows: .venv\Scripts\pip
.venv/bin/skills-ref validate skills/ps1-recomp
.venv/bin/skills-ref validate skills/eidetic-engine
.venv/bin/skills-ref validate skills/team-soho-engine
.venv/bin/skills-ref validate skills/neversoft-engine
python -m unittest discover -s tests   # script regression tests (Linux and Windows)
```

## Evaluations

[EVALS.md](EVALS.md) reports how Codex and Claude Code did on eight boot-test and release-check tasks with
no skill, `ps1-recomp` 0.32.0 and 0.33.0 (December 2026), and the changes it suggests for the skills.

## Contributing

Lessons from new games, corrections and scripts are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first: no game
data and no personal data, ever.

## Licence

MIT, see [LICENSE](LICENSE). This covers the skill text and scripts only; PSXRecomp, Beetle PSX and every game keep
their own licences and rights.

## Disclaimer

This is an unofficial fan project. It is not affiliated with, endorsed or sponsored by Sony Interactive Entertainment,
Bend Studio (formerly Eidetic) or any other rights holder. PlayStation, Syphon Filter, Porsche, Spider-Man and the
other names are trademarks of their respective owners and are named only to say what the skills work with. The skills
contain no game code, data or assets; use them only with games and a BIOS you own.
