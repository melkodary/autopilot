# Statistics: what the workers cost, and what came of it

**Status:** written by a worker on 1 January 2027. Phase 1, saving the numbers, is built, the same day: see
[Decided while building phase 1](#decided-while-building-phase-1). Phases 2 and 3 are not built. The
screen itself is there since, with [the brake in the last 30 days](../how-it-works.md#stopping-what-uses-too-much-too-fast) alone. Open the
[mockups](mockups/2027-01-01-statistics.html) in a browser. The yellow bar switches between the screens, how much
history there is, and dark and light. The choices on the screen really work there. All tasks in it are invented. The
mockups are the reference for the look of phases 2 and 3, and this spec for the behaviour.

**Phase 1 has a date.** Claude Code deletes a session 30 days after it was last used. The oldest run in the ledger is
from 30 December 2026, so from 29 January 2027 on the first numbers are gone. Phase 1 also saves what is still there of
earlier runs, so nothing is lost if it is on `main` before that.

## Assumed, for you to check

These were open. Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | "Cost per merged PR" counts all money spent on decided tasks, also on closed ones, failed tries and reviews of autopilot's own PRs, and divides it by the PRs that were merged | It is what a merged PR really cost you. With only the merged ones, a model that fails half the time would look cheap | Only the merged tasks' own cost. One rule, no change in what is saved |
| 2 | The money of a run goes to the model and effort that led it, also what its subagents spent on other models | You choose the leader. It chooses the rest, so that is part of what your choice costs | Money by the model that spent it. That is saved too, so it can be added |
| 3 | The page never says which model is better. It shows every task as a dot, and a row under 5 tasks gives no cost per merged PR | You give harder tasks to stronger models, so a higher cost alone proves nothing. See [today's numbers](#what-the-first-19-tasks-say) | A verdict in words. It would be wrong now |
| 4 | Phase 1 saves only what disappears: cost, tokens and subagents | Merges are on GitHub. Failures, pauses, retries, checks and reports are in the ledger already | More can be saved, but the ledger is read as a whole many times a minute |
| 5 | A subagent's role is saved in the worker's own words, such as "Review the change" | Your page shows it today, and it would go after 30 days. Nothing else that was said is kept | Only its kind, model and effort. Run details then lose the roles after 30 days |
| 6 | A repo is marked when something is at least twice as common there as in your other repos, and happened 3 times or more | You see where to look without reading a table. There is no score, because nobody could say what it means | No marks, only the figures |
| 7 | Statistics is a screen of its own, opened from the menu | It is something to look at once in a while, not every day | It becomes a panel on the home screen, with only the four figures |

## Why

In your words: "amazing. would even extend that further with some statistics dashboard or something". Two questions
should get an answer:

- **Does a model and effort earn its cost?** What did a merged PR cost, how often was the work closed, and how often did a try fail?
- **Which repos are poorly set up for agents?** Where do tries fail, checks not run, and workers ask or guess?

## What the first 19 tasks say

Worked out on 1 January 2027 from the ledger, the sessions and GitHub, for the two repos used so far.

| | |
|---|---|
| Tasks that were done | 19: 17 merged, 0 closed, 2 waiting for you |
| Runs that ended | 23, for 19 sessions. 4 ended in a pause, none failed, none hit a limit, nothing was retried |
| Cost at API prices | $108.61. Per merged PR $5.63, from $2.11 to $8.80. A third went to subagents |
| Why they paused | 3 of the 4 times because your usage couldn't be read, once because of you. Never because of a limit |
| From finished to merged | Half within 48 minutes. The longest was 9 h 36 min, a night |
| Decisions by the worker | 3 to 9 for each task |
| Checks | In 4 of the 19 reports one failed, and in 18 at least one wasn't run |

| Led by | Merged | Cost per merged PR |
|---|---|---|
| Opus, medium | 11 of 11 | $5.50 |
| Opus, high | 5 of 5 | $5.96 |
| Sonnet, medium | 1 of 1 | $5.48 |

**So what the idea asks can't be answered yet:**

- Nothing failed and nothing was closed. There is no difference between models to see.
- High effort was only used for specs, and medium mostly for builds. That compares specs with builds, not efforts. It needs
  the [task types](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-task-types-design.md), so that you can choose one kind.
- "Sonnet, medium" is a name for who led. Of its $5.48, 89% went to its two subagents, and 42% to Opus. So the row says how much
  went to subagents and to which models.

That is why the numbers are saved now and the screen comes later.

## Phase 1: saving the numbers

You see nothing new, except that "Run details" keep their cost and subagents after 30 days.

**When a run has ended**, however it ended, autopilot reads its session and adds one line to `local/ledger.jsonl`:

```json
{"type": "spent", "task": "my-app-dark-mode", "repo": "my-app", "session": "…", "since": "2027-01-01T10:00:00+00:00",
 "cost": 5.19, "how": "told", "models": {"claude-opus-5-6": {"cost": 4.94, "in": 60, "write": 310000, "write_1h": 190000, "read": 2900000, "out": 61000}},
 "lead": 3.80, "agents": [{"role": "Review the change", "kind": "general-purpose", "model": "opus", "effort": "high", "cost": 1.13}],
 "at": "2027-01-01T10:31:00+00:00"}
```

| Field | What it is |
|---|---|
| `session` and `since` | Which run: the session, and the `at` of its claim. A session that paused has a line for each part |
| `cost` | Dollars at API prices for this part alone |
| `how` | `told` by Claude Code, `least` if it told a cost but didn't know every model's price, or `counted` by autopilot |
| `models` | The cost and tokens for each model. `write` is all that was written to the cache, and `write_1h` the part of it kept for an hour. Tokens, so that it can be worked out again if a price was wrong |
| `lead`, `agents` | What the worker itself spent, and each subagent. Claude Code's own small helpers belong to neither, so these can add up to a few cents less than `cost` |

It is a line of its own and not part of the result, so that the same code serves three cases: a run that just ended,
one whose script was killed, and the runs from before this.

**One function, `save()`**, in `core/costs.py`. It
goes through all runs that have ended and have no `spent` line, and saves what is still there. A claim without a result has ended too
once a later claim of the same task took its place: its script died, and nobody wrote a result. It is called:

- by `work()`, after the result is written, also when the run was stopped from outside (in a `finally`, because `run_task` raises again then);
- by `tidy_up`, after it wrote the result of a run whose script was gone;
- by `watch` when it starts. An update starts it again, so the earlier runs are saved without you doing anything.

**Rules**

- **What Claude Code told comes first.** It writes the session's cost to the session's file when it ends, also when it
  is stopped. That number is for the whole session so far, so a part costs the difference with the one before.
- **Else it is counted**, from the tokens of each request between this claim and the next: a session that was killed hard
  or lost its power has no number, and the next number leaves that part out for good. The requests are counted as `brake.cost` does,
  each `message.id` once, and with every subagent's file.
- **A subagent's cost is always counted**, then scaled so that each model's sum fits what Claude Code told. So a price that
  is out of date in autopilot's list doesn't show, as long as there was a told number.
- **A subagent is in each part in which it spent something.** One that started just before a pause does its work after it. By its
  start alone, $1.80 of one run had no owner.
- **Three prices are corrected with it**, in `brake.py`: see [what was tried](#what-was-tried). For Haiku 5.5, `cost()` has to look at how long the prompt is.
- **Never started is $0.** If Claude wasn't started, as when no worktree could be made, the result says so with `session_cost: 0`,
  and the line is $0. The same goes for a session that can be read and has no request in this part. Else one such try would
  leave the whole task without a known cost.
- **Nothing to read, nothing saved.** No line is written when the session is gone and its result has no `session_cost`. The run is looked for again next time, which costs one look
  at the list of sessions. A run that never gets a line shows as "cost not known".
- **The run also keeps `session_cost` in its result**: `total_cost_usd` from what `claude -p` prints. That is documented, and the
  session's file [is not](https://code.claude.com/docs/en/sessions): it "changes between versions". If the file
  can't be read any more, the cost is still known: that total, less what is known to have been told before it, from an earlier
  `session_cost` or the session's `told` lines. The line then says `told`, without `models`, `lead` and `agents`. If an earlier part has neither, no line is saved.
- **A mistake here never costs a run.** It is caught, and `watch.log` says what went wrong. The result is written before it.
- **If a run gets two lines**, because two programs saved at once, the last one counts.

**Reading it back.** `store.py` gives `{(session, since): line}`. The page's run details take the saved line, and
read the session only when there is none, such as while the task runs. The reading in `page/spent.py` moves to `core/`,
so there is one place that knows how a session looks.

**Docs.** `docs/how-it-works.md`: run details no longer go after 30 days, and the ledger has one more kind of line.

## Phase 2: the screen

At `#stats`, called "Statistics", which is in the menu and has the brake's panel already. Your own sessions are in that panel, and stay out of
the figures below.

**[Adopted sessions](../how-it-works.md#adopting-one-of-your-own-sessions)** are in none of them either. One line under the figures says "Not counted: 3 adopted sessions, about $31". A session that was adopted twice counts once.
`store.events()` leaves their lines out unless it is asked with `adopted=True`.

**Under the brake's panel** you choose the time, the repo and the kind of task. All panels below follow: the choices don't change the brake's. The kinds appear once
tasks have a type, and older tasks are then only in "All kinds".

**Four figures:**

| Figure | How it is worked out |
|---|---|
| Merged, "40 of 49" | Merged tasks, of all decided tasks that aren't reviews of a PR. Under it: how many wait for you |
| Cost per merged PR | The cost of all runs of decided tasks, divided by the PRs merged. Tasks with a cost that isn't known are left out on both sides here, and it says how many. They still count in "Merged" |
| Failed tries, "5 of 63" | Sessions that ended as failed or stopped by the brake, of all sessions that say something about the task. A pause, a usage limit or a stop is none, as for `attempts`. Changes to a decision (`round`) aren't tries |
| From finished to merged | The middle one of all times between the last report before the merge and the merge |

**Words**

- **Decided**, asked in this order:
  1. You removed the task and it was never done: given up.
  2. It isn't done: not decided, but its failed tries count.
  3. It has a PR: merged once that is on `main`, also for a stacked one, or closed.
  4. It has no PR: merged if its branch had commits of its own and they are on `main`, else closed if the branch is gone.
     `review_state` calls an empty branch merged, so that has to be asked first. An empty one counts nowhere. There is no
     time of merging then, so it isn't in "From finished to merged".
- **A review of a PR that was there before** is no merged task, and it isn't in "Models and efforts". Its cost is in "Cost per merged PR" if a task of autopilot
  made that PR. A review of your own PR isn't in it. Without a type, a review is known by its PR: an earlier task made it, or the task's sources link it.
- **The choice of time picks tasks** by their last result, and then all their tries and costs count, also older ones. Only the
  table of phase 3 puts a failed try or a pause in the week it ended in. Weeks begin on Monday, in local time.
- **Changes you sent to a decision** are runs of the same task, so their cost counts for it.

**"Models and efforts"** has a row for each pair that led a run of a decided task, the most used first: a dot for each task it worked
on, the middle one of those it got merged, "20 of 26", the cost per merged PR, and the failed tries.

- **A dot is what this pair spent on one task.** If Sonnet failed and Opus finished it, the task has a dot in both rows, each with
  its own money. The merge counts for the one that led the last report. So the dots and the column always agree.
- A red diamond is a task that this pair didn't get merged: closed, given up, or finished by another. The shape says it without the colour.
- Under 5 tasks it says "too few" instead of the cost per merged PR. From 5 on, with nothing merged, it says "–". The opened row
  says how much was spent.
- Pointing at a dot shows its task in the line of the legend, so nothing moves.
- Opening a row shows how much went to subagents and to which models, how many decisions you changed, and its tasks.
  Each leads to its PR.

**"Repos"** has a row for each repo: tasks, right the first time, failed tries, questions to you, reports with a check that
failed or didn't run, and decisions the worker made per task.

- "Right the first time" is done without a failed try, a question or a partly done result before. A pause, a usage limit or a stop
  doesn't count against it, nor do changes you sent later.
- Opening a row shows the latest five reasons, in the worker's words: why a try failed, which check didn't run and why, and what it
  asked. That is what you can fix. Each leads to its PR, or to the task if it is still in the queue.
- The mark needs 5 tasks in this repo and 5 in the others together.
- At least one check that didn't run is normal: 18 of 19 reports have one. So the column says something only next to
  another repo, and the reasons say more than the count.

**When something is missing**

- Nothing finished yet: "No task has finished yet. The figures begin with the first one."
- GitHub can't be read: the figures from the last reading, with a line that says when that was.
- The choice fits nothing: "No task fits this choice."

**Saving what became of a PR.** Asking GitHub about every old PR each time would get slower with each task. So a merged or
closed one is written down once: `{"type": "outcome", "task": …, "session": …, "pr": …, "is": "merged", "when": …}`. Only what isn't merged is
asked about again, so a closed PR that you open again is noticed. This isn't in phase 1, because GitHub keeps it.

**No chart library.** Dots are elements placed by percent, like the marks in "Room to run". The page asks `/stats` once
when it opens and when the page's own refresh finds that a task ended.

## Phase 3: week by week

A table under the repos, with the latest 8 weeks, or 4 on a phone:

- tasks finished, their cost, and the middle time from finished to merged;
- tries that failed, and that ran into a usage limit;
- pauses by reason: a limit, you were working and it would run out, your usage couldn't be read, or you.

The reasons come from the words in the ledger. They are fixed sentences in `pausing.py`, `store.py`, `kinds.py` and `worker.py`, so a test keeps them
together. A reason that none of them has goes in a row "Another reason", which shows only when there is one.
Retries (`retry` lines) aren't a row: none was ever pressed, and the failed tries before them are there.

This is last because today it would have one column. Build it when there are four weeks.

## Weighed, and left out

| Figure | Why not |
|---|---|
| Commands that failed in a session | Looked at in all 19 sessions: 0 to 11 each, mostly a wrong file name or a search with no result. It says nothing about the repo |
| How much of your plan a run used | The percentages are for everything you do at once, so a run can't be told from your own work. Section 2 of the [usage research](../research/usage-limiter.md) shows that dollars are only a rough stand-in |
| Cost per changed line | Specs and builds differ too much, and more lines aren't better |
| Working time per task | Mostly how long tests take and whether the Mac slept. The nights show it |
| Claude Code's own totals (`stats-cache.json`) | They [stay](https://code.claude.com/docs/en/claude-directory), but for all sessions together, not for each |
| Sending the numbers through OpenTelemetry | It needs a server to receive them |
| A longer `cleanupPeriodDays` | It keeps everything that was said, for all your sessions, to save a few numbers |

## Acceptance checks

Phase 1, with the tests' stand-ins:

- [x] Given a run that ends as done, failed, paused or at a limit, then one `spent` line follows its result, with its cost, models and subagents.
- [x] Given a run that was stopped from outside, then its line is there too.
- [x] Given a first try for which no worktree could be made and a second that costs $5, then the task costs $5.
- [x] Given a claim without a result and a later claim of the same task, then both runs get a line.
- [x] Given a session with a told cost of $2 at its pause and $5 at its end, then its two lines say $2 and $3.
- [x] Given a session that was killed before it told a cost, then its line is `counted`. When it goes on and tells $5 after $2 before the
      kill, then that part costs $3.
- [x] Given a subagent that started before a pause and spent after it, then its cost is in the second part.
- [x] Given a model with a wrong price in `PRICES` and a told cost, then lead and subagents still add up to the told cost.
- [x] Given a ledger from before this and its sessions, when `watch` starts, then each ended run gets one line. When it
      starts again, then none is added.
- [x] Given a session's file that is gone, is empty or has an unknown form, then the run ends as it would have, and
      its cost comes from `session_cost` if there is one.
- [x] Given a session that Claude Code deleted, then "Run details" still show the cost and the subagents.
- [x] Given a ledger with `spent` lines, then the queue, the nights and what runs next are the same as without them.

Phases 2 and 3:

- [ ] Given two merged tasks of $4 and $6, a closed one of $2 and an open one of $9, then it says "2 of 3" and $6.00.
- [ ] Given a failed try of Sonnet for $3 and then Opus that gets it merged for $5, then the Sonnet row has a diamond at $3 and "0 of 1", and the Opus row a dot at $5 and "1 of 1".
- [ ] Given a removed task that failed without a commit, then it is given up, not merged. While it still waits, it isn't decided.
- [ ] Given a task done at once whose sent changes failed later, then it is right the first time, with no failed try.
- [ ] Given a review for $2 of a PR that another task made for $4, merged, then it says "1 of 1" and $6.00.
- [ ] Given a row with 4 tasks, then it says "too few". With 5 it says the cost.
- [ ] Given a stacked PR that was merged into the one below, then it counts as merged only when that one is on `main`.
- [ ] Given GitHub that can't be read, then the last known figures show, with the time of that reading.
- [ ] Given a pause for each reason that `pausing.py` can give, then each is counted in its own row, and an unknown one under "Another reason".
- [ ] In a browser: each state of the mockup at 375, 1000 and 1280 px, dark and light, by mouse and by keyboard only.
      Nothing scrolls sideways.

**Verify with:** `python3 tests/test_autopilot.py`. For phase 1 also by hand, on a copy of the real ledger in a temporary
`AUTOPILOT_HOME`: the sum of all lines is what the sessions told.

## With the other specs

- **[Groups](2026-12-31-group-tasks-design.md)** wanted a `cost` in each result. It becomes this `spent` line, and that spec now says so. Its open question is answered: after a
  pause, Claude Code gives the total so far. A group's run is one line, and counts as one PR and one task here.
- **[The session view](2026-12-31-session-view-design.md)** has the rule "numbers are kept, words are not". This keeps to it, but for the role of a subagent (5).
- **[Task types](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-task-types-design.md)** give the choice of a kind. Build them before phase 2, or it can't compare like with like.
- **[Running a task next to another](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-run-alongside-design.md)**: runs may then save at the same time. The rule for two lines covers it.

## Decided already

By you: the saving comes first, into autopilot's own history, and the screen later.

From how the code works: only the standard library, no framework on the page, and an older version that still runs passes over
lines of a kind it doesn't know.

## Out of scope

Changing the model by itself from these figures. Budgets or warnings about money. Your own sessions. Exporting. Statistics in the terminal.

## Agent may decide

Names in the code, small changes in wording, how close dots are stacked, and where `/stats` is worked out.

## Needs

Nothing new. Three PRs: phase 1 is small, phase 2 medium, phase 3 small.

- **Phase 1**: now, before 29 January 2027.
- **Phase 2**: after the task types, once about 30 tasks are decided and two pairs of model and effort have 5 each of the same kind.
- **Phase 3**: once there are four weeks.

## What was tried

On 1 January 2027, with Claude Code 2.1.358. A trial of `save()` ran outside the repo on a copy of the real ledger:

| Tried | What happened |
|---|---|
| Saving all 23 ended runs of the 19 sessions | 23 lines in 0.6 seconds, 11 KB together, half of them under 431 characters. A second time: none, in 2 milliseconds |
| What the rest of autopilot reads from the ledger, before and after | The same: results, runs, pauses, follow-ups and the reasons to stop |
| Counting the tokens, against what Claude Code told | Within 1% in 17 of the 19 sessions. One was 4% too low, because a request is missing in its file. One was 17% too high, because of a price |
| A tiny session: twice resumed, then stopped, resumed, killed hard, and resumed | The cost is always the total so far. A stop still wrote it. After the hard kill that part was missing, and in every later total too |

**Three prices in `brake.py` were out of date**, and phase 1 corrected them, against the [price list](https://platform.claude.com/docs/en/about-claude/pricing) of 1 January 2027:
Sonnet 5.5 and 5.6 read the cache for $0.10, not $0.20. Fable 5.1 reads it for $0.25, not $1. Haiku 5.5 costs a fifth of what was there
for prompts up to 100,000 tokens. The brake counted them too high, so it could stop such a session too early.

## Decided while building phase 1

On 1 January 2027, after the spec was written. Riskiest first.

| Decided | Why | If you disagree |
|---|---|---|
| A part that was `counted` is taken as never told, when a later cost has to be worked out from `session_cost` alone | Claude Code leaves such a part out of every later total. The rule above would save nothing for the later part, though its cost is known | `told_before` in `core/costs.py` gives up at a `counted` line |
| "Run details" say "About $4.00" for a cost that autopilot counted | It can be some percent off, and such a run showed no cost before | One word in `page/spent.py` |
| A subagent that never got an answer is listed with $0, in the part it began in | "Run details" showed it until now | It is left out |
| If the file of a subagent is damaged, the told cost is saved without `lead` and `agents` | One bad file must not lose the cost of the whole run | `told_alone` in `core/costs.py` |
| A total that is lower than the one before is not used, and the part is counted | It can't be a total so far | Nothing is saved then |
| A result's `cost`, which came with groups, is now `session_cost`. The old name is still read | `cost` in a `spent` line is for one run, and this is for the whole session | Both are called `cost` again |

Tried on a copy of the real ledger, which had grown: 48 ended runs got 48 lines in 1.2 seconds, 27 KB together, and all were `told`. Their sum was
$248.84, the same as what the sessions told. A second time added none, and the rest of the ledger read the same as before.

## Not certain

- **When exactly a session is deleted.** The [settings](https://code.claude.com/docs/en/settings-reference) say 30 days for sessions "you haven't
  used", and that it happens after some session starts. That the file's last change counts is said only for the desktop app.
- **Whether 5 is enough** for a cost per merged PR. In the runs so far one task cost up to four times another. The dots show that spread.
- **How often you close a PR.** So far never. If it stays that way, "Merged" says little, and the decisions you changed say more.
