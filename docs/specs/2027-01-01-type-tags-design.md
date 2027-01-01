# A tag for each task's type

**Status:** approved on 1 January 2027 from the [mockup](mockups/2027-01-01-type-tags.html), and built. The
yellow bar of the mockup switches between three layouts, and dark and light. **A, its own column,** is the one
to build. B and C are there for comparison.

**Needs:** phase 1 of [task types](2026-12-31-task-types-design.md), built together with this. Without it no task
has a type, so there is nothing to show.

## Why

A list of tasks shows a name and a repo. It doesn't say whether a task will give you research, a spec or a
working change. A tag that stands in the same place on every row can be read down the list.

## Assumed, for you to check

Neither the mockup nor your words settle these.

| # | Assumed | If you disagree |
|---|---|---|
| 1 | Without another choice from you, the layout is A | B puts the tag after the name at every width |
| 2 | The home screen's two lists show only the icon, as the narrow side lists do. The mockup has no home screen | They get the whole tag after the name |

## Behaviour

| Where | What shows |
|---|---|
| Every group of the queue screen, wider than 900 px | The tag in a column of its own, before the repo |
| The same at 900 px or less | The tag after the name. It goes to a new line if it doesn't fit |
| The panel of the running task, on the queue and home screens | The tag right after the name, before the time |
| The row for the task being written, in the form's "Next" list | The icon of the chosen type. None until one is chosen |
| The side lists "The queue" and "Next", and the home screen's lists | The icon alone, at the end of the line. Its name is its tooltip, and is read aloud |

- So that the column stands at the same place on every row, the repo and the last cell after it get a fixed
  width, and a row with nothing to put in the last cell keeps it, empty. This holds in the half-width groups
  "Paused" and "Waiting" too, where the tag goes after the name if the column leaves the name under 160 px.
- The tag's icon takes the tag's colour, not the colour of the other icons in a row.
- The five tags are "Research", "Spec", "Build", "PR review" and "Custom", each with the icon in the mockup.
- A tag is neutral, never amber, green, blue or red: on this page those say how a task is.
- A task without a type has no tag. Its column stays empty, so the others stay in line.
- The tag is not a button. Pressing it opens the task, as the rest of the row does.
- The line under a name stays as it is today. This replaces what task types says under "Elsewhere on the page"
  about the type under the name in the queue.
- `/queue` gives a `type` with every task it lists: queued, running, paused, follow-up, stuck and done. A row
  that shows a result gives the type of the run that made it. Any other row gives the file's, or the one in the
  claim if the file is gone. Without any it is `""`.
- In the ledger the key is `task_type`, because `type` already says what kind of line it is.

## Acceptance checks

- [ ] Given a task of each type and one without, then `/queue` gives each one's type, and an empty one for the
      last.
- [ ] Given a finished task, or a running one, whose file was removed, then it still has its type.
- [ ] Given a running, a paused, a stuck and a follow-up task with a type, then `/queue` gives each one's type.
- [ ] Given an edit of a queued task, then its tag keeps the type, or shows the new one if that was changed.
- [ ] In a browser on a throwaway `AUTOPILOT_HOME`, at 1280, 800 and 375 px, dark and light, with stand-ins for
      `claude` and `gh`: every place in the table shows what it says, the column is in line across the groups,
      each icon has its tooltip and its name for screen readers, and nothing scrolls sideways.
- [ ] The rule tests check that each type in `taskfile.py` has a name and an icon on the page.

**Verify with:** `python3 tests/test_autopilot.py`, then the browser check by hand.

## Out of scope

Filtering or searching by type. Tags on a night's screens and on a task's own screen, which task types covers.
Tags of your own.
