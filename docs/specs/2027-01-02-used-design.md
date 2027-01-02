# What a run used

**Status:** approved by the owner on 2 January 2027, with the assumptions as written. Not built yet. Open the [mockup](mockups/2027-01-01-control.html#insight) in a browser:
its screen 5 is the new screen, and "Where the time went" with the two lines under it on
[screen 1](mockups/2027-01-01-control.html#queue) is what the live panel gains. Everything in it is invented. Where the two
differ, this spec is right, and [what the mockup shows that this leaves out](#not-in-this-spec) is listed.

In the owner's words: "more extensive monitoring, cpu usage or memory of a session, ie resources used. which parts of the
session implementation took most of the time, tests?" Today the page knows what a run cost and which agents it started.
It doesn't say where the time went, which commands were slow or kept failing, or what the run took from the Mac.

[A running task, live](https://github.com/melkodary/autopilot/blob/57339188801a22d6550bbba29fcbc453ac0740f5/docs/specs/2027-01-02-live-design.md) has to be merged first, or this starts from its PR: it makes the live
panel that phase 2 adds to. If [one interface to the agent](https://github.com/melkodary/autopilot/blob/068a21caa23e32904fabc073daed9c9a9c0418cd/docs/specs/2027-01-01-agent-interface-design.md) was built before this,
some names below have moved behind its `Agent`: do the same at their new places.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| 1: the figures | Lead and build: `core/`, `page/*.py` and their tests | `opus` | `medium` | Measuring runs inside the loop that watches every worker, and the time has to add up from a file whose format may change |
| 2: the screen | Build: `page/src/` and the made-up data in `tests/shots.py` | `sonnet` | `medium` | It draws an answer that phase 1 has typed, after a mockup |
| All of it | Review: can measuring stop or slow a worker, and does the time add up to what it worked? | `opus` | `medium` | A mistake in the loop costs a worker its work, and wrong figures look as right as true ones |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-used --type build --source docs/specs/2027-01-02-used-design.md --after autopilot-live --model opus --effort medium --task "Build it"
```

## Tried first

On the owner's Mac, with 762 processes: `ps -axww -o pid=,ppid=,%cpu=,rss=,command=` takes 0.04 seconds, and `vm_stat`
0.01. Every 10 seconds, that is well under 1% of one core.

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | Where the time went is read from Claude Code's own file of the session, so it is gone when that file is, after 30 days. Cost, agents and the peaks stay, as they are in the ledger | Saving every step would repeat what the file says | The sums are saved in the ledger when a run ends, which means moving the naming of steps from `page/` to `core/` |
| 2 | "Against similar tasks" compares time and cost only, with runs of the same repo, type and model that ended as done | Only those are in the ledger for every run | With assumption 1 changed, the share of time in tests too |
| 3 | CPU is what `ps` says: 100% is one core, and it is an average over the last seconds. Memory is the sum of what each process holds, so what they share counts more than once | It costs nothing, and shows what matters: which command was heavy, and about how much | A helper program that asks macOS for exact figures, which is a new thing to build and keep |
| 4 | Measuring is on, with a tick to turn it off on the settings screen | It is cheap, and the owner asked for it | It is off until ticked |
| 5 | "Worth a look" is six fixed rules, listed under What it does, and says nothing about why | What a failed test printed would have to be read and understood, which is a model's work | A worker's report gets a field for it, in a spec of its own |
| 6 | A command is named by its first word, or its first two after `npm`, `git` and the like. So `npm test -- a` and `npm test -- b` are one command | It keeps the table short | The whole first line, cut at 60 characters |

## What it does

**A new screen, "What it used"**, for one session, at `/used/<session>`. A task's screen links to it beside "Everything it
wrote and ran", and so does the live panel. It works while the task runs, and after. From top to bottom:

- **Five figures**: Worked, Cost, Tokens with the share that was read from the cache, Peak memory, Longest quiet. The
  first two say "· usual 35 min" when there is a usual one.
- **Over time**: one lane for the worker and one for each agent it started, oldest first, coloured by what it was at. Under
  them a line for CPU and one for memory, on the same time. A break where the session was paused is a gap with a mark.
  Hovering or focusing a part says what and how long.
- **Who used what**: a row for the worker and each agent: what it ran on, its steps, its time, its tokens and its cost.
- **Commands it ran**: for each command, how often, how often it failed, its time in all, and the highest CPU and memory
  while it ran. Sorted by time, and it can be sorted by the other columns. The 20 first.
- **Worth a look**, each with the number it is about, and left out if none applies:
  1. A command failed 3 times or more: "npm test failed 4 times".
  2. The worker waited 10 minutes or more for its agents, in one stretch, with nothing else going on.
  3. Steps were refused by autopilot's rule.
  4. An agent was cut off.
  5. Memory went over 80% of what this Mac has.
  6. Nothing new for 10 minutes or more, in any of its files.
- **Against similar tasks**: time and cost beside the usual, which is the middle one of the last 12 such runs. Only with 3
  or more of them. Its ⓘ says which runs those are.
- **On this Mac, then**: the highest load with the number of cores, and the least free memory.

What the time is divided into, here and in the live panel:

| Shown as | What counts |
|---|---|
| Tests and builds | A command that fits what `page/session.py` knows as running the tests, the type check or the linter, and builds, which it gets a new pattern for |
| Editing | `Edit`, `Write`, `MultiEdit`, `NotebookEdit` |
| Reading | `Read`, `Grep`, `Glob`, the web, and commands that only search or read |
| Other commands | Every other command and tool, git and `gh` included |
| Agents | No step of its own is open, and it waits for an agent |
| Waiting | Waiting for the checks of its PR, or for a command in the background with nothing else open |
| Thinking | None of the above: it thinks, or writes its next step |

At every moment the worker is in exactly one of them: that of its oldest open step, else the first that applies from
"Agents" down. So they add up to the time it worked. An agent's lane is divided the same way. A step that never got a result, as after
"Stop now", ends when its run did. Only a step of a run that is still going ends now.

All figures are of the whole session: every run in it, follow-ups included, without the time it was paused.

**The live panel gains** "Where the time went" so far, as one bar with its parts named, and under it "CPU · now 182%" and
"Memory · now 2.1 GB", each with a line of the last 30 minutes, and "Most of it: vitest, 4 processes · 160% · 1.4 GB".

**When something is missing**: a run that wasn't measured says "CPU and memory were not measured for this run." in place of
those parts. A session whose file is gone shows the figures that the ledger has, and says "Claude Code has deleted this
session, so only what autopilot saved of it is here."

## How it is built

**Measuring**, phase 1. A new `core/sampling.py` with `Sampler(session, on)`.

- `run_task` makes one, with `on` from the setting, and hands it to `launch`, which gives it the worker's process after
  `Popen` and calls its `look()` in the loop, beside `pause.look()`. Every 10 seconds, or what `AUTOPILOT_SAMPLE` says for
  the tests, it asks `ps` once, with `command=` as tried above, takes the worker and everything under it by `ppid`, as `groups_under` does, and adds a line
  to `local/samples/<session>.jsonl`: `{"t": <seconds>, "cpu": 182.0, "mb": 2100, "top": ["vitest", 4, 160.0, 1400],
  "load": 5.8, "free_mb": 1100}`. `top` is the program that used the most CPU, with how many processes of that name and
  their sums. A program's name is the file name of the command's first word. For `node`, `python`, `python3`, `bun` and `deno` it is
  that of the first argument that is not an option. A path with a space in it gets a wrong name, which is accepted.
- Free memory is read from `vm_stat` on macOS and from `/proc/meminfo` on Linux, and is left out where neither can be read.
- Everything in `look()` is inside one `try`, which writes to `stderr` and goes on, as `Pause.look` does.
- `peak()` gives `{"cpu", "mb", "load", "free_mb"}`. `run_task` puts it into the result as `peak`, if anything was measured, also when `launch` raised.
- When it starts, it deletes the files in `local/samples/` that are older than 30 days.
- `core/settings.py`: a tick `features.measure`, on by default, in a new group "While a task runs": "Measure CPU and
  memory", with the note "Of the worker and everything it starts, every 10 seconds."

**The figures**, phase 1. A new `page/used.py`, asked by `/api/used?session=…`, and with `&brief=1` by the live panel. It
goes through `of_session` in `page/ui.py`, like `/live`.

- `page/session.py`: each `Step` gets a `sort`, one of `test`, `build`, `edit`, `read`, `ci`, `other` and `agent`, and a
  Bash step a `named`, its command's name. `kind` is taken: it says that something is a step. Both are worked out from the
  whole command, after `GO_THERE` and leading `NAME=value` are taken off, also when the worker gave a description:
  `command()` returns early for those today, and `code` is cut at 100 characters. `COMMANDS` gets a pattern for builds.
  `called()` returns more than two things then, which `tests/test_session.py` has to follow. A step that failed and whose
  result has "Autopilot rule:" is marked `refused`.
  `page/used.py` takes the `Session` that `opened()` keeps, so a session is read only once.
- `core/costs.py`, `part()`: `lead_tokens`, and `tokens` for each agent, each the sum of what was sent, written, read and
  answered. An older `spent` line has none, and the page shows "–".
- The answer, all of it in `page/src/api/server.ts` as `Used`:
  - `state`: `there`, `gone`, `starting` or `unread`, as `whole()` says.
  - `worked`, `cost`, `tokens`, `cached`, `peak_mb`, `quiet`.
  - `time`: `[{kind, ms}]` of the worker, the largest first.
  - `lanes`: `[{who, on, parts: [[from, to, kind]]}]`, the worker first, at most 12 agents. Parts too short to draw, under
    1/400 of the whole time, are added to the one before.
  - `breaks`: `[[from, to]]`, where it was paused.
  - `samples`: `[[t, cpu, mb]]`, at most 300, each the highest of its stretch. `now`: the last sample, with its `top`.
  - `who`, `commands`, `look`, `similar` and `mac`, as the screen lists them. `similar` is null with fewer than 3 others.
    It compares sessions: the runs of one session until its first `done` result, added up, without those that have a
    `round`. The others are the sessions of the same repo, `task_type` and `model` that got to `done`.
  - With `brief`: only `state`, `time`, `now` and the `samples` of the last 30 minutes.
- Names of commands and programs go through `hide`, like every other word of a session.

**The screen**, phase 2. `page/src/screens/used/Used.tsx` with its own CSS module, the address in `page/src/routes.tsx` and
`page/src/lib/place.ts`, and `useUsed` in `page/src/api/queries.ts`: every 15 seconds while it runs, and every 30 for the
live panel. The lanes and lines are SVG drawn by hand, as `page/src/screens/brake/Graph.tsx` is. No package is added.
`tests/shots.py` gets samples for its running task and `/used/two-search` among its screens, and its `address()` finds
the session of a task for `used` as it does for `session`.

## Checks

- Given a worker that started a child using a full core and holding 300 MB, and `AUTOPILOT_SAMPLE` at 1, when 5 seconds
  have passed, then its samples file has 2 or more lines, the last with `cpu` over 50 and `mb` over 300, and the result has a `peak` with both.
- Given `features.measure` off, then no file is written and the result has no `peak`.
- Given `ps` that fails, or a samples folder that can't be written, then the worker goes on and ends as it would have.
- Given a samples file from 31 days ago, when a worker starts, then it is gone.
- Given a session of 10 minutes with 4 minutes in `npm test`, 2 in `Edit`, 3 waiting for an agent and no step for 1, then
  `time` says 240,000 for tests and builds, 120,000 for editing, 180,000 for agents and 60,000 for thinking, and they add up
  to `worked`.
- Given a session that was paused for an hour in its middle, then that hour is in `breaks` and in no part.
- Given a step that is still open in a running task, then its part ends now. Given a run that was stopped in the middle of
  a step, then that step's part ends when the run's result was written.
- Given a step that read a file with "Autopilot rule:" in it and passed, then it is not `refused`.
- Given `npm test` with the description "Check it", then it counts as tests and builds, and is named `npm test`.
- Given `npm test` that ran 5 times and failed 3, then `commands` has one row for it with 5 and 3, and `look` has "npm test
  failed 3 times". With 2 failures, `look` has nothing of it.
- Given 2 earlier sessions of the same repo, type and model, then `similar` is null. Given 3 that took 10, 30 and 50
  minutes, one of them in two runs with a pause between, then the usual time is 30 minutes.
- Given a session whose file is gone, then the state is `gone`, and `worked`, `cost` and `peak_mb` are still there.
- Given a session that no claim names, then `/api/used` answers 404, and from another website 403.
- Given a session that was not measured, then the screen has no lines of CPU and memory and says why.

To verify:

```
python3 tests/test_autopilot.py Sampling Used Stopping Saving Reading Session SessionPage Settings Page
python3 tests/check_types.py
python3 tests/shots.py /used/two-search /queue /queue/two-search /settings
python3 tests/test_autopilot.py Rules
```

`Sampling` and `Used` are new groups. The first also has to pass on the owner's Mac, as it asks macOS.

## Not in this spec

Of the mockup's screen: "This run" and "All 2 tries", what each agent "did", the share of time in tests and "Your changes
after" against similar tasks, the disk a worktree took, and what was left running. And: opening the session's screen at the
step that something worth a look is about.
