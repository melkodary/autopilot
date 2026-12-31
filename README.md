# <img src="page/icon.svg" alt="" width="64" align="middle"> Autopilot

Works through the tasks you queued, one at a time, while you are away. Each task ends in one PR,
and you merge everything.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/page-dark.png">
  <img src="docs/images/page-light.png" alt="Autopilot's page: the task that runs now, what needs you, what is next, how much of your usage is left, and the last nights">
</picture>

```mermaid
flowchart LR
  spec[Approved spec] --> queue[(Queue)]
  idea[Idea] --> queue
  review[PR to review] --> queue
  queue -- while you are away --> worker[Worker, in its own worktree]
  worker --> pr[PR and report]
  pr --> you{You}
  you -- merge --> main[main]
  you -- queue a change --> queue
```

- **To queue something**, say "queue it", type `/queue`, or press "Add a task" on the page, which uses no agent.
- **An approved spec** gets built. It can be in the repo's own format or from [spec-template.md](skills/queue/spec-template.md).
- **An idea** comes back as a spec with mockups, and the answers the worker assumed. It is built only when you queue that too.
- **A PR to review** gets its fixes pushed to its own branch.
- **The worker** follows [this brief](agents/worker.md), and chooses its own agents.

## A task file

Each task is one file in `local/queue/`. It says what to do and where the work is described. How ideas and specs look, and where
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

Open the page with `python3 autopilot.py page`, at http://localhost:8787. You can do nearly everything there: add, change
and reorder tasks, run or pause one, read the reports, merge, and change the limits. `python3 autopilot.py --help` lists the commands.

`local/` holds your config, queue and history. Git ignores it, so back it up yourself. To add a repo, name it in
`local/config.json`.

[skills](skills) also has three skills that work in any repo: `orchestrator` for leading agents, `docs-guardrails` for turning
written rules into checks, and `onboard-agentic-repo` for setting a repo up for agents.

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
