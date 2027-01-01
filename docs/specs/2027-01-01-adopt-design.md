# Adopting one of your own sessions as a task

**Status:** draft of 1 January 2027, not approved and not built. Open the [mockup](mockups/2027-01-01-sessions.html) in a
browser: "Step 2" in its yellow bar is this spec. Press "Adopt" on "Export the orders as CSV" to see what follows. Everything in it is
invented. Where the two differ, this spec is right.

It builds on [the list of sessions](https://github.com/melkodary/autopilot/blob/6d4e66de28f20aef219bdc0a254b5beb7d4c8107/docs/specs/2027-01-01-sessions-design.md), which is merged, and reads transcripts with `core/transcript.py`.

In the owner's words, this step "does more work by pulling its records or transcripts from the brake.py (maybe brake.py files needs to be broken
up to share some functionality)". An adopted session gets a place beside the workers' tasks: what it cost, its subagents, its branch and its PRs, with "Merge".

**Adopting changes nothing in the session**, and nothing in when a task starts or the brake stops something.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `opus` | `medium` | It puts a new kind of line in the ledger that every part of autopilot reads, and moves code out of the brake. A mistake in either stops tasks, or lets a runaway go on |
| All of it | Review: does anything that reads the ledger take an adopted session for a worker? Does the brake stop what it stopped before? | `opus` | `medium` | The tests can't show all of it, and a miss is costly |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-adopt --type build --source docs/specs/2027-01-01-adopt-design.md --model opus --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | A session that closes isn't over. An adopted task is over when the PRs it made are merged or closed and the session has been closed for a day, when you put it away, or when Claude Code deleted the session | Closing says little: sessions here stay open for days, a restart of the Mac closes all of them, and each can come back under its ID | Over as soon as it is closed, and adopted again by itself when it comes back. That gives a pair of lines for each time |
| 2 | Its PRs are also read from the session's own file, where Claude Code notes each PR that the session made | By branch alone, only the PR of the branch it is on now is found. One session here had made 4 PRs | Only the PR of the branch it is on now shows, and the earlier ones are lost |
| 3 | Its open PR doesn't count towards the results that wait for your review, and isn't under "Needs you" | You made it yourself. Counted, two of your own PRs would stop all tasks in that repo | It counts like a worker's |
| 4 | Its cost stays out of the figures on models and on merged PRs | You may do many things in one session, and you led it | A kind of its own in those figures |
| 5 | The line for its end keeps the PRs, the cost and the number of subagents | Claude Code deletes a session 30 days after its last use. Without them, the history would be a name | Only how it ended is kept, and the rest goes after 30 days |
| 6 | A session of yours in the folder of an autopilot task can't be adopted | Its branch and PR are that task's, so both would show and count them | "Adopt" is there too, and the PR shows on both |

## Where this differs from what you settled

- **The claim line is as you said, but I would give it a type of its own**, such as `adopt`. Parts of autopilot that run a task take every claim for a
  worker's: an adopted one would count as a running task, so that nothing starts, and as no work of yours, so that tasks start while you are in it. So
  [one place hides these lines](#in-the-ledger) from all that doesn't ask for them. A new type would be passed over without that, also by an older version.
- **"The transcripts are read once" holds for each program.** The page and `watch` are two, and share the code and not what was read. Sharing that too would mean
  writing it down every 15 seconds. Reading again is cheap: see [what was tried](#what-was-tried).

## What it does

### Adopt

- **"Adopt"** is on each row marked "Yours". After a press the mark is "Adopted", and the row unfolds.
- **There is no button** on a session in a worktree that autopilot made, which begins with `autopilot-`. It says "It is in the folder of an autopilot task, so it
  can't be adopted." Its branch and PR are that task's. Nor is there one without an ID, or while the list is old.
- **Its name** as a task is the session's name at that moment, made like any task's: "shop-export-the-orders-as-csv", and with "-2" if that is taken. Without a
  name it is `shop-session-4c3a`. It keeps it when the session gets another one. The row in Sessions always shows the session's own name.
- **While it is open** it can be adopted at any time, also while it works. What it shows follows what the session does.

### What an adopted row shows

- **One line under the name**: the branch, the subagents, the cost and the PR, such as "orders-csv · 2 subagents · about $14.20 · PR 41 open".
- **Unfolded**: a row for each PR, what it can do, "Open" to its own screen at `/queue/<task>`, and "Put away".
- **Its own screen** has the same as the unfolded row, with its name as the title. Once it is over, that address says "That task isn't in the queue any more", as for any other.
- **The cost** is for the whole session, from before it was adopted too, at API prices.
- **The branch** is the one that is open in the session's folder now, while the session is open. Once it is closed, or the folder is gone, it is the last one in the
  session's file: by then somebody else may have switched that folder. With no git there, no branch shows.

**Several branches or PRs.** A session can go from one branch to the next. Its PRs are:

1. each one that Claude Code noted in the session's file as made by it, in a line of type `pr-link`
2. the PR of its branch on GitHub, if that isn't one of those and no worker's task has it. Not for `main`, or a folder that is on no branch: then GitHub isn't asked

The first kind always stays, also when a worker reviews that PR later. One PR shows as "PR 41 open", and more as "3 PRs, 1 open". Each has its state, and each open
one its own "Merge". Two adopted sessions in the same folder can both show the PR of its branch.

**On `main`, with no PR**, it says "no PR", and there is no "Merge".

### What it can do

One function works this out each time it is asked, for a worker's task and an adopted one, and nothing of it is kept. Each is **yes**, **no** or **lost**, with the
reason in words:

| | A worker's task | An adopted one |
|---|---|---|
| History and statistics | Yes | Yes: "It is in the nights once it is over. Its cost is counted apart from the workers'." Lost, in the night's row of one that is `gone`: "Claude Code deleted its session, so its cost and its PRs aren't known." |
| PR tracking and merge | Yes, if it has a PR. No: "It has no PR." | Yes, with the PR. No: "No PR yet: its folder is on main.", "No PR yet.", or "None of its PRs is open." Lost: "The repo shop isn't in config.json any more." |
| Report and decisions | Yes, once it reported. No: "It hasn't reported yet." | No: "A session that autopilot didn't start was never asked for a report." |
| Follow-up | Yes, once it is done. No: "It isn't done yet." Lost: the words of `follow_up.hindrance()` | No: "Started outside autopilot" |

- **No** leaves the control out everywhere. The line in the unfolded list stays, in grey, with the reason.
- **Lost** leaves the control in place, in grey, and the reason is beside it.
- The list shows only on adopted tasks. A worker's screens stay as they are.
- **With conflicts**, the PR says "It conflicts with main." There is no "Resolve conflicts", as that is a follow-up. It adds: "Ask its session to
  resolve it, or queue a PR review that links it."
- **"Merge" asks first**, as always. If the session is working then, the question begins with "Its session is still working."

### When it is over

| What is so | What the page says | A result line? |
|---|---|---|
| The session is in the list | Working, Waits for you or Idle | No |
| It isn't, in a list that is up to date | Closed | No. Opened again with the same ID, it is open again by itself |
| It has been closed for a day, Claude Code noted a PR that it made, and no PR of it is open | Merged, or Closed without a merge if none was merged | Yes |
| It is closed and Claude Code deleted its file, so nobody can open it again | Gone | Yes, without cost or PRs: they went with the file |
| You press "Put away", open or not | It leaves the queue | Yes |

- **`watch` looks for this every 5 minutes**, only at adopted tasks that aren't over. It asks GitHub only about those that were closed for a day.
- **These decide nothing**: a list that is old, that failed, or that had entries which couldn't be read; a repo that isn't in `config.json` any more, whose sessions aren't in the list; and a PR, or the
  search for the PR of its branch, that GitHub didn't answer. `github.find_pr()` gives None for "no PR" and for "no answer", so this needs one that tells them apart.
- **A day**, because a restart of the Mac closes a session that is between two PRs. `watch` notes in `local/sessions.json` since when an adopted one is missing, and forgets it when it is back.
- **A PR found only by its branch doesn't end it**, as another session may have made it. If that one is open, it does keep the task from ending.
- **Opened again after it is over**, the session is "Yours", with "Adopt". Adopting it again gives it the same task name.
- **`/clear` starts another session** with a new ID in the same window. That one is "Yours", and the adopted one is closed. So is a copy made with `--fork-session`. Nothing
  follows by itself, as what comes after `/clear` is mostly other work.
- No notification comes when it is over: you were there.

### Where it shows

- **The queue** has a group "Adopted" after "Waiting", with all that aren't over, open or closed. It isn't in line: it has no number, can't be moved, run, edited or grouped, and the menu's number for the queue doesn't count it. No task
  can run after it: `--after` refuses its name.
- **The overview** doesn't show it.
- **The nights**: once it is over, it is on that day, in a panel "Your own sessions" under "What ran". The row has how it ended, its name, repo, subagents,
  cost and links to its PRs. It isn't in the headline, the strip, the marks in the menu or "worked 1 h 15 min". A day with nothing else is listed too, and says "Nothing ran". One
  that you put away without a PR isn't shown, so a wrong press leaves no trace.

## How it is built

### In the ledger

```json
{"type": "claim", "origin": "adopted", "task": "shop-export-the-orders-as-csv", "repo": "shop", "session": "…", "at": "…"}
{"type": "result", "origin": "adopted", "task": "…", "repo": "shop", "session": "…", "status": "over", "why": "merged", "prs": ["…"], "cost": 14.2, "agents": 2, "at": "…"}
```

- `why` is `merged`, `closed`, `gone` or `put away`. A worker's claim gets `"origin": "worker"`. One without it, from before this, is a worker's.
- **`store.events()` leaves out every line with `origin` `adopted`**, unless it is asked for them with `adopted=True`. So all that reads claims and results today
  goes on as it is. That matters most for these, which would otherwise be wrong:

| What reads claims | What would happen |
|---|---|
| `history.running()` and `worker.tidy()` | It counts as a running task for hours, or gets a result "stopped" |
| `owner.active()` | Your work in it doesn't count as you being there, so tasks start |
| `Others.since()` in `brake.py` | The brake never looks at it |
| `history.in_a_row()` | Its end wipes out a failure, so autopilot doesn't stop itself |
| `nights()` | It has no `run`, so the page can't show any night |

- **Three ask for them**: the new `core/adopted.py`, `tasks.known_tasks()` so that no task gets the same name, and `nights()` for its panel. `tasks.check_after()` then has to refuse
  an adopted name, or a task would wait for it forever.
- **Step 1's list** marks a session "Autopilot task" by the claims of workers only.
- A merge on the page writes its `merge` line with the `origin` too.
- **An old `watch` can go on for hours after the update**, as long as a task runs, and it must not meet such a line. So the new one writes `"adopts": true` into
  `local/sessions.json`. Without that there is no "Adopt", and `/adopt` refuses with "Autopilot was just updated. Try again when the running task has ended." An older version that is put back later would stop at
  them, and say "something is wrong". The PR says so, with how to take the lines out.

### The rest

- **`core/meter.py`**, new, gets `PRICES`, `cost`, `session_of` and `Meter` from `brake.py`, which imports them, so `brake.cost` and `brake.Meter` still work. `Meter` can then
  also add up a whole session, from its beginning. `used()` gives the same for it: dollars, and how many subagents. The brake's own two meters stay at 10 minutes.
  [The brake on the page](https://github.com/melkodary/autopilot/blob/a02faa380ef4d6ecbfa1dc10fdf4dfa4f2c9c2e2/docs/specs/2027-01-01-brake-design.md) is built, and gave `Meter` a `window` in seconds. Use that.
- **One `Meter` for all adopted sessions** is kept in the page's server, with a lock around it, and one in `watch` for the result lines. The oldest file is read first, so a request
  that a copied session repeats counts once, if both are adopted. When another one is adopted or is over, it starts anew. Else the order of adopting would decide who pays.
- **Counted, not told.** Claude Code also writes its own total into a session, which the page shows for workers. That one is for the whole window: after `/clear` it holds the session before
  it too. So an adopted cost is added up from its requests, and says "about".
- **`core/adopted.py`**, new: which are adopted and not over, adopting, putting away, the branch and the PRs of one, and whether it is over. `pr-link` lines are read along
  with the cost, so each file is read once. Of each, only the link is used, and only if `github.PR_URL` fits it.
- **`core/abilities.py`**, new: the function of [what it can do](#what-it-can-do). For a worker's task it asks `follow_up.hindrance()`, and `can_go_on()` in `cards.py` goes through it, with
  the same answers as today.
- **GitHub is asked as little as now.** The page shows each PR as it was last seen. `/check?task=` asks about an adopted task when its row is unfolded or its screen opened. A PR nobody has looked at yet says "PR 41", without a state.
- **Merging**: `merging.about()` and `merge()` take the PR from a worker's result. They get a way to be given an adopted task and the number of one of its PRs, which has to be in its list. The
  rest stays: the same checks, the question, the commit that was shown, and pulling `main`. For an adopted one the answer never has `conflict`, which is what brings up "Resolve conflicts". The page keeps
  what it knows of a PR by task (`prKey` in `page/src/api/queries.ts`), so there it has to go by task and PR.
- **`/adopt` and `/put-away`** are new in `page/actions.py`, and only the page can do them, like merging. `/adopt` takes a session's ID, which has to be in the kept list and marked "Yours". Adopting, putting away and the
  look of `watch` are in two programs, so each goes through `store.alone`, and looks inside it whether that is still to be done.
- **`docs/how-it-works.md`** gets a section on adopting, the lines in the ledger and the new files. Today it says that of your sessions only times are read. Of an adopted one it is also token counts, the
  branch and links to PRs. Never what was said.

## Acceptance checks

- [ ] Given an idle session of yours, when you adopt it, then the ledger has one new line, its row says "Adopted", and no file of the session has changed.
- [ ] Given two presses at once, then there is one line. Given a session ID that isn't in the list, one of a worker, or one in an `autopilot-` worktree, then `/adopt` refuses it.
- [ ] Given an adopted session that is open and one that is closed, then the next task starts as it would without them, `list` and `next` say the same, "Run now" says nothing of other tasks, and no result
      line comes after an hour.
- [ ] Given an adopted session that was used a minute ago, then autopilot waits because you are working. Given one that uses $21 in 10 minutes, then the brake stops it as one of yours.
- [ ] Given a failed task, then an adopted one that is over, then a failed task, then autopilot has stopped itself.
- [ ] Given two adopted sessions with open PRs in a repo where one result may wait, then a task there still starts.
- [ ] Given a session with $3 of its own, $2 of each of two subagents, and a request that is in its file twice, then it says "2 subagents" and "about $7". When $1 is added, only the new part is read.
- [ ] Given a session that made PRs 39, 41 and 44, now on the branch of 44, then all three show. Given one without `pr-link` lines, then the PR of its branch shows. Given a folder on `main`, or on no branch, then it says "no PR", and GitHub isn't asked.
- [ ] Given a list without `"adopts"`, as an older `watch` writes it, then there is no "Adopt", and `/adopt` refuses.
- [ ] Given PR 41 that the session made, and a finished review by a worker that links it, then 41 and its "Merge" are still on the adopted task.
- [ ] Given a closed session whose checkout was switched to a branch with a merged PR, then that PR isn't shown, and nothing ends. Given an open one that made no PR, on such a branch, then the PR shows, and it doesn't end it.
- [ ] Given a checkout that is on the branch of a worker's PR, then an adopted session in it doesn't have that PR.
- [ ] Given a folder that is gone, then the last branch in the session's file is used.
- [ ] Given a closed session with PR 41 open, then it is under "Adopted" as "Closed". When it is resumed under its ID, it is open again, with no new line. When 41 is merged and it has been closed for a day, then one result line says `merged`, with the PR and the cost. After 23 hours there is none, and being opened again starts the day anew.
- [ ] Given PR 41 merged while the session is still open, then there is no result line until it has been closed for a day.
- [ ] Given PRs 41 merged and 44 open, then it isn't over. Given 41 merged and, each alone, a list that is 3 minutes old, one with an entry that couldn't be read, the repo not in `config.json`, or a search for the branch's PR that fails, then it isn't either.
- [ ] Given a closed session whose file Claude Code deleted, then it ends as `gone`, and the night says that its cost and its PRs aren't known.
- [ ] Given "Put away" on an open one, then its row says "Yours", and it can be adopted again under the same task name.
- [ ] Given a night with two tasks and an adopted one that was merged, then the headline says two, and the panel has one. Given a day with only the adopted one, then that day is there.
- [ ] Given an adopted task, then `add --after` its name is refused, and a new task with the same name gets "-2".
- [ ] Given each answer in the table of what it can do, for both kinds of task, then the function gives its answer and reason. Given an adopted PR with conflicts, then there is no "Resolve conflicts".
- [ ] Given two open PRs of one session, when you merge one, then the other still has its "Merge", and only the first was merged.
- [ ] Given a repo that was taken out of `config.json`, then its adopted task is still shown, without a state, with "Merge" in grey and the reason.
- [ ] Given "Put away" pressed while `watch` ends the same task, then there is one result line.
- [ ] Given a copied session that was adopted first and its original after it, then the page and a `watch` that just started give the same cost for each.
- [ ] The tests in `tests/test_brake.py` pass without a change to what they expect.
- [ ] `tests/shots.py /sessions /queue /nights`: as in the mockup. What you unfolded, the focus and the scroll position stay when the page refreshes. By hand, with `--stay`: all of it by keyboard only.
- [ ] By hand, on this Mac, with a temporary `AUTOPILOT_HOME`: adopt a throwaway session in a terminal, close it, resume it, and use `/clear`. The page says what this spec says each time.

**Verify with:** `python3 tests/test_autopilot.py Adopting`, a new group, with `Braking Watching Starting Merging Page`. Then `python3 tests/shots.py /sessions /queue /nights`, and the full run in CI.

## Later: follow-up in an adopted session

Sending changes, or a conflict, to a session that autopilot didn't start. Not part of this. It would take:

1. **A second path through `follow_up.py`.** All of it expects autopilot's own worktree: `tree_of()` makes its name from the task, and `bring_back()` makes it again. Your session is in
   your checkout, or in a worktree with another name, perhaps with edits of yours that aren't committed. Running there would mix the two. The safer path is a copy (`--fork-session`) in a new worktree on the
   PR's branch, which leaves your session alone. That copy doesn't know what you say in the session afterwards.
2. **The worker's rules, in a session that began without them.** The hook that keeps a worker from merging and the permission mode are given at each start, so they would hold. The [brief](../../agents/worker.md)
   was never read, so the message has to bring it along, and the form of the report. What you told the session earlier, such as "push to main", is still in it. Only the hook stops that.
3. **From then on the copy is a worker**, with a claim of its own: for the brake, for whether you are there, and for the limits. The adopted session stays yours.
4. **A trial on throwaway sessions first**, as the [session view](https://github.com/melkodary/autopilot/blob/6d4e66de28f20aef219bdc0a254b5beb7d4c8107/docs/specs/2026-12-31-session-view-design.md#opening-it-in-claude-code) did: whether a copy starts in another folder than the session's, whether the hook refuses a push to `main` in
   it, whether it can pause and go on, and what happens while the session itself is open. That spec found already that one session opened twice writes to one file in two branches, and that a paused one then can't go on.

It is about as much work as this step, and the riskier one. Until then, you can queue a PR review that links the PR.

## Out of scope

Follow-up. Adopting a session that is closed: open it again first. Adopting by itself. Renaming an adopted task. Splitting the cost of a session over its PRs. What was said in a session.

## Decided already

By the owner: the button and that it changes nothing in the session. A claim line with `origin` as its only stored fact. One function for what a task can do, with reasons, never stored. Left out if it never had it, and grey if it lost it. No follow-up, with "Started
outside autopilot". The cost from the brake's own counting, in a module that both share. The branch from git and the PR from GitHub, worked out fresh. What the row shows and unfolds.

## Agent may decide

Names in the code, small changes in wording, and how the queue's answer carries the adopted tasks.

## What was tried

On 1 January 2027, with Claude Code 2.1.358. Of the sessions, only times, token counts, IDs, branches, folders and PR links were read, and whether a command made a PR:

| Tried | What happened |
|---|---|
| Adding up the whole of ten open sessions, with today's `Meter` | 0.24 seconds |
| The same for the largest session here, 255 MB | 1.04 seconds, and then nothing until it grows |
| PRs in those ten sessions | Two had made any: one 2 and one 4. Each of the 6 was in a `pr-link` line, and no other PR was |
| The branches in the session's file | The one with 4 PRs named only 1 branch. So the file's branches don't find them |
| Claude Code's own total against the counting | In the 3 sessions that had one, $11.00 to $14.69, $10.08 to $6.13 and $2.16 to $1.14. The first was written before the session went on. Why the others are higher wasn't looked into. A total that goes on after `/clear` would explain it |
| Resuming, `/clear`, `/exit` and a hard kill | In [the list's spec](https://github.com/melkodary/autopilot/blob/6d4e66de28f20aef219bdc0a254b5beb7d4c8107/docs/specs/2027-01-01-sessions-design.md#what-was-tried) |

## Not certain

- **`pr-link` lines aren't documented**, and a transcript's form "changes between versions". Without them the PR of the branch is still found.
- **Six PRs in two sessions** are few to say that only PRs the session made are noted.
- **That Claude Code's total goes on after `/clear`** is a guess from the numbers. The spec doesn't depend on it: counting is right either way, apart from the prices that the [statistics spec](https://github.com/melkodary/autopilot/blob/6d4e66de28f20aef219bdc0a254b5beb7d4c8107/docs/specs/2027-01-01-statistics-design.md#what-was-tried) found out of date.
