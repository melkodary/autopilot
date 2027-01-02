# Activity: what you asked for, and where it is

**Status:** approved by the owner on 2 January 2027, with the assumptions as written. Not built yet. Open the [mockup](mockups/2027-01-01-control.html#log) in a browser: the
"Activity" button at the top and the list under it are this spec, and so is the "Undo" in the line at the bottom.
Everything in it is invented. Where the two differ, this spec is right.

The owner finds that the page lacks "connectivity or control", and wants "more intuitive actions that seem live". Today a
button answers with one line at the bottom that is gone after 6 seconds. Whether the task that was asked to run did start,
and what was removed by a slip of the hand, is nowhere.

[Features](https://github.com/melkodary/autopilot/blob/022c14aed29df720dec2dcf8f1d361fe7f208dd1/docs/specs/2027-01-02-features-design.md) has to be merged first, or this starts from its PR: both add to the top of the
page and to `page/src/api/actions.ts`.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `sonnet` | `medium` | A list kept by the page of what its own buttons did, and one new command that puts a removed task back |
| All of it | Review: can "Undo" put back something other than what was taken, or over something newer? | `sonnet` | `medium` | Every undo is an action that exists, but the wrong one would surprise |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-activity --type build --source docs/specs/2027-01-02-activity-design.md --after autopilot-features --model sonnet --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | The list is kept in this browser, for a day, at most 50 lines. Another browser doesn't see it, and neither does what was done with `autopilot.py` | It is about what you pressed here. The ledger doesn't have every action, such as a removal | A new ledger line for every action, and the page reads them |
| 2 | Six things can be undone: removing a queued task, a pause, "merge by itself", a new order, a new group, and a note that wasn't read. All else says nothing, and a merge says "can't be undone". Breaking up a group can't be undone: its own text and its session would be lost | Each is undone by an action that is there, but putting back a removed task | More, one by one, each with its own way back |
| 3 | "Undo" is offered for 10 minutes, and for an order or a note only on the newest such line. A task that is put back has lost its tie to the decision it came from, if it had one | After that the queue may have moved on | It stays for the whole day |
| 4 | The line at the bottom stays for 6 seconds, as today, now with "Undo" in it | The list keeps what it said | It stays until it is closed |

## What it does

- **A button "Activity" at the top**, beside the switch for dark and light. It shows "2 in progress" while that many of
  its lines are. Pressing it opens and closes a list under it, the newest first, and Esc closes it without going up a screen. With nothing in it: "Nothing
  yet. What you do on this page shows here."
- **A line for each thing a button did**: what, to which task, when, and where it is now. The task's name opens it.
  - Asked to run: "asked 23:11", then "started 23:11 · at work", then how it ended, such as "needs you" or "done".
  - Asked to pause or to stop: "pauses at its next step", then "paused".
  - A note: "not read yet", then "read 23:19".
  - Sent changes, conflicts to solve, or going on from there: as asked to run.
  - Everything else is done when it is said: "Blog removed · 23:02".
  - One that was refused says why, in red, and is never in progress.
- **In progress** are the lines of the first four kinds until their last state. A note whose run ended before it was read
  says "it ended before reading this", and is over.
- **Undo**, on the lines of assumption 2 and in the line at the bottom. It does the opposite, adds a line of its own,
  "Blog is back in the queue", and the first line loses its "Undo". If it can't be done any more, it says why, as every
  refusal.

## How it is built

- `page/src/lib/activity.ts`: a `Store` of the lines, `{id, at, path, task, session?, name, text, undo?, refused?}`, written to
  `localStorage` on every change and read when the page opens. Lines older than a day are dropped then, and all but the
  newest 50.
- `page/src/api/actions.ts`: `act` and the functions beside it add a line when the server has answered, with the words
  they `say` today. So do the places that post by themselves: `/send` in `page/src/screens/decisions/cards.ts`, `/group`
  in `page/src/screens/queue/ticked.ts`, and `/tell`, `/untell` and `/stop` in the live panel. `say` in
  `page/src/lib/say.ts` takes an optional undo, which `page/src/shell/Shell.tsx` shows as a button in the line at the
  bottom.
- **Where it is now** is not kept: it is read from the queue that the page has, `useQueue()`, by the task's id, each
  time the list is drawn. For a note, from `/api/live` of its session, asked while a note is in progress. Once its task
  runs no more, the note is over.
- Esc is caught before `page/src/parts/Screen.tsx` gets it, as `page/src/screens/queue/ticked.ts` does.
- **What undoes what**:

  | Done | Undone by |
  |---|---|
  | `/remove` of a task without sent changes | `/restore`, new |
  | `/pause` with `on` | `/pause` with the other `on` |
  | `/merge-by-itself` | the same with the other `on` |
  | `/order`, the newest | `/order` with the order from before, kept in the line |
  | `/group` that made a new group | `/ungroup` of that group |
  | `/tell`, the newest | `/untell`, and for "Pause first" also `/pause` with `on` false |

  A `/group` that added tasks to a group that was there has no undo.

- `core/tasks.py`: `restore(name)`. `remove` returns where it kept the file, `kept_as`, and `page/actions.py` hands that
  file's name to the page as the answer of `/remove`. `restore` takes such a name, refuses one that is not a file in
  `store.REMOVED`, and refuses with "a task called … is in the queue again" if the queue has a file of that name, or the ledger a claim for
  it from after the removal. Else it moves the file back into the queue. It does not go by `known_tasks`, which would
  refuse every task that ever ran. A task that was in a group comes back alone, at the end of the line.
- `page/src/shell/Top.tsx` gets the button, and a new `page/src/shell/Activity.tsx` the list.

## Checks

- Given a queued task, when it is removed on the page and "Undo" is pressed, then its file is in `local/queue/` again with
  the same text, and the list has two lines.
- Given a removed task and a new task of the same name, when "Undo" is pressed, then 409 with "a task called … is in the
  queue again", and the new one is as it was.
- Given `/api/restore` with a name that has a `/` in it, or of no file in the removed folder, then 409 and nothing moves.
- Given an order changed by dragging, when "Undo" is pressed, then `/api/order` is sent with the order from before.
- Given a line that is 11 minutes old, then it has no "Undo".
- Given two changes of the order, then only the second line has "Undo".
- Given a group that was broken up, or a task that was added to a group that was there, then its line has no "Undo".
- Given a "Pause first" note, when "Undo" is pressed, then the note and the `.asked` file are both gone.
- Given the list open on a task's screen, when Esc is pressed, then the list is closed and the screen is the same.
- Given a task asked to run, then the button says "1 in progress" until the queue has it among those that need you or are
  done, and then says nothing.
- Given an action that the server refuses, then its line is red with the reason and has no "Undo".
- Given 51 lines, or one from 25 hours ago, when the page is opened, then 50 are left, or that one is gone.
- Given a reload, then the list is as it was.

To verify:

```
python3 tests/test_autopilot.py Queue Groups Page Shots
python3 tests/check_types.py
python3 tests/shots.py / /queue --js "$('activity').click()"
python3 tests/test_autopilot.py Rules
```

The checks of the list itself are cases in `tests/test_shots.py`, which drives a browser. The ages are made by writing
older lines into `localStorage` before the page is read.

## Not in this spec

What autopilot did by itself while the owner was away: that is [the bell](https://github.com/melkodary/autopilot/blob/7150efa24e18bb5abf1b2db0ce4642c0f2363573/docs/specs/2027-01-01-bell-design.md). And undoing a mark on
a decision, a retry, or a change of the settings.
