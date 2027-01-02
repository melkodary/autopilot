# Find or do anything, and keys for the rows

**Status:** approved by the owner on 2 January 2027, with the assumptions as written. Not built yet. Open the [mockup](mockups/2027-01-01-control.html#palette) in a browser:
the field at the top and the list that ⌘K opens are this spec. Everything in it is invented. Where the two differ, this
spec is right, and [what the mockup shows that this leaves out](#not-in-this-spec) is listed.

The owner wants "more intuitive actions" and "more control" without more on the page. Today every action is a button on
the screen of its task, so pausing a task from elsewhere is a walk of three clicks, and the keyboard only closes a screen
and goes left and right.

[Activity](https://github.com/melkodary/autopilot/blob/689fc01c7aec4e4a6994fbc9a0738272b52d646e/docs/specs/2027-01-02-activity-design.md) has to be merged first, or this starts from its PR: the key Z undoes what it
lists, and both add to the top of the page.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `sonnet` | `medium` | It is only the page, and every command calls a function that a button calls today |
| All of it | Review: can a key act while the owner types, or a command do something its button would have asked about first? | `sonnet` | `medium` | A key that merges or removes by accident is the one costly mistake here |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-palette --type build --source docs/specs/2027-01-02-palette-design.md --after autopilot-activity --model sonnet --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | No key merges, removes, runs or stops a task by itself. Those are in the list of ⌘K, where each does what its button does. "Stop now" asks first there, as it can't be undone. "Remove" doesn't, as it can | One wrong letter must not cost anything | P, R and the like act on the chosen row at once |
| 2 | The single keys are J and K to move, Enter to open, G for the first task that needs you, 1 and 2 on a decision, Z to undo, and ? for this list. They can be switched off under Features. ⌘K always works | They change nothing but where you are, a mark that can be taken back, and what "Undo" undoes | Fewer, or none |
| 3 | It finds by the words typed: each has to be in the line somewhere, in any order. No guessing of misspelt words | The queue has tens of tasks, not thousands, and no package is added | A package for fuzzy search, which the owner has to agree to |
| 4 | It finds tasks in the queue and those done in the last nights, screens, and switches. Not ideas, not the text of reports | Those are what actions belong to | They are added to what it finds |

## What it does

**⌘K, or Ctrl with K, or the field "Find or do anything" at the top**, opens a field with a list under it, over the page.
Esc, or a press beside it, closes it. Up and down choose, Enter does, and the focus goes back to where it was.

With nothing typed, the list is:

1. **Here**: what can be done with the task that is open, or whose row has the focus. Its first line is what its screen
   offers first, with ↵ beside it.
2. **Anywhere**: "Add a task", "Switch autopilot off" or "on", "Pause" for each running task, and "Go to" the first task
   that needs you.

Typing finds among everything, at most 8 lines, in this order: lines of "Here", tasks whose name begins with what was
typed, then the rest. A task's line opens it. Typing on after a task's name, or choosing it with Tab, shows its commands.

What a task has, by its state. Each does what the button of that name does, its question included if it has one. "Stop
now" asks "Stop … now? A step in the middle and its agents are lost." here:

| State | Commands |
|---|---|
| Running | Pause or Don’t pause · Stop now · Tell it, which opens the task's screen with the field in focus, and is left out while notes are switched off |
| Next, or waiting | Run now · Edit · Remove · Merge by itself, on or off |
| Paused | Run now |
| Needs you | What its screen offers first, such as "Go on from there", "Answer" or "Decisions" · Merge, only while the page knows that its PR can be merged |
| Any with a session | Everything it wrote and ran · What it used |
| Any | Open |

And beside the tasks: every screen of the menu as "Go to …", "Dark" or "Light", every switch of the features screen as
"Feature: … · on", which flips it, and "Activity".

**Keys**, when the focus is in no field and nothing else is open:

| Key | Does |
|---|---|
| J, K | The focus goes to the next or the previous row of the queue, or of the list at the side |
| Enter | Opens the row, as today |
| G | Opens the first task that needs you |
| 1, 2 | On a decision's screen: "Keep it" and "The other way" |
| Z | What the newest "Undo" of [the activity](https://github.com/melkodary/autopilot/blob/689fc01c7aec4e4a6994fbc9a0738272b52d646e/docs/specs/2027-01-02-activity-design.md) does, if it is still offered |
| ? | Shows this table, and Esc closes it |

A key that did something says so in the line at the bottom, as its button would.

**A new switch under Features**, "Keys for actions", in "The page", kept in this browser and on at first. Its ⓘ says: "J
and K move, Enter opens, G goes to what needs you, 1 and 2 choose, Z undoes, ? lists them. ⌘K works either way."

## How it is built

- `page/src/shell/Palette.tsx`, drawn once in `page/src/shell/Shell.tsx`, and the field in `page/src/shell/Top.tsx`. It is
  a `dialog` element, opened with `showModal()`, so that the browser keeps the focus in it and Esc closes it. The list
  is a `listbox`, and the field says which line is chosen with `aria-activedescendant`.
- `page/src/lib/commands.ts`: `commands(queue, nights, settings, program, here)` gives the lines, each `{id, group, text, hint, run}`.
  The `run` of a task's command calls what its button calls, from `page/src/api/actions.ts`: `act`, `runNow`, `merge`,
  `switchAuto` and the like, or `go` from `page/src/lib/place.ts`. No command posts to the server by itself. "Merge" is there only while `prNow(id).can` is true: `merge` does nothing
  otherwise, and that is read only for a task that was opened or unfolded. "Stop now" asks with `ask` from
  `page/src/lib/place.ts`. A state that
  the page doesn't know gets only "Open".
- `find(lines, typed)` in the same file: lower case, split at spaces, every word has to be in the line's text.
- **The keys**: one listener in `page/src/shell/Shell.tsx`, which asks `isForPage` from `page/src/lib/place.ts` first, as
  `page/src/parts/Screen.tsx` does for Esc and the arrows. That leaves out fields, a drag, a question of the
  browser, and any key with Cmd, Ctrl, Alt or Shift. `isForPage` gets a second argument that lets Shift through, for `?`. It does nothing
  while the palette or the list of keys is open, or the switch is off.
- The list of keys is a `dialog` too. The listeners for Esc in `page/src/parts/Screen.tsx` and
  `page/src/screens/queue/ticked.ts` do nothing while a `dialog` is open, or Esc would also go up a screen.
- J and K move the focus among the elements with the class `line` that are a link or a button, or a label with a box in
  it, in `#main`, and in `#side` if the focus is there. A row of the queue is such a button, in `page/src/parts/Row.tsx`. 1 and 2 press the buttons of the decision's card by their ids.
- The switch is one more name in `page/src/lib/features.ts` and one more line on the features screen.

## Checks

- Given any screen, when Cmd with K is pressed, then the field has the focus. Esc closes it, and the focus is where it was.
- Given the focus in a text field of the form for a new task, when J, G, Z, 1 or ? is typed, then the letter is in the
  field and nothing else happens. Cmd with K still opens the list.
- Given a running task called Search, when "pau sea" is typed, then the first line is "Pause Search", and Enter sends
  `/api/pause` for it.
- Given a running task, when "Stop now" is chosen for it, then the browser asks, and on "Cancel" nothing is sent.
- Given a task that is next, when "Remove" is chosen for it, then it is removed and the line at the bottom has "Undo".
- Given the list of keys open on a task's screen, when Esc is pressed, then it closes and the screen is the same.
- Given notes switched off, then a running task has no command "Tell it".
- Given a task whose PR can't be merged, or was never read, then it has no command "Merge".
- Given nothing that needs you, when G is pressed, then nothing happens, and the list has no "Go to" for it.
- Given the queue with the focus on its second row, when J is pressed, then the third row has the focus. On the last
  row, it stays.
- Given a decision's screen, when 2 is pressed, then it is marked as "The other way" does, and Z takes nothing back, as a
  mark is not in the activity.
- Given a removed task in the activity, 2 minutes old, when Z is pressed, then it is back in the queue.
- Given "Keys for actions" off, then J, G, Z, 1 and ? do nothing, and Cmd with K opens the list.
- Given 30 tasks and the letter "a" typed, then the list has 8 lines.

To verify:

```
python3 tests/test_autopilot.py Page Shots
python3 tests/check_types.py
python3 tests/shots.py /queue --js "dispatchEvent(new KeyboardEvent('keydown', {key: 'k', metaKey: true}))"
python3 tests/test_autopilot.py Rules
```

The checks are cases in `tests/test_shots.py`, which drives a browser. The one with 30 tasks is a test of `find` and
`commands` alone, with made-up lines.

## Not in this spec

Of the mockup: the keys P for pause, Space for the panel and H for later, and "Needs you" one by one, which is screen 3
without its card. And: finding ideas or the text of reports.
