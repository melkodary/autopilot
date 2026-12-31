# <img src="page/icon.svg" alt="" width="64" align="middle"> Autopilot

Works through the tasks you queued, one at a time, while you are away. Each task ends in one PR,
and you merge everything.

1. **Have something to hand over.** Either a spec you approved, in the repo's own format or from
   [spec-template.md](skills/queue/spec-template.md), or only an idea. For an idea the worker
   researches, assumes the answers to its own questions, and hands back a spec with mockups. Or a PR
   to review: the worker pushes its fixes to that PR's own branch.
2. **Say "queue it"**, type `/queue`, or fill in "Add a task" on the page, which uses no agent. That
   writes one task file in `local/queue/`.
3. **While you are away**, [always.py](always.py) starts one orchestrator per task
   ([worker.md](agents/worker.md)), each in its own worktree and branch. The orchestrator chooses its
   own agents.
4. **Read the report**, look at the riskiest decisions, and merge each PR on the page or on GitHub, or close it. To change
   something, queue a new task that links the PR. A spec that came from an idea is built only when
   you queue it too.

A task file says what to do and where the work is described. How ideas and specs look, and where
they live, is up to each repo. For example `local/queue/my-app-dark-mode.toml`:

```toml
repo = "my-app"
task = "Build phase 1 only."
sources = ["docs/specs/2026-12-26-dark-mode-design.md"]   # paths or links, or none
queued = 2026-12-27T18:30:00
after = ["my-app-settings-page"]   # optional: must be done and merged first
stack = true                       # optional: don't wait for the merge, start from its open PR

[orchestrator]                         # optional: the default is in local/config.json
model = "opus"
effort = "high"
```

For an idea, the same with
`task = "Research the 'saved searches' idea and write a spec with mockups. Don't build it."` and
`sources = ["ideas.md"]`. For a review, `task = "Review this PR and fix the real problems."` and the
PR's link in `sources`.

## Set up

You need a Mac with Claude Code 2.1.349 or later, `gh` and Python 3.14 or later. Check
`python3 --version`: the one that comes with macOS is too old.

1. `mkdir -p local && cp config.example.json local/config.json`, then set the folder your repos are in
   and name them. Git ignores `local/`.
2. Link the skills, from this folder: `mkdir -p ~/.claude/skills && ln -sfn "$PWD"/skills/* ~/.claude/skills/`
3. `python3 autopilot.py on`. macOS then keeps autopilot and its page running, also after a restart.
   `off` stops that, and lets a running task finish.
4. `python3 autopilot.py hook on`, if autopilot may also stop your own sessions when they use far too much too
   fast. It adds one hook to `~/.claude/settings.json`. `hook off` takes it out.

## Use

| To | Do this |
|---|---|
| Add a task, see the nights, what needs you, what is next and what was done lately | `python3 autopilot.py page`, then http://localhost:8787 |
| See every task and why it waits | `python3 autopilot.py list` |
| Take a task out | Open it on the page, then Remove, or `python3 autopilot.py remove <task>` |
| Change a task, or answer a blocked one | Open it on the page, then Edit, or edit the task file |
| Change what runs first | Open Next on the page and drag a task by its dots, or `python3 autopilot.py order <task> <task>` |
| Run a task now, also a paused one, while you work, or with the switch off | Open it on the page, then Run now, or `python3 autopilot.py run <task>` |
| Give a stuck task a fresh start | "Try again" on the page, or `python3 autopilot.py retry <task>` |
| Have it start tasks by itself, or not | The On/Off switch at the top of the page. The running task goes on either way |
| Merge a PR and pull `main` in your checkout | Open the task on the page, then Merge |
| Pause the running task | Pause, on the page's first screen. It stays paused until you run it again |
| Let it go on after it stopped itself | The same switch, or `python3 autopilot.py go-on` |
| Let your own session go on after it used too much too fast | "Let it go on" on the page, or `python3 autopilot.py let-go`. Then tell the session to continue |
| Change a limit, or a default for new tasks | The sliders icon on the page |
| Add a repo | `local/config.json` |
| See what a run cost, and how the work was split | Open its night on the page, then the task, then Run details |
| See the history | `local/ledger.jsonl`, one line per start, per result and per merge on the page |

| Folder | Holds |
|---|---|
| `agents/` | What the workers get: their instructions, settings and guard. And the hook that stops a session |
| `*.py` | The program. `autopilot.py` has the commands, and each file says at its top what it is for |
| `page/` | The local page |
| `skills/` | `/queue` with the spec template, and three for any repo: `orchestrator` for leading agents, `docs-guardrails` for turning written rules into checks, and `onboard-agentic-repo` for setting a repo up for agents |
| `docs/` | [How it works](docs/how-it-works.md), and the specs and research behind it |
| `tests/` | The checks |
| `local/` | Yours only: config, queue and history. Git ignores it, so back it up yourself |

## Good to know

- Workers can't merge or push to `main`: [guard.py](agents/guard.py) refuses it, for workers only.
  It catches mistakes. It is not a sandbox.
- Workers get none of your connectors (Drive, 1Password and so on). They can open public pages and what `gh` can reach.
- Only one task runs at a time. By default it starts when you are away, and pauses before your usage runs out.
- The Mac must be awake with its lid open. On power, a running task keeps it awake.
- The page works on this Mac only, and loads its font from Google.
- `~/.claude/skills` holds a link to each skill, so moving this folder means making those links again.

[How it works](docs/how-it-works.md) says when a task starts, pauses and stops, what to do when one is stuck, and how
stacked PRs and merging work.
