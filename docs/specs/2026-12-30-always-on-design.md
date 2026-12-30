# Autopilot, always running

**Status:** the plan was approved on 30 December 2026. The answers below were assumed and are the
owner's to correct. Built in two PRs: this spec first, then
[pausing](2026-12-30-usage-limiter-design.md).

**Answers assumed, riskiest first**

1. **No more nightly report in the Claude app.** The page and a notification on the Mac replace it. So
   nothing reaches the owner's phone, unless they look at the PRs on GitHub.
2. Until pausing is built, a task that has started runs to its end, also when the owner comes back.
3. The limit of two tasks per repo per night goes away. The limit on results waiting for review stays,
   and is what keeps work from piling up.
4. After two failures in a row, nothing starts until the owner says so.
5. While a worker runs and the Mac is on power, autopilot keeps it awake. Closing the lid still stops it.

## Why

Tasks wait for 01:11 even when the owner is away all afternoon. Work should start whenever there is a
task and room for it.

## Behaviour

**Switching it on.** `python3 autopilot.py on` has macOS start two things at login and restart them if
they crash: the program that runs tasks, and the page. `off` removes both, and lets a running worker
finish. Neither uses any tokens itself. `on` says to switch off the nightly task in the Claude app,
which autopilot can't do. If both are on, still only one worker runs at a time.

**Starting a task.** The next task starts within a minute once all of these hold:

- it is ready, by the same rules and in the same order as today
- the owner hasn't used Claude Code on this Mac for 30 minutes. Autopilot's own workers don't count
- usage is under the `stop_at_…` marks. Over only the Fable mark, Fable tasks wait and others go on
- nothing else is running

If usage can't be read, nothing starts, and it tries again a few minutes later. A new or edited task is
noticed within seconds, and a merge on GitHub within about five minutes.

**When something goes wrong**

- **A worker hits a usage limit:** wait for the reset. As today, that isn't an attempt.
- **Two tasks in a row fail:** stop starting tasks, say so on the page, and offer "Go on".
- **The program crashes or the Mac restarts:** a worker left behind is stopped first, and its task is
  recorded as `stopped`. It then starts again on its earlier branch. Never two workers at once.
- **Autopilot's own files change:** the program loads them between tasks, never during one, and only if
  they can be read as Python.
- **Claude Code or GitHub is signed out:** nothing starts, and the page says which one.

**The page**

- The strip at the top says what is happening and why, for example:
  - "Running: Dark mode, for 12 minutes"
  - "Waiting: you're working. Starts when you've been away for 30 minutes"
  - "Waiting for the weekly limit, which resets on Wed 6 Jan at 20:00"
  - "Nothing to do" / "Held by you" / "Stopped after two failures" / "Not switched on"
- **"Keep going"** ignores the owner being active until the 5-hour limit resets. The marks still hold.
- **"Leave it all to me"** starts nothing until it is pressed again, also after a restart.
- "Run now" works as today, whatever these say, unless a worker is running.
- "Next run" becomes "Next", and the Nights tab becomes "Days", with one row per task as now. Old nights
  stay readable.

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
- [ ] Given two failures in a row, then a third task doesn't start until "Go on".
- [ ] Given the program is killed while a worker runs, when it comes back, then one worker runs, not two,
      and no attempt was counted.
- [ ] Given "Leave it all to me", when the program restarts, then still nothing starts.
- [ ] By hand, once: `on`, log out and in, and one small real task goes from queued to a PR. Then `off`
      leaves nothing behind in `~/Library/LaunchAgents`.

**Verify with:** `python3 tests/test_autopilot.py`. Tests never touch the real LaunchAgents folder.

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
transcripts (only times and session ids may be read, not messages), and the exact wording on the page.

## Needs

Nothing new to install. **Tried on 30 December 2026** with a temporary job that `launchd` started:

- Claude Code was signed in, read `/usage`, and finished a small task in auto mode in its own worktree
- `gh` was signed in, and `git` could read from GitHub
- after the job was killed, macOS started it again about ten seconds later
- it needs a `PATH` written into the job, since `launchd` doesn't read the shell's settings

Not tried: starting at login, a push to GitHub from such a job, and running for days.
