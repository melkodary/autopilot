# The brake, live on the page

**Status:** draft of 1 January 2027, not approved and not built. Open the [mockup](mockups/2027-01-01-brake.html) in a
browser. The yellow bar switches the screens, the states, and dark and light. On "Brake, live", press "Let time pass" to see
a task reach the limit. All sessions in it are invented. Where the two differ, this spec is right. What the mockup has in
Statistics is in [the spec for the last 30 days](2027-01-01-brake-history-design.md), which is built after this one.

The brake stops a session that uses $20 of tokens, at API prices, within 10 minutes. In the owner's words: "currently its
not clear how it works or when it will brake or why it brakes". The page shows nothing of it until it has stopped
something. This shows how close every session is now, and what made it climb.

**Nothing changes in when the brake stops a session, or how.**

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build: what is kept and answered, in `core/` and `page/*.py`, with the tests | `opus` | `medium` | The behaviour is settled. But it touches `brake.py`, where a mistake stops the owner's own work or lets a runaway go on |
| All of it | Build the page's part, in `page/*.js` and `page/page.css`: panel, bars, meter and graph | `sonnet` | `medium` | About half of the work, at half the price. The mockup has the markup, and `draw()` and `put()` already keep the focus |
| All of it | Review: does the brake still stop what it stopped before, and nothing else? | `opus` | `medium` | The tests can't show all of it, and a miss is costly |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-brake-live --type build --source docs/specs/2027-01-01-brake-design.md --model opus --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | The page works the numbers out from the files Claude Code keeps, instead of the brake writing down what it sees | Nothing new is written every 15 seconds, it works while autopilot isn't running, and the graph has its whole hour at once. It took 0.17 seconds ([tried](#what-was-tried)) | `watch` and each worker's script write a file at each look. The graph then begins empty after each start |
| 2 | While autopilot isn't running, your own sessions aren't shown. One that is stopped already still is, because the hook goes on blocking it | Nothing would stop the others, so a bar with a red mark would be untrue | They show without the mark |
| 3 | Amber begins at 60% of the limit, $12 of $20 | In the last 30 days 13 of 297 sessions got that far, about one every two days. Seldom enough to mean something | One number |
| 4 | There is no guess of when it will stop, such as "in 3 minutes" | Use comes in bursts, so the guess would mostly be wrong | A line on the task's meter |
| 5 | A session that answers a question about a decision isn't shown | It is short, and you didn't start it as a session | It shows under its task's name |

## Words

- **What a session uses**: its tokens in the 10 minutes before a moment, at API prices, with its subagents. It is the brake's own
  number, apart from up to 15 seconds between two looks.
- **From when it counts** is the brake's rule too. Each of these is a start: when changes sent to it began, when it was
  stopped, when you let it go on, and when its run ended. What it uses now counts from the latest.
- **A paused task that goes on is the exception**: then the end of its run is no start any more. Its own brake counts from
  its beginning, or from when the changes sent to it began (`since` in `kinds.py`), and so does the page.
- **A point in the graph** counts from the latest start before that moment. Else a start would wipe out the climb before it.
- **Close**: at 60% of the limit or more. The limit is `brake.limit(config)`, so it follows the setting. A task that already
  runs is still stopped at the limit it started with.
- **Autopilot isn't running** when `store.watching()` says so. That is not the switch at the top: with that off, no task
  starts, but the brake still looks at your sessions.
- **Dollars are rounded down.** $19.70 rounded up would say "$20 of $20" of a session that goes on. `spending()` rounds down
  too, so the notification says the same.

## What it does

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
  - autopilot not running: "Your own sessions aren't watched, because autopilot isn't running."
- **A stopped session of yours shows what it had used when it was stopped**, not what it uses now. It stays here and in
  "Room to run" until you let it go on, also when it has used nothing for an hour.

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
- **A session that was stopped** in the last hour has a red cross where that was, and "when it was stopped at 05:14". If you
  let it go on, its line goes on and the cross stays.
- With the hook off, the limit says "you're notified" for your own session, and "it's stopped" for a task.
- **Pointing at the graph** shows the time and each session's dollars then. With the keyboard, the graph takes the focus, left
  and right move by a minute, and Escape ends that first, before it goes up a level. Left and right do nothing else meanwhile.
- **"The last hour as a table"** unfolds the same for every 10 minutes.
- After six names: "8 quieter". Their lines are there either way.
- **It follows by itself**, every 15 seconds while the page is visible. What is pointed at, the focus and the open
  table stay.
- Nothing in the last hour: "No session used anything in the last hour." While autopilot isn't running: "No task used anything
  in the last hour."

## How it is built

- **`/brake`** answers with the limit, whether autopilot runs and the hook is on, and for each session its name, whether it is a
  task and which, its dollars, its subagents, what those used, and when it was stopped. The graph's points are only in
  the answer when the Brake screen asks for them.
- **The page has a `Meter` of its own**, with 70 minutes instead of 10: the hour, and the 10 minutes before its
  first point. So how far back it goes becomes a value of each `Meter`, and the brake's two stay at `WINDOW`. `used` adds up all
  that is kept, so it also gets an end, and the page always asks for 10 minutes. Several requests can come at once, so a
  lock is around it.
- **All starts of a session** come from one function. What `Others.since()` gives the brake stays as it is: for a running
  worker that is "never", because its own script looks at it, and the page needs the real start.
- **Each stop is kept.** `watch` adds a line of type `brake` to the ledger when it stops a session of yours, as the
  [bell](2027-01-01-bell-design.md) describes, with the dollars as a number. Whichever is built first adds it. For a task,
  its result says `runaway` already.
- **So is each time one goes on**, with whether you did it or it was forgotten after 7 days. Letting it go on deletes its file
  in `local/stopped/`, so without these lines the graph would lose the cross and the start after it. `local/allowed/` stays as it
  is, for the brake. Times in the ledger are whole seconds, so a start is the second after.
- **The stop and the notification come first.** A line that can't be written is only logged, and the other sessions are still looked at.
- **The file in `local/stopped/`** also keeps the dollars, the subagents and what those used, as numbers. One from before this has
  them only as text. Then it says "Stopped", with a full bar and no dollars.
- **Names**: a task has its own, a session of yours what `Others.title()` says. That one reads the whole file, so the name is kept,
  and then only the new part of the file is read.
- **Only times, token counts, names and folders are read**, as today. Never what was said.
- `/brake` reads no git and no GitHub. If it fails, the page shows no Brake panel, and the Brake screen says "This
  can't be read now. It is tried again by itself." A page that is newer than its server does the same.
- The graph is an SVG, made in the browser.
- `docs/how-it-works.md` gets the new lines in what it says of the history.

## Acceptance checks

- [ ] Given a task's session with $16 in the last 10 minutes, then the side panel, "Room to run" and the task's screen say $16 in amber, and
      the brake's own `used` gives the same.
- [ ] Given sessions with $11.90 and $3, then the side panel is one line, and the task has no meter. With $12, both show.
- [ ] Given $19.90, then it says $19. Given a limit of 30 in the settings, then $16 isn't close, and the bars end at $30.
- [ ] Given $16 that was used 11 minutes ago, then the session is at $0 now, and the graph still shows the climb.
- [ ] Given $9 used 50 minutes ago and $18 used 5 minutes ago, then it says $18.
- [ ] Given a task that used $9, was paused, went on 3 minutes later and used $5, then it says $14, and its own brake gives the same.
- [ ] Given changes sent to a task whose session used $18 a minute before, then it starts at $0, and the graph keeps the $18 before that.
- [ ] Given a session of yours that was stopped at $21, then it is first in the panel, in red, and its line ends in a cross. When you let it go on
      and it uses $2, then it says $2. 20 minutes later the graph still has the climb, the cross, and $2 after it.
- [ ] Given that session, stopped and left for two hours, then the panel still says it was stopped at $21, and the graph has no line for it.
- [ ] Given a file in `local/stopped/` without the numbers, then the panel lists it as stopped, and the others as always.
- [ ] Given a ledger that can't be written, when two sessions go over, then both are stopped and notified.
- [ ] Given the hook off, then the panel says so, also while nothing is close.
- [ ] Given autopilot not running, a task that runs, and two sessions of yours of which one is stopped, then the task and the stopped one
      are listed. Given only the switch at the top off, then all three are.
- [ ] Given a session and its subagents that used $3 and $13, then it says "$13 of the $16".
- [ ] Given a request that is copied into a forked session, then it counts once.
- [ ] Given `/brake` that fails, then the rest of the page works as before.
- [ ] Given the graph with the focus and a time that is pointed at, when new numbers come, then both stay. Escape ends the
      pointing, and a second Escape goes up.
- [ ] The tests in `tests/test_brake.py` pass without a change to what they expect.
- [ ] Each state of the mockup, as `tests/shots.py` takes it: nothing scrolls sideways, and nothing is told by colour alone. By hand,
      with `--stay`: all of it by keyboard only.

**Verify with:** `python3 tests/test_autopilot.py Braking` and the new tests, then
`python3 tests/shots.py '' '#queue/two-search' '#room' '#brake'`. Its made-up home needs sessions that used something, and a
way to choose the state: quiet, close, stopped, hook off and not running. Then the full run in CI.

## Out of scope

- Another rule for the brake, such as one for several sessions together, or stopping a session by hand from here.
- Switching the hook on from the page. It changes the owner's settings for every session, so it stays a command.
- The three prices that the [Statistics spec](2027-01-01-statistics-design.md#what-was-tried) found out of date. The brake and these screens
  count them too high in the same way, until its first phase corrects them.

## Decided already

By the owner: a side panel, the bars in "Room to run", and a live graph on a screen of its own, one click from the panel. The
history goes in Statistics, in a spec of its own.

## Agent may decide

Names in the code, small changes in wording, the exact size of the graph, and whether the page asks `/brake` along with
`/program` or on its own.

## What was tried

On 1 January 2027, with today's `Meter` on the owner's own sessions, reading only times and token counts:

| Tried | What happened |
|---|---|
| A first look at the last 70 minutes, in 2,035 files of 6 GB, without names | 0.17 seconds, for 14 sessions |
| A second look right after | 0.04 seconds |
| `Others.title()` on a file of 255 MB | 0.32 seconds, too long for every 15 seconds |
