# Autopilot

Works through the specs you queued, one at a time, while you are away. Speccing happens
with you; building doesn't need you; you merge everything.

1. **Write a spec** in the repo with Claude, in the repo's own format, or from
   [spec-template.md](skills/queue/spec-template.md).
2. **Say "queue it"**, or type `/queue`. That writes one task file in `local/queue/`.
3. **Overnight**, the dispatcher ([dispatcher.md](agents/dispatcher.md)) starts one orchestrator per
   task ([worker.md](agents/worker.md)), each in its own worktree and branch. The orchestrator
   chooses its own agents.
4. **Read the report**, look at the riskiest decisions, and merge or close each PR. To change
   something, write a new spec that links the PR.

A task file, for example `local/queue/my-app-dark-mode.toml`:

```toml
repo = "my-app"
specs = ["docs/specs/2026-12-26-dark-mode-design.md"]
queued = 2026-12-27T18:30:00
after = ["my-app-settings-page"]   # optional: must be done and merged first
notes = "Phase 1 only."                # optional

[orchestrator]                         # optional: the default is in local/config.json
model = "opus"
effort = "high"
```

## Set up

You need a Mac with the Claude desktop app, Claude Code, `gh` and Python 3.11 or later (tested on 3.14). Check
`python3 --version`: the one that comes with macOS is too old.

1. `mkdir -p local && cp config.example.json local/config.json`, then set the folder your repos are in
   and name them. Git ignores `local/`.
2. Link the skills, from this folder: `mkdir -p ~/.claude/skills && ln -sfn "$PWD"/skills/* ~/.claude/skills/`
3. In the Claude app, add a nightly scheduled task in auto mode with the prompt "Read
   <this folder>/agents/dispatcher.md and follow it. AUTOPILOT is <this folder>." A small model is enough.
   Set `runs_at` in `local/config.json` to its time, which the page shows.

## Use

| To | Do this |
|---|---|
| See the nights, what needs you and what is next | `python3 autopilot.py page`, then http://localhost:8787 |
| See every task and why it waits | `python3 autopilot.py list` |
| Take a task out | Delete its file |
| Answer a blocked task, or retry a partial one | Edit the spec or the task file |
| Add a repo, or change a limit | `local/config.json` |
| See the history | `local/ledger.jsonl`, one line per start and per result |

| Folder | Holds |
|---|---|
| `agents/` | What the overnight agents get: their instructions, settings and guard |
| `page/` | The local page |
| `skills/queue/` | The `/queue` skill and the spec template |
| `skills/orchestrator/` | How a main session leads agents, in any repo |
| `skills/docs-guardrails/` | Turns written rules into checks, in any repo |
| `skills/onboard-agentic-repo/` | Sets up a repo for agents: guides, decisions, tests, CI |
| `tests/` | The checks |
| `local/` | Yours only: config, queue and history. Git ignores it, so back it up yourself |

## Good to know

- A task waits until its specs are on `main` (on GitHub, if the repo has a remote).
- Finished tasks move to `local/queue/finished/`.
- A repo is skipped while too many of its results wait for your review, and a task that keeps
  failing waits for you. `limits` in `local/config.json` sets both. Hitting a usage limit, or
  stopping the run, doesn't count as a failure.
- Workers can't merge or push to `main`: [guard.py](agents/guard.py) refuses it, for workers only.
  It catches mistakes. It is not a sandbox.
- Workers get none of your connectors (Drive, 1Password and so on).
- Worktrees stay in the repo's `.claude/worktrees` until you remove them.
- Without a PR, a branch counts as merged once `main` has its changes, also after a squash. If one
  keeps counting as waiting for review, delete the branch.
- A partly done task doesn't release the tasks that wait for it. Take it out of their `after` if
  what it built is enough.
- The page works on this Mac only, and loads its font from Google. It reads your usage from
  `claude /usage`, and shows what the last run saved when it can't. It
  starts again by itself when its files change.
- The skills are in [skills](skills). `~/.claude/skills` holds a link to each, so moving this folder
  means making those links again.
- The Claude app must be open and the Mac awake with its lid open.
