# Features: switches that work at once

**Status:** approved by the owner on 2 January 2027, with the assumptions as written. Not built yet. Open the [mockup](mockups/2027-01-01-control.html#features) in a browser:
its screen 4 is this spec. Everything in it is invented. Where the two differ, this spec is right, and
[what the mockup shows that this leaves out](#not-in-this-spec) is listed.

In the owner's words: "I like the idea of features being turned on an off for instance this gives further control." Today
what can be switched is three ticks among the numbers of the settings screen, which take effect only after "Save settings",
and what the new specs add can't be switched at all.

[A running task, live](https://github.com/melkodary/autopilot/blob/57339188801a22d6550bbba29fcbc453ac0740f5/docs/specs/2027-01-02-live-design.md) and [what a run used](https://github.com/melkodary/autopilot/blob/57339188801a22d6550bbba29fcbc453ac0740f5/docs/specs/2027-01-02-used-design.md) have to be merged first,
or this starts from their PR: four of the switches are for what they make.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `sonnet` | `medium` | A new screen from settings that are there, saved by a function that is there, and four places that ask a switch |
| All of it | Review: does each switch do what its line says, and does the settings screen still save? | `sonnet` | `medium` | A switch that does nothing looks like one that works, but none of them can lose work |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-features --type build --source docs/specs/2027-01-02-features-design.md --after autopilot-used --model sonnet --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | The on-and-off settings leave the settings screen, which keeps the numbers and the two choices, and is called "Limits and defaults" | One place for each thing. A switch that saves at once doesn't fit a form with "Save settings" | They show on both, and the settings screen keeps its name |
| 2 | Only what exists gets a switch. The mockup's "go on by itself after a run without a report", "keep the session when a usage limit stops it", "start a failed task again", "merge by itself" and the brake have none | The first is not built, the next two can't be turned off today, and the last two are set per task or by a number | Each becomes a change of how autopilot works, in a spec of its own |
| 3 | Three switches are kept in this browser and not on the Mac: they change only what the page shows | Another browser, or a phone, may want them otherwise | They go into `local/config.json` with the rest |
| 4 | A switch has no undo and no question. Pressing it again is the undo | It is one press either way | — |

## What it does

**A new screen, "Features"**, at `/features`, in the menu above "Settings", which is now called "Limits and defaults".
Under its title: "A switch works at once." and a link "Limits and defaults".

Each line is a name, an ⓘ with what is the note today, a chip that says when it takes effect, and a switch. A switch that is
pressed changes at once. If it can't be saved it goes back, and the page says why. The groups and their lines:

| Group | Switch | Takes effect | Kept |
|---|---|---|---|
| When a task may start | Wait until I’m away | next start | Mac |
| | Start before the earlier task is merged | new tasks | Mac |
| While a task runs | Pause when I’m back and usage is running out | next task | Mac |
| | Notes to a running task | now | Mac |
| | Show what it cost so far | now | Mac |
| | Measure CPU and memory | next task | Mac |
| The page | Say when an agent is quiet for 5 minutes | this browser | browser |
| | Live panel beside the queue | this browser | browser |
| | Explanations always shown, not behind ⓘ | this browser | browser |

All are on at first, but the last one, and "Start before the earlier task is merged", which is off as today.

What the new ones do when off:

- **Notes to a running task**: the live panel has no "Tell it", and `/api/tell` refuses with "Notes are switched off."
  A note that waits is still read.
- **Show what it cost so far**: a running row and the live panel leave the cost out, as before that spec.
- **Say when an agent is quiet**: the amber "Nothing new for 9 min" is not shown.
- **Live panel beside the queue**: the queue has no panel and no "Live" buttons. A task's own screen keeps it.
- **Explanations always shown**, when on: every ⓘ is replaced by its text, in small grey letters under the line.

**The quick controls** beside the queue keep their lines. The note "Changed in the settings, not saved yet" can't happen
for a switch any more, and stays for the two choices.

## How it is built

- `core/settings.py`: "Start before the earlier task is merged" moves to the group "When a task may start", and "Pause
  when I’m back and usage is running out" to "While a task runs", so that the groups are those of the table. Each `tick`
  gets a `when`, one of "next start", "new tasks", "next task" and "now", which the page
  shows as it is. Two new ones, `features.notes` and `features.cost_so_far`, both on, in the group "While a task runs".
  `measure` is there from [what a run used](https://github.com/melkodary/autopilot/blob/57339188801a22d6550bbba29fcbc453ac0740f5/docs/specs/2027-01-02-used-design.md).
- `page/actions.py`, `tell`: refuses while `features.notes` is off. `page/session.py`, `live`: `can_tell` is false then,
  and `cost` is "" while `features.cost_so_far` is off.
- `page/src/screens/features/Features.tsx`, its address in `page/src/routes.tsx` and `page/src/lib/place.ts`, and its line in
  the menu, `page/src/shell/Menu.tsx`. It draws the settings of the kind `tick`, grouped as they are, and saves with
  `saveSetting` from `page/src/api/settings.ts`, which the quick controls use. `Setting` in `page/src/api/server.ts` gets
  `when`.
- `page/src/screens/settings/Settings.tsx` leaves out the kind `tick`, and its title and trail say "Limits and defaults".
  Its address stays `/settings`.
- The three of the browser are kept in `localStorage`, as the theme is in `page/src/shell/Top.tsx`: a new
  `page/src/lib/features.ts` with `useFeature(name)` and `setFeature(name, on)`, which tells every part that uses one.
  `page/src/parts/Info.tsx`, the live panel and the queue ask it.
- `tests/test_shots.py` knows the menu by heart, ticks the switches on the settings screen and tries "not saved yet" on
  one: it gets the new menu, the side of `/features`, and tries "not saved yet" on a choice.
- A worker's own settings file is not touched, and nothing here is read by a hook.

## Checks

- Given the screen, when "Wait until I’m away" is pressed, then `local/config.json` has it off within a second, with no
  other press, and the quick control of the same name is off too.
- Given a folder of the config file that can't be written, when a switch is pressed, then it goes back and the page says why.
- Given `features.notes` off and a running task, when `/api/tell` is sent, then 409 with "Notes are switched off." and no
  note is written. `/api/live` says `can_tell` false.
- Given `features.cost_so_far` off, then `/api/live` has `cost` "".
- Given "Explanations always shown" on, then the features screen has no ⓘ button and each note is on the page. After a
  reload it is still on. In a browser that never switched it, it is off.
- Given "Live panel beside the queue" off, then `/queue` has no element with the id `now-panel`, and `/queue/two-search`
  has one.
- Given the settings screen, then it has no checkbox, and changing a number and "Save settings" saves it as today.
- Given a setting in `core/settings.py` of the kind `tick` without `when`, then a test fails.

To verify:

```
python3 tests/test_autopilot.py Settings Page Session Shots
python3 tests/check_types.py
python3 tests/shots.py /features /settings /queue
python3 tests/test_autopilot.py Rules
```

`tests/shots.py` gets `/features` among its screens.

## Not in this spec

Of the mockup's screen: the five switches of assumption 2, "Tell me in the browser when something needs me", which belongs
to [the bell](https://github.com/melkodary/autopilot/blob/7150efa24e18bb5abf1b2db0ce4642c0f2363573/docs/specs/2027-01-01-bell-design.md), the chips "new", and "Keys for actions", which
[find or do anything](2027-01-02-palette-design.md) adds.
