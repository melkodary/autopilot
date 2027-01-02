# More in Statistics

**Status:** approved by the owner on 2 January 2027, with the assumptions as written. Not built yet. Open the [mockup](mockups/2027-01-02-statistics.html) in a browser. All data in it is invented. It is
right for the look, and this spec for what is counted.

Statistics shows only the brake. You want to see there what the work cost, where most of it was spent, and how often it
was paused or stopped by the brake. You chose one page over tabs.

[Keep where each session's time went](https://github.com/melkodary/autopilot/blob/62dffafcb0b219923f9334026186d3dba8db7584/docs/specs/2027-01-02-time-split-design.md) has to be merged first: "Where the work went" reads what it saves.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `sonnet` | `medium` | It adds up what is saved already, and the mockup settles the look |
| All of it | Review: does each figure count what its row below says, and do they add up? | `sonnet` | `medium` | A wrong sum looks right on the page. Nothing in it can do harm |

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | "Cost per merged PR" is the cost of all decided tasks, also failed and closed ones, divided by the merged PRs | That is what a merged PR really cost you | Only the merged tasks' cost |
| 2 | Opening Statistics doesn't ask GitHub, as with the queue. A PR you merged there counts as open until autopilot has looked | It opens at once | It asks GitHub each time, which takes seconds |
| 3 | A subagent's role is told from the words it was started with | Nothing else says it. On the real ones, 3 of 90 ended in "Other" | One row for all subagents |
| 4 | Stops of your own sessions count whatever repo is chosen, and the panel says so | The ledger has no repo for them | They are left out once a repo is chosen |

## What it shows

From top to bottom: the time (7 days, 30 days, 8 weeks; 30 at first) and the repo, the four main figures, "Where the
work went", "Cost" beside "Interruptions", "How it went, by repo", and the brake's panel as it is today. The choices
change all but the brake's panel. Days are local ones, and today is one of them.

**Main figures.** A task is in the period of its last result. A group is one task, and tasks with the same PR, such
as its review, count once in "Merged". What a task counts as, by its last result:

- `done` with a PR: merged, closed or waiting for you, as `github.outcome` says. Only these are asked about: it would call a failed one without commits merged.
- `failed` or `runaway`: failed. `partial` or `blocked`: waiting for you.
- Anything else, and `done` without a PR: in none of these. Its cost is only in "Cost in all".

| Figure | Counted |
|---|---|
| Merged, "34 of 37" | Merged PRs, of the tasks that are decided: merged, closed or failed. Under it, those closed or failed, and those that wait for you |
| Cost per merged PR | The cost of all runs of those decided tasks, divided by the merged PRs. "–" with none |
| Cost in all | All runs that ended in the period, whatever became of them. The columns of "Cost" add up to it |
| Typical run | The middle one of all sessions, and the longest. From the ledger: each session's results minus their claims, added up, without results that are `orphan` |

**Where the work went**, from `local/worked.json`, for the sessions that ended in the period:

- One bar, and its legend with hours and share. Reading and editing are one kind. "Waiting" is called "Waiting for CI or a command".
- "Workers" or "Subagents" chooses whose time it is. Then a bar for each repo, if there are several, for the workers only.
- What the subagents did: how many, their time and cost, by role. The first of these that is in its words counts: Review (review,
  check, verify, audit), Build (build, implement, fix, write, add, phase), Research (research, explore, look, find, search, investigate,
  read, map, survey), or else Other.
- The 5 commands that took longest, added up by name.
- If sessions of the period have no entry, a line says how many aren't in it.

**Cost**: a column for each day, or for each 7 days with 8 weeks. Pointing at one or the arrow keys show its sum and runs. Under it, by model, and by
workers and their subagents. What Claude Code's own helpers cost goes to the workers, so that both add up to the whole. A
`spent` line without `models` counts for the model of its claim, and one without `agents` for the workers.

**Interruptions**

- **Stopped by the brake**: what `peaks.stops()` finds, as tasks and sessions of yours.
- **Pauses**, in place of the mockup's "Tasks paused 8 of 37", as a task can pause twice: each result that is `paused` or `limited` counts once. It stood still until the next claim of the same task, or until now if it still waits.
- **Why**: "A usage limit" (`limited`, or a percentage of a limit), "Usage couldn't be read", "You were working", "You paused
  it" (`by_owner`, or an older text that begins with "you pressed"), or "Another reason". Rows with 0 are left out.
- **What came of it**, for both: "Went on", "Still waiting" or "Left as it was". Of what `peaks.stops()` says, "Tried again" and "You let it go
  on" are the first, "Waits for you" the second, and the rest the third. A pause went on if its task has a later claim. Else it still waits
  if the task's file is in the queue or it is in `history.sent()`, and if not, it was left.

**How it went, by repo**: tasks, checks that passed, failed and weren't run, decisions per task, decisions you
changed, times it was sent to resolve conflicts, and the middle time from the last result to the merge.

**When something is missing**: with no result in the ledger, "No task has finished yet. The figures begin with the first
one." and the brake's panel. If the choice fits nothing, "No task fits this choice." A run whose cost isn't known is left out of the
costs, and a line says how many.

## How it is built

- **`page/figures.py`**: `answer(days, repo)` adds all of it up. It reads `history.runs()`, `history.last_results()` without those that have
  `of`, `store.spent()`, the `changes` lines, `local/worked.json` and `peaks.stops()`. A run's cost is on the day of its result, not of its `spent`
  line, which may be written later. A subagent's cost is found as `used.of_agents` does, by ID or else by role.
- `github.outcome` is called inside `github.reading(shown=True, saved=True)`, and when it was merged is
  in `github.known()`.
- **`/figures?days=30&repo=…`** in `page/ui.py`, through `of_session`, as names of commands are for the page alone. Other days than the three
  count as 30. Its type `Figures` goes in `page/src/api/server.ts`, and the path in `ANSWERS` of `tests/check_types.py`, which has to send the repo's choice too.
- **The page**: `useFigures(days, repo)` in `page/src/api/queries.ts`, which keeps showing the last answer while the next one comes. The panels are in
  `page/src/screens/stats/Figures.tsx`, with a CSS module beside it. `Stats.tsx` puts them above the brake's panel. The colours are the `k-*` of
  `page/src/styles/live.css`, in the mockup's order: blue and purple look alike to some, so they are never side by side. No chart package.
- **Docs**: a short section on Statistics in `docs/how-it-works.md`, and `figures.py` in "The code".

## Checks

A new group `Figures` in `tests/test_figures.py`. It writes a ledger and `worked.json`, and asks `figures.answer()`, without a browser:

- Given merged tasks of $4 and $6, a closed one of $2, a failed one of $2 without commits, an open one of $9 and one of $1 with only a report, then it says 2 of 4, $7.00 for each merged PR and $24 in all. The days, the models, and workers with subagents each add up to $24, also if one `spent` line has only a cost.
- Given results 6 and 8 days old in two repos, then 7 days has only the first, and the other repo's choice only the second.
- Given a pause for each reason, one of them still waiting, then each is under its reason, and the time stood still ends at the next claim.
- Given two sessions in `worked.json` with the same command and a reviewer each, then both are added up, and a third session without an entry is counted as missing.
- Given an empty ledger, then it says that nothing has finished, without an error.

What is there covers the rest. `Shots` opens `/stats` in all four looks, and fails on an error or on what sticks out of
the screen. `Shots.test_the_dots_of_the_statistics_are_reached_by_keyboard` still has to pass as it is. `check_types.py`
compares the answer with its type. So no new browser test, and nothing is checked by hand.

To verify, before the push. CI runs the rest, and must pass.

```
python3 tests/test_autopilot.py Figures Shots.test_the_dots_of_the_statistics_are_reached_by_keyboard Rules
python3 tests/check_types.py
python3 tests/shots.py /stats
```

## Not in this spec

Comparing models or efforts, and trends by week: there are too few tasks yet. CPU and memory. Budgets or warnings. Your own sessions, but for the brake.
