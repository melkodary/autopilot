# Let tasks start while you work, from the top of the page

**Status:** draft, written by a worker on 31 December 2026. Not approved and not built. Open the
[mockups](mockups/2026-12-31-start-while-you-work.html) in a browser. The first screen shows the four options side
by side. The yellow bar switches between screens, options, states, the wording of the line at the top, and dark and
light. The mockups are the reference for the look, and this spec for the behaviour.

## Assumed, for you to check

These were open. Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | "Pause when I'm back and usage is running out" still holds. So with the new switch on, a task can still wait or pause while you work, and right after another task pressing it may start nothing | It protects your 5-hour limit, and has a setting of its own. But it [bites early](#what-can-still-hold-a-task-back) when you and a worker both use the plan | The new switch also turns that rule off, as "Keep going" did. One more condition where a task starts and one where it pauses |
| 2 | It stays on until you switch it off | Your words were "ignore" and "automatically", and it is the smallest change. See [the options](#how-long-it-holds) | Option D is the next best. It needs a stored state and a rule for when it ends |
| 3 | The setting "Wait until I'm away" moves from Settings to the top. It is not in both places | Two places for one thing look like two things | The tick stays in Settings too, and both show the same value |
| 4 | It is called "While I work", with "on" or "off" after it. Off means that tasks wait until you are away | It reads on from the Autopilot switch. "Ignore idle" needs you to know what the idle rule is | Other words, in three places |
| 5 | Pressing it asks nothing, though a task may start within a minute | You can press it back, and pause the task. "Run now" does ask | One question, as "Run now" has |

## Why

Your words: "somewhere in the header next to autopilot on, something like ignore idle condition - this
automatically skips the 15 min idle condition and just proceeds with next task."

When a task ends while you are at the Mac, the next one waits until you haven't used Claude Code for 15 minutes. That
is `owner_away_minutes` as you have set it. A new install has 30, and the page always shows the real number. You can
already switch that off, but only in Settings, and nothing at the top says that you can.

## What is there already

| | What it skips | How long |
|---|---|---|
| "Wait until I'm away" in Settings (`wait_until_away`) | The wait for you to be away | Until you change it |
| "Run now" on a task | That wait, the marks for starting, the results that wait for your review, the pause when usage would run out, and the Autopilot switch | That one task |
| "Keep going", a button until 31 December | That wait, and the pause when usage would run out | Until the 5-hour limit reset |

"Keep going" was built on 30 December and went the next morning, when three buttons became the one Autopilot
switch. The setting came an hour later. So the page has had a second control of this kind before, and this spec
shouldn't bring back what was cleared away: two controls with almost the same meaning.

## How long it holds

| | Good | Bad |
|---|---|---|
| **A. Until you switch it off** (recommended) | It does what you asked for with one press. It is the setting itself, so nothing new is stored and nothing has to end. The smallest change | You can forget it. Tasks then share your plan and your Mac while you work, day after day |
| **B. Just the next task** | Can't be forgotten | "Run now" on the next task already does nearly this. For three tasks in an afternoon you press three times, each at the right moment |
| **C. Until the 5-hour limit resets** | Uses what is left of that limit | Ends in the middle of your work, at a time you didn't choose |
| **D. Until you have been away** | Ends by itself when the rule would have let tasks start anyway, so it can't be forgotten | A lunch break ends it, and you press again afterwards. No way to say "always". A stored state, and a rule for when it ends |

B, C and D could each take the place of the setting too, so none of them has to mean two switches. But then "always",
which you can choose today, is gone. To keep it, the setting has to stay beside them.

**A, because it is what you described and the least to build.** Forgetting it has a price: tasks may use your weekly limit up
to its mark while you work. Three things keep that small. The switch says "on" on every screen, no task starts over
your marks, and a running one pauses before a limit is used up. If you do forget it often, go to D.

## Behaviour

**The switch** stands at the top of every screen, right after the Autopilot switch, and looks like it.

| It says | Looks | Tasks start | In `local/config.json` |
|---|---|---|---|
| "While I work: off", as after a new install | Grey | Once you have been away | `"wait_until_away": true` |
| "While I work: on" | Green | Also while you work | `"wait_until_away": false` |

- It is the same value as today, so what you have set stays set, and changing the file by hand still works. The
  page shows that within its usual 10 seconds.
- Switching autopilot off and on again doesn't change it. Nor does a restart.
- "Wait until I'm away" goes from the Settings screen. "I'm away after" stays there, with this note: "Without using
  Claude Code on this Mac. With “While I work” on, at the top of the page, tasks don’t wait for this."

**Pressing it**

- **On:** the page says "Tasks also start while you work." If the next task waited only for you to be away, it starts
  within about a minute, unless [your usage holds it back](#what-can-still-hold-a-task-back). Autopilot first looks at
  GitHub and at your usage.
- **Off:** "The next task waits until you're away." If a task runs, also: "The running task goes on."
- **While autopilot is off** it can be pressed too, so that you can set it before you switch autopilot on. The page then
  says "Once autopilot is on, tasks also start while you work." or "Once autopilot is on, tasks wait until you're away."
- If it can't be saved, the page says why, and the switch stays as it was. Pressing twice fast counts once.

**The line beside it**

| When | It says |
|---|---|
| Off, and you are working | "Next: Offline mode, in 15 min", which counts down once you are quiet. Until the countdown is built: "when you've been away for 15 minutes". Another reason to wait shows only once you are away, as today |
| Off, you are away, and something else holds it back | What it says today, such as "Next: Offline mode. Waiting for the weekly limit, which resets on Wed 6 Jan at 20:00" |
| Just switched on, before autopilot has looked again | "Next: Offline mode, in a moment", instead of the time that no longer holds |
| On, and something else holds it back | What it says today, also while you work |
| Autopilot itself was just switched on | What it says today: "Next: Offline mode. Looking for the next task" |
| A task runs | "Working on Offline mode, for 24 min", in both positions |

- "Goes on" on a paused task's screen, and on its row if the countdown adds it there, follow the same table.
- With the switch on, there is never a countdown, also if you are quiet.
- "In a moment" shows as long as the last thing autopilot wrote is that it waits for you, or can't tell whether you
  work. That can take longer than its 5 seconds between looks, because reading your usage may take up to 40.

**When the page can't tell how it stands,** it says "While I work" without "on" or "off", is grey with a dashed border, and
can't be pressed. That is so when `config.json` can't be read, and for some seconds after an update, when the old page
program doesn't say it yet. The rest of the top must go on working.

**On a narrow screen** the line gets a row of its own under the switches, from 1000 px down. On a phone the second switch
goes to the second row, beside the two icons.

## What else it changes

Whether you are working counts in three places, and this switch changes only the first:

| Where | What it does | With the switch on |
|---|---|---|
| Starting a task (`always.py`) | Waits for you to be away | Skipped |
| Starting a task (`always.py`) | Waits if you work and the 5-hour limit would run out at the last hour's rate | Holds |
| A running task (`pausing.py`) | Pauses for the same reason | Holds |

So these follow from it:

- **"I'm away after" still counts**, because the last two use the same minutes.
- **Paused tasks go on sooner too.** They start by the same rule, and go before new ones. One that you paused still
  waits for you.
- **It also starts when it can't tell whether you work.** Today that alone holds everything back.
- **Your usage is read more often**: every minute while a task is ready, or every 5 minutes while a limit or the rate holds
  it back. Today it isn't read at all while a task waits for you. This costs no tokens.
- **The Mac is busier while you use it.** A worker runs tests, browsers and servers. Its files are in a worktree of
  its own, but a port or a simulator is shared with you. Notifications of tasks that end come while you work.

Everything else holds as it is: the marks for starting and pausing, the wait after a task hit a limit, results that
wait for your review, the order, what a task runs after, one task at a time, and stopping after two failures.

### What can still hold a task back

The rule in assumption 1 looks at the last hour of all your usage, yours and the worker's together. With 30% of the
5-hour limit used and 4 hours left, it holds from 17.5% an hour. That is soon reached when you both work. It needs
readings from at least a quarter of an hour, and they count for an hour. A running task leaves some, a waiting one
none. So there are two cases:

- **A task ran in the last hour.** The rate may be known already. If it is too high, pressing the switch starts nothing, and
  the line at the top says why. The same goes for the next task in a row.
- **None did.** The task starts. After 15 to 20 minutes the rate is known, and if it is too high, the task pauses.

Either way it goes on by itself, up to 5 minutes after the rate is low enough or the limit has reset.

That can feel as if the switch doesn't work, so the line at the top has to keep giving this reason. "Run now" gets
past it for one task, and "Pause when I'm back and usage is running out" in Settings turns it off for tasks that start
after that.

## Acceptance checks

With the tests' stand-ins and a temporary `AUTOPILOT_HOME`:

- [ ] Given an owner who works, a task that waits for that, and usage that allows it, when the switch is pressed, then
      the task starts without anything else being done, and when it ends the next one follows.
- [ ] Given a running task, when it is switched off again, then the task goes on, and the next one waits.
- [ ] Given it is on and usage over a mark for starting, then nothing starts and the page says which limit.
- [ ] Given it is on, an owner who works, and a rate that would use up the 5-hour limit, then nothing starts, a
      running task pauses, and it goes on by itself once the rate allows it.
- [ ] Given it is on and transcripts that can't be read, then a task starts.
- [ ] Given a `config.json` with `wait_until_away` false from before the update, then it says "on". Given one without
      that line, then "off".
- [ ] Given a `config.json` that is cut short, then the page still says what autopilot does, and the switch shows
      neither "on" nor "off" and can't be pressed. The same with an answer from `/program` that lacks it.
- [ ] Given autopilot is off or has stopped itself, then the switch can be pressed. When autopilot is then switched
      on, it starts tasks by what the switch says.
- [ ] Given it was just pressed and `watch` hasn't looked again, then no countdown and no "when you've been away"
      show, at the top or on a paused task's screen.
- [ ] Given unsaved changes on the Settings screen, when the switch is pressed, then they are still there, and saving
      them doesn't change the switch.
- [ ] In a browser: every state of option A in the mockup, by mouse and by keyboard only, at 375, 768, 1000 and 1280
      px, dark and light. The focus stays on the switch after pressing it.

**Verify with:** `python3 tests/test_autopilot.py`, then the browser check by hand.

## Out of scope

The countdown itself, which is a task of its own (`autopilot-away-countdown`). Changing the rule in assumption 1, or saying
earlier that it will bite. A schedule, such as only on weekdays. A command for the terminal. Another way to tell
whether you work.

## Decided already

By you: it is in the header, next to the Autopilot switch, and skips the wait for you to be away.

From how the code works:

- **Pressing it saves the setting through `/settings`**, which already takes this key. So no new address on the
  server, and no second place that holds the state. `watch` reads the config at each look.
- **`/program` says how the switch stands**, not `/settings`, because the page asks for it every 10 seconds.
- **The key and its default stay in `settings.py`.** Only the Settings screen leaves it out.
- **Either order works with the countdown.** Whichever is built second takes care of "in a moment". The countdown's
  task already says that there is none while tasks don't wait for you.

## Agent may decide

Names in the code, how `settings.py` marks a setting that isn't drawn on the Settings screen, whether the server or the
page turns the old wait into "in a moment", and small changes in wording. `docs/how-it-works.md` has two places to
change: the point "You are away" and, if needed, "Run now".

## Needs

Nothing new. One PR.

## What was tried

On 31 December 2026, with the tests' stand-ins and the code as it is, by changing the setting the way the
switch would:

- The waiting task started within a second (the test looks ten times a second, and its GitHub and usage answer at
  once), and the next one followed while the owner worked.
- Switched back during a task, that task went on and the next one waited.
- A task paused for the rate while the owner worked, and went on by itself later.
- The marks held. With activity that can't be told, the task started.
- With the wait off, `owner_away_minutes` still decided whether the rate counted.
- No usage was read while a task waited for the owner.

Not tried: a real worker beside a real owner. So how often the rate rule bites is worked out, not measured.
