# Working with several agents or sessions

Recomp work parallelises well (one bug per agent) and collides badly (one build tree, one debug port, one game.toml).
Agree on these rules with the user before starting a second agent, and write them into the project's instructions
so every agent (whatever tool it runs in) reads them.

## Isolation

- **One git worktree and branch per task**, cut from `origin/main` (not local main, which may hold another session's
  unpushed commits), with its own build directory. Disc and BIOS can be hard-linked into the
  worktree; local framework checkouts can stand in for submodule URLs (`url.<local>.insteadOf=<remote>`
  rewrites, given as `GIT_CONFIG_*` environment variables; pipeline.md, "Framework from a local clone"), but
  never write those local URLs into the main repo's config.
- **One debug port per agent** (for example 4390 + n), passed with the runtime's port flag. Write the port into the
  brief. Two agents on one port send each other's runtime `load`, `present_shot` and `quit` commands. An agent whose
  harness starts several game processes (base, on and off builds side by side) needs a port range of its own (for
  example 20 ports per agent); write the range into the brief. The runtime may bind its port exclusively: on a busy
  port its server does not start, and the client talks to whatever holds the port. Or both processes may bind the
  same port, and each command reaches either of them. Use one port per parallel run, never a shared one. Check the
  port is free before starting, and that the listener is the process you started; unattended tools take a free port
  from the OS, but release and test scripts an agent runs need a `--port` option so it can stay inside its range.
- **A new worktree needs the framework's submodules.** Initialize them recursively in the worktree
  (`git -C <worktree>/<framework> submodule update --init --recursive`) before the first generate, or it fails with
  `Missing shared component` (pipeline.md, "1. Scaffold").
- **Look before you write a brief or report file.** A second brief for the same task got the first one's name and overwrote
  it. Put the version or date in the name.
- **Never kill processes by image name** (`taskkill /IM`, `pkill name`): other sessions run the same executable. Stop
  the process you started, by its PID, or by asking it to quit over its own port.
- **One owner per hot file.** Files every fix touches (the 60 fps renderer, the near-clip code, `game.toml`) get one
  owner at a time; others send diffs. Concurrent edits to one TOML produced duplicate keys and a broken config on
  one port.
- Builds in a worktree may need what the main tree already has (generated code, the compiled BIOS backend). Copy them
  only from a tree at the same commit, and say so in the report.
- An executable locked by another session's probe cannot be rebuilt in place; build in the worktree instead.
- A worktree made by another agent running under a different OS account makes git refuse it ("dubious
  ownership"). Pass `safe.directory` for that command only (`GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory
  GIT_CONFIG_VALUE_0=<path>`) instead of changing global config or ownership. Another session may rebase that
  agent's branch meanwhile: check the branch reflog before merging.

## Briefing a subagent

A brief is all the context the agent gets. Include:

- Goal and "done" criteria (what the playtester should see, which numbers must move).
- The savestate (file path, mapped from the player's slot number, scene checked), settings, route, recording.
- What is already ruled out and how (so it does not re-prove it), and suspected files.
- Its worktree, branch, build directory, debug port, output folder for evidence, and the zip name to produce.
- Rules: muted runs, pads blocked, never write the player's saves, never commit or push, no edits outside its files.
- Deliverable: diff, zip, before/after numbers with repeats and a control, the evidence folder, open questions.

- Pointers to the agent's own earlier reports and test harnesses, so it reuses them instead of rewriting them;
  drafts of project docs that are not on the main branch yet, copied into its worktree.
- Builds to test: tell it to copy them into its worktree and run the copies (with an explicit memory-card
  folder inside the copy), never to run or edit another tree in place.

Do not ask an agent to confirm your hypothesis; give it the observations and ask for the cause.

A report format that worked well with a second agent tool on research tasks: every finding tagged O or I with the
address and a link to the evidence file; a table of every process it started (port, PID, exit status) and a
statement that all have exited; open questions at the end; a short separate summary file for the hand-over.

## Collecting results

- Before copying an agent's findings into the shared notes, reproduce the one or two that matter most yourself, on
  your own build copy and port (for example: load the same savestate, or recompute an address from the format it
  describes). Mark them as reviewed and spot-checked in the notes.
- Read the agent's diff yourself; check it against the main branch (worktrees go stale while main moves: rebase
  before commit).
- Commit only the parts the playtester approved; never commit another agent's half-finished hunks. Stash or branch
  work that is not yours instead of including it.
- Re-measure merged builds on a quiet machine: agents' numbers from copied build trees can differ. Before a timing
  run, check that no other agent's game or build is running (measuring-performance.md).
- Clean up merged worktrees and build trees with the user's OK; leave worktrees you did not create alone. Before
  deleting a branch or worktree because "it's merged", check it: `git fetch`, then
  `git merge-base --is-ancestor <branch tip> origin/main` (exit code 0 = merged). On one project the pull request
  was still open when cleanup was asked for. A rebase or squash merge on the hosting site makes new commit ids, so
  that check fails on the old tip: check the pull request's merged flag
  (`gh api repos/<owner>/<repo>/pulls/<n> --jq .merged`) and compare trees
  (`git rev-parse <branch tip>^{tree}` against the merged commit's).
- **Before opening a pull request, list what it carries:** `git log --oneline origin/main..HEAD`. A branch started
  from a local main that is ahead of the remote carries those unpushed commits too (on one project a release commit
  another session had not pushed). Move only your commits: `git rebase --onto origin/main <last commit not yours>`.
  If the source the build uses is the same at the old base and at `origin/main`
  (`git diff --stat <old base> origin/main -- <source dirs>` prints nothing), the tested build still stands;
  otherwise rebuild and retest before the pull request.
- **Removing a worktree on Windows** fails with "Permission denied" while any shell's working directory is inside it.
  Run the removal from the parent folder, as the last command of its step. If it failed that way, git has already
  unregistered the worktree: remove the empty folder, then delete the branch once the merge check passed.
  Before a forced removal, look inside: directory junctions (the disc or BIOS folder of the main checkout) are
  deleted *through*, so remove the junction itself first (`rmdir <junction>`, not recursive). Hard links are safe:
  deleting one name leaves the other. Git asks for `--force` whenever the worktree has submodules, so check each
  submodule for uncommitted and unpushed work yourself. Afterwards, check that the main checkout's disc and BIOS files
  are still there.
- **Before removing a worktree, search for its path outside it:** test kits, start scripts, build caches and other
  sessions' notes. On one project a playtest kit still read its disc from the worktree.
- **Keep the test scripts, delete the tree.** Move the few reusable ones to one folder with a short README that says what
  they expect. Then update every note that names the old paths.
- **Fetch before reordering or merging into main.** Another session may push main at any moment, even a release
  commit. On one project local main was rewritten to put a fix before an unpushed release commit; the other session
  had pushed that release commit minutes earlier, and `git status` then showed main "ahead 2, behind 1". Never
  force-push to fix that: reset local main to `origin/main` and put your commits on top; the tested build stands
  only if the source it used is unchanged (see the pull-request check above).
- **`gh pr merge` answers "already merged"** when the user or another session merged it first (it happened to two
  pull requests in a row on one project). Not an error: check the merged flag and that your tip is in
  `origin/main`, then clean up. Main can also change under a series of small pull requests (another session
  replaced the README's picture between two of them): start each new branch from a fresh `origin/main` and read
  the file there before you edit it, not your memory of it.
- **`git cherry` marks a commit picked with a conflict as not merged** (`+`): the patch changed while the conflict
  was resolved. Before deleting such a branch, find the commit on main that carries it (same subject) and check
  its diff holds the branch's change.
- **Pushing a local main another checkout cannot switch to** (the main checkout is on another session's branch):
  add a temporary worktree on main, rebase onto `origin/main`, push from there, and remove the worktree only after
  any post-push build it started has finished.
- Timing agents (pace, frame-rate A/B) need a quiet machine while other agents build and play: give them a gate that
  waits and retries disturbed runs (measuring-performance.md, "Keep the machine quiet"), not a single check.

- **After pulling main, check the framework pin.** A pull moves the pin but not the framework checkout: on three of
  five ports `git status` then showed the submodule as changed, and committing that would have put the old pin back.
  Check that the submodule has no uncommitted or unpushed work and that no build or game runs from it, then
  `git submodule update --init --recursive`. Existing builds still hold the old framework: rebuild before you test.
- **Several ports can build at once** if each gets a share of the cores: `CMAKE_BUILD_PARALLEL_LEVEL=<n>` for
  `rebuild` and `--jobs <n>` for the emitters. Without them every build starts one job per core.

## When the host session ends

Background agents run inside the session that started them. When that session ends (for example the user closes
it), they stop mid-task, and nothing reports it. Before resuming:

- Resume the agent with a message (its context is kept) instead of starting a new one, if the agent tool allows it.
- Look in its worktree for partial work: uncommitted edits, half-written evidence files, a build that did not finish.
  Tell the resumed agent what you found.
- Look for processes it left behind (game runs holding its debug ports, builds) by the PIDs it logged or the ports
  in its brief; stop only those, never by image name.
- Re-run any timing run that was cut off; never read a number from a run that did not finish.

## Stacked pull requests

Features ported one per branch, each from the previous, give a stack of pull requests: each one's base is the
branch below it. If the bottom one merges into the main branch first, merging the others on the hosting site
merges each into its *base feature branch*, not into main. The site shows them merged, but main lacks their work.

- Before merging, retarget each pull request's base to main. With the GitHub CLI, `gh pr edit --base` failed once on
  an unrelated GraphQL error (Projects classic); the REST API worked:
  `gh api -X PATCH repos/<owner>/<repo>/pulls/<n> -f base=main`.
- Or merge bottom-up and retarget the next one to main after each merge.
  Retarget **before** anyone merges the bottom one: on one project the second was merged 7 seconds after the first, into the
  feature branch, and main needed a third pull request.
- Afterwards, check that each feature's last commit is on main: `git fetch` then
  `git merge-base --is-ancestor <commit> origin/main` (exit code 0 = it is). If not, open one more pull request
  from the top branch, or ask the user how to recover.
- A pull request left open whose changes are already on main changes nothing; close it, with the user's OK.

## One tested tree, several branches

When many fixes were tested together in one working tree and each needs its own branch:

1. Commit the whole tested tree to a local branch and tag it. Never push it.
2. Build each branch from the updated main with only its own hunks. Split by place in the file, so that two branches
   never change the same or neighbouring lines; fixes that share lines belong in one branch, as separate commits.
3. Compile every commit, not only the branch tips.
4. Merge all branches in a temporary worktree and compare the result with the tag. It must be empty, or differ only in
   comments: then the playtest still counts for what you push.
5. A framework submodule needs one commit that holds all its fixes. Stack the framework branches, point the game at the
   top one, and ask for merge commits: a squash or rebase changes the hash the game pins.

## Guarding pushes to a public repo

Rules in an instruction file are only text: an agent can miss one, and a push to a public repo cannot be undone. With
the user's OK, back the rules with checks:

- **Push protection on the hosting site** (on GitHub: secret scanning and push protection, free for public repos)
  blocks known token types. It does not see disc data, saves, private notes or a personal email.
- **A pre-push hook** covers those. Scan every new commit, not only the final files: a secret that a later commit
  removed is still pushed. Check file names, added lines, commit messages and author addresses. Print commit, file and
  line, never the value. Agents must not use `--no-verify` unless the user says so for that push.
- **A check in CI runs after the push**, when the leak is already public. It does not replace the hook.
- **Hooks are not cloned.** New clones, and submodules in a new worktree, have none. One global folder
  (`git config --global core.hooksPath <folder>`) covers them all, but Git then ignores every repo's own
  `.git/hooks`: call the repo's own hook from the global one. It changes Git for every repo of that user, so ask first.
- **A repo's own `core.hooksPath` beats the global one** and switches the check off without a message. Search the docs,
  agent notes and hook comments for that command and correct all of them in one go; on one project the third copy
  turned up only after the first two were fixed. Chain the project's hook from the global one instead.
- Test the hook with pushes to a local bare repo: a clean push, one per rule that must block, a secret added and then
  removed, a fresh clone, a submodule in a new worktree. Then run it over real history to find false alarms.
- **Not every tool reads a parent folder's rules.** Some look only from the repo root down, so put the privacy rules in
  each game repo's `AGENTS.md` too, and in every brief.

## Different agent tools

If the user runs several agent tools (for example one for input/camera work and one for renderer work), give each
its own worktree, branch, build dir and port, one owner per hot file, a written brief per feature, and have each side
review the other's diff before the user playtests. The project's `AGENTS.md` (read by most tools) should state these
rules; tool-specific files can point to it.

**Copies of the skills.** Projects keep copies of these skills in each tool's skills folder. Before refreshing a copy,
compare it with the release it came from, ignoring line endings, so local edits are not lost. Name every skill an
agent should load in the project's agent notes, an engine skill beside this one included: on one port a copied
engine skill went unused because the notes named only this skill.
