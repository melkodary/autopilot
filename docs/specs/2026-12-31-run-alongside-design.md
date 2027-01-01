# Run a task now, next to one that is running

**Status:** built on 1 January 2027, after the owner asked for it, with the assumed answers as written. Changes to decisions
run next to other tasks too. Two checks are still open, at the end of [the list](#acceptance-checks). Open the
[mockups](mockups/2026-12-31-run-alongside.html) in a browser. The yellow bar switches between the screens, how many
tasks run, what "Run now" does, and dark and light. "Run now", "Pause" and the Autopilot switch really work there.
The mockups are the reference for the look, and this spec for the behaviour.

## Assumed, for you to check

These were open. Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | "Run now" is refused next to a task that works on the same PR | Two sessions would push to one branch, and each would undo or miss what the other did | It becomes a warning in the question. One condition |
| 2 | No cap on how many. The question says how many it makes, and how much of the 5-hour limit is used | Each extra one is a press by you. But nobody has measured how fast several use up your plan: see [Not certain](#not-certain) | A setting for the most at once, and one more reason to refuse |
| 3 | The queue starts nothing by itself while anything runs, also when only a task that you started is left | Then more than one runs only when you pressed for it. This is what you were told | The queue counts only its own task, so your "Run now" never holds it up. Two then run at night without a press |
| 4 | Failures and usage limits of tasks that ran at the same time count as one, for "two failures in a row" and "three usage limits in a row" | Otherwise three tasks that hit one limit together switch autopilot off until you switch it on again. That was tried, and it does | They count one by one, as today |
| 5 | Workers are told that others may run beside them: use a free port and a simulator of their own, stop only what they started, and don't use `git stash` | Today a worker may end whatever holds "its" port, which can be the other task's server. The stash is shared by all worktrees of a repo | The paragraph in the brief goes |
| 6 | For one update only, "Run now" next to a running task is refused while a program from before the update still works | [That program ends workers it doesn't know](#an-update-meets-the-old-version) | Nothing to choose: without this, a running task could be lost |

## Why

Your words: "tackle task now on a task even if some task is running. of course if monitor or rate limiter feature
decides to stop it or pause it thats fine."

Today "Run now" says that only one task runs at a time. To start a small task you have to pause the long one, or wait
for up to four hours.

## Where this differs from what you were told

| You were told | Here |
|---|---|
| "Run now" starts it next to whatever runs | The same, except on the same PR (1) and right after this one update (6) |
| The queue stays one at a time, and waits until every running task has ended | The same. A pause ends a run too, so pausing the last one lets the queue go on |
| At a usage limit, running tasks pause and go on one by one | The same, with autopilot on. Once your usage is under that mark again, you can also press "Run now" on a paused one, and it goes on next to the others |
| The brake watches each task separately | The same, and [what follows from it](#limits-the-brake-and-failures) is said below |
| No cap | The same |
| Not mentioned | Failures at the same time count as one (4), and the brief gets a paragraph (5) |

## What you accept with it

- **Your plan is used up faster**, by each task as much as before. Tasks reach the marks for pausing sooner, and what is
  left for you too.
- **Two tasks in one repo** each have their own worktree and branch, but share its ports, its simulator and any local
  database. Their PRs may conflict. Then you queue a task that links the PR, as today.
- **Tasks in different repos** share this Mac too: ports, the simulator, memory and processor. Tests may get slower, or
  fail because they ran out of time.
- **More to review at once.** "Run now" ignores how many results wait for you, so the queue may then hold back that repo.

## Behaviour: "Run now"

**On the task's screen** the button can be pressed while others run. A line under it says "“Offline mode” runs now. You
can run this one next to it." and, if so, "“Offline mode” is in my-app too." It takes the place of "Only one task runs
at a time."

**The question** stays the browser's own. With nothing running it is today's. Else:

> Run “Faster images” now, next to “Offline mode”?
>
> That makes 2 tasks at once, so your Claude usage goes up faster. The 5-hour limit is 38% used now, and tasks pause at
> 85%.
>
> “Offline mode” is in my-app too. They share ports and the simulator, and their PRs may conflict.
>
> Nothing else starts by itself while any of them runs. You can pause each one from this page.

- With more running, the title says "next to 2 other tasks".
- In another repo, the third part is "They share this Mac's ports and simulator."
- If your usage isn't known, that sentence is left out. The percentages are the page's last reading and your settings.
- The command `autopilot.py run NAME` doesn't ask, as today.

**When it starts** the button says "Starting…", then "It runs now, next to “Offline mode”." You can press "Run now" on
another task meanwhile. Tasks get under way one after the other, so the second may take some seconds longer.

**When it is refused**, the reason stands under the button. All of today's reasons stay. The new ones:

| When | It says |
|---|---|
| A running task works on the same PR | "“Offline mode” is working on the same PR, #41. Run this one when that no longer runs." |
| This update isn't complete yet | "Autopilot was just updated, and its old version is still at work. Run this one when “Offline mode” has ended." |
| Another start takes over two minutes | "Another task is still starting. Try again in a moment." |

A task works on the PRs that its sources link, on its own from an earlier run, and on the one that it opened in this run.
That last one isn't in the ledger yet, so GitHub is asked for the PR of the running task's branch.

**What can be run** stays the same: a task that is next, one that waits only for your reviews, or a paused one. One
that waits for another task or for a merge can't, also when that other task is running.

## Behaviour: several running tasks

| Where | One runs | Two or more run |
|---|---|---|
| Home and Queue | Today's line | One panel "Running" with the number, and a row for each, the longest-running first: its state, name, time, repo and its own "Pause". In its heading: "Nothing else starts by itself while any of them runs." Only with autopilot on |
| The top | "Working on Offline mode, for 24 min" | Two: "Working on Offline mode, for 24 min, and Blog search, for 3 min". Three or more: "Working on 3 tasks", which links to the panel in the queue |
| The top, with a pause | "Pausing Offline mode at its next step" | "Working on Offline mode, for 24 min. Pausing Blog search at its next step", "Working on 2 tasks, pausing 1", or "Pausing Offline mode and Blog search at their next step" |
| The top, autopilot off | "Nothing starts after it" | "Nothing starts after them" |
| The menu, beside Queue | Counted with the rest of the queue | How many run, in green, before how many need you |
| Room to run | "A task runs now" | "3 tasks run now". Both say that "Run now" starts another one next to them |
| A running task's screen | As today | Also "Runs next to: Blog search", and "The other tasks go on" under the buttons |
| A paused task | "Goes on: After the task that runs now" | "After the tasks that run now" |
| Its day | One row "Running" | A row for each. The headline counts them, such as "one done, two running" |

- The panel shows every running task, also on the overview, so that each "Pause" is one press away. There, each row also
  has what is known of its run. The task's text is only there while it runs alone.
- Filtering the queue by repo or name filters these rows too.
- Pausing, editing, removing and merging go by the task: only the one that runs can't be edited or removed, and "Merge" is
  refused if any running task works on that PR.
- Each task that ends gives its own notification, as today.
- `list`, `next` and `off` in the terminal name all running tasks.

## Limits, the brake and failures

**The usage limits.** Every running task reads your usage itself every 5 minutes, and pauses at 85% of the 5-hour limit or
90% of the weekly one. So they all pause within about 5 minutes of each other, each at its next step. After the reset
the queue takes them one by one, the one that paused first at the front. With autopilot off, they wait for you.

**While you work**, the pause for the last hour's rate holds only for a task that autopilot started. A task that you
start next to it raises that rate. So autopilot's own task may pause, and yours goes on. It resumes by itself once
nothing runs and the rate allows it.

**The brake** stops a task that uses $20 within 10 minutes. Three tasks that each stay under it can use $60 together, and
nothing stops that but the usage limits. The brake is for a runaway, and three tasks you asked for are none.

**In a row.** Autopilot switches itself off after two failures, or three usage limits, in a row. After a failure or a limit, only
a run that began later says anything new, whether it ends well or not. So:

| What happens | Counts as |
|---|---|
| Three tasks hit the 5-hour limit together | One usage limit. The queue waits for the reset and goes on |
| Two tasks fail while your internet is gone | One failure |
| One ends well, one that ran beside it fails after that, and the next one fails | Two. A success hides no failure that comes after it |
| One fails, and the next one that starts fails too | Two, and autopilot stops, as today |
| It stopped after two, and one that ran beside them ends later, well or not | Still two. It stays off until you switch it on, or until a task that you start after that ends well, as today |
| One fails, one that ran beside it ends well, and the next one fails | Two. Today the success between them would clear the count |

**The time a task may work** and its attempts count for each task alone, as today.

## How it is built

**One lock for each run.** Today the ledger's one lock means "a worker is running", and a run that has no result while the
lock is free has crashed. With several, that lock can't tell which one crashed. So:

| Lock | Held by | Says |
|---|---|---|
| `local/running/<name>`, new. A new name for each claim, noted there as `lock` | The script of one run, from before its claim until after its result | This run is alive. The system frees it the moment the script ends, however it ends |
| `local/start.lock`, new | A run, from choosing its task until its claim is written, and whoever tidies up | Two runs can't choose at once, so the same task never starts twice |
| The ledger's, as before | Every run, but now shared (`LOCK_SH`) | Something runs. `watch` tries to get it for itself alone, as today, and can't while any run has it |

- **Telling alive from crashed:** `store.running()` gives a list. A claim without a result is alive if its lock is held.
  Look with a shared lock, or two that look at the same time take each other for the run. Read the ledger once more
  before calling one crashed: it may have ended in between. If a lock's file is missing, go by the process as today,
  and never end a worker on that alone.
- **Tidying up** also has to happen while others run, before `watch` says "running". A worker whose script is gone has
  nobody to pause it or watch what it uses. `tidy_up` ends only that one. Each start does it too, since `watch` may be off.
- **A start** is, in this order: update stacked PRs and read your usage if by hand, `start.lock` (waits up to two minutes),
  the ledger's lock shared, tidy up, choose, its own lock, the claim. Then it lets go of `start.lock`. Reading your usage
  can take 40 seconds, so it must not hold up another start. A run by the queue ends there if
  anything is alive.
- **Not the process number**, which is in the claim already: a later program can get the same one. **Not a file with the
  time**, which looks old after the Mac slept.

**What assumes one running task today**, and has to go through the list:

| Where | What changes |
|---|---|
| `tasks.py` | `pick` refuses only the queue's runs. `edit` and `remove` check for this task. `listing` gives all |
| `look.py` | Every running task is "running" |
| `stacking.py` | `at_work` gives the PRs of all running tasks, also one opened in this run. `catch_up` asks again right before each push, and holds `start.lock` for that check and the push. Else a task could start in between, and its own push would be rejected |
| `merging.py` | Through `at_work`, and names the task that works on the PR |
| `always.py` | Tidies up first. `off` names all. `program()` gives the running tasks' ids, so the page notices a second one that starts or ends: today it compares only "running" or not |
| `store.py` | `stopped_itself` counts as above. Whether a run began after a result goes by their order in the ledger, not by their times, which are whole seconds |
| `usage.py` | `save` passes over a reading that began before the last saved one. Today a lower one means that the limit was reset, and the last hour is forgotten. With several tasks that read, an older answer can arrive later: 59% after 60% was enough to lose the rate |
| `github.py` | `main_ref` fetches a second time if the first fails: [two at once in one repo clash](#what-was-tried) |
| `actions.py` | `run_now` doesn't refuse, and `pause` finds its task in the list |
| `data.py`, and the page's scripts | The list in `/queue` and `/nights`. `able` no longer turns false while something runs, which hides "Run now" today. "Starting…" for each task instead of one. Nothing in the new page reads `running`: that is for old tabs only |
| `agents/worker.md` | The paragraph of assumption 5 |

**Docs.** `docs/how-it-works.md`: "When a task starts", "Run now", "Pausing", "Stopping what uses too much too fast" and "Two
failures in a row". The README gets half a line.

### An update meets the old version

The page starts again within seconds of an update. `watch` waits until nothing runs, which can take hours. So a new "Run
now" can meet an old `watch` or an old run.

- **An old `watch` ends every worker without a result once it gets the ledger's lock.** That is why each run keeps holding
  it, shared. This was tried: with it the runs went on, without it the old `watch` ended both within seconds.
- **Next to an old run** nothing can start: that has the ledger's lock for itself alone. This gives the second refusal
  above.
- **Next to a new run, under an old `watch`**, a second one is refused too. That `watch` knows only one running task, and could
  push an update to the PR the other works on. A new `watch` writes a mark in `watch.json` as soon as it has its lock, so a
  missing one tells, if `watch` runs at all.
- **A claim without `lock`** is from before, and is judged as today.
- **An open tab from before the update** goes on with its old scripts until you refresh it. So the list gets a new name
  in `/queue`, and `running` stays beside it with the first task. A new tab that still gets an old answer makes a list
  of that one.
- No file moves, so an old program can still check that the new files load.

## With the other specs

- **[Changing decisions](2026-12-31-decision-cards-design.md), phase 2.** It is open as PR #11 now. There "Make them now" is
  refused while another task runs, with "Only one task runs at a time". It becomes what "Run now" is here: the same
  question, the same refusals, and a row of its own in the panel. A follow-up works on its task's PR, so (1) covers a
  review of that PR beside it. PR #11 already counts a running task's own PR in `at_work`. Whichever is built second
  changes that row in the spec, the refusal and the line on "What you want changed". It also has to change what looks at
  one running task there without failing: `being_made` in `decisions.py`, and the uses of `queue.running` in
  `decisions.js` and `task.js`. Else a follow-up that runs second says "Your changes go next" and offers "Take them back". A start takes `start.lock` before
  the lock of the decisions. Phase 3, asking a question beside a running task, has a lock of its own and needs nothing.
- **[Starting while you work](2026-12-31-start-while-you-work-design.md).** That switch is about what starts by itself, this
  about what you press. With both, one task by itself plus those you press is the most. Switched off, it says "The
  running tasks go on." A task that you add raises the rate that holds the queue back while you work, so the switch may
  seem to do nothing more often. The top has two switches then, and the line for two tasks gets its row of its own below
  1000 px, as planned there.
- **[The session view](2026-12-31-session-view-design.md).** Its live check is on each running task's own screen and asks for
  one session, so it works as written. Each entry of the new list needs the `session` that it adds to `running`.
- **[Groups](2026-12-31-group-tasks-design.md).** A group is one run, so one row. Its tasks can't be run alone while it runs,
  and (1) goes by the PRs of all of them.

## Acceptance checks

With the tests' stand-ins and a temporary `AUTOPILOT_HOME`:

- [x] Given a running task, when "Run now" is pressed on two others, then all three run, each with its own time and
      "Pause", and pausing one leaves the others alone.
- [x] Given two running tasks that you started, a ready one and autopilot on, then it starts only after both have ended or
      are paused.
- [x] Given "Run now" pressed on one task four times at once, then it runs once.
- [x] Given three running tasks, when the script of one is killed, then its worker is ended and its result written
      while the others go on, with autopilot on, and at the next "Run now" with it off.
- [x] Given two running tasks and usage at the mark, then both pause, no attempt is counted, and they go on one after the
      other.
- [x] Given a task that autopilot started and one by you, while you work and the rate is too high, then only the first
      pauses.
- [x] Given three tasks that hit a usage limit together, then autopilot waits for the reset and doesn't stop itself. Given
      two failures one after the other, then it does. Each row of the table under "In a row" has a test.
- [x] Given a running task whose source links a PR, then a second task on that PR is refused, "Merge" is refused, and
      `catch_up` leaves it alone. The same for each of three running tasks.
- [x] Given a running task that opened its PR in this run, then a review of that PR is refused beside it.
- [x] Given a task that starts while `catch_up` is at work, then its PR isn't pushed to.
- [x] Given two failures in a row, when a task that ran beside them ends well, then autopilot stays off.
- [x] Given a usage reading that arrives after a newer one, then the last hour's rate stays.
- [x] Given a run or a `watch` with the code from before, then a new run beside it is refused, and none that runs is ended.
- [x] Given a tab from before the update with unsent text, then it still shows the first running task.
- [x] Given two starts in one repo whose `main` has moved, then both start.
- [x] Given two running tasks, when a third ends or starts, then the page shows it within 10 seconds or so.
- [ ] In a browser: every state of the mockup, by mouse and by keyboard only, at 375, 1000 and 1280 px, dark and light. The
      focus stays on "Pause" when another task starts or ends. Seen so far: the states with their texts at 1280 px, the
      panel in each size, a start and a pause by keyboard, and the focus when a task ends. Not every state in each size and theme.
- [ ] By hand, with the real Claude on a throwaway repo: two small tasks at once, one of them paused and run again.

**Verify with:** `python3 tests/test_autopilot.py`, then the checks by hand. `test_only_one_task_runs_at_a_time` changes its
meaning: it then holds for the queue.

## Out of scope

Several tasks at once by the queue itself. A cap. "Pause all" with one press. "Run now" from a row in the queue. Ports or
a simulator handed out by autopilot. Warning that two tasks change the same files.

## Decided already

By you: a task can be started while another runs, and the limiter and the brake may still pause or stop it.

From how the code works: one worktree and one session for each run, which already keeps their files, pauses and costs
apart. The ledger needs no new lock for writing: three programs that wrote 900 long results at once lost none.

## Agent may decide

Names in the code, the name of the list in `/queue`, small changes in wording, and how the locks' files are cleaned up.

## Needs

Nothing new. One PR, medium: the core is small (some 60 lines in the trial), most of it is the page and the tests. Best
after PR #11, which changes the same places.

## What was tried

On 31 December 2026, on a copy with the three locks built in, with the tests' stand-ins for Claude:

| Tried | What happened |
|---|---|
| Two runs started by hand, with `watch` from before the change | Both went on and ended well. Without the shared lock, that `watch` ended both within 3 seconds and wrote two results for each |
| A run next to one from before the change | Refused |
| The script of one of two runs killed | Its worker was ended and its result written within 6 seconds. The other ended well |
| Autopilot switched on beside two runs | It started the third task only after both had ended |
| The same task started four times at once | One run, three refusals |
| Three tasks that hit the limit at once, judged by today's rule | "Three tasks in a row hit a usage limit": autopilot would stop itself |
| All of autopilot's tests | They passed, but for the one that says only one task runs at a time, and two that need a git checkout, which the copy wasn't |
| Three `git fetch` at once in one repo, 40 times, each after `main` had moved | One worked and two failed each time. Making three worktrees at once never failed |

## Not certain

- **How fast several tasks use up the plan.** The margin between pausing at 85% and the limit was chosen with one worker in
  mind. A pause can take ten minutes or more, so several may still hit the limit. Then they end as "Hit a usage limit",
  which costs no attempt, but each starts again on its branch without what its session knew. If that happens, read the usage
  more often while several run.
- **How long a start takes** with a real GitHub and several repos. The stand-ins answer at once.
- **Two real workers side by side** weren't tried, nor how well they keep to the paragraph on ports and simulators.
- **How many this Mac can take.** That shows only in use.
