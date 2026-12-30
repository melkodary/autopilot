# Draft, not approved: pause workers while the owner needs the plan

From [this research](../research/usage-limiter.md).

**Answers assumed, riskiest first**

1. Workers wait whenever the owner is using Claude Code, even with most of the limit left.
2. The owner counts as away after 30 minutes without a request on this Mac. Use on claude.ai or the
   phone doesn't count. A session of theirs that is still working by itself does.
3. The weekly limit keeps its plain 80% mark for starting, and pauses at 90%, with no pacing over the week.
   The 90% wasn't tested.
4. This comes with or after the always-on program. That program has no spec yet, and the nightly run
   can't resume a paused task by itself.

## Why

An always-on autopilot shares the plan with the owner. It should use what they leave, not compete.

## Behaviour

- **Starting.** A task starts only when the owner has been away for 30 minutes and usage is under the
  existing marks. If usage can't be read, nothing starts.
- **Pausing.** Usage is checked every 5 minutes while a worker runs. The worker pauses at 85% of the
  5-hour limit or 90% of the weekly one. It also pauses when the owner is back and the last hour's rate
  would reach 100% before the reset. If usage can't be read twice in a row, it pauses.
- **How it pauses.** A file per task asks for the pause. A hook sees it and defers the main session's
  next tool call. Subagents finish first. The report call is never deferred.
- **Going on.** When starting is allowed again, the same session resumes with the same settings and no
  prompt. A paused task goes before new ones. The time paused doesn't count towards `worker_hours`.
- **Not a failure.** A pause is its own status, `paused`, and not an attempt. If the session can't be
  resumed, the task starts again on its earlier branch, as a stopped one does today.
- **The page** says why work is paused and when it is expected to go on. "Keep going" ignores the owner
  being active until the 5-hour limit resets. "Leave it all to me" pauses now, and holds until pressed
  again.

## Acceptance checks

- [ ] Given the owner made a request 10 minutes ago, when a task is ready, then it doesn't start, and
      the page says why.
- [ ] Given a worker and usage at 86%, when usage is next checked, then the worker ends with
      `tool_deferred`, the ledger says `paused`, and no attempt is counted.
- [ ] Given a paused worker with a subagent running, then the subagent's work is finished and kept.
- [ ] Given a paused task and usage back under the marks, then the same session id goes on and the task
      ends with one report and one PR.
- [ ] Given a worker that is handing in its report, when a pause is asked for, then the report arrives.
- [ ] Given a worker's own requests, then they never count as the owner being active.
- [ ] Tried once by hand: a real worker on Opus in auto mode, in a throwaway repo, paused for over an
      hour and resumed.

**Verify with:** `python3 tests/test_autopilot.py`

## Out of scope

The always-on program, forecasting the week, learning habits, changing a task's model, and use on other
devices.

## Decided already

- Only the standard library. Percentages come from `claude -p "/usage"`, never from tokens.
- The owner's own work comes first. When unsure, workers wait.

## Agent may decide

Where the pause file lives, how the last hour's rate is kept, and the wording on the page.

## Needs

Claude Code 2.1.349 or later, which keeps deferred calls in order when several are made at once.
