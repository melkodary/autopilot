# How autopilot works

What it does by itself, and why a task may wait, pause or stop. The [README](../README.md) has the setup and the
commands. The numbers here are the defaults. Most are settings: “Limits and defaults” in the page’s menu changes
them, and what is on or off is switched under “Features”, where a switch works at once.

## What to queue

Each task has a type, which says what you get back. The page shows it as a tag.

| Type | You give | You get |
|---|---|---|
| `research` | A question | A PR that adds one file in `docs/research/`: what was found, and where |
| `spec` | A clear idea, or research you approved | A PR with a spec file, and mockups if it has a screen |
| `build` | A spec you approved, in the sources | A PR with the working change |
| `review` | The link of an open PR, in the sources | Fixes pushed to that PR's own branch |
| `custom` | Anything else | What the task says |

- `add --type` is required. The text can be left out for a build, a review and a spec with sources.
- A spec can be in the repo's own format or from [template.md](../skills/write-spec/template.md). It is built only
  when you queue that too. How ideas and specs look, and where they live, is up to each repo.
- A task file from before there were types has none. It runs as a `custom` one, and nothing rewrites it.
- When a worker says it is done, autopilot looks once at the files the PR changes. If they don't fit the type, such as a
  research task that also changed code, the task is still done, and the page says what is off beside "Merge".
- The build that finishes a spec also deletes it and its mockups, in the same PR, and its report says so. Git history keeps them. A
  spec with something left to build stays, and a repo with its own way to archive specs keeps that.
- Merged research and specs offer [their next step](#from-research-to-a-spec-to-a-build).
- A `custom` task that ends with no PR and no commits has only its report. It waits under "Needs you" as "To read" until
  you press "Got it". Tasks that run after it don't wait for that.

## Ready-made tasks

A text that you queue again and again, such as a check of the dependencies, can be a file. The overview then has a button for it under "Ready-made",
which queues it for the repo you chose there. "Ready-made" in the menu has them all, to queue, adjust, edit, remove and make them.

- **The files**: the examples are in [`ready-made/`](../ready-made), and yours go in `local/ready-made/`, one `.toml` file for each. Yours counts where both folders have
  the same file name. The page writes them, and you can also do it by hand, under any name but `new.toml`:

  ```toml
  name = "Dependency check"               # at most 40 characters
  gives = "One PR with the safe updates"  # optional: what the button says you get, at most 60
  type = "custom"                         # or research, or spec
  task = """
  Check what this repo depends on…"""
  sources = []                            # optional

  [orchestrator]                          # optional, and so is each of the two
  effort = "medium"
  ```

- **Changing them**, at `/ready`. An example that you edit gets a file of yours, so a later version's text doesn't reach it. A new name doesn't rename the file, and saving drops the comments in it. If the file was
  changed elsewhere since you began, saving is refused and what you typed stays.
- **"Adjust first"** opens "Add a task", filled in for this one time. What comes of it is an ordinary task without `ready_made`, so "Last ran" doesn't count it. The other way round,
  "Keep this as a ready-made task" under "Add a task" makes a new one of what you typed there.
- **Removing** keeps the file in `local/ready-made/removed/`, where an older one of that name gets the date in its name. An example with a file there isn't shown until you
  press "Put back", or have one of your own by that file name. One of your own comes back when you move its file to the folder above.
- **One at a time for each repo**: while the last one is in the queue, runs or waits for you, its button opens it. After a merge, a close or "Got it" it says when
  it last ran, and queues again. A PR that you merged on GitHub counts as open until you open its task.
- **"Undo"** takes it back until it starts.
- **The task** is an ordinary one, with the text as it was at the press and `ready_made = "<file name>"`. Its line in the ledger has `ready_made` too, and that of
  a group `ready_mades`, by task.
- **The command**: `autopilot.py ready-made` lists them, and what is wrong with one that can't be used. `autopilot.py add --repo my-app --ready-made dependency-check` queues one. It
  also takes `--after`, `--stack`, `--no-stack`, `--model` and `--effort`.
- The dependency check installs the updates to run the repo's checks, so their install scripts run on this Mac.

## From research to a spec to a build

Merging research or a spec approves it. The page then offers the next step: "Spec this" for research, "Build this" for a spec. Nothing
is queued until you press it.

- **Where**: on the task's screen, and in the queue under "Ready to spec or build". It stays there until you press it or "Leave it",
  which moves it to "Recently done". You can still queue it from its screen after that.
- **What you want changed** is said on the [decision cards](#changing-a-decision), before or after the merge. Everything that is
  "To change" goes into the next task, which also puts it in the spec. What you left open stays as the file has it.
- **A spec with several phases** becomes one task for each phase you leave ticked. Each waits for the one before it, or starts from its PR if
  that is your default for new tasks.
- **A change that you queued as a task of its own** isn't in the next task, which waits until that one is merged. If its PR is closed, the
  change is "To change" again. So is one that the session made only after you merged the PR on GitHub.
- **Remove the queued task** and the offer is back. A build of the same file that you queued yourself counts as the next step too.
- There is no offer when the report names no file, as before there were types, or when that file isn't on `main`. After a merge on GitHub,
  open the task once, so that `main` is fetched.

## Ideas

"Ideas" in the page's menu lists every spec and research file on `main`, in every repo, that isn't built yet, whoever wrote it. The
overview says so once one has waited more than a week.

- **Where it looks**: the `.md` files in `docs/specs/` and `docs/research/`. For a repo with other folders, name them in
  `local/config.json`: `{ "name": "my-app", "specs": "docs/design", "research": ["notes", "docs/research"] }`.
- **What state a spec is in** comes from its status: the paragraph in its first 15 lines that starts with `**Status:**` or `Status:`. "Draft" or
  "not approved" is to approve, "not built" is ready to build, and anything else counts as built. So write "approved, not built".
  Without a status it is built once a build has had it as a source. Research is done once a spec task has had it as a source.
- **"Build this"** and "Spec this" queue a task with your default model and effort. Building a draft approves it, and the task says so.
  For the result of a task it is [the same offer](#from-research-to-a-spec-to-a-build), with its phases and your changes.
- **"Not now"** hides one for 14 days, and **"Leave it"** for good. "Bring it back" undoes both. A file that is moved counts as a new one.
- The repos are read through `gh` while the page is open, at most every 10 minutes. One that can't be read shows its last reading.

## Groups

Several queued tasks of one repo can be one group: **one worker, one PR**. Say "queue these as one PR", press "Group tasks" on the queue and tick them, or run
`python3 autopilot.py group NAME NAME`. It is for fewer PRs. It doesn't promise to use less of your plan.

- The worker does them one after another, by default each with a fresh agent on the model you set for it. The one
  that leads gets the strongest model and the highest effort of them, unless you give the group its own with `--model`.
- Each task has commits of its own, which end with `Autopilot-Task: <name>`. The tasks are merged together or not
  at all. "Merge" on the page uses a merge commit or a rebase if GitHub allows one, also where your repo's default is to squash.
  So each task's commits reach `main`. Where only a squash is possible, the page warns first.
- A task that is blocked is left out, and asks its question alone. One that needed it goes back in line. The group
  ends with that first report.
- A group is one place in line, and one result that waits for your review. The time a worker gets is for the whole
  group, as are its attempts.
- A task that works on a PR that is there already, such as a review, can't be in a group.
- The tasks can be of different types. Each is checked against its type by its own commits.
- `ungroup NAME` breaks a group up, or takes one task out. On the group's own screen you can
  also drag its tasks into another order, add one, and change its text, model and effort.

## The workers

- Each follows [this brief](../agents/worker.md), with the [rules of its task's type](../agents/types), in its own
  worktree and branch, and chooses its own agents.
- They can't merge or push to `main`: [guard.py](../agents/guard.py) refuses it, for workers only. It catches mistakes. It is not a sandbox.
  It also refuses releases, and starting a workflow. A repo's own settings can't switch it off.
- If a PR that the task names is from a fork or another repo, or can't be read, only your own Claude settings are loaded, not those of the repo.
  Claude Code would else run the hooks of a branch that the worker checks out.
- They get none of your connectors (Drive, 1Password and so on). They can open public pages and what `gh` can reach.
- The Mac must be awake with its lid open. On power, a running task keeps it awake.

## When a task starts

With the switch on, the next task starts once nothing else runs, also none that you started, and all of this holds:

- **You are away**: you haven't used Claude Code on this Mac for 30 minutes. It reads the times in Claude Code's
  transcripts, [not what was said](#what-it-reads-of-your-sessions). You can also let tasks start while you work.
- **Your usage is under the marks for starting**: 70% of the 5-hour limit and 80% of the weekly one. Tasks led by
  Fable also wait at 80% of the weekly Fable limit. That mark is only in `local/config.json`, as
  `stop_at_fable_weekly_percent`. [Without a plan](#without-a-claude-plan), none of this is looked at.
- **Its sources are on `main`**, on GitHub if the repo has a remote. This is about files. A link never makes a task wait.
- **The tasks in its `after` are done and merged**, or it may [start from their open PR](#stacked-prs).
- **Fewer than two results in its repo wait for your review.** Without a PR, a branch counts as merged once
  `main` has its changes, also after a squash. If one keeps counting as waiting, delete the branch.

The page says what it waits for, and counts down the minutes until you count as away. Switching autopilot off lets the
running tasks finish.

**Order.** Paused tasks go on first, then [changes you sent](#changing-a-decision) and [conflicts to resolve](#resolving-conflicts). Then come the tasks you put in order, which `local/queue/order.json` keeps. For the rest,
it finishes the repos it began that day, then goes to the one left longest.

**"Run now"** ignores the switch, whether you are away, the marks for starting and the results that wait for your review. It doesn't ignore
the marks for pausing, or what the task waits for.

It also starts a task next to those that run, as many as you press. Nothing starts by itself until all of them have ended or are
paused. Expect this of several at once:

- **Your plan is used up faster**, and they reach the marks for pausing sooner.
- **They share this Mac**: ports, the simulator, memory and processor. Two in one repo have a worktree and a branch each, but their
  PRs may conflict. Each worker is told to use its own port and simulator.
- **Two on the same PR** never run at once: the second is refused.
- **Right after an update** a second one may be refused, until the task that runs has ended.

## Pausing

A running task pauses when:

- your usage reaches 85% of the 5-hour limit or 90% of the weekly one, or can't be read (see below). This also holds for a task you ran yourself.
  Several that run at once all pause, and then go on one after the other, the first that paused at the front.
- you are back, and at the last hour's rate the 5-hour limit would run out before it resets. This holds only for a task
  that autopilot started, and you can switch it off. One that you start next to it raises that rate.
- you press Pause.

When a usage reading fails, `local/usage.log` says why, and it is read again a minute later. A running task pauses
only after three failures in a row, and only if the last reading is over 30 minutes old or was within 10% of a pause
mark. Autopilot does not start a task by itself without a reading; one you run yourself does start.

It pauses at its next step, once the agents and commands it started are done, so it can take ten minutes or more.

A paused task goes on by itself, in the same session, once a task may start again. One that you paused waits
until you run it. Until then you can only run or remove it. A pause isn't a failure, and doesn't count towards the
longest a task may work. One that hits a usage limit as it goes on stays paused, with its session. If the session is
lost, the task starts again on its branch.

**"Stop now"** ends a running task and everything it started, mostly within seconds. While your usage is being read it can take a minute. A step in the middle and agents at work are lost, and so is a
report it hasn't handed back yet. Its commits and files stay. It then waits for you as after "Pause", and is told that it was cut off when it goes on.

## Telling a running task something

"Tell it", in the panel of a running task, sends its worker a note of up to 2,000 characters.

- **"At its next step"**: the worker reads it before its next step, and goes on without stopping. Its subagents don't get it.
- **"Pause first"**: it pauses at its next step, and reads the note when you run it again.
- **While it only waits for its agents it reads nothing.** The page says "not read yet" until it has, and you can take the note back until then. A new
  note takes the place of one that waits.
- **A note that was never read** is removed when the run ends, unless the task is paused.

## Stopping what uses too much too fast

A session that uses $20 of tokens at API prices within 10 minutes is stopped, with its subagents. This is
meant for a session that starts far too many agents, not for budgeting: many sessions that each stay under
it are not stopped, also not several tasks that run at once. It looks every 15 seconds, and requests that are under way still finish.

- **A task's worker** is ended, and the task waits until you try it again. What it committed stays.
- **Your own session**, in the app or a terminal on this Mac, ends at its next step and waits for you. That needs autopilot
  and its hook switched on. Without the hook you only get a notification. To let it go on, press
  "Let it go on" on the page or run `python3 autopilot.py let-go`, then tell the session to continue. One that you leave is
  forgotten after a week.

The page shows how close each session is. The limit is a setting, and a worker that runs already keeps the one it started with.

- **"Brake" at the side** is one line until a session is at 60% of the limit. Then it has two: those that were stopped first, then those that used the most.
  "Room to run" lists each session that used something in the last 10 minutes, and a running task that is close says so on its screen.
- **The Brake screen** has a line for each session of the last hour: what it used in the 10 minutes before each moment. So a line falls by
  itself 10 minutes after the use. A red cross is where one was stopped.
- **What counts begins anew** when changes are sent to a task, when one that ended goes on in its session, when its run ended, and when your session was stopped or let go on. A paused task that
  goes on counts from its beginning.
- **While autopilot isn't running**, your own sessions aren't shown, because nothing would stop them. One that is stopped already still is.
- Dollars are rounded down.

"Statistics" in the page's menu shows how often that happens, so you can tell whether the limit is right.

- **A dot for each session** of the last 30 days, at the day and the height of the most it used in any 10 minutes, counted as above. A red cross
  is one that was stopped. A dot above the limit without a cross went over and wasn't stopped, such as while the hook was off.
- **Under it** are all that were stopped, with what came of each, and the three that came closest.
- **It is read once the screen is opened**, in the background, which takes some seconds the first time after the page started. The highest
  10 minutes of each session are kept, because Claude Code deletes sessions. A kept dot only goes up.
- A stop of your own session from before autopilot wrote them down has no cross. Above "nine in ten" the dollars are rounded up.

**When a worker's use can't be read**, the brake can't hold. So a worker that has worked for 10 minutes without one request whose tokens
could be read is stopped, and counts as failed. One readable request is enough for the rest of the run. A paused task that goes on with the step it
paused at has 30 minutes. Your own sessions have no such check.

## Without a Claude plan

If you pay per use, or go through an AI gateway, switch "Follow my Claude plan's limits" off under “Features”. Then `claude /usage` is never
asked, and no percentage makes a task wait or pause. Waiting until you are away, the brake, the longest time and the hour's wait after a task hit a usage
limit stay. A task that runs already keeps the setting it started with.

For a gateway:

- Put `ANTHROPIC_BASE_URL` and the key under `env` in `~/.claude/settings.json`. Variables from your shell don't reach autopilot once macOS runs it.
- If it has model names of its own, set `ANTHROPIC_DEFAULT_OPUS_MODEL` and the like there too. Tasks go on saying `opus`.
- Give what those models cost in `local/config.json`, in dollars per million tokens: input, written to the cache for 5 minutes, for an hour, read from
  it, output. Such as `"prices": {"corp/big-one": [4, 5, 8, 0.2, 20]}`. The first name that is part of the model's name counts, before the built-in prices.
  One that isn't five numbers above 0 is passed over, and a model that no name fits counts as the dearest.
- It has to pass on how many tokens each request used. Without that, every worker is stopped after 10 minutes, as above.

## When something goes wrong

- **A task fails twice**: it waits for you. `attempts` in `local/config.json` sets how often it may try. Hitting
  a usage limit, stopping the run or pausing it doesn't count as a failure.
- **Two failures in a row, or three usage limits in a row**: autopilot stops starting tasks, and tells you. Its switch on
  the page, or `python3 autopilot.py go-on`, starts it again. Tasks that ran at the same time count as one: after a failure or
  a limit, only a task that began later says anything new, whether it ends well or not.
- **A task has a question**: answer it where it is asked, by pressing what it advises or with "Answer…". Its session gets the answer, and goes on
  when it is next. Once that can't go on, add your answer to the task with Edit.
- **"Go on from there"** lets a task that failed, was partly done, was stopped for using too much or has a question go on in the same session and
  branch. It is told how its last run ended, which of its agents were cut off and how many commits it has, and you can change that text. Going on
  reads the whole session again first, and the page says about how much that costs at API prices. It gets one attempt: if it fails again, it waits for you. If it is
  ended from outside, it goes on in that session once more.
- **It starts over instead** if Claude Code doesn't have the session any more, its worktree or branch is gone, or its PR was merged or closed.
  The page says which. A group always starts over.
- **A fresh start**: "Try again", "Start over" or editing the task gives it one. It is told which branches hold earlier work, how the last run ended, and what you
  added. Changing what is in its sources, such as its spec, doesn't give it one.
- **"Tries"** at the side of a task lists its runs: how each ended and why, how long it took, what it cost, and whether it went on in the session before it.
- **A partly done task** doesn't release the tasks that wait for it. Take it out of their `after` if what it
  built is enough.

## Stacked PRs

With "Start before it is merged" (`stack`), a task starts from the open PR of the task before it, in the same
repo, once that is done. Its own PR goes into that PR's branch, so it shows only its own changes. A stack
counts as one result waiting for your review, and is at most three PRs high.

Once two or more of them wait for you, they are together under "Needs you", in the order they are merged, and [one button merges
them](#merging-a-stack). Each says what it is built on, and its own screen has a panel with the whole stack. If two are built on the
same PR, the one that finished first is in the stack, and the other is on its own.

You can also merge them one by one, from the bottom up. When the lower PR changes or is merged, autopilot merges that into the ones above it and
points them at `main`: every five minutes while its switch is on, else when you run a task yourself. The
page says when to wait before merging the next one. [Conflicts are left to you](#resolving-conflicts). To change what a worker decided, [send the change to its session](#changing-a-decision). For
anything else in a PR, queue a new task that links it.

## Changing a decision

A worker decides what its task left open. On a finished task, "Go through them" shows those decisions one by one:

- **"Keep it"** goes on to the next open one. **"Do it the other way"** takes the other choice the worker named. Reports from before
  this have no other choice to take.
- **"Or talk to it"** has one field: ask, or say how you want it. "Send" or Enter sends it to a copy of the session that made the PR,
  and Shift with Enter makes a new line. The copy can only read files, so nothing changes until you send your changes. You can go on
  meanwhile: the side says "Answer" when it is there. Some quick questions are above the field while the decision is open.
- **A question gets an answer**, and the decision stays as it was. If the answer suggests a change, "Do what it suggests" takes it.
- **A request is "Taken as your choice"**: the decision is marked to change, to the session's wording of it, also if you had marked it
  before. "I was only asking" opens it again. In doubt it counts as a question.
- **Where nothing can be asked**, your own words can still be marked: with "Do it like this" once Claude Code has deleted the session,
  or with the link of that name under a refusal.
- **"What you want changed"** lists the changes. They all go to the session that made the PR, which adds them to it. "Make them now" is
  like "Run now", also next to other tasks. "Queue them" waits like any task, but goes before new ones and doesn't wait for your reviews.
- **While they wait, are made or are paused**, the PR can't be merged here and the decisions can only be read. "Take them back" keeps
  your marks and words.
- **What comes back** is a new report on the whole PR. Each change says how it is now, or why it wasn't made. New decisions come
  at the end.
- **If it fails**, the task stays done, with its first report. A usage limit or a stop isn't a failure: it goes on by itself.
- **Once research or a spec is merged**, the changes go into [its next step](#from-research-to-a-spec-to-a-build).
- **"Queue as a new task"** is there instead when the session can't go on: Claude Code deleted it, its branch is gone, or the PR is
  merged or closed. It fills in the form, and nothing is queued until you add it. A worktree that is gone is made again.
- **"Merge" asks first** while changes to that PR aren't sent, or are in a new task that isn't done.

A decision you leave open stays as it is.

**What a message costs.** The first one reads the whole session again, and the ⓘ beside "Or talk to it" says about how much that is
at API prices. More within an hour cost a few cents, because the same copy answers them. After changes were made, the next one needs
a new copy.

- It is answered while a task runs too, and also over the marks for starting. Over a mark for pausing, or when your usage can't be read, it isn't sent.
- Questions are answered one at a time. One ends after 5 minutes, or when you press "Stop" or send changes. "Ask again" asks it once more.
- What you asked about a change goes along with it, to the session or into the new task.
- Once Claude Code has deleted the session, after 30 days by default, it can't be asked any more. What was said stays.

## Resolving conflicts

When a finished task's PR conflicts with `main`, or with the PR it is built on, "Resolve conflicts" is there instead of "Merge".
Nothing resolves one until you press it. The session that made the PR then goes on, in the same worktree, branch and PR:

- **It merges the other side into its branch.** It never rebases, and only adds commits. Before that it reads what changed there, and why.
- **The report says how each conflict was resolved**, under "Conflicts".
- **Where the two sides want opposite things, it asks you.** Then nothing is merged or pushed. Say which way you want it above
  "Resolve conflicts", and press that again.
- **"Resolve conflicts" is like "Run now"**, and "Queue it" waits its turn like changes you sent. Until it is done the PR can't be merged here,
  and the decisions can only be read. Changes you marked but didn't send stay as they are.
- **It reads the whole session again first.** The page says about how much that costs at API prices. A new task may cost less, but doesn't
  know why the first one did what it did.
- **If it fails**, the task stays done, and you can press it again. What you answered is filled in, also after you took it back.
- **If the session can't go on**, such as when Claude Code deleted it, queue a task that links the PR.

Once a lower PR was squashed, GitHub may see a conflict where there is none. The page then says that autopilot merges it by itself.

## Merging from the page

"Merge" uses the repo's default way to merge on GitHub ([a group](#groups) has its own), and only for the commit the page showed. Failed or
running checks are a warning, so set a rule on GitHub if they must block.

Then `main` is pulled in your checkout. That only moves it forward: your own edits and the branch you are on stay. If it
can't be done, the page says why. A PR you merge on GitHub itself is not pulled.

### Merging a stack

"Merge all 3" and "Merge these 2" merge a PR with the open ones it is built on, in one go, and pull `main` once. Each
stays its own commit on `main`. The button goes up to where they can be merged: a draft, a conflict, or one without the latest of
the PR below holds back those above it too.

- **GitHub's stacks do it.** Autopilot makes the stack when you press the button, with just the PRs that are merged then, as GitHub may
  rewrite the branches of those that stay in one. What is left of the stack is undone after it.
- **If something was pushed** since the page read the PRs, to any of them, nothing is merged.
- **If GitHub refuses the stack**, the page says why, and the button is for the lowest one only. That holds until one of the PRs or
  `main` changes, and for an hour at most. GitHub wants a linear history, so a merge to `main` in between may be enough. Nobody has
  tried that with a real stack yet.
- **If it stops partway**, what was merged shows as merged, and the page says where it stopped. The rest is updated at once, so that you can
  try again, also while autopilot's switch is off.
- **If GitHub needs over 2 minutes**, the page says so and has no button. Until it is over, nothing is pushed to those PRs or
  sent to their sessions, and no task starts on them. Whoever
  looks next goes on with it: the page, or autopilot itself.
- **A stack you made on GitHub yourself is left alone.** Only its lowest open PR can be merged here, and only by
  you: [by itself](#merging-by-itself) it isn't.
- **With [a group](#groups) in it**, a stack is merged one by one, as a group has its own way to merge.
- **When GitHub rewrote a PR's branch**, its worktree is moved there before its session goes on. If that has changes that
  aren't committed, nothing starts, and it says so.

### Merging by itself

A task with "Merge by itself" has the tag "Auto-merge". Autopilot looks every five minutes and merges its PR without your review.

- **It waits** until the task is done, no check of CI fails or still runs, and "Merge" could merge it too. It also waits five
  minutes after the run, so that CI can begin. A repo without CI has no checks to wait for. What it waits for is on the task.
- **Only the PR of the task's own branch merges**, into `main`, and only while it is at the commit the task ended on. GitHub says which PR
  that is, and not the worker's report. It waits for you if the worker ended on another branch than autopilot made for it, after another
  push, once you sent changes or conflicts to its session, and if you made a stack with it on GitHub.
- **What the worker reports doesn't hold it back**, such as a check it didn't run or something it left for you.
- **Only while autopilot is switched on**, and not after it stopped itself.
- **Only the page switches it on**, with the "Merge by itself" button, one task at a time. A `build` or `custom` task has the button until
  its PR is merged or closed: queued, running, paused, done or [stacked](#stacked-prs). Not one in a group, and not while it makes changes
  you sent. A new text, type, source or `stack` from elsewhere than the page switches it off.
- **A stacked PR waits** until the one it is built on is in `main`. The merge of `main` that autopilot then pushes to it counts as the
  task's own work, and CI gets five minutes to begin again. After a push from anywhere else it waits for you.
- You get a notification, and the task says "Merged by itself". Then `main` is pulled as after "Merge".

## The page

- It works on this Mac only, for your own user, and loads its two fonts from Google.
- Every screen has its own address, such as `/queue/one-dark`. Escape goes one level up, and left and right go to the one before and after
  it in the list at the side.
- "Find or do anything" at the top, or ⌘K or Ctrl+K, finds a task in the queue or done in the last nights, a screen or a switch by the words
  you type, and does what the buttons do. It starts with what the open task, or the row with the focus, offers. Nothing is sent that a button
  wouldn't send, and "Stop now" asks first there.
- With no field in focus, J and K move between rows, G opens the first task that needs you, 1 and 2 choose on a decision, Z does what the newest
  "Undo" does, and ? lists the keys. "Keys for actions" under "Features" switches these off; ⌘K works either way.
- The bell at the top counts what happened since you last opened it: how tasks, groups and changes you sent ended or paused, when autopilot stopped itself, and
  what the brake said of your own sessions. Each has one row, for the latest of it, and a task that runs again has none until that ends. A pause by you has none either. It goes as far back as the nights do.
- "Activity" at the top lists what the buttons of this page did, and where each is now, such as at work, needs you, or a note that was read.
  It is kept in this browser for a day, at most 50 lines, so it has nothing of another browser or of `autopilot.py`.
- "Undo", there and in the line at the bottom, is offered for 10 minutes for removing a queued task, a pause, "Merge by itself", a new
  order of the queue, a new group and a note that wasn't read. A new order and a note have it only on the newest one. A task that is put
  back is at the end of the line, and has lost its tie to the decision it came from.
- A build that is queued, running or paused shows its “Phases”: the table of agents in its spec on `main`, in [the form of
  write-spec](../skills/write-spec/SKILL.md#the-agents), with the model and effort of each. It only shows the plan: the
  lead may divide the work otherwise. A build in a group shows none.
- "View mockup" on a task opens the `.html` files that its PR adds or changes under a `mockups/` folder, also after the merge.
  They come from git or GitHub, and nothing is checked out. A mockup runs in a sandbox: it can't use the page's buttons
  or read its data. It also can't store anything, ask with the browser's own dialogs, or load files that lie beside it.
  Once you click in it, it gets the keys, so Escape no longer closes it. "Close" does.
- What you type or change stays until you send or discard it, but not when the tab is closed or reloaded.
- It reads your usage from `claude /usage`, and shows what the last run saved when it can't. With your plan's limits switched off it shows none.
- It starts again by itself when its Python files change, once the requests it is answering are done, or after a minute.
  Until you refresh, an open tab keeps the old version and says that there is a new one.
- Run details, on a night's task and on the same task in the queue ("Details" while it runs), show the cost, the subagents and why the work was split that way. The cost is what the API would charge, not a bill. The reason for the split is the worker's own account. All
  of it stays when Claude Code deletes the session, because autopilot saves the numbers when a run ends. "About" means that autopilot
  counted the cost itself, as for a run that was killed, and "At least" that Claude Code didn't know every price. The page keeps the
  latest 14 nights, so a task that last ran before them shows none.

## Sessions

"Sessions" in the page's menu lists every session of Claude Code that is open in the folder of one of your repos, also in a worktree under it. It says
what each does now, and "Autopilot task" leads to the task of one that autopilot started. Nothing there stops or starts anything. "Adopt" makes [a task of your own](#adopting-one-of-your-own-sessions).

- **Where it comes from**: autopilot asks `claude agents --json` every 30 seconds while it runs, also with its switch off.
- **The states**: "Working", "Waits for you" when it asks for a permission or an answer, and "Idle". "Open" means that Claude Code said something else.
- **When the list is over 2 minutes old**, the states go and the screen says why, such as when autopilot isn't running.
- **Sessions in other folders** are only counted. A session you close goes from the list, and comes back when you resume it.

## Adopting one of your own sessions

"Adopt" on one of your open sessions gives it a place beside the workers' tasks: its branch, its subagents, about what it cost, and its PRs, each with "Merge".
It changes nothing in the session, nor in when a task starts or what the brake stops.

- **It is under "Adopted" in the queue** until it is over, open or closed. It is never in line, no task can run after it, and its PRs don't count towards those that wait for your review.
- **Its PRs** are those that Claude Code noted as made by the session, and the one of the branch it is on, unless that is a task's or `main`.
- **Its cost** is counted from its requests at API prices, from before you adopted it too.
- **It has no report, decisions or follow-up**, because autopilot didn't start it. If a PR has conflicts, ask the session itself, or queue a review of the PR.
- **A session in the folder of an autopilot task** can't be adopted: its branch and PR are that task's.
- **It is over** once the session has been closed for a day and the PRs it made are merged or closed, when Claude Code has no file of the session (it deletes them after a while), or when you press "Put away". It is then in the
  night of that day, under "Your own sessions", unless you put it away without a PR. While the list of sessions or GitHub can't be read, nothing ends.
- **Closing it ends nothing**: resumed, it is the same task. After `/clear` it is another session, which you can adopt too.

## What it reads of your sessions

- **Of your own sessions** it reads times, token counts, their name and their folder, to tell whether you are
  away, to stop one that uses too much and to show how close each came. For [the list](#sessions) also whether it is open and working. Of one that you [adopted](#adopting-one-of-your-own-sessions) also its branch and the links of the PRs it made. Never what was said.
- **Of a worker's session** the page also shows what it wrote and ran, when you open that task. It reads this from Claude Code's own file each time, keeps no copy and sends it nowhere. Only what a run cost, its tokens and its subagents, each with the few words the worker started it with, are
  saved in autopilot's own history.
- **Known kinds of keys are hidden** there. Others can still show, so look before you share your screen.
- **Claude Code deletes a session** after 30 days by default. Then it is gone here too. `cleanupPeriodDays` in your Claude
  settings changes that, for all your sessions.

Every task that ran has a "Session" panel with the session's ID, the way to everything it wrote and ran, and a command that opens a copy of it in Claude Code. The copy
starts in plan mode. Don't open the session of a paused task itself: autopilot couldn't go on with it.

A running task has two tabs. "Details" has everything about it in one list, with its earlier runs folded under it.

"Now", the other one, is also beside the queue, for the first running task or the one whose "Live" you pressed. It says how long the task has worked, how long
it still may, and about what its session cost so far, which can be a little low while an answer is still coming. An agent with nothing new for 5 minutes is marked.

It lags a few seconds behind. It can't tell thinking from writing, or how far a command is, and a long
command is quiet. So it says how long nothing new has come, and leaves it to you what that means.

"Everything it wrote and ran" has each text in full and a line for each step, which unfolds to what was asked and what came back: the
first 40 lines, and up to 200 KB when you ask for the rest. Subagents have a view of their own. What it thought isn't there, because
Claude Code keeps only for how long.

### What a run used

"What it used", beside "Everything it wrote and ran", is about one session with all its runs, without the time it was paused. It works while the task runs too.

- **Where the time went**: at each moment the worker is in one of seven: tests and builds, editing, reading, other commands, agents, waiting or thinking. What counts is
  its oldest open step. Without one, it is "Agents" while an agent works, and "Waiting" while only a command in the background runs. So short thoughts beside a working agent count as "Agents".
- **CPU and memory** are those of the worker and everything it started, measured every 10 seconds. 100% is one core. Memory that programs share counts more than once. "Measure CPU and memory" under “Features” turns
  it off, from the next run on.
- **A command** has the name of its first word, or of more for `npm`, `git`, `python3` and the like. Of several in one line, it is named after the part
  that makes it a test, a build or a wait for CI. Else after the first that does more than read or prepare, such as `mkdir x` or `D=$(mktemp -d)`, and else
  after the first that reads. A loop that only waits is `a loop`. The session’s screen uses these names too.
- **"Worth a look"** has fixed rules: a command failed 3 times, 10 minutes of waiting for agents or without anything new, steps that autopilot refused, agents that were cut off, and memory over 80% of what the Mac has.
- **"Against similar tasks"** is beside the middle of the last 12 sessions with the same repo, type and model that got to done, once there are 3. What you sent a session after it was done doesn't count.
- **Once Claude Code has deleted the session**, only the time, the cost, the agents and the peaks are left.

### How the page is built

It is made with React, and Vite turns its files into what the browser loads. Autopilot does that by itself, as the page starts and
whenever its files changed, such as after an update. It takes some seconds, and longer when packages have to be installed first.

- **Until the first one is built**, the address says so, and then shows the page by itself.
- **After an update**, the page before it stays until the new one is there. An open tab then offers to load it.
- **If it can't be built**, the page before it stays too, and says why. It is tried again after a minute, and at once when the files change.
  If that fails too, the packages are installed again once.
- **Without Node 22.22 or later**, there is no page, only what to do about it. Tasks run all the same.
- **Its files** are in `page/built/`, which keeps the last two builds, and its packages in `page/node_modules/`. Git ignores both, and
  without them they are made again.

## Your files

- `local/` holds your config, queue and history. Git ignores it, so back it up yourself. Only your user can open it.
- To add a repo, name it in `local/config.json`.
- Your own [ready-made tasks](#ready-made-tasks) are in `local/ready-made/`, and those you removed in `local/ready-made/removed/`.
- `~/.claude/skills` holds a link to each skill, so moving autopilot's folder means making those links again.
- Besides `/queue`, three [skills](../skills) work in any repo: `write-spec` for a spec that says who should build and review it, `docs-guardrails` for turning written
  rules into checks, and `onboard-agentic-repo` for setting a repo up for agents.
- Finished tasks move to `local/queue/finished/`, and removed ones to `local/queue/removed/`.
- The history is `local/ledger.jsonl`: one line per start, per result, per run for what it cost, per merge on the page or by itself, each time "Merge by itself" is switched on or off, per "Try again" with what you told its session, per "Got it", "Leave it", "Not now" or "Bring it back", per copy of a session that answers questions, each time you send changes or conflicts to a session, or take them back, and each time your own session was stopped or reported for using too much too fast, or let go on. A line with `"origin": "adopted"` is about a session of yours: that you adopted it, that it is over, or that one of its PRs was merged. Only what asks for those lines gets them.
- PRs known to be merged are in `local/merged.json`, so GitHub isn't asked about them again.
- The page shows the queue from what GitHub last said of each PR, in `local/seen.json` and `local/found.json`, and what git last said, in `local/git.json`. It asks GitHub about a task only when you open it. So a PR that you merge on GitHub counts as open until then, or until autopilot looks for a task to start in the same repo, which always asks GitHub.
- Your [notes to running tasks](#telling-a-running-task-something) are in `local/notes/`, and not in the history. Those that were read stay there.
- The most that each session used in any 10 minutes of the last 30 days is in `local/peaks.json`, with its name, for [Statistics](#stopping-what-uses-too-much-too-fast).
  Without it, it is made again from what Claude Code still has.
- Where the time of each ended session went is in `local/worked.json`: by kind, for each of its agents, and its 30 longest commands. The page’s server
  adds it while it is on, at once and then every 10 minutes, as Claude Code deletes a session’s files after about 30 days. Nothing removes an entry, and one isn’t replaced by one with less in it.
- What a worker took of this Mac is in `local/samples/`, one file per session, with the names of programs. Those older than 30 days are removed as a worker starts. The peaks are in the history.
- The [open sessions](#sessions) in your repos are in `local/sessions.json`, with their names and folders, and since when an adopted one is closed. Of others only the number is there.
- The last reading of the [ideas](#ideas) is in `local/ideas.json`. Without it the repos are read again.
- Removing `local/merged.json` and `local/seen.json` loses no work, but merged PRs then show as open until you open their tasks.
- What you said of each decision, your questions and the answers are in `local/decisions/`, one file per session. Nothing removes them.
- How much of the history you have seen at the bell is in `local/bell.json`, as a number of lines. Without it, everything until then counts as seen.
- Worktrees stay in the repo's `.claude/worktrees` until you remove them.

## The code

`autopilot.py` has the commands and starts everything else. Each file says at its top what it is for. In `core/`:

- **What the rest builds on**: `store.py` (what is kept in `local/`), `history.py` (what the ledger says
  of each run, task and follow-up), `settings.py`, `shell.py` (git and gh), `say.py` (wording)
- **The agent**: `agent.py` (what autopilot needs of an agent's command line, with what every agent must have), `claude.py` (Claude Code's commands, answers and
  settings) and `transcript.py` (its files of a session). Nothing else in `core/` knows how Claude Code looks
- **What it reads**: `taskfile.py` (also the types and their rules), `plan.py` (the agents a spec names), `github.py`, `owner.py` (whether you are working), `usage.py` (your plan), `sessions.py` (what is open now), `meter.py` (what sessions used, and the prices)
- **The queue**: `look.py` (what each task waits for), `tasks.py` (its commands, and what runs next), `groups.py` (what a
  group's run hands back), `readymade.py` (the ready-made tasks, and where each is for a repo)
- **PRs**: `stacking.py`, `merging.py`, `together.py` (a stack in one go), `stacks.py` (GitHub's calls for that), `auto_merge.py` (merges the tasks that you don't want to review)
- **What comes after merged research and specs**: `onward.py`, and `ideas.py` for all those on `main` that nobody built
- **What you said of a worker's decisions**: `decisions.py` (marks, sending and taking back, also of conflicts to resolve), `follow_up.py` (going on in the same session),
  `asking.py` (questions to a copy of it)
- **Your own sessions as tasks**: `adopted.py`, and `abilities.py` (what a task can do on the page, also a worker's)
- **A run**: `worker.py`, `kinds.py` (what differs between a new task, one that goes on and a follow-up), `fits.py` (whether the result fits its type), `again.py` (what a session is told that goes on after its run ended), `pausing.py`, `brake.py` (stops what uses too much too fast), `costs.py` (saves what a run cost), `sampling.py` (measures its CPU and memory)
- **What keeps running**: `always.py`, `restart.py` (starts it again when its files change)

In `page/`, `building.py` builds the page, `ui.py` serves it, `data.py` has the answers to what it asks for, and `actions.py` is what its
buttons do. The answers come from `nights.py` (what ran, with `spent.py` for how its cost is worded), `queued.py` (the queue and
its form), `cards.py` (what needs you, and what was done), `tries.py` (the runs of each task), `mockups.py` (the mockups in a PR), `session.py` (what a worker does now, with `hide.py` for what must not show), `used.py` (what it used, which `screens/used/` draws), `worked.py` (what is kept of where each session's time went), `climbs.py` (how close each session is to the brake, which `screens/brake/` draws) and
`peaks.py` (how close they came in the last 30 days, which `screens/stats/` draws). `bell.py` has what happened since you last looked. `common.py` has what these share. `peer.py` tells whether you are the one who asks.

`page/src/` runs in the browser: `screens/` has a folder for each screen, `parts/` what several of them show, `shell/` the menu and the top bar, and `api/` what it asks the server.
