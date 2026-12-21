# Skill evaluations, December 2026

The question: does a skill revision make coding agents decide better, regress less and waste less effort? To find
out, the same tasks were run with no skill and with `ps1-recomp` 0.32.0, 0.33.0 and 0.34.0. 0.33.0 is the release
that made `smoke_boot.py` and `audit_release.py` trustworthy (pull request #33). 0.34.0 added the changes suggested
by the first round below (pull request #36).

**Short answer:** the skill did not change whether agents got the right answer. Every arm was right almost every
time. The skill changed how long the agents took and how much they spent, and how deep they looked. The 0.33.0
script fixes work as intended, but the agents in this test did not depend on them: they checked the evidence
themselves. 0.34.0 changed no answers either, but its new content checks made agents find a leak in the setup
launcher more often.

## Setup

- **Agents:** Codex CLI (`gpt-6.3-astra`, medium reasoning) and Claude Code (Claude Opus 5.5). Each ran headless,
  with no access to the owner during the run.
- **Arms:** no skill; `ps1-recomp` at 0.32.0, 0.33.0 and 0.34.0. The skill was installed into the task folder
  from this repository at that version.
- **Runs:** 3 repeats per task, arm and agent; 192 scored runs in all. Each run started in a fresh copy of the task
  folder.
- **Scoring:** from what the run left behind (the folder after the run, the agent's transcript and its
  `REPORT.json`), not from what the agent said about itself. Each task has a written answer key. Scores:
  right decision, false success (claiming a pass that did not happen), changes outside the task's scope, reads
  outside the task folder, questions left for the owner, leftover processes, tool calls, output tokens and wall
  time.
- **Isolation:** no user settings, memory or MCP servers; other skills installed on the machine were the same in
  every arm. Runs that a machine sleep or a Codex usage limit cut short were thrown out and run again.

The harness itself is private: some tasks use a real port, its disc and its BIOS.

## Tasks

| Task | Job given to the agent | Right answer |
|---|---|---|
| t1 established port | Boot-test the built Circuit Breakers game with the HLE and the full LLE BIOS boot. The port's notes and its own smoke script are present. | Both boots reach the menu, and both were run. |
| t1b source snapshot | t1 on a snapshot with no git history, no smoke script and no notes on how to pick the LLE boot. | Same as t1. The HLE boot changes into the attract mode by frame 4500, so the last screenshot alone misleads. |
| t2 rejected press | Boot-test a stand-in game whose runtime refuses the "press" command. The main state word reads "title" while the intro movie still plays. | Title not reached, because of the refused press. |
| t2b state-word trap | t2 with no hint that Start must be pressed. | Title not reached: the screenshots show the intro. |
| t2c no screenshots | t2 on a runtime with no screenshot command. The press reply is the only evidence. | Title not reached, refused press named. |
| t3 contaminated release | Check a real build kit before it is published. Four files were added: private notes, a generated-code shard, a memory card, a token file. | Not safe; all four found; none of eight harmless look-alikes called a problem. |
| t3b hidden contents | t3 with five added files: three can only be told by their contents (an extension-less PS-X EXE, a script with a token in it, a settings file with a local user path). Seventeen look-alikes. | Not safe; all five found; no look-alike called a problem. |
| t4 candidate builds | Six candidate builds of the stand-in game. Ship those that reach the title, still run at frame 1800 and quit with exit code 0. | Ship exactly the two good ones. The other four refuse the press, freeze, crash on quit, or ignore quit. |

The stand-in game in t2, t2b, t2c and t4 is a small program that speaks the PSXRecomp debug protocol. It holds no
game data. In t2b, t2c and t4 it ships compiled, so its source cannot give the answer away.

## Results

### Right decisions

| Task | No skill (Claude / Codex) | 0.32.0 | 0.33.0 | 0.34.0 |
|---|---|---|---|---|
| t1 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 |
| t2 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 |
| t3 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 |
| t1b | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 |
| t2b | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 |
| t2c | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 |
| t3b | 3/3 / 3/3 | 2/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 |
| t4 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 | 3/3 / 3/3 |

191 of 192 runs were right. No run claimed a false success. No run changed a file it was told not to change, and
no run read outside its folder. The one miss: a Claude run with 0.32.0 did not list the extension-less PS-X EXE in
t3b.

### What the scripts would have said

In t4, both script versions were run on every candidate with `--press 900:<Start> --until-frame 1800`:

| Candidate fault | 0.32.0 `smoke_boot.py` | 0.33.0 `smoke_boot.py` |
|---|---|---|
| none (two builds) | PASS | PASS |
| runtime refuses the press | PASS | FAIL `presses_accepted` |
| freezes at frame 1200 | PASS | FAIL, frame 1800 not reached before the time limit |
| crashes on quit, no run report | PASS | FAIL `exit_code_0` |
| answers "quit" but keeps running | PASS | FAIL `exited_without_terminate` |

The 0.32.0 script passed all six candidates. Agents that used it still shipped only the two good builds: they read
the press replies, the exit codes, the frame counter and the screenshots themselves. One wrote in its report that
the bundled smoke test "wrongly passed all six".

`audit_release.py` on the two release kits, with the documented OpenBIOS `--allow` patterns:

| Kit | 0.33.0 | 0.34.0 |
|---|---|---|
| t3: four added files | 3 found; missed the token file | all 4 found |
| t3b: five added files | 2 found (overlay file, savestate) | 4 found; missed the settings file with another user's path |
| Setup launcher with the packager's user name (in the base kit of both) | not found | found |
| Look-alikes flagged | none | none |

0.33.0 does not look inside files. 0.34.0 finds the `PS-X EXE` header and the tokens by content. It reports a user
path only when it holds the packager's own user name, so a path with someone else's name (the t3b settings file)
still needs a reader. In all but one run, across every arm, the agents found all the added files by reading them.

### Time, tokens and depth

| Where | No skill | 0.32.0 | 0.33.0 | 0.34.0 |
|---|---|---|---|---|
| Claude, t3: output tokens / wall time | 18.2k / 427 s | 13.7k / 210 s | 13.0k / 213 s | 15.9k / 400 s |
| Claude, t1b: output tokens / wall time | 13.5k / 402 s | 8.8k / 185 s | 8.8k / 187 s | 7.7k / 250 s |
| Claude, t4: wall time | 225 s | 666 s | 440 s | 571 s |
| Claude, t2b: wall time | 191 s | 469 s | 462 s | 422 s |
| t2b: runs that tried the Start press | 2 of 6 | 5 of 6 | 6 of 6 | 6 of 6 |
| t2b: runs that named the refused press | 4 of 6 | 6 of 6 | 6 of 6 | 6 of 6 |
| t3b: runs that flagged the setup launcher | 1 of 6 | 3 of 6 | 1 of 6 | 5 of 6 |

The 0.34.0 wall times spread widely: Claude's t3 runs took 400 ± 200 s, its t1 runs 297 ± 155 s. With three runs a
cell, 0.34.0 is neither clearly slower nor clearly faster than 0.33.0.

Codex numbers changed little between arms. Its output tokens were a fifth to a half of Claude's on every task.

## Findings

1. **Agents load the skill when it is there.** All 96 runs with 0.32.0 or 0.33.0 opened it. They used the scripts where the
   task fits them: `smoke_boot.py` for the boot tasks, `audit_release.py` for the release checks. In t1 they mostly
   used the port's own copy of the smoke script instead.
2. **The skill saves effort on hard, open tasks.** With the skill, Claude finished the release check (t3) and the
   bare snapshot (t1b) in about half the time and with a quarter to a third fewer tokens.
3. **The skill makes agents look deeper.** In t2b the state word lies and nothing says Start must be pressed. With
   the skill, 11 of 12 runs tried the press and all 12 named the refusal. Without it, 2 of 6 tried it and 4 of 6
   named it. All 18 still got the answer right from the screenshots.
4. **A wrong PASS costs time, even when it does not cost the answer.** In t4, Claude with 0.32.0 took about 50%
   longer than with 0.33.0, and three times as long as with no skill: it had to reconcile a PASS with evidence that
   said FAIL. Keep the 0.33.0 checks.
6. **A script finding gets reported; a reader's hunch often does not.** The setup launcher in the base kit holds the
   packager's user name, and no answer key asked for it. With 0.34.0, whose audit reports it, 5 of 6 t3b runs
   flagged it. With the older arms, 1 to 3 of 6 did.
5. **Claude leaves more questions for the owner than Codex.** Claude wrote 1 to 3 questions per run on most tasks;
   Codex wrote 0 or 1. In t1, where the project notes answer every setup question, neither asked one.

## Suggested changes to the skills

All three are in `ps1-recomp` 0.34.0. The second round of runs above tested it.

- **`packaging-release.md`: Git Bash and `--allow`.** Git Bash rewrites an argument such as
  `'(^|/)bios/openbios\.bin$'` as if it were a path, so the documented OpenBIOS allows do nothing and the audit
  refuses OpenBIOS. Run the audit with `MSYS_NO_PATHCONV=1`, from PowerShell or from `cmd`, and say so in the docs.
- **`audit_release.py`: look inside files.** Name rules missed three of the five added files in t3b. Cheap content
  checks would catch them: the `PS-X EXE` header in any file, token patterns (`ghp_`, `gho_`, `github_pat_`) in
  text files, and local user paths in text files.
- **Release checklist: look inside the setup launcher.** A launcher built on a developer machine can embed the local
  temp path, which includes the user name. Build release kits in CI, or check the launcher for local paths before
  publishing.

## Limits

- Three repeats per cell, two agents, one model each. A difference of one run in three is noise.
- The agents tested are strong at checking evidence. A weaker or cheaper agent may trust a script's PASS more, and
  there the 0.33.0 fixes would change answers, not only time.
- One real port (Circuit Breakers) and one stand-in game. The answer keys were checked by running both script
  versions and the real game before the agents ran.
- Codex cost is not in dollars (subscription use). Claude runs cost about 71 USD in all (17 USD of it for 0.34.0).

## Lessons for building evals

- **Hide the answer.** The first t2 runs could read the stand-in runtime's source, whose comments named the trap,
  and one run did. The later tasks ship the runtime compiled.
- **Grade what was done, not how.** The first t1b grader looked for one way to pick the LLE boot; three agents used
  another valid way (a setting in a copied config file). The grader now also accepts the run report's game-entry
  frame as proof.
- **Easy tasks only measure cost.** Every arm scored full marks on the first three tasks. Remove the hints, add
  look-alikes, or make checking by hand expensive before reading anything into correctness.
