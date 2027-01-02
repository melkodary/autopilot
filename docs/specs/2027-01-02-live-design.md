# A running task, live: see it, tell it, stop it

**Status:** approved by the owner on 2 January 2027, with the assumptions as written. Not built yet. Open the [mockup](mockups/2027-01-01-control.html#queue) in a browser: the
"Running" rows and the panel at the right of its screen 1 are this spec. Everything in it is invented. Where the two differ,
this spec is right, and [what the mockup shows that this leaves out](#not-in-this-spec) is listed.

The owner wants "more control of sessions created or running" and "better interfacing with the live session". Today a running
task is a row that says "Running, for 14 min". What it does shows only on its own screen. The owner can ask it to pause,
which waits for its next step and for its agents, and can say nothing to it.

[Going on in the same session](https://github.com/melkodary/autopilot/blob/db19a531bee3bbd5c04a17952eb39cdd47ba12dd/docs/specs/2027-01-01-go-on-design.md)
made the ⓘ part, `page/src/parts/Info.tsx`, that this uses. If [one interface to the agent](https://github.com/melkodary/autopilot/blob/068a21caa23e32904fabc073daed9c9a9c0418cd/docs/specs/2027-01-01-agent-interface-design.md)
was built before this, some names below have moved behind its `Agent`: do the same at their new places.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `opus` | `medium` | It changes the loop that watches every worker and the hook that every worker's step goes through |
| All of it | Review: can the hook now block or lose a step, and can "Stop now" lose a report that was just written? | `opus` | `medium` | A mistake in either costs a worker its work, and the tests can't show every order of events |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-live --type build --source docs/specs/2027-01-02-live-design.md --after autopilot-go-on --after autopilot-talk --model opus --effort medium --task "Build it"
```

## Tried first

With Claude Code 2.1.358, `claude -p`, and a `PreToolUse` hook given by `--settings`:

- A hook that prints `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "…"}}` and exits 0 lets
  the step run, and the session reads the words: told to end its answer with a certain word, it did.
- A session that was paused by `"permissionDecision": "defer"` and goes on with `--resume` runs the hook again for the step
  it paused at. A note that was put there meanwhile reached it the same way.

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | A note reaches the worker itself at its next step, never one of its subagents. While it only waits for agents it reads nothing, and a note it never read is removed when the run ends | A hook can't wake a session that waits. The page says "not read yet" until it is read | Nothing cheaper exists. The other way is to start workers so that they take messages all the time, which changes how every worker starts and ends |
| 2 | "Stop now" ends the worker within seconds and kills what it started. A step in the middle and agents at work are lost, and so is a report that it wrote but didn't hand back yet, as while it waits for agents in the background. Commits and files stay, and it waits for you as a paused task | That is what "now" means. "Pause" stays for the careful way | It asks first, or it is only offered once "Pause" has waited for a minute |
| 3 | What the session cost so far shows while it runs, as "about $1.80", counted from its answers so far, earlier runs of the same session included. Today the page leaves it empty until the run ends | You asked for more of what is known. It can be a little low while an agent's answer is still coming | It stays empty while it runs |
| 4 | The words of a note are kept in `local/notes/`, and are not written to the ledger | They are yours, and the session's own file has them too | A ledger line for each note |
| 5 | On the queue the panel shows one running task: the first, or the one whose "Live" you pressed | One panel fits beside the queue | A panel for each, one under the other |
| 6 | There is no switch for notes or for "Stop now" | Each does nothing until you press it | A tick for each on the settings screen |

## What it does

- **A running row says what the worker is at.** Under the name: what it does now, then "2 agents at work" if any, then
  "last step 5 s ago". At the right: "14 min · about $1.80 · 3 h 46 left". Each part is left out when it isn't known. On
  the queue and on the overview.
- **The live panel** is the "Now" part that a task's screen has today, with more in it, and it also shows on the queue, at
  the top of the side column. With several running tasks each row gets a "Live" button that chooses whose panel that is.
  From top to bottom:
  - What it does now, the command under it, and its agents and background commands, as today.
  - An agent with nothing new for 5 minutes says "Nothing new for 9 min" in amber, with an ⓘ: "An agent that is quiet
    this long may be stuck, or in a long command. You can tell the worker to check on it, or stop the task. Its work is
    kept."
  - Three figures: "Worked", "Used so far", "May work", the last one being what is left of the longest a task may work.
  - Its last five steps and the link to everything it wrote and ran, as today.
  - "Tell it", then "Pause" and "Stop now".
- **Tell it** is a field, a choice of two, and "Send". Cmd with Enter sends.
  - "At its next step" is chosen at first: the worker reads the note before its next step and goes on without stopping.
  - "Pause first": it pauses at its next step, as "Pause" does, and reads the note when you run it again.
  - A note that waits shows in place of the field: its words, "sent 23:18 · not read yet" and "Take back", which removes
    it and puts its words back into the field. Once read it says "read 23:19", and the field is back under it.
  - The ⓘ beside the choice says: "It reads your note before its next step. While it only waits for its agents, that can
    take a while."
- **Stop now** ends the worker at once. The row says "Stopping", which comes before "Pausing", and has no "Pause"
  button meanwhile. Then the task is with the paused ones as "you paused
  it", as after "Pause". Running it again goes on in the same session, which is told that it was stopped in the middle of
  a step. The ⓘ beside the two buttons says: "Pause waits for its next step and lets its agents finish, which can take
  minutes. Stop now ends it at once: a step in the middle and its agents are lost. Both keep its work and its session."

## How it is built

**Stop now.** A file says it, and the loop that watches the worker acts on it.

- `core/store.py`: `stop_now(session)`, the file `PAUSES / f"{session}.now"`, beside `asked`.
- `core/pausing.py`: `Pause` keeps it as `self.now`, and `clear()` removes it too.
- `core/worker.py`: a class `Cut(str)`, "why a worker was ended at once". In `launch`'s loop, before `pause.brake.look()`
  and `pause.look()`, which can take most of a minute while the usage is read: if `pause.now.exists()`, then `stop(p)`.
  `stop` now returns what the worker printed. If that is an answer with a report, `launch` goes on as if the worker had
  ended by itself. Else it returns `None, [], Cut(store.BY_OWNER)`.
- `how_it_ended` gives `("paused", error, True)` for a `Cut`, before it looks at anything else. In `run_task`, `by_owner`
  is also true for a `Cut`: the owner may press "Don't pause" while it stops, which removes `asked`. `tidy` removes the file
  with the other two.
- `page/actions.py`: `stop(task_id)` for `/stop`. Like `pause`, it refuses with "That task isn't running any more." Else it
  touches `store.asked(session)` first, so that the result counts as the owner's, and then `store.stop_now(session)`.
- A `work` from before the update doesn't know the file. It sees only `asked`, and pauses at its next step.

**A note.**

- `core/store.py`: `NOTES`, the folder `notes` in `LOCAL`, made absolute as `PAUSES` is, because the hook runs in the
  worktree. `/tell` makes the folder. A note that waits is the file `NOTES / session`, as JSON:
  `{"at": <ms>, "words": "…"}`. One that was read is `NOTES / f"{session}.{<ms when read>}"`.
- `agents/worker-settings.json` gives `agents/guard.py` a second place, `'NOTE'`, and `Claude.guard` in `core/claude.py` fills it in
  with `store.NOTES / session`, as it does `PAUSE`. The claim of such a run gets `"notes": true`. A worker from before the
  update has the old settings and the new hook, so the hook must go on as today when it is given no second place.
- `agents/guard.py`, in this order: the pause, as today. Then its rules, as today. Then, only if nothing was refused, the
  session is the worker's own (`agent_id` is empty), the step is not `StructuredOutput`, and the file of "Pause", which is
  the first place with `.asked` after it, is not there: rename the note to its read
  name, read it, and print `additionalContext` with "A note from the owner, who is watching this run. Take it into account
  from here on, and say in your report what you did about it:" and the words. Renaming comes first, so that of two steps at
  once only one hands it over. Whatever goes wrong here, the hook ends with 0 and prints nothing: a note must never block a
  step.
- `page/actions.py`: `tell(sent)` for `/tell`, with `task`, `words` and `pause`. It refuses if the task isn't running, if
  the words are empty or longer than 2,000 characters, and with "This task started before notes could be sent." if its
  claim has no `notes`. With `pause` it touches `store.asked(session)` first: the worker hears of a pause up to 2 seconds
  later, and must not read the note before. Then it writes the note, replacing one that waits. `untell(sent)` for `/untell` removes the note that waits, or refuses with "It has read
  that already."
- `core/worker.py`, `run_task` and `tidy`: when a result has no `seconds`, which is how one says that its session goes on,
  a note that still waits is removed.

**What the page is told.** `page/session.py`, `live(id)`: the answer gains, in every state

- `worked`: milliseconds, the claim's `seconds` and the time since this run began. `left`: what is left of
  `limits.worker_hours`.
- `cost`: "about $1.80", or "". From `costs.part` over `agent.recorded()`, as `page/spent.py` reads them, from the session's
  first claim on, also when it is only counted. Worked out at most every 30 seconds for a session, and "" if it can't be read.
- `newest` for each of `agents`, which only `now` has: when its file last got a line.
- `notes`: the last five of this session, oldest first, each `{words, at, read}`, where `read` is null while it waits.
- `stopping`: whether the file of "Stop now" is there. `can_tell`: whether its claim has `notes`.

These go into `Live` in `page/src/api/server.ts`.

**The page.** `page/src/screens/task/Live.tsx` moves to `page/src/parts/Live.tsx` and gets the new parts. The task's screen
uses it as today. `page/src/parts/Running.tsx` asks `useLive` for each running row, and the queue's screen puts the panel
over its side column. `PauseButton` gets a sibling `StopButton` in `page/src/parts/TaskButtons.tsx`.

## Checks

- Given a worker in the middle of a long command, when `/api/stop` is sent for its task, then within 30 seconds the worker
  and what it started are gone, the ledger's last line has `status` "paused", `by_owner` true and `cut` true, and neither
  of the two files is left.
- Given that task, when it is run again, then Claude is started with `--resume` and the same session, and is told
  `kinds.CUT_OFF`.
- Given a stand-in worker that prints its answer with a report when it is asked to end, when `/api/stop` is sent, then the
  result is `done` with that report, and the file is gone.
- Given `/api/stop` and then `/api/pause` with `on` false before the worker is gone, then the result still has `by_owner`
  true.
- Given no running task of that name, when `/api/stop` or `/api/tell` is sent, then the answer is 409 with "That task isn't
  running any more." and no file is written.
- Given a note that waits, when the hook is run for a step of the worker's own, then it prints the words as
  `additionalContext`, ends with 0, and the note has its read name. Run again, it prints nothing.
- Given a note that waits, when the hook is run with an `agent_id`, or for `StructuredOutput`, then it prints nothing and
  the note still waits.
- Given a note and a `git push origin main`, when the hook is run, then it refuses with "Autopilot rule:" and the note
  still waits.
- Given a note and the pause file, when the hook is run, then it defers and the note still waits.
- Given a note and only the `.asked` file, when the hook is run, then it prints nothing and the note still waits.
- Given the hook with one place only, as a worker from before has it, then it pauses and refuses as today.
- Given a task whose claim has no `notes`, when `/api/tell` is sent, then 409 and no note is written.
- Given a note that is not JSON, or a folder that can't be written, when the hook is run for an allowed step, then it ends
  with 0.
- Given `/api/tell` with 2,001 characters, then 409. With `pause` true, then the note is there and so is the `asked` file.
- Given a note that was read, when `/api/untell` is sent, then 409 with "It has read that already."
- Given a run that ends as `failed` with a note that waits, then the note is removed. As `paused`, or as `limited` with
  `seconds`, it stays.
- Given a running task with two agents, one of them quiet for 9 minutes, then its row says "2 agents at work" and the
  panel says "Nothing new for 9 min" for that one. `tests/shots.py` gives one of its made-up agents such an old line.

To verify:

```
python3 tests/test_autopilot.py Stopping Pausing PausingByHand GoingOn Guard GuardPauses Session SessionPage Page
python3 tests/check_types.py
python3 tests/shots.py / /queue /queue/two-search
python3 tests/test_autopilot.py Rules
```

And the hook live, as `AGENTS.md` says for a change of `agents/guard.py`, once more with a note: put one where the settings
say, ask for `echo hi`, and the note must have its read name afterwards.

## Not in this spec

Of the mockup's panel: "Where the time went" and the lines of CPU and memory, which are in
[what a run used](2027-01-02-used-design.md). And: a note to a paused or finished task, the notes in "everything it wrote
and ran", the ⋯ menu of a row, and the Space key.
