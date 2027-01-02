# <img src="page/public/icon.svg" alt="" width="64" align="middle"> Autopilot

Works through the tasks you queued while you are away. Each one ends in a PR, and you merge it, or let a task merge by itself.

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
  you -- change a decision --> worker
```

## Features

- **Queue anything**: a question to research, an idea to turn into a spec with mockups, an approved spec to build, a PR to
  review and fix, or anything you describe. Say "queue it" in Claude Code, or add it on the page. Once you merged research or a
  spec, one press queues what comes next.
- **Ready-made tasks**: one press queues a dependency check, a doc survey or a look for stale branches, or [one you wrote yourself](docs/how-it-works.md#ready-made-tasks).
- **Stays out of your way**: tasks start when you are away and your Claude usage is low, and pause before it runs out.
  A paused task goes on later by itself. "Run now" starts one at once, also next to others.
- **Stops runaway sessions**: one that uses far too much too fast is stopped, also your own if you want.
- **One PR for several tasks**: group them, and one worker does them all, with commits and a report for each.
- **Stacked PRs**: a task can start from the open PR of the one before it, and autopilot keeps the stack up to date.
- **You decide what lands**: you merge, except for a task that you switched to "Merge by itself" on the page. That one merges once CI passes, if its PR is still as the worker left it. Workers are kept from merging or pushing to `main`. This catches mistakes, but is not a sandbox.
- **No spec is forgotten**: one list of every spec and research file on `main` that nobody built yet, in all your repos.
- **One page for it all**: reports, order, limits, and merging with one click. See what a worker does now and everything it wrote and ran, where its time went and what it took of your Mac, and open a copy of its session. What you pressed is listed with where it is now, and much of it can be undone. ⌘K finds a task or a switch and does what its buttons do, and a few keys move around. Your own open sessions are listed there too, and you can adopt one to follow its cost and merge its PRs.

[How it works](docs/how-it-works.md) has the rules and limits behind these.

## A task file

Each task is one file in `local/queue/`, such as `my-app-dark-mode.toml`. `/queue` and the page write it for you. Whether it merges by itself is not in it: only the page switches that.

```toml
type = "build"                          # research, spec, build, review or custom
repo = "my-app"
task = "Build this spec."
sources = ["docs/specs/2026-12-26-dark-mode-design.md"]   # paths or links, or none
queued = 2026-12-27T18:30:00
after = ["my-app-settings-page"]   # optional: must be done and merged first
stack = true                       # optional: don't wait for the merge, start from its open PR

[orchestrator]                         # optional: the default is in local/config.json
model = "opus"
effort = "high"
```

## Set up

You need a Mac with Claude Code 2.1.349 or later, `gh`, and Python 3.14 or later (the one in macOS is too old).
Its page also needs Node 22.22 or later, with npm. Without it, tasks still run.

1. `mkdir -p local && cp config.example.json local/config.json`, then name your repos and their folder in it.
2. Link the skills, from this folder: `mkdir -p ~/.claude/skills && ln -sfn "$PWD"/skills/* ~/.claude/skills/`
3. `python3 autopilot.py on` keeps autopilot and its page running, also after a restart. `off` stops that.
4. Optional: `python3 autopilot.py hook on` lets it stop your own runaway sessions too. It adds a hook to
   `~/.claude/settings.json`, and `hook off` removes it.

Then open http://localhost:8787. The first time, the page needs up to a minute to build itself. `python3 autopilot.py --help` lists the commands.
