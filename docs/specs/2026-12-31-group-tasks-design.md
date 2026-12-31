# Groups: several tasks, one worker, one PR

**Status:** draft, written by a worker on 31 December 2026. Not approved and not built. Open the
[mockups](mockups/2026-12-31-group-tasks.html) in a browser. The yellow bar switches between the screens, their states,
and dark and light. On the "Queue" screen you can really tick tasks and group them. The mockups are the reference for
the look, and this spec for the behaviour.

## Assumed, for you to check

These were open. Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | A group is for fewer PRs. It is not expected to save usage, and the page doesn't promise it | In [a trial and a replay](#what-it-costs) it came out about even. Every result keeps its cost, so that you can see after a few groups | Nothing to change. If usage is your main reason, wait for the numbers before phase 2 |
| 2 | By default the worker gives each task to a fresh agent, one after another, and does small ones itself. It may decide otherwise and says why, as today | It keeps the leading session small, and each task can run on the model you set for it. The cost was about the same either way | One paragraph in the brief: the worker does all tasks itself |
| 3 | A group's PR is merged with a merge commit or a rebase, if the repo allows one, also when its default is to squash | A squash makes one commit of all tasks, so none can be taken back on its own | It is squashed like any other. One rule less, and "each can be reverted" then holds only before the merge |
| 4 | A group ends with its first report. A task that was left out goes on alone | A group that waits for one answer would hold back the PR of the others, or make a second one | The left-out tasks stay a group. They need a rule for when it runs again |
| 5 | A review of an existing PR may be in a group, with a warning. Its fixes go to that PR, so there are two to check | You said that a warning is fine and blocking isn't | Refuse it. The report's `pr` for each task goes |
| 6 | The leading worker gets the strongest model and the highest effort set for any of its tasks. You can change both | A weaker one could spoil the task you wanted a strong one for | Your default model and effort instead. One line |
| 7 | The 4 hours of `worker_hours` are for the whole group | See [Time](#time) | 4 hours for each task. The 6 hours after which a run counts as dead must grow too |
| 8 | A group counts as one result that waits for your review | The limit counts PRs today | It counts tasks. Then one group of three fills a limit of two |
| 9 | You press "Group tasks" before you can tick | See [below](#where-this-differs-from-what-we-discussed) | A box in every row, always |

## Why

Your words: "group tasks together under one session/orchestrator instead of each getting their own agent or
session", because of "too many prs to check perhaps + perhaps usage".

- **PRs: yes.** Three tasks give one PR instead of three. The lines to read stay the same: the 13 PRs so far added 229
  to 3,230 lines each, half of them over 728. So a group of three is about 2,000 lines, and its report has to be
  readable task by task.
- **Usage: about even, as far as it can be told.** See [what it costs](#what-it-costs).
- **What you give up:** the tasks of a group are merged together or not at all. One that you don't like holds up the
  others until it is out.

"I carry the risk and decision of what tasks can be grouped together." So autopilot never suggests a group and never
argues with one. It warns, and it refuses only [what can't run at all](#what-can-be-in-a-group).

## Where this differs from what we discussed

| The direction | Here | Why |
|---|---|---|
| Tick tasks on the page and press "Group" | "Group tasks" first, then tick, then "Group 3 tasks" | A row is a link with a handle for dragging. A box that is always there makes three things to hit on a phone. The boxes take the handle's place |
| One commit per task, so each can be reverted | The same, and a group's PR is merged so that its commits reach `main` | Merging squashes when that is the repo's default, as in this repo. Then one commit would hold all tasks |
| A blocked task goes back to the queue | The same, and a task that builds on the blocked one goes back with it, as if it had not run | It could not be done either, but it has no question for you |
| One PR | One, plus the PR that a review works on, if you group a review | Those fixes belong in that PR |

## How the worker leads a group

**One session leads. By default it gives each task to a fresh agent, one after another, in its own worktree.** It holds the
plan, looks at each task's commits, and has the whole branch reviewed once at the end. A small task it does itself.
As today, the split is the worker's call, and it says why in `split`.

Four ways were [tried](#what-it-costs) on the same three small tasks:

| | Cost | The leading session grew to | Each task on its own model | Pausing |
|---|---|---|---|---|
| **A fresh agent for each task** (recommended) | $2.68 | 52,000 tokens | Yes | Once the agent is done |
| The worker does them all | $3.25 | 134,000 | No, all on the strongest | At its next step |
| A fork for each task: an agent that starts with all the worker has read | $2.60 | 117,000 | No, a fork runs on its parent's model | Once the fork is done |
| Apart, as today | $1.92 | 55,000 to 77,000 each | Yes | At its next step |

- **The costs don't decide it.** Between the groups the difference is mostly the review: $0.57 to $1.23. Without it
  they cost $1.97 to $2.11. One trial can't tell such numbers apart.
- **Size does.** Those tasks were small. The sessions of the 13 runs so far grew to 85,000 to 304,000 tokens for one task,
  half of them over 218,000. Three of those in one session would pass the 400,000 or so at which Claude Code
  shortens a session, which can lose details of the brief. With an agent for each, the reading goes with the agent.
- **Your choice of model stays.** A task that you set to Sonnet runs on Sonnet, also when its group is led by Opus.
- **A fork** does save reading everything again: the second and third began with about 100,000 tokens from the cache. But
  it carries all of that along, and can't take another model.
- **Never two at once.** They share one worktree. An agent with a worktree of its own would start from `main`, or from
  the worker's last commit if a setting says so, and then somebody has to merge.

**What its brief says**, in a new `agents/group.md` that only the worker of a group gets, after today's brief:

- Do the tasks in the order given, one after another, on one branch.
- Each task has at least one commit, whose first line starts with the task's name. No commit holds work of two tasks.
  A later fix to a task is one more commit of that task.
- An agent that does a task gets that task's model and effort, and what earlier tasks changed that it has to know. The
  worker waits for it, and never ends its turn while it runs.
- Push after each task. If the run is cut off, the next attempt finds the finished tasks on the branch.
- A blocked task is left out: none of its changes stay on the branch. Work worth keeping goes on a branch of its own,
  which its section names. A partly done task stays in only if what is there works without the rest.
- While at it, run only the tests a task touches. All checks and the review of the whole branch come once, at the end.
- The owner chose the group. If the tasks don't fit together, do them anyway, and say so in the report.

## What it costs

**No saving is promised.** Two things were looked at, both at API prices:

**A trial**, on 31 December 2026: three small tasks on a copy of this repo, led by Opus at medium effort, once apart and
once in each of the three ways above.

- Apart they cost $0.51, $0.68 and $0.73, together $1.92. No agent reviewed them: each worker judged its change too small.
- In a group the same work cost $1.97 to $2.11, and the review of the branch came on top. So a group of small tasks
  cost more, and got a review for it.
- It was one trial, and all six sessions ran at the same time on one Mac. The tests were slow and one of them failed for
  that reason, which cost every session some extra steps.

**A replay** of 11 past runs, as if each had gone on in the session of the previous task in its repo. They cost $41
without their agents:

| What changes | Dollars |
|---|---|
| Saved: starting anew, and reading again what the previous task had read (2 to 51% of what it read) | -6 |
| Added: carrying the previous task's full history along | +13 |
| The same, if more than an hour passed in between | +31 |
| Added: carrying a summary of 40,000 tokens instead | +7 |

That agrees with what an earlier session found. The replay carries only one earlier task. A third one in the same session
would carry two.

**Where a saving could come from:** one review instead of three. An agent's work cost $1.22 in the middle of the 20 so
far, and most of these were reviews. For tasks that would each get one, a group of three saves about two of them, less what leading
costs, about $0.60 in the trial. Whether the one review of a three times larger change costs the same is not known.

## What is stored

### The group's file

A group is a task whose work is other tasks. It has a file of its own in `local/queue/`, and the files of its tasks
don't change:

```toml
repo = "my-app"
group = ["my-app-dark-mode", "my-app-shortcut-keys", "my-app-csv-export"]  # in the order to do them
task = "They all change the same menu."  # optional: what holds for all of them
queued = 2027-01-04T21:10:00

[orchestrator]
model = "opus"
effort = "high"
```

- **Why a file:** the order, "Run now", pausing, attempts, "Try again" and the model all hang on a task's name today.
  With a name of its own a group gets all of them with little new code.
- **Why not a line in each task's file:** a changed file is a fresh start, and such a line couldn't hold the
  group's own model or order.
- **Its name** is the repo, "group", and the first task, such as `my-app-group-dark-mode`. The page shows
  "Dark mode, and 2 more", worked out from the tasks that are in it.
- **Its version**, which decides whether it gets a fresh start, comes from its own file and those of its tasks. So editing
  one of its tasks gives the group a fresh start.
- A task is in one group at most. While it is, its own state is "in the group Dark mode, and 2 more", and it doesn't
  start by itself.
- A name in `group` that has no file in the queue any more is passed over. With one task left, that task runs on its
  own. A group's file that breaks a rule, after an edit by hand, waits with the reason, and so do its tasks.

### The ledger

A run of a group has one line for its start and one for its result, as any run. Both have the group's name as `task`,
and `group`: each task's name with its version at the start. The result also has each task's section of the report.

**`last_results()` then gives each task its own result**, made from that one line: its own status and section, with the
run's session, branch and PR. Everything that asks about one task goes on working, such as what waits for it.
One line means that a crash can't leave half of the results. What goes through all results to look at PRs
(`stacking.py`, the cards, the count of open results) takes each session's PR once.

The group's own status is worked out by autopilot, not said by the worker:

| Status | When |
|---|---|
| `done` | At least one task is done |
| `partial` | None is done, and at least one is partly done |
| `blocked` | All are blocked |
| `failed`, `limited`, `stopped`, `paused`, `runaway` | As today: there is no report |

From phase 1 on, every result also keeps `cost`, which Claude Code gives at the end of a run. Today the cost is only in
the transcript, which is deleted after 30 days. Without it nobody can tell later whether groups save anything.

## Making and changing a group

### On the page

As in the mockup:

- **"Group tasks"** stands in the head of "Next". It shows boxes at the tasks in "Next" and "Waiting". After the first
  tick, tasks of other repos can't be ticked, and say why. A bar at the bottom counts, says who will lead, and shows
  the warnings.
- **"Group 3 tasks"** makes it at once, without a question, and opens it. "Break up" undoes it.
- **A group** has one row, with its tasks under its name. It takes the place of its first task in line. Its tasks have no
  row of their own.
- **Its screen** has "Run now", "Edit", "Move to the top" and "Break up", and its tasks in order. They can be dragged, or
  moved with the arrow keys, as in "Next". "Take out" puts one back in line, right after the group.
- **"Add another task"** goes back to ticking, with the group ticked. Ticking two groups makes them one, with the name,
  model and text of the first.
- **"Edit"** has the group's model and effort, and one text for what holds for all of them.
- **"Break up"** puts all its tasks back where the group was, in the same order. There is no "Remove": that would take
  several tasks out of the queue with one press.
- **A task in a group** keeps its screen, with "Edit" and "Take it out". "Remove" is there too, and takes it out first.
- While a group runs or is paused, it and its tasks can't be changed, as a task today. Breaking up a paused group
  gives up its session. That asks first.

### In the terminal

| Command | What it does |
|---|---|
| `group NAME NAME [NAME ...] [--task TEXT] [--model M] [--effort E]` | Makes a group, in that order. If one of the names is a group, the others join it |
| `ungroup NAME` | On a group: breaks it up. On a task: takes it out |
| `edit GROUP [--task] [--model] [--effort]` | As for a task. `--source`, `--after` and `--stack` are refused: they belong to its tasks |
| `run`, `retry`, `order` | Take a group's name like a task's. For a task in a group they refuse, and name the group |
| `list` | Shows a group with its tasks, and "in the group …" at each of these |
| `remove GROUP` | Refused: "break it up first" |

`add` stays as it is, so a task is queued first and grouped after. `--after` with a group's name is refused, and names its tasks:
a task waits for the one it needs.

### In the queue skill

- "Queue these three as one PR", or "group them", means: `add` each, then `group`, all in one shell command. Then no task
  starts in between. If one did, `group` refuses and says which, and the skill tells the user.
- It groups only when the user says so, and doesn't suggest it. It passes on the warnings that `group` gives.
- "One task is one PR" gets "unless the user groups them".

## What can be in a group

**Refused, because it can't run:**

- tasks of two repos. One worker has one worktree, and one PR is in one repo
- a task that runs or is paused, since it has a session of its own, or that waits for you after a problem. "Try again" or an
  edit brings it back in line first
- a circle: a task in the group waits for one outside it, and that one waits for a task in the group. The refusal says
  to add the one between them

**Allowed, with a warning.** The words are in the mockup:

| Warned when | Because |
|---|---|
| A task waits for something | The whole group waits with it |
| A task works on a PR that is there already | It ends with one more PR to check |
| A spec or research is with a build | Merging approves the one and ships the other |
| There are more than four tasks | The longest run so far took 51 minutes, and a run gets 4 hours |
| Only some are led by Fable | The whole group then counts towards the weekly Fable limit |

### By type of task

In terms of the [task types](2026-12-31-task-types-design.md):

| Together | One PR? |
|---|---|
| `build` with `build` or `custom` | Yes. This is what groups are for |
| Phases of one spec | Yes. In a group a phase doesn't wait for the merge of the one before it. You then review them as one, which the phases were meant to avoid |
| `spec` with `spec`, `research` with `research` or `spec` | Yes. Each has its own file, decisions and next step. Merging approves all of them |
| `spec` or `research` with `build` | Yes, with the warning |
| The spec of an idea with its own build | Never starts: the build waits for a spec on `main` that only the group would make. You approve in between, as today |
| `review` with anything | Its fixes go to the PR it names, and its section says so. The others share the group's PR. If a group has only reviews, it opens no PR |

The two specs fit together like this, whichever is built first:

- **Each task's brief for its type** goes in with that task. A type that comes twice is there once.
- **The check whether a result fits its type** looks at that task's commits, not at the whole PR. Else no research would
  fit in a group.
- **"Spec this" and "Build this"** work per task: each section has its own `file`, `phases` and `decisions`.
- **Until types exist**, a task with a PR's link in its sources counts as a review, for the warning only. For specs
  there is no warning.

## How it meets the rest

### `after` and `stack`

- **Inside the group**, `after` only sets the order. It doesn't wait for a merge. If the order you drag breaks it, the
  one that is needed goes first, and the page says so.
- **Into the group**: it waits until everything that its tasks wait for outside the group is there. The same goes for their
  sources.
- **Out of the group**: a task that waits for one of its tasks waits for the group's PR, as for any PR. If that one was left
  out, it goes on waiting.
- **Starting from an open PR**: only if all its tasks that wait for an open PR have `stack`. If they wait for several
  PRs, it starts from the one that holds the others, as today, or else waits. A group counts as one of the three PRs
  that may be stacked.

### Order

A group is one place in line. `order.json` holds its name instead of its tasks' names. Without an order of yours, it counts as
queued when its oldest task was, so grouping doesn't send tasks to the back.

### Pausing and going on

One session, so it pauses and goes on as a task does. Two things weigh more:

- **It pauses only when the agents it started are done.** With an agent for each task that can be a whole task: the longest agent so far ran
  43 minutes. The button already says "at its next step", and the group's screen adds "once this task is done".
- **After more than an hour, the whole session is read again.** For 200,000 tokens that is $1.60 at API prices, once for
  each pause.

### Time

`worker_hours` stays 4 hours for the whole group, not for each task. It is there to end a worker that hangs, and a
hanging group of five would hold up the queue for 20. Runs took 13 to 51 minutes, half of them under 26. If a
group runs out of time, that is a failed attempt, and the next one finds the finished tasks on the branch.

### The runaway stop

The same $20 within 10 minutes, for the whole session. Tasks one after another use no more per minute than one task: the most
so far was $4.80. The group then waits for "Try again" as a whole.

### Attempts

- A group has its own, 2 as a task. It fails or not as a whole, and counts once for "two failures in a row".
- The next attempt gets the earlier branch, and which tasks have commits there, by their first lines. It checks them and
  goes on with the rest.
- Out of attempts, it is "Failed", with "Try again", "Edit" and "Break up". After that its tasks start without a failed
  attempt, since none of them was tried alone.

### Results that wait for your review

A group counts as one, because the count goes by PR. In a repo without a remote it goes by branch, which is new: today
each task counts there. A grouped review counts as its own PR does today.

**This makes the limit weaker.** Two groups of four are two results, but eight tasks to check. It isn't changed here: the
number of PRs is what you wanted less of.

## What comes back

### The report

A worker of a group gets its own report form. `branch`, `checks`, `split` and `noticed` are for the whole run. `tasks`
has one section for each task, and since the form names them, none can be missing:

`status`, `built`, `changes`, `commits`, `decisions`, `left`, `question`, and `pr` and `branch` if they aren't the
group's. A blocked task says in `built` that nothing of it is there.

Autopilot checks one thing: that a done task has at least one of its commits on the branch. If not, an amber line in
its section says so. The status stays.

### Each task afterwards

| Its section says | Its file | On the page |
|---|---|---|
| done | Goes to `finished/` | In the group's row and screen |
| partly done | Stays in the queue | Also a row of its own in "Needs you", as today |
| blocked | Stays in the queue | Also a row of its own in "Needs you", with its question |
| blocked, and it runs after another that isn't done | Stays in the queue, as if it had not run | Back in line, waiting for that one |

**The group ends with its first report.** Its file goes to `finished/`, whatever the report says. A task that was left out is
on its own from then on, and can be grouped again.

**A partly done task that you try again** waits until the group's PR is merged or closed, since part of its work is in
there. With `stack` it starts from that PR.

### On the page

- **One row for each PR**, not for each task, in "Needs you" and "Recently done". Two kinds of row come from one group:
  the PR to review, and each task with a question.
- **The group's screen** has one "Merge", then a section for each task that unfolds, with its commits as links to GitHub.
  Checks and run details are below, once.
- The address of a done task opens the group's screen.
- **A night** shows the run as one row. The counts at the top count tasks, so "One question, three done" stays true.
- **Run details** have the cost for the whole run, as "$7.40 for 3 tasks". It isn't split: when one session does them all,
  what each cost can't be told.
- **The notification** says "Dark mode, and 2 more: 2 done, 1 question".

### Merging

"Merge" asks GitHub which ways the repo allows, and for a group takes the first of: a merge commit, a rebase, a squash. The
first two keep one commit or more for each task on `main`. The page says beforehand which it will be, and warns when it is
a squash: then you can't take back one task on its own.

- A rebase isn't possible when the branch has merge commits that don't fit, such as after an update from a PR below
  it. Then it is a squash, with the warning.
- Even with a commit of its own, taking back a task can conflict, if a later one changed lines next to it. In the trial
  that was so for the first task of each group.

**If you don't want one of the tasks**, "Ask for its removal" opens "Add a task" with the PR's link and the commits to
revert. That is the review task that exists today, with the text written for you.

## Acceptance checks

With the tests' stand-ins and throwaway repos:

- [ ] Given three ready tasks of one repo, when they are grouped on the page or with `group`, then their files are the same
      as before, there is one row in the place of the first, and `watch` starts one worker, whose brief has all three in
      order.
- [ ] Given tasks of two repos, a running or paused one, one that is stuck, or a circle, then `group` refuses with the
      reason, and nothing is written.
- [ ] Given each row of the warnings table, then the warning shows on the page and in the answer of `group`, and the
      group is made.
- [ ] Given a report with one done, one partly done and one blocked, then there is one PR to merge, two rows of their
      own in "Needs you", one file in `finished/` besides the group's, and a task that runs after the done one starts once the PR is merged.
- [ ] Given a blocked task and one in the group that runs after it, then the second is back in line with its attempts
      unused.
- [ ] Given a group where all are blocked, then there are only questions, and nothing counts as waiting for your review.
- [ ] Given a group paused by usage, then it goes on in the same session. Given one that you paused, then it waits.
- [ ] Given a group that fails after its first task was committed and pushed, then the second attempt's brief names the branch. After
      the second failure, "Break up" gives three tasks that can start.
- [ ] Given a task in the group that is edited after a failed attempt, then the group has its attempts back.
- [ ] Given a group stacked on an open PR, and a task stacked on the group, then `catch_up` updates each PR once, and
      the merge of the lower one, by rebase too, leaves the upper one with only its own changes.
- [ ] Given a group in a repo that allows merge commits, one that allows only rebase and squash, and one that only squashes,
      then the first two leave the commits on `main`, and the last warns first.
- [ ] Given a group and one open result in a repo with a limit of two, then a third task waits. The same without a remote.
- [ ] Given a queue without groups from before the update, then every state, version and screen is as before.
- [ ] Live, in a throwaway repo with a real worker: three small tasks, one of which can't be done without an answer.
      The branch has nothing of that one, and every other has its own commits.
- [ ] In a browser: every screen and state of the mockup, by mouse and by keyboard only, at 375 and 1280 px, dark and
      light. The ticks stay while the page refreshes.

**Verify with:** `python3 tests/test_autopilot.py`, then the live and browser checks by hand.

## Phases

1. **A group from the terminal and the skill, and its result on the page.** The file, `group` and `ungroup`, the brief,
   the report, the ledger with `cost`, all of "How it meets the rest", one row for each PR, the sections, and merging that keeps the
   commits. Useful alone: "queue these three as one PR" works.
2. **Making and changing it on the page**: ticking, the bar with its warnings, the group's screen with dragging, "Take
   out", "Edit" and "Break up". Phase 1 shows a group's screen with only "Run now" and "Break up".
3. **"Ask for its removal"**, once you have wanted it.

**Between 1 and 3, look at the cost.** After five groups, compare the `cost` per task with that of tasks on their own. If
groups cost more, they are still fewer PRs. You then know the price.

## Out of scope

Groups that autopilot suggests. Tasks of a group at the same time. More than one PR from a group's own work. Splitting
the cost by task. Progress per task while it runs, which the [session view](2026-12-31-session-view-design.md) can show
later. A group that lasts, such as "everything about the menu". Another limit for results that wait for your review.

## Decided already

By you: you pick the tasks, autopilot warns at most, one PR with at least one commit for each task, one report with a section
for each, and a blocked task goes back while the others ship.

From how the code works:

- **An update meets the old version still running.** An old `watch` calls `group` an unknown field, so the group waits, but
  its tasks look free to it for the seconds until it has started again. If it starts one in that time, the group waits
  for that task to end and then goes on without it.
- **`task` stays required** in every file that has no `group`.
- **The [decision cards](https://github.com/melkodary/autopilot/pull/7)**, a draft too, send changes to the session of
  a PR. For a group that is one session for all its tasks' decisions, which fits as it is.

## Agent may decide

Wording, names in the code, how the version of a group is worked out, and where the warnings are made, as long as the page
and the command give the same ones.

## Needs

Nothing new.

## What was looked at

**Tried with real workers** (Claude Code 2.1.358, throwaway copies without a remote):

- The trial above. All three groups finished all tasks, each with a commit of its own.
- Taking back one task: `git revert` of each task's commit on the three branches. Six of nine went through. The first
  task conflicted each time, because the others had changed lines next to it.
- A group of four tiny tasks with the brief above. One lacked an answer and one built on that. Both came back as
  blocked, with nothing of them on the branch. The other two had a commit each, whose first line began with the task's name.
- The report form with one section for each task's name. All four workers filled it in.

**Not tried:** pausing a group, a group with a remote and a PR, a review inside a group, and tasks of the usual size.

**Read in this Mac's transcripts**, only sizes and times. A worker starts at 25,000 to 27,000 tokens and was at 57,000 to 176,000
by its sixth request. 20 of 20 agents began without their parent's cache.

**From Claude Code's documentation**, read on 31 December 2026:

- A fresh agent doesn't read its parent's cache, and a fork does ([prompt caching](https://code.claude.com/docs/en/prompt-caching)).
  A session keeps its cache for an hour, an agent for five minutes.
- An agent's worktree starts from the repo's default branch, or from the parent's commit with `worktree.baseRef`.
  It can't be set for each call ([worktrees](https://code.claude.com/docs/en/worktrees)).
- Agent teams don't start with `claude -p` ([agent teams](https://code.claude.com/docs/en/agent-teams)).
- An agent in the background is ended 10 minutes after the last turn of a `claude -p` session
  ([headless](https://code.claude.com/docs/en/headless)). So the brief says to wait for each agent.
