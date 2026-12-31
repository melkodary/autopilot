# Let tasks start while you work, from the top of the page

**Status:** draft, written by a worker on 31 December 2026. Not approved and not built. Open the
[mockups](mockups/2026-12-31-start-while-you-work.html) in a browser. The first screen shows the four options side
by side. The yellow bar switches between screens, options, states, the wording of the line at the top, and dark and
light. The mockups are the reference for the look, and this spec for the behaviour.

## Assumed, for you to check

These were open. Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | "Pause when I'm back and usage is running out" still holds. So with the new switch on, a task can still wait or pause while you work | It protects your 5-hour limit, and has a setting of its own. But it [bites early](#what-can-still-hold-a-task-back) when two of you use the plan | The new switch also turns that rule off, as "Keep going" did. One more condition where a task starts and one where it pauses |
| 2 | It stays on until you switch it off | Your words were "ignore" and "automatically". And only this way is it one switch, not two. See [the options](#how-long-it-holds) | Option D is the next best. It needs a stored state, a rule for when it ends, and words for both switches |
| 3 | The setting "Wait until I'm away" moves from Settings to the top. It is not in both places | Two places for one thing look like two things | The tick stays in Settings too, and both show the same value |
| 4 | It is called "Also while I work", and is lit when tasks don't wait for you | It reads on from "Autopilot: On". "Ignore idle" needs you to know what the idle rule is | Other words, in three places |
| 5 | Pressing it asks nothing, though a task may start within a minute | You can press it back, and pause the task. "Run now" does ask | One question, as "Run now" has |
| 6 | While autopilot is off, it can be seen but not pressed | Nothing starts then, so it would seem broken | It can be pressed, and counts once autopilot is on |

## Why

Your words: "somewhere in the header next to autopilot on, something like ignore idle condition - this
automatically skips the 15 min idle condition and just proceeds with next task."

When a task ends while you are at the Mac, the next one waits until you haven't used Claude Code for 15 minutes
(`owner_away_minutes`). You can already switch that off, but only in Settings, and nothing at the top says that you
can.

## What is there already

| | What it skips | How long |
|---|---|---|
| "Wait until I'm away" in Settings (`wait_until_away`) | The wait for you to be away | Until you change it |
| "Run now" on a task | That wait, the marks for starting, the results that wait for your review, and the Autopilot switch | That one task |
| "Keep going", a button until 31 December | That wait, and the pause when usage would run out | Until the 5-hour limit reset |

"Keep going" was built on 30 December and went the next morning, when three buttons became the one Autopilot
switch. The setting came an hour later. So the page has had a second control of this kind before, and this spec
shouldn't bring back what was cleared away: two controls with almost the same meaning.

## How long it holds

| | Good | Bad |
|---|---|---|
| **A. Until you switch it off** (recommended) | It is the setting itself, so there is one switch and one value. Nothing to explain about when it ends. The smallest change | You can forget it. Tasks then share your plan while you work, day after day |
| **B. Just the next task** | Can't be forgotten | "Run now" on the next task already does nearly this. For three tasks in an afternoon you press three times, each at the right moment |
| **C. Until the 5-hour limit resets** | Uses what is left of that limit | Ends in the middle of your work, at a time you didn't choose. The setting stays beside it, so there are two switches |
| **D. Until you have been away** | Ends by itself when the rule would have let tasks start anyway | A lunch break ends it, and you press again afterwards. Also two switches |

**A, because forgetting it costs little.** It is lit on every screen, no task starts over the marks you set, and a running
one pauses before your limit is used up. B, C and D pay for that small risk with a second switch that means almost
the same as the first.

If you do forget it often, D is the one to go to.

## Behaviour

**The switch** stands at the top of every screen, right after the Autopilot switch, and looks like it.

| It is | Tasks start | In `local/config.json` |
|---|---|---|
| Grey, as after a new install | Once you have been away | `"wait_until_away": true` |
| Lit | Also while you work | `"wait_until_away": false` |

- It is the same value as today, so what you have set stays set, and changing the file by hand still works. The
  page shows that within its usual 10 seconds.
- Switching autopilot off and on again doesn't change it. Nor does a restart.
- "Wait until I'm away" goes from the Settings screen. "I'm away after" stays there, with this note: "Without using
  Claude Code on this Mac. “Also while I work”, at the top of the page, skips this wait."

**Pressing it**

- **On:** the page says "Tasks also start while you work." If the next task waited only for you to be away, it starts
  within about a minute. Autopilot first looks at GitHub and at your usage.
- **Off:** "The next task waits until you're away." If a task runs, also: "The running task goes on."
- If it can't be saved, the page says why, and the switch stays as it was. Pressing twice fast counts once.

**The line beside it**

| When | It says |
|---|---|
| Off, and only you hold it back | "Next: Offline mode, in 15 min", which counts down once you are quiet. Until the countdown is built: "when you've been away for 15 minutes" |
| Just switched on, before autopilot has looked again | "Next: Offline mode, in a moment", instead of the time that no longer holds |
| On, and something else holds it back | What the line says today, such as "Next: Offline mode. Waiting for the weekly limit, which resets on Wed 6 Jan at 20:00" |
| A task runs | "Working on Offline mode, for 24 min", in both positions |

- "Goes on" on a paused task's screen, and on its row if the countdown adds it there, follow the same table.
- With the switch on, there is never a countdown, also if you are quiet.
- "In a moment" shows as long as the last thing autopilot wrote is that it waits for you, or can't tell whether you
  work. That can take longer than its 5 seconds between looks, because reading your usage may take up to 40.

**When it can't be pressed:** autopilot is off, has stopped itself, or isn't set up; or `config.json` can't be read.
The last must not stop the rest of the top from working. The same goes for the seconds after an update, when the old
page program doesn't say yet how the switch stands.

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
- **Your usage is read more often**: every minute while a task is ready, also while you work. Today it isn't read at
  all while a task waits for you. This costs no tokens.
- **The Mac is busier while you use it.** A worker runs tests, browsers and servers. Its files are in a worktree of
  its own, but a port or a simulator is shared with you. Notifications of tasks that end come while you work.

Everything else holds as it is: the marks for starting and pausing, the wait after a task hit a limit, results that
wait for your review, the order, what a task runs after, one task at a time, and stopping after two failures.

### What can still hold a task back

The rule in assumption 1 looks at the last hour of all your usage, yours and the worker's together. With 30% of the 5-hour
limit used and 4 hours left, it holds from 17.5% an hour. That is soon reached when you both work. It needs a quarter of
an hour of readings, and none are taken while a task waits for you. So the usual course would be:

1. You switch it on, and the task starts.
2. After 15 to 20 minutes the rate is known. If it is too high, the task pauses, and says why.
3. It goes on by itself once the rate is low enough, or you are away, or the limit has reset.

That is the rule doing its work. But it can feel as if the switch doesn't work, so the line at the top has to give this
reason, as it does today. "Run now" gets past it for one task, and "Pause when I'm back and usage is running out" in
Settings turns it off for tasks that start after that.

## Acceptance checks

With the tests' stand-ins and a temporary `AUTOPILOT_HOME`:

- [ ] Given an owner who works and a task that waits for that, when the switch is pressed, then the task starts
      without anything else being done, and when it ends the next one follows.
- [ ] Given a running task, when it is switched off again, then the task goes on, and the next one waits.
- [ ] Given it is on and usage over a mark for starting, then nothing starts and the page says which limit.
- [ ] Given it is on, an owner who works, and a rate that would use up the 5-hour limit, then nothing starts, a
      running task pauses, and it goes on by itself once the rate allows it.
- [ ] Given it is on and transcripts that can't be read, then a task starts.
- [ ] Given a `config.json` with `wait_until_away` false from before the update, then the switch is lit. Given one
      without that line, then it is grey.
- [ ] Given a `config.json` that is cut short, then the page still says what autopilot does, and the switch can't be
      pressed.
- [ ] Given it was just pressed and `watch` hasn't looked again, then no countdown and no "when you've been away" show,
      at the top or on a paused task's screen.
- [ ] Given unsaved changes on the Settings screen, when the switch is pressed, then they are still there, and saving
      them doesn't change the switch.
- [ ] In a browser: every state of option A in the mockup, by mouse and by keyboard only, at 375, 768, 1000 and
      1280 px, dark and light. The focus stays on the switch after pressing it.

**Verify with:** `python3 tests/test_autopilot.py`, then the browser check by hand.

## Out of scope

The countdown itself, which is a task of its own (`autopilot-away-countdown`). Changing the rule in assumption 1, or saying
earlier that it will bite. A schedule, such as only on weekdays. A command for the terminal. Another way to tell
whether you work.

## Decided already

By you: it is in the header, next to the Autopilot switch, and skips the wait for you to be away.

From how the code works:

- **Pressing it saves the setting through `/settings`**, which already takes this key. So no new address on the server, and no
  second place that holds the state. `watch` reads the config at each look.
- **`/program` says how the switch stands**, not `/settings`, because the page asks for it every 10 seconds.
- **The key and its default stay in `settings.py`.** Only the Settings screen leaves it out.
- **Either order works with the countdown.** Whichever is built second takes care of "in a moment". The countdown's task
  already says that there is none while tasks don't wait for you.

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
