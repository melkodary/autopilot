# Your own sessions, on the page

**Status:** approved by the owner on 1 January 2027 and built the same day, with the five assumptions as written: see
[Decided while building](#decided-while-building). Open the [mockup](mockups/2027-01-01-sessions.html) in a
browser: "Step 1" in its yellow bar is this spec, and "Step 2" is [adopting a session](https://github.com/melkodary/autopilot/blob/6d4e66de28f20aef219bdc0a254b5beb7d4c8107/docs/specs/2027-01-01-adopt-design.md), which was
built after this one. All sessions in it are invented. Where the two differ, this spec is right.

In the owner's words: "is it possible to also somehow track in autopilot tasks or sessions that are launched here and not
explicitly as tasks noted down in autopilot?" This step is only the list: what is open now, in which repo, and whether it is
working.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `sonnet` | `medium` | It follows what is there: a thread of `watch`, a kept file, an answer and a screen. Nothing in it can stop or start anything |
| All of it | Review: a command that fails, hangs or changes, and sessions that are autopilot's own | `sonnet` | `medium` | There a wrong list looks like a right one. A miss costs little, as the list changes nothing |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-sessions --type build --source docs/specs/2027-01-01-sessions-design.md --model sonnet --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | The list is read every 30 seconds while autopilot runs, also when nobody looks at the page | Step 2 has to know when a session closed. It takes about 1% of one processor core | Only while the page is open. Step 2 then notices a close later |
| 2 | There is a third state, "Waits for you": the session asks for a permission or an answer | Claude Code tells it apart, and it is the one you want to see. Calling it idle would hide it | It shows as idle |
| 3 | A list older than 2 minutes still shows, without the states, and says from when it is | What was open is still useful. What it did then is not | Only the sentence shows, without the rows |
| 4 | A session that answers your question about a decision is marked "Autopilot task" too, and leads to that task | Its ID is in the ledger, on a `copy` line instead of a claim | It is left out of the list |
| 5 | Closed sessions aren't noted, so they can't be listed later | See [what that would cost](#noting-closed-sessions-not-worth-it) | A step of its own, after step 2 |

## What it does

- **"Sessions" in the menu**, between "Nights" and "Room to run", with the number of rows. The screen is at `#sessions`.
- **A row for each open session in the folder of a configured repo**, also in a worktree under it. It has the name, the repo,
  how long it has been open, and one of these:

| Claude Code says | The row says |
|---|---|
| `busy`, or `working` for a background session | Working |
| `waiting`, or `blocked` | Waits for you |
| `idle`, or `done` | Idle |
| Anything else, or nothing | Open |

A background session can have both a `state` and a `status`. Then the `state` counts.

- **The order**: those that wait for you, then working, then the rest. In each, the one opened last is first.
- **"Autopilot task"** marks a session whose ID is on a claim. It leads to the task's screen. If the queue doesn't have the task any more,
  it leads to its latest run in the nights, and if that is gone too, it is no link. **"Yours"** marks every other one.
- **A session with no name shows its ID.** That is rare: Claude Code names one that you didn't, such as `blog-3f`.
- **Under the rows**: "4 others are open outside your repos. Only open sessions are listed. One that you close goes from this list."
  With none outside, the first sentence is left out.
- **Nothing open**: "No session is open in your repos."
- The side has "Room to run". The rows have no buttons in this step.

### When the list is old or can't be read

Up to 2 minutes old, the list shows as always, also if the last look failed. After that the states and times go, the
menu has no number, and a notice says why:

| Why | The notice |
|---|---|
| Autopilot isn't running | "Autopilot isn't running, so this list isn't kept up to date. This is how it was at 14:05." |
| The last look failed | "Claude Code's list of sessions can't be read now: “…”. This is how it was at 14:05.", with the first line of what the command said |
| Neither, as after the Mac slept | "This is how it was at 14:05." |
| It was never read | "The sessions haven't been read yet." With a failure or while autopilot is off, its reason as above |

"Isn't running" is what `store.watching()` says, not the switch at the top. With that off, the list is still read.

## What the command promises

Claude Code's documentation calls `claude agents --json` [the supported way to read session state from
outside](https://code.claude.com/docs/en/agent-view), and lists its fields. It says nothing of when `--json` came, and doesn't promise that it
stays as it is. The page that describes it is marked as a research preview. So:

- **Only these fields are used**: `sessionId`, `cwd`, `name`, `status`, `state` and `startedAt`. Others are ignored.
- **`cwd` and `startedAt` are always there**, says the documentation. `sessionId` and `name` are there "when set", and `status` only
  while the process is alive. A background session has a `state`, and can be listed without a process.
- **An entry without a usable `cwd` is left out** and counted: "1 session couldn't be read." An ID that isn't a UUID counts as none, because
  step 2 looks for files with it.
- **The look failed** if the command can't be started, takes over 20 seconds, ends with an error, prints no JSON list, or prints a list in
  which no entry can be used. An empty list is a good answer.
- `README.md` asks for Claude Code 2.1.349 or later. Only 2.1.358 was tried. An older one without `--json` ends in the notice.

## How it is built

- **`core/sessions.py`**, new: runs the command, sorts out what it says, and keeps it in `local/sessions.json`: when, the
  sessions in your repos with their folder, how many others, how many couldn't be read, and why the last look failed. Names of sessions
  outside your repos are never written down.
- **A thread in `watch`** looks every 30 seconds, as `brake.keep_looking` does: the main loop can wait minutes for GitHub. A mistake is
  logged, and the next look comes. A failed look keeps the sessions and their time, and adds why.
- **The command** is `claude agents --json`, with `AUTOPILOT_CLAUDE` in place of `claude` if that is set, and with `shell.clean_env()`. It has to
  be run so that what it writes as an error can be read, which `shell.run` throws away.
- **Which repo**: `cwd` is the repo's folder under `root`, or is below it, both with links resolved. `cwd` is where a session was
  opened, and stays that when it goes elsewhere.
- **Autopilot's own**: an ID on a `claim` or a `copy` line of the ledger. The server works this out when the page asks, so a task that
  has just started isn't "Yours" for 30 seconds.
- **Reading your usage is a session too**, for about 6 seconds each time: `claude -p /usage` shows in the list as an interactive one. So `usage.read()`
  adds `--name "autopilot: usage"`, and a session with exactly that name and an ID that isn't in the ledger is left out and not counted.
- **`/sessions`**, a new answer in `page/data.py`: what was kept, with the marks. It starts no program. The page asks for it along with
  `/program`, every 10 seconds, because the menu needs the number.
- **`page/sessions.js`**, new, has the screen. `address.js` gets the address and `menu.js` the place. Names go in with `el()`, as text.
- While the old server still runs after an update, `/sessions` is a 404. Then there is no number, and the screen says "Reading the sessions…".
- **The stand-in for Claude in `tests/base.py`** has to answer `agents --json` from a file, before it reads its input: today it would take
  this call for a worker. `tests/shots.py` gets sessions in each state.
- **`docs/how-it-works.md`** gets the screen, `local/sessions.json` and `core/sessions.py`. `README.md` gets a few words under "One page for it all".

## Acceptance checks

- [ ] Given a session in `root/one`, one in `root/one/.claude/worktrees/x`, one in `root/one-more` that isn't configured, and one elsewhere, then two rows
      show, with "2 others are open outside your repos."
- [ ] Given a running task and its session in the list, then its row says "Autopilot task" and leads to `#queue/<task>`. Given a merged task that only the nights still have, then it leads to
      its run there.
- [ ] Given a session on a `copy` line, then its row leads to the task that was asked about.
- [ ] Given a session called `autopilot: usage`, then it is neither a row nor counted. The tests' stand-in sees that name when usage is read.
- [ ] Given `busy`, `waiting`, `idle`, `state: blocked` with `status: idle`, `state: working` without a `status`, and `status: napping`, then the rows say Working, Waits for you, Idle,
      Waits for you, Working and Open.
- [ ] Given an entry without a name, then its ID shows. Given one without a `cwd`, then it says "1 session couldn't be read", and the others show.
- [ ] Given a command that ends with "error: unknown option", hangs, prints `{}`, or prints a list of entries that have other fields, then the last
      list stays. After 2 minutes its states are gone and the notice says why. The brake still looks every 15 seconds meanwhile.
- [ ] Given a list that failed once and then worked, then no notice was there.
- [ ] Given autopilot not running and a list from 14:05, then it says so, and the menu has no number. Given only the switch at the top off, then the list is
      kept up to date.
- [ ] Given `[]`, then it says "No session is open in your repos." and the menu says 0.
- [ ] Given a name with `<img onerror>` in it, then it shows as text.
- [ ] Given sessions outside your repos, then `local/sessions.json` has none of their names or folders.
- [ ] `tests/shots.py '#sessions'`: as in the mockup, with the focus and the scroll position kept when the list is read again. Nothing scrolls sideways.
- [ ] By hand, on this Mac: with an open session of your own, `claude agents --json` and the page agree. Close it, and its row is gone within a minute.

**Verify with:** `python3 tests/test_autopilot.py Sessions`, a new group, with `Page Braking`, then `python3 tests/shots.py '#sessions'`, and the full run in CI.

## Noting closed sessions: not worth it

`watch` could note each session it sees, so that a closed one stays listed. **Running it costs next to nothing**: about 10 new sessions a day here, a
few hundred characters each, and no extra look. **Building it costs** a second list on the screen, a rule for how long one stays, and a second sentence on
what the list leaves out.

It gives little for that. A closed session has no state to show. What matters of one is its PR and its cost, and step 2 keeps those for any
session you adopt. To adopt one that you have closed already, open it again with `claude --resume`: it comes back under the same ID, so its row is there within a minute. If you
find yourself doing that often, it is worth a step of its own after step 2.

## Out of scope

Reading transcripts, costs, branches and PRs, which are step 2. Opening, stopping or writing to a session from the page. Sessions on other computers or on the
web. Sessions outside the configured repos, other than their number.

## Decided already

By the owner: the list comes from `claude agents --json`. An ID on a claim is autopilot's, every other one is the owner's. Only sessions in the configured repos show, and a
line counts the others. The place in the menu with a count, the two marks, and the ID where there is no name. `watch` fetches the list and the page reads
what it kept. Only open sessions.

**One thing turned out otherwise.** The command isn't slow here: it took 0.2 seconds with 10 sessions. `watch` still
fetches the list, because the page is asked every 10 seconds by each tab, a busy Mac takes longer, and step 2 needs the list with no page open.

## Decided while building

Riskiest first.

1. **Only the name `autopilot: usage` is left out**, and not every name that begins with `autopilot: `, as this spec said first. A session that you
   open from a worker's can keep the worker's name under a new ID, as after `/clear`. It is yours, and would have been missing without a word.
2. **A session of autopilot shows its task's name**, as in the mockup, and not "autopilot: " with the task's ID. One that answers a question says
   "A question about" that task. If you gave the session another name, that one shows.
3. **Only what the command writes as an error is quoted.** What it prints instead of a list could name sessions outside your repos, and those are
   never written down. Then the notice has words of its own, such as "It didn't give a list".
4. **Folders are compared as the disk does**, so `~/projects` in `config.json` is the same as `~/Projects`.
5. **A list from another day says which**: "This is how it was on Thu 31 Dec at 14:05."
6. **A session with neither a name nor a usable ID** is "A session in" its folder.
7. **While the queue is still being read**, a task that the nights don't have either leads to its screen in the queue.

## Agent may decide

Names in the code, small changes in wording, and the icon in the menu.

## What was tried

On 1 January 2027, with Claude Code 2.1.358, on throwaway sessions and on the sessions that were open:

| Tried | What happened |
|---|---|
| The command, 7 times, with 10 sessions open | 0.19 to 0.22 seconds, and about 0.26 seconds of processor time |
| What was open | 10 sessions: 6 in configured repos, 4 elsewhere. The oldest had been open for 55 hours, and one was a worker |
| `claude -p`, as workers run | In the list while it runs, as `interactive` and `busy`. Gone when it ended |
| Asked for a permission in a terminal | `waiting`, with `waitingFor: permission prompt` |
| Closed with `/exit`, or killed hard | Gone at the next look, half a second later |
| Resumed with `--resume` | Back under the same ID, with a new process |
| `/clear` | **A new ID** in the same process, with the old name. The old ID is gone from the list |
| `--fork-session` | A new ID |
| `claude -p /usage --name "autopilot: usage"` | In the list under that name, and the usage is still read |
