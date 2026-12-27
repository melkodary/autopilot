# Autopilot, for agents

Runs the owner's queued specs overnight, one Claude worker at a time. What it does and how it
is used is in the [README](README.md). The queue's rules are in `autopilot.py`. When a doc
disagrees with the code, follow the code and fix the doc.

## Names

- **Owner**: the person whose repos these are. They merge everything.
- **Dispatcher**: the nightly session that follows `agents/dispatcher.md`.
- **Worker**: the Claude session that builds one task. It is also that task's orchestrator.
- **Run**: one night, named by its date.

## This checkout may be the live one

The nightly run uses the files as they are in the owner's checkout, unfinished edits and other
branches included. Work in a separate worktree, or leave the checkout on `main` with the tests
passing.

`autopilot.py work` starts a real worker on a real repo. To try something, point
`AUTOPILOT_HOME` at a temporary folder with its own `config.json`, as the tests do.

## This repo is public

Keep the names of the owner's repos, home-folder paths and anything from `local/` out of files
and commit messages. Use `my-app` in examples. A test checks the files.

## Leave these alone unless the task says so

- **Workers start with `claude -p`.** Scheduled runs have no tool for starting app sessions.
- **The dispatcher relays, it doesn't check.** The worker's report is enough, because the owner
  reviews every PR.
- **The base branch is always `main`.** There is no detection and no setting for it.
- **Only the standard library.** It runs straight from the checkout, with nothing to install. A
  test checks this.
- **The ledger is append-only.** The page and the queue read old entries, so new code must still
  accept them.
- **The skill reaches this folder with `~/.claude/skills/queue/../../`.** That works only in shell
  commands, because the shell follows the link first. File tools shorten the path and miss.

## Run and verify

```
python3 tests/test_autopilot.py                 # everything, about 10 seconds
python3 tests/test_autopilot.py Guard           # one group
python3 tests/test_autopilot.py Guard.test_allowed
```

- **Fixing a bug**: add a test that fails without the fix.
- **`agents/guard.py` or `worker-settings.json`**: also try it live. In a throwaway repo, run
  `claude -p` with `--settings` set to what `autopilot.worker_settings()` returns, and ask for
  `git push --dry-run origin HEAD:main`. The hook must refuse it.
- **`page/`**: also open it at desktop and phone width.

Do not say a check passed without running it.

## Writing

- Plain, short sentences, in the docs and on the page.
- Commit subjects say what changes, in the imperative, with no prefix. The body says why.

## Keeping the docs current

Change these in the same commit as the code: the README for what the owner sees or does,
`agents/` for what the nightly agents must do, and this file for what an agent would get wrong.
