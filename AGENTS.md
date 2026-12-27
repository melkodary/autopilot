# Autopilot, for agents

- **This checkout may be the live one.** The nightly run uses the owner's checkout as it is,
  unfinished edits and other branches included. Work in a separate worktree, or leave it on
  `main` with the tests passing.
- **`autopilot.py work` starts a real worker on a real repo.** To try something, point
  `AUTOPILOT_HOME` at a temporary folder with its own `config.json`.
- **This repo is public.** Keep the owner's repo names, home-folder paths and anything from
  `local/` out of files and commit messages. The tests check the files, not the messages.

## Settled, so leave these alone unless asked

- Workers start with `claude -p`, because scheduled runs have no tool for starting app sessions.
- The dispatcher doesn't check a worker's report, because the owner reviews every PR.
- The base branch is always `main`, with no detection and no setting.
- Only the standard library, so it runs from the checkout with nothing to install.
- The skill uses `~/.claude/skills/queue/../../` only in shell commands. File tools shorten that
  path before following the link, and miss.

## Verify

Run `python3 tests/test_autopilot.py`. After changing `agents/guard.py` or
`agents/worker-settings.json`, also try the hook live: in a throwaway repo, run `claude -p` with
`--settings` set to what `autopilot.worker_settings()` returns, and ask for
`git push --dry-run origin HEAD:main`. It must be refused.
