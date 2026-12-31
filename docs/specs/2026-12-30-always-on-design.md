# Autopilot, always running

**Status:** the plan was approved on 30 December 2026. The answers below were assumed and are the
owner's to correct. Built in two PRs: this spec first, then
[pausing](2026-12-30-usage-limiter-design.md). The nightly run, its dispatcher, `runs_at` and
`tasks_per_repo` were removed on 31 December 2026, so what is said of them below is history.

**Answers assumed, riskiest first**

1. **No more nightly report in the Claude app.** The page and a notification on the Mac replace it. So
   nothing reaches the owner's phone, unless they look at the PRs on GitHub.
2. *No longer so: [pausing](2026-12-30-usage-limiter-design.md) is built.* Until pausing is built, a task that has started runs to its end, up to `worker_hours`, also when the
   owner comes back, and can use up the rest of the 5-hour limit. So the owner leaves this off, apart
   from trying it, until pausing is built too.
3. The limit of two tasks per repo per night goes away. The limit on results waiting for review stays,
   and is what keeps work from piling up.
4. After two failures in a row, nothing starts until the owner says so.
5. While a worker runs and the Mac is on power, autopilot keeps it awake. Closing the lid still stops it.

## Why

Tasks wait for 01:11 even when the owner is away all afternoon. Work should start whenever there is a
task and room for it.

## Behaviour

**Switching it on.** `python3 autopilot.py on` has macOS start two things at login and restart them if
they crash: the program that runs tasks, and the page. `off` removes both, and lets a running task
finish. Neither uses any tokens itself. `on` says to switch off the nightly task in the Claude app,
which autopilot can't do. If both are on, still only one worker runs at a time.

**Starting a task.** The next task starts within a minute once all of these hold:

- it is ready, by the same rules and in the same order as today
- the owner hasn't used Claude Code on this Mac for 30 minutes. Autopilot's own workers don't count
- usage is under the `stop_at_…` marks. Over only the Fable mark, Fable tasks wait and others go on
- nothing else is running
- the owner hasn't pressed "Pause autopilot", and it hasn't stopped itself after failures

If usage or the owner's activity can't be read, nothing starts, the page says so, and it tries again a
few minutes later. The queue's files are looked at every few seconds, GitHub at most every five minutes.

**Who counts as the owner.** Any Claude Code request on this Mac, except from a worker, its subagents, or
a session started inside a repo's `.claude/worktrees/autopilot-*` folder.

**One task, one process.** The program starts each task as its own `autopilot.py work` process, in a new
session, and holds no lock itself. So the ledger's lock still means "a worker is running", "Run now" works
while the program is idle, and `off` or a restart of the program leaves the task running. When the
program comes back and the lock is held, it waits.

**The nightly run obeys too.** While both exist, `work` starts nothing when held by the owner or stopped
after failures. Only `run <task>`, which is "Run now", ignores that.

**When something goes wrong**

- **A worker hits a usage limit** (`limited`): nothing starts until the latest reset that `/usage` shows for
  a limit at or over its mark, or for an hour if there is none. As today, that isn't an attempt.
- **It stops itself** when the last two results are both `failed`, or the last three are all `limited`.
  This is counted from the ledger, since `on` or the last "Go on", so a restart doesn't clear it. The page
  says so and offers "Go on". Any other result starts the count again, except `stopped`, which is skipped.
- **A worker can't start,** for example because `claude` isn't found: that is now `failed`, not `stopped`.
- **A `work` process dies and leaves its worker behind,** which is so when a claim has no result and nobody
  holds the lock, whatever the claim's age. The program finds the worker by its session id in the list of
  processes, stops it and what it started, and records `stopped` with its branch. Then the task starts
  again on that branch. If that happens to a task twice in a row, it waits for the owner.
- **Autopilot's own files change:** the program ends itself between tasks, and macOS starts it with the new
  ones. If they can't be read as Python, it carries on with the old ones.

**The page**

- The strip at the top says what is happening and why, for example:
  - "Running: Dark mode, for 12 minutes"
  - "Waiting: you're working. Starts when you've been away for 30 minutes"
  - "Waiting for the weekly limit, which resets on Wed 6 Jan at 20:00"
  - "Nothing to do" / "Paused by you" / "Stopped after two failures" / "Not switched on"
- **"Keep going"** ignores the owner being active until the 5-hour limit resets, or for 5 hours if no reset
  is shown. The marks still hold.
- **"Pause autopilot"** starts nothing until it is pressed again, also after a restart.
- "Run now" works as today, whatever these say, unless a worker is running.
- "Next run" becomes "Next". The Nights tab stays as it is, with a date as the run's name. A date without
  a closing note no longer says that one is missing.
- An open page refreshes every minute, not only while a task runs.

**What the nightly run did until now.** The program saves its last usage reading, for when the page can't
read it. `runs_at` no longer drives the page's warnings, and `tasks_per_repo` counts only for the nightly
run.

**Notifications.** The Mac shows one when a task ends or has a question, and when autopilot stops itself.
Not when it only waits.

## Acceptance checks

With a temporary `AUTOPILOT_HOME` and a stand-in worker, unless it says otherwise:

- [ ] Given an owner who is away and usage under the marks, when a task is added, then it starts within
      a minute, and the next one follows when it ends.
- [ ] Given the owner made a request 10 minutes ago, then nothing starts and the page says why. Given
      only a worker made one, then the next task starts.
- [ ] Given usage over a mark, or unreadable, then nothing starts. Given usage back under it, then a task
      starts without anyone doing anything.
- [ ] Given two failures in a row, or three `limited`, then nothing starts until "Go on", also after a
      restart. Given one `limited` and usage under the marks, then nothing starts for an hour.
- [ ] Given `claude` can't be found, then the task fails, and isn't started over and over.
- [ ] Given the program is killed while a task runs, when it comes back, then that task goes on and no
      second one starts. The same for a task started with "Run now".
- [ ] Given the `work` process is killed too, then its worker is stopped before anything starts, and no
      attempt is counted.
- [ ] Given activity that can't be read, then nothing starts and the page says why.
- [ ] Given `off` during a task, then the task still ends with its result in the ledger.
- [ ] Given "Pause autopilot", when the program restarts, or the nightly run calls `work`, then still
      nothing starts, but "Run now" does. Given "Keep going", then an active owner doesn't hold it back.
- [ ] Given only the Fable mark reached, then a Fable task waits and an Opus task starts.
- [ ] By the owner, once: `on`, log out and in, and one small real task goes from queued to a PR. Then `off`
      leaves nothing behind in `~/Library/LaunchAgents`.

**Verify with:** `python3 tests/test_autopilot.py`. Tests use stand-ins for the transcripts and LaunchAgents
folders, `launchctl`, `osascript` and `caffeinate`, and never the real ones. An agent that builds this
never runs `on` or `off` for real, and reports the check by the owner as not run.

## Out of scope

Pausing a running worker (the second PR), several workers at once, notifications on the phone, opening
the page from another device, and running while the Mac sleeps.

## Decided already

- Only the standard library, one Mac, one owner. No server and no message broker.
- macOS runs it (`launchd`), for this user only, without administrator rights.
- Workers still start with `claude -p`, with the same settings, guard and brief.
- The program decides in code. No Claude session acts as dispatcher, so `agents/dispatcher.md` goes once
  the owner has switched over. Until then the nightly run keeps working.
- Percentages come from `claude -p "/usage"`, as on the page.
- The two buttons' state is kept in `local/`, so it outlives a restart.

## Agent may decide

Names of files and functions, how often to look, how to tell that the owner is active from the local
transcripts (only times, session ids and folders may be read, not messages), and the exact wording on the page.

## Needs

Nothing new to install. **Tried on 30 December 2026** with a temporary job that `launchd` started:

- Claude Code was signed in, read `/usage`, and finished a small task in auto mode in its own worktree
- `gh` was signed in, and `git` could read from GitHub
- after the job was killed, macOS started it again about ten seconds later
- a process in its own session went on when the job was removed
- it needs a `PATH` written into the job, since `launchd` doesn't read the shell's settings

Not tried: starting at login, a push to GitHub from such a job, and running for days.
