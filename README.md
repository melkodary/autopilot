# Autopilot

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
   own agents. Or, with a nightly task, the dispatcher ([dispatcher.md](agents/dispatcher.md)) does.
4. **Read the report**, look at the riskiest decisions, and merge or close each PR. To change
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

You need a Mac with the Claude desktop app, Claude Code 2.1.349 or later, `gh` and Python 3.11 or later (tested on 3.14). Check
`python3 --version`: the one that comes with macOS is too old.

1. `mkdir -p local && cp config.example.json local/config.json`, then set the folder your repos are in
   and name them. Git ignores `local/`.
2. Link the skills, from this folder: `mkdir -p ~/.claude/skills && ln -sfn "$PWD"/skills/* ~/.claude/skills/`
3. `python3 autopilot.py on`. macOS then keeps autopilot and its page running, also after a restart.
   `off` stops that, and lets a running task finish.
4. `python3 autopilot.py hook on`, if autopilot may also stop your own sessions when they use far too much too
   fast. It adds one hook to `~/.claude/settings.json`. `hook off` takes it out.

Or let it work at night only: instead of step 3, add a nightly scheduled task in auto mode in the
Claude app, with the prompt "Read <this folder>/agents/dispatcher.md and follow it. AUTOPILOT is
<this folder>." A small model is enough. Set `runs_at` in `local/config.json` to its time, which the
page shows. Use one of the two, not both.

## Use

| To | Do this |
|---|---|
| Add a task, see the nights, what needs you, what is next and what was done lately | `python3 autopilot.py page`, then http://localhost:8787 |
| See every task and why it waits | `python3 autopilot.py list` |
| Take a task out | Choose it on the page, then Remove, or `python3 autopilot.py remove <task>`. Its file is kept in `local/queue/removed/` |
| Change a task, or answer a blocked one | Choose it on the page, then Edit, or edit the task file |
| Change what runs first | Drag a task on the page by its dots, or `python3 autopilot.py order <task> <task>` |
| Run a task now, also a paused one, while you work, or with the switch off | Choose it on the page, then Run now, or `python3 autopilot.py run <task>` |
| Give a stuck task a fresh start | "Try again" on the page, or `python3 autopilot.py retry <task>` |
| Have it start tasks by itself, or not | The "Autopilot" switch on the page. The running task goes on either way |
| Pause the running task | Choose it on the page, then Pause. It stays paused until you run it again |
| Let it go on after it stopped itself | The same switch, or `python3 autopilot.py go-on` |
| Let your own session go on after it used too much too fast | "Let it go on" on the page, or `python3 autopilot.py let-go`. Then tell the session to continue |
| Change a limit, or a default for new tasks | The sliders icon on the page |
| Add a repo | `local/config.json` |
| See what a run cost and which subagents worked on it | Open its task under Nights. The cost is what the API would charge, not a bill. Both go when Claude Code deletes the session, after 30 days by default |
| See the history | `local/ledger.jsonl`, one line per start and per result |

| Folder | Holds |
|---|---|
| `agents/` | What the overnight agents get: their instructions, settings and guard. And the hook that stops a session |
| `page/` | The local page |
| `skills/queue/` | The `/queue` skill and the spec template |
| `skills/orchestrator/` | How a main session leads agents, in any repo |
| `skills/docs-guardrails/` | Turns written rules into checks, in any repo |
| `skills/onboard-agentic-repo/` | Sets up a repo for agents: guides, decisions, tests, CI |
| `tests/` | The checks |
| `local/` | Yours only: config, queue and history. Git ignores it, so back it up yourself |

## Good to know

- The sliders icon on the page opens the settings: when tasks start, pause and stop, and what a new task gets.
  They are kept in `local/config.json`, with a few more, such as `attempts`.
- Switched on, a task starts once you haven't used Claude Code on this Mac for 30 minutes and your
  usage is under the marks in the settings. You can also let it start while you work. The page says what it waits for. It reads
  the times in Claude Code's transcripts, not what was said.
- A running task pauses at 85% of the 5-hour limit or 90% of the weekly one (both are
  settings), or when your usage can't be read, also one you ran yourself. One that autopilot
  started also pauses when you are back and the last hour's rate would use up the 5-hour limit, unless you switch that off. It pauses at its next step, once the
  agents and commands it started are done, so it can take ten minutes or more.
- A paused task goes on by itself, in the same session and before new ones, once a task may start
  again, unless you paused it: then it waits until you run it. Until then you can only run or remove it. It isn't a failure, and the pause isn't part of
  `worker_hours`. If its session is lost, it starts again on its branch.
- A session that uses $20 of tokens at API prices within 10 minutes is stopped, with its subagents
  (also a setting). That is meant for a session that starts far too many
  agents, not for budgeting: many sessions that each stay under it are not stopped. It is looked at every 15
  seconds, and requests that are under way still finish.
  - A task's worker is ended, and the task waits until you try it again. What it committed stays.
  - Your own session, in the app or a terminal on this Mac, ends at its next step and waits for you. That needs
    autopilot and its hook switched on. Without the hook you only get a notification.
    One that you leave is forgotten after a week.
- It stops itself after two failures in a row, or three usage limits in a row, and tells you.
- `tasks_per_repo` counts for the nightly run only.
- A task waits until the files in its `sources` are on `main` (on GitHub, if the repo has a remote).
  A link never makes it wait. Workers can open public pages and what `gh` can reach.
- With "Start before it is merged" (`stack`), a task starts from the open PR of the task before it, in the
  same repo, once that is done. Its own PR goes into that PR's branch, so it shows only its own changes. A
  stack counts as one result waiting for your review, and is at most three PRs high. Merge from the
  bottom up. When the lower PR changes or is merged, autopilot merges that into the ones above it and points
  them at `main`: every five minutes while its switch is on, else at the start of a nightly run. The page says when to wait before merging the next one. It leaves conflicts to you.
- Finished tasks move to `local/queue/finished/`.
- A repo is skipped while too many of its results wait for your review, and a task that keeps
  failing waits for you. `limits` in `local/config.json` sets both. Hitting a usage limit, stopping the
  run or pausing it doesn't count as a failure.
- Tasks you put in order run first, in that order. The rest follow: a run finishes the repo it is
  on, then goes to the one left longest. `local/queue/order.json` keeps your order.
- Running a task now ignores the limits per repo and the marks for starting, but not the marks for pausing or what a task waits for. Only one task
  runs at a time. If one is still going when the night starts, the night waits for it.
- Workers can't merge or push to `main`: [guard.py](agents/guard.py) refuses it, for workers only.
  It catches mistakes. It is not a sandbox.
- Workers get none of your connectors (Drive, 1Password and so on).
- Worktrees stay in the repo's `.claude/worktrees` until you remove them.
- Without a PR, a branch counts as merged once `main` has its changes, also after a squash. If one
  keeps counting as waiting for review, delete the branch.
- Changing a task's sources, such as its spec, doesn't restart a stuck task. Editing the task does.
- A partly done task doesn't release the tasks that wait for it. Take it out of their `after` if
  what it built is enough.
- The page works on this Mac only, and loads its font from Google. It reads your usage from
  `claude /usage`, and shows what the last run saved when it can't. It
  starts again by itself when its files change.
- The page is dark or light as your Mac is. The sun or moon at the top right changes it in that browser.
- The skills are in [skills](skills). `~/.claude/skills` holds a link to each, so moving this folder
  means making those links again.
- The Mac must be awake with its lid open. On power, a running task keeps it awake. The Claude app must
  be open for the nightly run only.
