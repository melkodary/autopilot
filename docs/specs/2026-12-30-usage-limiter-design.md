# Pause workers while the owner needs the plan

**Status:** built on 30 December 2026, after the owner approved the plan and asked for this to be
built. The answers below were assumed and are the owner's to correct. From
[this research](../research/usage-limiter.md).

**Decided while building**

- "Run now" while "Pause autopilot" is on runs the task, as before. Pressing it again pauses it.
- "Keep going" also switches off the pause for the last hour's rate, or the two would take turns.
- The rate needs a quarter of an hour of readings. A mark for pausing never counts as lower than the
  one for starting.
- A pause that is no longer needed before the worker got to it is taken back.
- A task whose file is changed by hand while paused starts afresh, as any edited task does.
- *No longer so: the nightly run is gone.* With the nightly run only, a paused task goes on in the next run.
- Claude Code also waits for commands the worker left running, such as a dev server. It ends those after
  10 minutes by default, so a pause can take that long. The wait uses none of the plan.
- In auto mode, Claude Code refuses the step a session paused at once, because its check of that step
  is no longer valid. It tells the worker to try again, and that works.

**Answers assumed, riskiest first**

1. A running worker isn't paused just because the owner is back, only when a mark is reached or the limit
   would run out. No new task starts while they are active.
2. The owner counts as away after 30 minutes without a request on this Mac. Use on claude.ai or the
   phone doesn't count. A session of theirs that is still working by itself does.
3. The weekly limit keeps its plain 80% mark for starting, and pauses at 90%, with no pacing over the week.
   The 90% wasn't tested.

**Built after** the [always-on program](2026-12-30-always-on-design.md), which decides when a task may
start and has the two buttons. This adds pausing.

## Why

An always-on autopilot shares the plan with the owner. It should use what they leave, not compete.

## Behaviour

- **Pausing.** Usage is checked every 5 minutes while a worker runs. The worker pauses at 85% of the
  5-hour limit or 90% of the weekly one. It also pauses when the owner is back and the last hour's rate
  would reach 100% before the reset. If usage can't be read twice in a row, it pauses.
- **How it pauses.** A file per task asks for the pause. A hook sees it and defers the main session's
  next tool call, whatever the tool: today's guard looks only at `Bash`. Subagents finish first. The
  report call is never deferred.
- **Going on.** When starting is allowed again, the same session resumes with the same settings and no
  prompt. Resuming adds a new claim for that session, so it counts as running again. A paused task goes before new ones. The time paused doesn't count towards `worker_hours`.
- **Not a failure.** A pause is its own status, `paused`, and not an attempt. A paused task can't be
  edited, or run a second time; removing it gives up its session. If the session can't be
  resumed, the task starts again on its earlier branch, as a stopped one does today.
- **The page** says why work is paused and when it is expected to go on. "Pause autopilot" now also
  pauses the running worker, and "Keep going" lets a paused one go on while usage
  is under the marks for starting.

## Acceptance checks

- [x] Given a running worker, when "Pause autopilot" is pressed, then it pauses at its next step.
- [x] Given a worker and usage at 86%, when usage is next checked, then the worker ends with
      `tool_deferred`, the ledger says `paused`, and no attempt is counted.
- [x] Given a paused worker with a subagent running, then the subagent's work is finished and kept.
- [x] Given a paused task and usage back under the marks, then the same session id goes on and the task
      ends with one report and one PR.
- [x] Given a worker that is handing in its report, when a pause is asked for, then the report arrives.
- [x] Tried once by hand: a real worker on Opus in auto mode, in a throwaway repo, paused for over an
      hour and resumed. Done on 30 December 2026, with a tiny task and a pause of 62 minutes.

**Verify with:** `python3 tests/test_autopilot.py`

## Out of scope

Starting tasks, forecasting the week, learning habits, changing a task's model, and use on other
devices.

## Decided already

- Only the standard library. Percentages come from `claude -p "/usage"`, never from tokens.
- The owner's own work comes first. When unsure, workers wait.

## Agent may decide

Where the pause file lives, how the last hour's rate is kept, and the wording on the page.

## Needs

Claude Code 2.1.349 or later, which keeps deferred calls in order when several are made at once.
