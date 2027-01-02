# Autopilot, for agents

- **This checkout may be the live one.** Autopilot runs from the owner's checkout as it is, at any
  time, unfinished edits and other branches included. Work in a separate worktree, or leave it on
  `main` with the tests passing.
- **`autopilot.py` works on the owner's real queue.** Treat every command as live: some
  start a real worker on a real repo, and most write to the queue or the ledger. To try something,
  point `AUTOPILOT_HOME` at a temporary folder whose `config.json` has a throwaway `root`, and `AUTOPILOT_CLAUDE` at a
  stand-in. Without the stand-in, they still start the real Claude.
- **`on` and `off` change what macOS runs for the owner**, whatever `AUTOPILOT_HOME` is. Leave them to the
  owner. The tests put stand-ins for `launchctl` first on the `PATH`.
- **`hook on` and `hook off` change the owner's Claude settings for every session.** Leave them to the owner too, and
  point `AUTOPILOT_SETTINGS` at a temporary file to try them. A hook that exits with 2 blocks all their work.
- **This repo is public.** Keep the owner's repo names, home-folder paths and anything from
  `local/` out of files and commit messages. The tests check the files, not the messages.

- **An update meets the old version still running.** `watch` and the page go on for some seconds with the
  old code while the new files are there. To notice the update, an older one imports `autopilot.py` and then every
  `page/*.py`, with only those two folders on its path. So `autopilot.py` stays in the root, puts `core/` on the
  path itself, and `page/` stays where it is. `page/building.py` imports nothing beyond `core/`.

## Settled, so leave these alone unless asked

- Workers start with `claude -p`, because autopilot runs outside the Claude app, with no tool for starting app sessions.
- The base branch is always `main`, with no detection and no setting.
- Python uses only the standard library. The page is React and TypeScript, built by Vite where autopilot runs. Nothing
  built is committed. Add a package only if the owner agrees. `ruff` runs in CI only.
- The queue skill uses `~/.claude/skills/queue/../../` only in shell commands. File tools shorten that
  path before following the link, and miss.

## Verify

**Leave the full test run to CI.** Without arguments, `python3 tests/test_autopilot.py` starts every group at once, which
loads the owner's Mac. Leave whole groups that open a browser or run many tasks, such as `Shots`, `Page`, `Groups` and
`Queue`, to CI too: named together they run one after another, for an hour or more. This holds too where a spec says to
verify with either, and a spec names only the single tests it touches, and the group that new ones go in.

- **Add few tests, and cheap ones.** A feature gets one normal case and one failure case through the command line. Another
  edge case gets a test only if it could lose work, merge the wrong thing or touch the owner's own files, and then as a
  direct call with handmade data, without a worker. First look for a test to extend. In a test, run code with
  `self.call` or `self.run_code`, as a new Python process takes many times longer. Start one only if it must go on by itself.
- While you work, run only the tests for what you changed, such as
  `python3 tests/test_autopilot.py Sampling Page.test_reset_times_are_read`.
- To look at the page or a mockup, use `python3 tests/shots.py` instead of a script of your own. It takes the screenshots, on
  made-up tasks, and `--help` says how to click first. For a small change, give it only the screens you changed.
- While you change how the page looks, `python3 tests/shots.py --dev` shows it on made-up tasks, and each change at once.
- After changing `page/src/` or what the server answers, run `python3 tests/check_types.py`. It takes some
  seconds. A new field of an answer also goes in `page/src/api/server.ts`.
- Before every push, run `python3 tests/test_autopilot.py Rules`, which takes seconds. Only on the owner's Mac does it
  know the private repo names, so CI can't catch them, and after a push they are public.
- Then push and open a PR, as CI runs on PRs and not on other branches. `gh pr checks --watch` waits for the
  result. The work is verified only once CI passes on the last commit.
- CI runs on Linux. If a change depends on macOS, run the tests for that part here.

After changing `agents/guard.py` or
`agents/worker-settings.json`, also try the hook live: in a throwaway repo, run
`claude -p --permission-mode auto` with `--settings` set to what
`PYTHONPATH=core python3 -c "import agent; print(agent.of().guard('none'))"` prints, and ask for `git push --dry-run origin HEAD:main`. The refusal must contain
"Autopilot rule:". Any other refusal doesn't prove the hook ran.
