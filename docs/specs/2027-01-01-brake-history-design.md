# The brake in the last 30 days

**Status:** draft of 1 January 2027, not approved and not built. Open the [mockup](mockups/2027-01-01-brake.html) in a
browser and choose "Statistics" in the yellow bar. All sessions in it are invented. Where the two differ, this spec is right.

[The brake, live on the page](https://github.com/melkodary/autopilot/blob/25e1787c8f606eede28eedaaab0331f3ed29dabd/docs/specs/2027-01-01-brake-design.md) is built, and its spec deleted. Its [words](https://github.com/melkodary/autopilot/blob/25e1787c8f606eede28eedaaab0331f3ed29dabd/docs/specs/2027-01-01-brake-design.md#words)
hold here too, and it writes down the stops that this one shows. `brake.starts()` is the function for the starts.

The live part says how close a session is now. This says how often that happens: which sessions the brake stopped, and how
close the others came. So the owner can tell whether the limit is right.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `sonnet` | `medium` | With one `Meter` for the 30 days there is little left to design, and nothing in it can stop a session |
| All of it | Review: forks, follow-ups, and files that are gone | `sonnet` | `medium` | There a wrong dot looks like a right one |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-brake-history --type build --source docs/specs/2027-01-01-brake-history-design.md --model sonnet --effort medium --task "Build it"
```

## Assumed, for you to check

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | The Statistics screen begins with the brake alone | The [worker figures](2027-01-01-statistics-design.md) wait for about 30 decided tasks | This waits for them |
| 2 | The highest 10 minutes of each session are kept in a file of their own | Reading 30 days took 15 seconds, and Claude Code deletes a session after about 30 days | Nothing shows until they are read, each time the page's server started again |

## What it does

At `#stats`, called "Statistics", in the menu between "Nights" and "Room to run". For now it only has this panel.

- **At the top**: "3 of 214 sessions were stopped. Nine in ten never used more than $9 in any 10 minutes." With fewer than 10
  sessions, the second sentence is left out.
- **A dot for each session**, at the day and the height of its highest 10 minutes, with the limit as a red line.
  A red cross is one that was stopped. Pointing at either shows its name, day and dollars.
- **A dot above the line** is a session that went over and wasn't stopped: autopilot wasn't running, its hook was off, the
  limit was another one, or it was before the brake. The mockup has none.
- **Under it**, as a list: every one that was stopped, with what came of it ("Waits for you", "You let it go on", "Left as it
  was", "Tried again"), then the three that came closest. A task leads to its screen, if the queue still has it.
- "See it live" opens the Brake screen, which gets a link back: "The last 30 days, in the statistics".

## How it is built

- **The page's server works them out in a thread of its own**, once Statistics is opened, with one `Meter` of 30 days that it
  keeps. That reads everything once after the server started, the oldest file first, so a request that a fork copied counts for the
  first session. Then it reads only what is new. A fork mostly doesn't say which session it came from, so reading only the
  changed sessions would charge it for all it copied.
- **Nothing waits for it.** Until it is done, what was kept is shown. The first time it says "Reading the last 30 days. This
  takes a moment."
- **The highest 10 minutes of each session are kept** in `local/peaks.json`: when, how much, and how many subagents. A kept dot only goes
  up, and only by requests made since it was kept. So a first session that is gone doesn't charge its fork.
- **They count from the latest start before them**, by the function that the live graph uses.
- **Entries older than 30 days go.** If the file is lost, it is made again from what Claude Code still has.
- **What was stopped** comes from the `brake` lines in the ledger and from `runaway` results. Only a line for a stop counts, not
  one for a session that goes on or uses a lot. Stops of your sessions from before those lines have no cross.
- **The [Statistics spec](2027-01-01-statistics-design.md) changes in the same PR.** The screen is in the menu, not on a line at the side of the
  home screen. Your own sessions stay out of the worker figures, but not out of this panel. Its choices of time, repo and kind go
  under this panel, as they don't change it.
- `docs/how-it-works.md` gets `local/peaks.json` in its list of files.

## Acceptance checks

- [ ] Given sessions of 29 and 31 days ago, then only the first has a dot.
- [ ] Given a session with $4, then a quiet hour, then $9, then its dot is at $9 on that day.
- [ ] Given a session that was read and whose file grew, then only the new part is read.
- [ ] Given a kept session whose file is gone, then its dot stays, also after the server started again.
- [ ] Given a fork with $2 of its own and $18 that it copied, when only the fork grew, then its dot is at $2. The same when the
      first session is gone and the fork's dot was kept before.
- [ ] Given $18 before changes were sent and $10 after, then the dot is at $18, not $28.
- [ ] Given a session of yours that was stopped and let go on, then it has a cross, and the list says "You let it go on". Left for 7
      days instead, it says "Left as it was".
- [ ] Given a session over the limit that was never stopped, then it has a dot above the line, and isn't counted as stopped.
- [ ] Given the first visit, then the rest of the page answers while the 30 days are being read.
- [ ] Given 9 sessions, then there is no sentence on nine in ten. With 10 there is.
- [ ] The screen as `tests/shots.py` takes it: nothing scrolls sideways, and nothing is told by colour alone. By hand, with `--stay`: all
      of it by keyboard only.

**Verify with:** `python3 tests/test_autopilot.py` with the names of the new tests, then `python3 tests/shots.py '#stats' '#brake'`, and
the full run in CI.

## Out of scope

The worker figures of the Statistics spec, and its correction of the prices.

## Decided already

By the owner: the history of stops, and how close sessions came, is in Statistics and not on the Brake screen.

## Agent may decide

Names in the code, small changes in wording, and how dots that are close together are drawn.

## What was tried

On 1 January 2027, with today's `Meter` on the owner's own sessions, reading only times and token counts:

| Tried | What happened |
|---|---|
| The last 30 days, all at once | 15 seconds, for 51,308 requests in 297 sessions. Only tried once |
| The highest 10 minutes of each of them | Half stayed under $1.20, nine in ten under $6.40. 11 were between $12 and $20, and 2 above |
| Which sessions hold requests that an older one has too | 86. Only 10 of them name such an older session |
