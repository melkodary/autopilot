# The brake, where you can see it

**Status:** draft of 1 January 2027, not approved and not built. Open the
[mockup](mockups/2027-01-01-brake.html) in a browser. The yellow bar switches the screens, the states, and dark and
light. On "Brake, live", press "Let time pass" to see a task reach the limit. All sessions in it are invented. Where
the two differ, this spec is right.

The brake stops a session that uses $20 of tokens, at API prices, within 10 minutes. In the owner's words: "currently its
not clear how it works or when it will brake or why it brakes". The page shows nothing of it until it has stopped
something. This gives an answer to each: how close every session is now, what made it climb, and how often that happened.

**Nothing changes in when the brake stops a session, or how.**

## Who should build it

Two phases, each a task and a PR of its own. The second starts once the first is merged.

| Phase | Led by | Why |
|---|---|---|
| [1: live](#phase-1-live) | **Opus, medium effort** | The behaviour is settled here, so it needs no high effort. But it touches `brake.py`, where a mistake stops the owner's own work or lets a runaway go on |
| [2: history](#phase-2-the-last-30-days) | **Sonnet, medium effort** | It reuses the reading and the drawing of phase 1, and nothing in it can stop a session |

Who leads decides who does each piece. A suggestion:

| Phase | Piece | Agent |
|---|---|---|
| 1 | What the server answers: `core/brake.py`, `/brake`, and their tests | The lead itself |
| 1 | The side panel, the bars and the meter on a task | Sonnet, medium. The mockup has the markup, and the page's own pieces do the rest |
| 1 | The graph, with pointing, keys and the table | Sonnet, high. Redrawing it without losing the focus is the hard part of the page |
| 2 | Keeping each session's highest 10 minutes, and its tests | The lead itself |
| 2 | The Statistics screen and its dots | The lead itself, from the graph of phase 1 |
| Both | Review of the whole change | Opus, high, new to it. In phase 1 it is asked first of all whether the brake still stops what it stopped before |

To queue them, once this is approved and on `main`. Each line is one task, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-brake-live --type build --source docs/specs/2027-01-01-brake-design.md --model opus --effort medium --task "Phase 1"
add --repo autopilot --id autopilot-brake-history --type build --source docs/specs/2027-01-01-brake-design.md --model sonnet --effort medium --task "Phase 2" --after autopilot-brake-live
```

## Assumed, for you to check

Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | The page works both charts out from the files Claude Code keeps, instead of the brake writing down what it sees | Nothing new is written every 15 seconds, it works while autopilot is off, and the graph has its whole hour at once. It took 0.17 seconds ([tried](#what-was-tried)) | `watch` and each worker's script write a file at each look. The graph then begins empty after each start |
| 2 | While autopilot is off, your own sessions aren't shown in the live part | Nothing would stop them, so a bar with a red mark would be untrue | They show without the mark |
| 3 | Amber begins at 60% of the limit, $12 of $20 | In the last 30 days 13 of 297 sessions got that far, about one every two days. Seldom enough to mean something | One number |
| 4 | There is no guess of when it will stop, such as "in 3 minutes" | Use comes in bursts, so the guess would mostly be wrong | A line on the task's meter |
| 5 | A session that answers a question about a decision isn't shown | It is short, and you didn't start it as a session | It shows under its task's name |
| 6 | The Statistics screen begins with the brake alone | The [worker figures](2027-01-01-statistics-design.md) wait for about 30 decided tasks | Phase 2 waits for them |

## Words

- **What a session uses**: its tokens in the 10 minutes before a moment, at API prices, with its subagents. It is what
  `Meter.used` gives, and always the same number as the brake goes by.
- **From when it counts** is the brake's rule too: for changes sent to a finished task, from when they began. For a session you let
  go on, from then.
- **Close**: at 60% of the limit or more. The limit is `brake.limit(config)`, so it follows the setting.
- **Dollars are rounded down.** $19.70 rounded up would say "$20 of $20" of a session that goes on.

## Phase 1: live

### The Brake panel at the side

- On the overview, the queue and the nights, under "Room to run".
- **When nothing is close**, it is one line: "Nothing is close to $20 in 10 min".
- **When one is close or stopped**, it has the two sessions that used the most, stopped ones first. Each has its
  name, "yours" if it is no task, its dollars, and a bar. Under them: "And 2 quieter. Stops a session at $20 in 10 min."
- The bar is full at the limit, with a red mark at its end. It is blue, amber when close, and red when stopped. The
  dollars have the same colour, and "Stopped" is a word too.
- The arrow and "See the last hour" open the [Brake screen](#the-brake-screen).
- **It says when your own sessions aren't protected**, in every state:
  - hook off: "Your own sessions: you're only notified, because the hook is off."
  - autopilot off: "Your own sessions aren't watched while autopilot is off."

### In "Room to run"

- A panel "Brake" under the limits: what it does, in two sentences, and a bar for each session that used something in
  the last 10 minutes. After the first six: "Show 8 quieter".
- Each says whether it is a task or your session, how many subagents it has, and "$16 of $20".
- At the side: what happens to a task and to your own session when it is stopped. With the hook off it also gives
  the command, `python3 autopilot.py hook on`. The page can't switch it on.

### On a task

A running task that is close has "Close to the brake" under its buttons: the bar, how many subagents, and what happens at
the limit. Else there is nothing. "Pause" is right above it, and keeps the work.

### The Brake screen

At `#brake`. In the menu it belongs to "Room to run", and has no place of its own.

- **A line for each session** that used something in the last hour, and a red line at the limit. Each point is what the session
  used in the 10 minutes before it, so a line falls by itself once its use is over 10 minutes old. That is said above it.
- **One session is in colour**, the others are grey. At first it is the one that used the most, or the last that was
  stopped. Pressing a name under the graph picks another, and that stays until you leave the screen.
- **Above the graph**: its name, its dollars, and where they came from, as "Most of it came from its 9 subagents: $13
  of the $16". If the session itself used more than half: "Most of it came from the session itself".
- **A session that was stopped** has a red cross where that was, and "when it was stopped at 05:14". If it goes on,
  its line does too.
- With the hook off, the limit says "you're notified" for your own session, and "it's stopped" for a task.
- **Pointing at the graph** shows the time and each session's dollars then. With the keyboard, the graph takes the focus, left and right
  move by a minute, and Escape ends that first, before it goes up a level. Left and right do nothing else meanwhile.
- **"The last hour as a table"** unfolds the same for every 10 minutes.
- After six names: "8 quieter". Their lines are there either way.
- **It follows by itself**, every 15 seconds while the page is visible. What is pointed at, the focus and the open
  table stay.
- Nothing in the last hour: "No session used anything in the last hour."

### How it is built

- **`/brake`** answers with the limit, whether autopilot and the hook are on, and for each session its name, whether it is a task and
  which, its dollars, its subagents, what those used, and when it was stopped. The graph's points are only in
  the answer when the Brake screen asks for them.
- **The page has a `Meter` of its own**, with 70 minutes instead of 10: the hour, and the 10 minutes before its
  first point. So how far back it goes becomes a value of each `Meter`, and the brake's two stay at `WINDOW`. Several
  requests can come at once, so a lock is around it.
- **From when a session counts** comes from one function that the brake uses too. Today `Others.since()` says "never" for a
  running worker, because its own script looks at it, and `kinds.py` has the real start. The page needs that one.
- **`local/allowed/`** has to keep a file for 70 minutes instead of 10. Else the graph shows a session that you let go on
  above the limit afterwards. The brake only looks at the last 10 minutes, so nothing changes for it.
- **Names**: a task has its own, a session of yours what `Others.title()` says. That one reads the whole file each time, so
  it is kept until the file grows.
- **Only times, token counts, names and folders are read**, as today. Never what was said.
- `/brake` reads no git and no GitHub. If it fails, the page shows no Brake panel, and the Brake screen says "This
  can't be read now. It is tried again by itself." A page that is newer than its server does the same.
- The graph is an SVG, made in the browser. No library.

## Phase 2: the last 30 days

At `#stats`, called "Statistics", in the menu between "Nights" and "Room to run". For now it only has this panel.

- **At the top**: "2 of 297 sessions were stopped. Nine in ten never used more than $7 in any 10 minutes."
- **A dot for each session**, at the day and the height of its highest 10 minutes, with the limit as a red line.
  A red cross is one that was stopped. Pointing at either shows its name, day and dollars.
- **A dot above the line** is a session that went over and wasn't stopped: autopilot or its hook was off, the limit was
  another one, or it was before the brake. The mockup has none.
- **Under it**, as a list: every one that was stopped, with what came of it ("Waits for you", "You let it go on", "Tried again"),
  then the three that came closest. A task leads to its screen, if the queue still has it.
- "See it live" opens the Brake screen, which gets a link back: "The last 30 days, in the statistics".
- With fewer than 10 sessions, the sentence on nine in ten is left out.

**How it is built**

- **The highest 10 minutes of each session are kept** in `local/peaks.json`: when, how much, and how many subagents. Reading 30 days took
  15 seconds, which is too long for each visit. Claude Code also deletes a session after about 30 days.
- **The page's server works them out** in a thread of its own once Statistics is opened, and then only for sessions
  whose files changed. The first time it says "Reading the last 30 days. This takes a moment." Nothing else waits for it.
- **So it isn't empty on the first day**: it has all that Claude Code still keeps.
- **Entries older than 30 days go.** If the file is lost, it is made again.
- **That one of yours was stopped** is nowhere once you let it go on. So `watch` adds a line to the ledger each time, of type `brake`. That is the line
  the [bell](2027-01-01-bell-design.md) needs too: whichever is built first adds it, as it is described there. For a task, its
  result says `runaway` already. Stops of your sessions from before this have no cross.
- **The [Statistics spec](2027-01-01-statistics-design.md) changes in the same PR.** The screen is in the menu, not on a line at the side of the home
  screen. Your own sessions stay out of the worker figures, but not out of this panel. Its choices of time, repo and kind go under this panel, as they don't change it.

## Acceptance checks

Phase 1:

- [ ] Given a task's session with $16 in the last 10 minutes, then the side panel, "Room to run" and the task's screen say $16 in amber, and
      the brake's own `used` gives the same.
- [ ] Given sessions with $11.90 and $3, then the side panel is one line, and the task has no meter. With $12, both show.
- [ ] Given $19.90, then it says $19. Given a limit of 30 in the settings, then $16 isn't close, and the bars end at $30.
- [ ] Given $16 that was used 11 minutes ago, then the session is at $0 now, and the graph still shows the climb.
- [ ] Given a session of yours that was stopped at $21, then it is first in the panel, in red, and its line ends in a cross. When you let it go on
      and it uses $2, then it says $2, also 20 minutes later in the graph.
- [ ] Given changes sent to a task whose session used $18 a minute before, then it starts at $0.
- [ ] Given the hook off, then the panel says so, also while nothing is close. Given autopilot off and a task
      that runs, then only the task is listed.
- [ ] Given a session and its subagents that used $3 and $13, then it says "$13 of the $16".
- [ ] Given a request that is copied into a forked session, then it counts once.
- [ ] Given `/brake` that fails, then the rest of the page works as before.
- [ ] Given the graph with the focus and a time that is pointed at, when new numbers come, then both stay. Escape ends the
      pointing, and a second Escape goes up.
- [ ] The tests in `tests/test_brake.py` pass without a change to what they expect.

Phase 2:

- [ ] Given sessions of 29 and 31 days ago, then only the first has a dot.
- [ ] Given a session with $4, then a quiet hour, then $9, then its dot is at $9 on that day.
- [ ] Given a kept session whose file grew, then only its files are read again. Given one whose file is gone, then its
      dot stays.
- [ ] Given a session of yours that was stopped and let go on, then it has a cross, and the list says "You let it go on".
- [ ] Given a session over the limit that was never stopped, then it has a dot above the line, and isn't counted as stopped.
- [ ] Given the first visit, then the rest of the page answers while the 30 days are being read.

Both: each state of the mockup at 375, 1000 and 1280 px, dark and light, by mouse and by keyboard only. Nothing scrolls
sideways, and nothing is told by colour alone.

**Verify with:** `python3 tests/test_autopilot.py` with the names of the new tests and of `tests/test_brake.py`, then
`python3 tests/shots.py '' '#room' '#brake'`, and in phase 2 `'#stats'`. Its made-up home needs sessions that used something. Then
the full run in CI.

## Out of scope

- Another rule for the brake, such as one for several sessions together, or stopping it by hand from here.
- Switching the hook on from the page. It changes the owner's settings for every session, so it stays a command.
- The three prices that the [Statistics spec](2027-01-01-statistics-design.md#what-was-tried) found out of date. The brake and these screens
  count them too high in the same way, until its first phase corrects them.
- The worker figures of that spec.

## Decided already

By the owner: a side panel, the bars in "Room to run", a live graph one click from the panel on a screen of its own, and
the history in Statistics. And a suggested agent for each phase.

## Agent may decide

Names in the code, small changes in wording, the exact size of the graphs, how close dots are drawn, and whether the page asks
`/brake` along with `/program` or on its own.

## What was tried

On 1 January 2027, with today's `Meter` on the owner's own sessions, reading only times and token counts:

| Tried | What happened |
|---|---|
| A first look at the last 70 minutes, in 2,035 files of 6 GB | 0.17 seconds, for 14 sessions |
| A second look right after | 0.04 seconds |
| The last 30 days, all at once | 15 seconds, for 51,308 requests in 297 sessions |
| The highest 10 minutes of each of them | Half stayed under $1.20, nine in ten under $6.40. 11 were between $12 and $20, and 2 above |
| The oldest file still there | 52 days, so Claude Code deletes later than its 30 days at times |

## Not certain

- **How long the first 30 days take on a busy Mac.** Only tried once. That is why nothing waits for it.
- **Whether 60% stays right** once more tasks run at once. The dots of phase 2 will show it.
