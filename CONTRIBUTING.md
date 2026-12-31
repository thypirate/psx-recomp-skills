# Contributing

Thanks for helping. These skills are meant to help anyone recompile a PlayStation 1 game they own, with any
coding agent. Lessons from a new game, fixes to wrong guidance and better scripts are all welcome.

## The one hard rule: no game data, no personal data

This repository is public. A pull request is refused, whatever else it adds, if it contains any of these:

- **Disc-derived data.** Game addresses (code, data or `$gp` offsets), instruction words, byte patterns, hex
  dumps, magic values, tables or strings copied from a disc. Describe code with mnemonics
  (`addiu a3,zero,<imm>`, `jal *`) and name a site by its role or signature id; the scripts find the address in
  each user's own disc.
- **Game or BIOS files**, and anything made from them: disc images, executables, overlays, decompiled or
  generated code, assets, savestates, memory cards, RAM dumps, screenshots of copyrighted art, evidence bundles.
- **Code under another licence.** Do not copy code from PSXRecomp (PolyForm Noncommercial 1.0.0), Beetle PSX
  (GPL) or any other project into this MIT repository. Write it fresh, or link to it.
- **Personal data.** Names, e-mail addresses, local paths (`C:/Users/...`, `/home/...`), machine names. Use
  placeholders such as `<project>` and `<disc>`.

`tools/lint_public.py` checks for the common slips and runs in CI on every push and pull request. It does not
catch everything: read your own diff with this list in mind.

If a long hex constant is a hardware or ISA fact (a RAM base, an instruction-field mask) or a clearly made-up
example, add it to `tools/hex-allowlist.txt` with the narrowest path and a reason. Never allowlist a game value.

## What makes a good contribution

- **A lesson from a real port.** Say what you saw, why it happened and what fixed it, in a general form that
  applies to other games. Put game-specific facts in an engine skill such as `eidetic-engine`, not in
  `ps1-recomp`.
- **A correction.** If the skill sent you the wrong way, say which file and section, what you did and what
  happened. Skill-test reports (see below) are the most useful kind.
- **A script.** Game-independent, every game-specific value a parameter, Python 3 standard library where
  possible, `--help` that explains the inputs. It must pass `python -m py_compile` (or `bash -n`).
  A script that gives a verdict (PASS/FAIL, OK/REFUSED) needs tests in `tests/` with a fake runtime or synthetic
  input: one case that passes and one per way it must fail. Check that the failing cases fail on the old script.
- **A new engine skill.** A new folder under `skills/`, layered on `ps1-recomp`, following the same rules.

## Writing style

- Follow the [Agent Skills specification](https://agentskills.io/specification): `SKILL.md` frontmatter `name`
  matches the folder, `description` says what the skill does and when to use it (max 1024 characters), body
  under 500 lines, detail in one-topic files under `references/` linked from `SKILL.md`.
- Tool-neutral wording: describe actions ("search the code", "run a shell command"), not one agent's tool names.
  The skills must work with Claude Code, Codex, Gemini CLI and any other agent.
- Plain, short sentences. An agent reads every word on every run.
- Bump `metadata.version` in the `SKILL.md` you change (SemVer: new guidance is a minor bump, a correction a patch).

## Checks before you open a pull request

```bash
python tools/lint_public.py
python -m venv .venv
.venv/bin/pip install "git+https://github.com/agentskills/agentskills#subdirectory=skills-ref"   # Windows: .venv\Scripts\pip
.venv/bin/skills-ref validate skills/ps1-recomp
.venv/bin/skills-ref validate skills/eidetic-engine
.venv/bin/skills-ref validate skills/team-soho-engine
.venv/bin/skills-ref validate skills/neversoft-engine
python -m py_compile skills/*/scripts/*.py
python -m unittest discover -s tests   # script regression tests, synthetic inputs only
```

## Pull requests

- One topic per branch and pull request. Commit subjects start with `feat:`, `fix:` or `chore:`.
- By contributing you agree that your contribution is released under the MIT licence of this repository.

## Testing a skill on a new game

The best evidence that a skill works is a fresh agent using it alone. Give an agent only the skill, your own disc
and BIOS, and a clear goal (for example: scaffold to a passing boot smoke test on both BIOS paths). Ask it to keep
a `SKILL-FEEDBACK.md` as it goes: a timeline, numbered items tagged WRONG, MISSING, UNCLEAR, NOISE or GOOD with the
skill file and section, and a top-10 summary. Open an issue or pull request with the findings, with no game
addresses or disc bytes in it.
