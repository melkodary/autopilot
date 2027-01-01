# Go on in the same session

**Status:** approved by the owner on 1 January 2027, with the assumptions as written. Not built yet. Open the [mockup](mockups/2027-01-01-control.html#failed) in a browser: its screen 2 is
this spec, with the "Needs you" rows of screen 1. Everything in it is invented. Where the two differ, this spec is right, and
[what the mockup shows that this leaves out](#not-in-this-spec) is listed.

In the owner's words: "a failed task (due to agent review was killed) then its possible to reque using same session with the
details of what happened so they are alligned." Today "Try again" starts a new session in a new worktree, which is told only
the names of the earlier branches. A question is answered by editing the task, which starts over too.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `opus` | `medium` | It adds a kind of run beside three that are there. A mistake resumes the wrong session, or starts a task again and again |
| All of it | Review: what starts next after each way such a run can end, and a session or worktree that is gone | `opus` | `medium` | The tests show the ways that were thought of. A miss runs unattended, at the owner's cost |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-go-on --type build --source docs/specs/2027-01-01-go-on-design.md --model opus --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | After a run that went on and failed, nothing starts the task again by itself. It waits for you | It already had the help of knowing what went wrong. A fresh start after that would throw the session away unasked | It gets the attempts every task has, each a fresh start |
| 2 | The retry that autopilot makes by itself after a first failure still starts over | You asked for the button. Going on by itself is a switch of its own, in a later spec | That retry goes on in the session too |
| 3 | The run that goes on may work the full "Longest a task may work" again, with the model and effort of the run before | The session was made with them. The mockup's fields for them are left out | Two fields on the panel, as in the mockup |
| 4 | The note is yours to change, and the session gets exactly what the field holds | You see what it is told. Autopilot adds nothing you can't read | A fixed first line from autopilot, then yours |
| 5 | A group can't go on in its session. It keeps "Try again" as today | Its tasks end one by one, and what is kept of each is another question | A spec of its own |

## What it does

### On a task that waits for you

This is for a task in one of `look.STUCK`: Failed, Partly done, Question, Too fast, and the one that autopilot was stopped
on twice.

- **Its screen gets a panel, "Go on from there"**, with two ways: "Same session" and "Start over".
- **"Same session" is chosen if it is possible**, and says what reading the session again costs, from `follow_up.reading`.
  If it isn't possible, "Start over" is chosen, "Same session" can't be pressed, and one sentence says why:

| Why | The sentence |
|---|---|
| The last run has no session that Claude Code still has | "Claude Code doesn't have its session any more." |
| Its worktree is gone and can't be made again | What `follow_up.hindrance` says, such as "Its worktree and its branch are gone, here and on GitHub" |
| It is a group, or its last result came from a group's run (the result has `of`) | "A group starts over." |
| It has a PR that is merged or closed, or its branch is gone | "Its PR is merged.", "Its PR is closed." or "Its branch is gone.", from `reviewed` in `look.py`, as `look.follow_up` asks it |

- **A field holds what the session is told.** It starts with a note that autopilot wrote, and the owner can change all of
  it. With "Start over" the field starts empty, and what is in it is added to the brief.
- **Two buttons**: "Go on now" starts it at once, as "Run now" does. "Queue it" lets it run when its turn comes. With "Start
  over" they say "Start now" and "Queue it".
- **Under them**: "Edit the task", "Open its files" and "Remove", as today.
- **An ⓘ beside the heading** says: "The same session goes on, in the same branch. It knows the task and what it did, and it is told
  what went wrong." It is the part `page/src/parts/Info.tsx`, a button that shows its text on hover and on focus, as in the mockup.
  [Talk about a decision](2027-01-01-talk-design.md) uses the same part: whichever is built first makes it.
- **If "Go on now" can't start it**, as when the usage is too high, the task stays queued to go on, and the refusal shows under the
  buttons with "It is queued, and goes on when it can."

The note that autopilot writes, each line only if it has something to say:

| Line | When | Such as |
|---|---|---|
| How it ended | Always | "Your last run ended without a report: stopped after 4 hours." For Partly done: "You reported it partly done." For Too fast: "Autopilot stopped you, because …" |
| Agents that were cut off | The transcript has an agent that never answered, also one started in the background | "The agent you started, Reviewer, was cut off and gave no answer." |
| What is kept | Its branch has commits that `main` doesn't | "Your branch has 4 commits. Keep them, and don't redo what is done." |
| What to do | Always | "Look at what is there, then finish your task and report." |

### A question

- **The card of a Question gets its answer where it is**, in the queue's row and on the task's screen: a button with what it
  recommends, marked "its advice", and "Answer…", which opens a field with "Send".
- Both go on in the same session. It is told: "The owner answers your question “May the export hold e-mail addresses?”:
  Leave them out." and then "Go on with your task and report."
- With no recommendation there is only the field. If it can't go on in the session, the card is as it is today.

### The other cards in "Needs you"

Failed, Partly done and Too fast get "Go on from there" as their first button, which opens the panel on the task's screen.
"Try again" stays beside it, and is the first button where it can't go on. The hint of a Question, "Add your answer to the
task and it runs again", goes where the answer can be given on the card.

### Tries

The side of the task's screen lists every run the task had, newest first: its number, when it began, how it ended in a few
words, how long it worked and what it cost. One that autopilot began by itself says so, and one that went on in a session
says "went on". A row leads to what that run wrote and ran, if Claude Code still has its session. A task that ran once has
the list with one row.

### What the run does

- It runs in the session and the worktree of the run before, on the same branch, as a follow-up does.
- The brake counts only what it uses from its start, as for a follow-up. Else a task that was stopped as "Too fast" would be
  stopped again at once.
- Paused, it goes on as every paused task does. At a usage limit it keeps its session, and goes on after the reset.
- Stopped from outside, as by a crash, a restart of the Mac or a signal, it goes on in the session again at its next start. Only
  a session or worktree that is gone makes it start over.
- If its session or its worktree turns out to be gone when it starts, it starts over by itself, and its brief has the
  owner's words.
- Editing the task's file after "Queue it" gives the session up, as it does for a paused task. It then starts over.
- **A fresh start says more than today**, also the one autopilot makes by itself: after the earlier branches, the brief says
  how the last run ended, and then what the owner wrote, under "The owner says:".

## How it is built

- **The ledger**: the `retry` line gets three optional fields, `session`, `words` and `version`. `version` is what the task's
  version will be with this line counted. `tasks.retry(name, session=None, words="")` writes them, and refuses a session
  that isn't the one of the task's latest result, and every case of the table above. Older versions read the line as a plain retry, which is a fresh start.
- **`look.py`**: `add_history` puts `again` on a task whose latest `retry` line has a session and this version, and for
  which no claim of this version is there yet, or whose only results of this version are `stopped` without a `Lost` session. Like a
  follow-up, it takes `model`, `effort` and `base` from the last result, and falls back to the task's own where that has none: the
  result of a run that autopilot was stopped on has `model: None`. `ended` gives `Kind.FAILED` for a version that had such a line and one
  attempt (assumption 1).
- **`kinds.py`**: a kind `Again(New)` between `GoesOn` and `New` in `kind_of`. It resumes, `starts_over` is true, its session
  and branch are those of `again`, `get_ready` uses `follow_up.bring_back`, `since` is now, and `message` is the words.
  `brief` adds the two new lines from the task's latest result and latest `retry` line.
- **`worker.py`**: `kept` is also true for this kind, so that a usage limit pauses it. `tasks.pick` passes `again` on.
- **The page's answers**: each card in `needs` gets `go_on`: `{"can": bool, "why": text or null, "note": the note, "reading":
  dollars or null}`, and a Question also `ask` as today. Each task gets `tries`. Both go in `page/src/api/server.ts`.
- **`/api/retry`** takes `session` and `words` beside `task`. "Go on now" is that and then `/api/run`.
- **The note's line on agents** comes from the `agents` list that `page/session.py` already makes: those whose `about_agent(...)["how"]`
  is `cut`. The step that started an agent doesn't tell: one started in the background counts as ended at once.

## Not in this spec

The mockup's screen 2 also shows these. Leave them out: the strip of steps (Plan, Build, Tests, Review, Report), "Led by"
and "May work", "Ask the session why", "When this happens again", "Where the time went" and "What it did last". So are
screens 1, 3, 4 and 5, but for the buttons on the three "Needs you" rows of screen 1.

## Checks

- **Given** a task that failed twice, whose session Claude Code still has and whose branch has 2 commits, **when** the owner
  presses "Queue it" with the note as it is, **then** the next run has `--resume` with that session, no `--worktree`, and on
  stdin a text with "ended without a report" and "has 2 commits".
- **Given** that run fails too, **when** autopilot looks for what to start, **then** it doesn't start this task, and its
  card is Failed.
- **Given** a Question with the recommendation "Leave them out", **when** the owner presses that button, **then** the run
  resumes its session and is told "The owner answers your question", the question and "Leave them out".
- **Given** a task that was stopped as Too fast, **when** it goes on, **then** its pause counts the use from the start of
  this run, and not the dollars that stopped it.
- **Given** "Queue it" was pressed and the session's file is then deleted, **when** the task starts, **then** that run ends
  as stopped, and the next one is a fresh start whose brief has "The owner says:" and the owner's words.
- **Given** "Queue it" was pressed, **when** the task's text is edited, **then** the next run has `--session-id` with a new
  session.
- **Given** a task whose last run couldn't start, so that no session is there, **then** `go_on.can` is false, "Same session"
  can't be pressed, and `/api/retry` with that session is refused with 409.
- **Given** it goes on and the worker is killed with a signal, **when** autopilot starts the task again, **then** that run has
  `--resume` with the same session and the same words.
- **Given** a task that autopilot was stopped on twice, whose results have `model: None`, **when** it goes on, **then** the run
  has the task's own model and effort.
- **Given** the last run started an agent in the background (`isAsync` true) that never answered, **then** the note names it as cut
  off. **Given** every agent answered, **then** the note has no such line.
- **Given** a Partly done task whose PR was merged, **then** `go_on.can` is false and `why` says its PR is merged.
- **Given** a task whose last result has `of`, **then** `go_on.can` is false.
- **Given** "Go on now" while the usage is over the start mark, **then** the answer is 409, and the `retry` line with the session
  is in the ledger.
- **Given** a group that failed, **then** its card has "Try again" and no "Go on from there".
- **Given** a plain "Try again" on a task that failed with "stopped after 4 hours", **then** the fresh brief has that error.
- **Given** a task with three runs, one begun by autopilot and one that went on, **then** `tries` has three rows, newest
  first, and marks those two.
- **Given** a `retry` line without the new fields, **then** the task starts over, as before.

## Verify

```
python3 tests/test_autopilot.py Attempts GoingOn Sending Ending Hindered Page
python3 tests/check_types.py
python3 tests/shots.py /queue /queue/two-flaky /queue/one-export /queue/one-stuck
python3 tests/test_autopilot.py Rules
```

The new tests go beside those of `Attempts` in `tests/test_queue.py` and of `GoingOn` in `tests/test_pausing.py`. In
`tests/shots.py` the session of `two-flaky` is gone on purpose, and shows the panel that can't go on. Add a made-up task `stuck` in
the repo `one` that can: failed, with a session, a transcript with an agent that was cut off, and a branch with commits. Then the PR, and CI on its last commit.
