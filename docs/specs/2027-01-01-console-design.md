# The page as a console

**Status:** the owner chose this look from three on 1 January 2027 and asked for it to be built. It is built: phase 1, the
look and the parts, and phase 2, unfolding, quick controls and tabs, both the same day. See
[Decided while building](#decided-while-building).
Open the [mockups](mockups/2027-01-01-console.html) in a browser: the yellow bar jumps between the seven screens and
switches dark and light. The mockups are the reference for the look, and this spec for the behaviour. Where they
differ, this spec is right, and each screen's yellow line says where that is.

It follows [the flight deck](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-flight-deck-design.md). What that spec says still holds, except
what is changed here.

## Assumed, for you to check

Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | A task's type tag only shows for a task that has a type. No task has one until [task types](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-task-types-design.md) is built, which is queued. Until then no tag shows | That draft says autopilot never guesses a type from the text | The page guesses from how the text starts, for the three starts the form offers |
| 2 | A click on a row of the overview or the queue unfolds it in place. "Open" in the unfolded part goes to the task's screen | You asked for things to unfold, and the mockups show it | A click opens the task's screen, as today, and only the arrow at the row's start unfolds |
| 3 | A quick control and a mark on a room card save at once, without "Save settings" | A switch that waits for a save bar elsewhere is not quick | They count as changes on the settings screen, and its bar saves them |
| 4 | The one-line tiles in the side are gone. The menu on the left is always there in their place | Both say where you can go | The tiles stay under the right side's panels |
| 5 | The chips for one state on the queue, the search in the top, the cost of a night and the night's strip are not built here | The first three are new things, and the strip has [its own spec](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-night-timeline-design.md) | Each is a task of its own |

## Why

The page works, but looks like a hobby cockpit: an aviation typeface, capital labels on every panel, and
boxes of the same weight. A row shows only a name, so every question takes a click. And the five settings
that change often are a screen away.

## The model

Three parts, as before, and a menu.

- **Top**, always the same: the name, the on/off switch, one sentence on what autopilot does now, "Add a
  task" and the theme button. The theme button is right of "Add a task". The mockups leave it out, and
  show a search field that is not built.
- **Menu**, left: Overview, Queue with how many tasks are in it, Nights, Room to run with the highest
  limit's percentage, and Settings. The open one is marked. Under it, the last three nights, each with
  its label, a mark for each task and how they ended.
- **Main**: the overview's panels, or the one thing that is open. The trail with "Close" stays above it.
- **Side**, right: what belongs to what is open.

| Address | Main | Side |
|---|---|---|
| none | Running, Needs you, Next | Quick controls, Room to run, Recently done |
| `#queue` | Every group of the queue, with the search and the repo buttons | Quick controls, Room to run |
| `#queue/<task id>` | That task, with its actions | This run, Subagents, the queue around it |
| `#nights`, `#nights/<night>` | That night: a row per task | The nights, Room to run |
| `#nights/<night>/<n>` | The task that ran | This run, Subagents, that night's tasks |
| `#room` | Each limit in full | Whether a task may start now |
| `#settings` | The settings, by group | Where the marks are now |
| `#add`, `#edit/<task id>` | The form | Next, with the new task's place |

Under about 900 px the menu becomes a row under the top. Under about 700 px the side goes below the main
part. Nothing scrolls sideways.

## Behaviour

### The look

- **Type.** Inter for text, JetBrains Mono for numbers, times, repos and branches. Labels are in sentence
  case, with no capitals and no letter-spacing.
- **Colours** are the variables at the top of the mockup's style, dark and light. States keep their
  meaning: green is Running and Done, amber is Question, blue is Review and the meters, grey is Paused
  and Waiting, red is Failed, Stopped, Too fast and Hit a usage limit. The one accent, green, is also the
  main button's.
- **Weight.** The running task is the largest thing on the overview, then what needs you, then what is
  next. A panel has one thin line around it, and none has a coloured edge.
- **A row says more than a name.** Beside the name: the repo, and how long ago it asked, how long it
  runs, or when it starts, as the mockups show for each group. A type tag is right of the name, before
  the repo, in the type's own colour: violet for build, cyan for spec, pink for PR review, and grey for
  research and custom. Those three colours are never a state's.

### Phase 1: the look and the parts

Everything the page does today, in the new look and the new parts. No address changes.

- The top, the menu and the side are as in the table. The tiles are gone, also one that another spec
  adds: what a tile said goes in the menu, as a count beside the entry it belongs to.
- Every screen is restyled as its mockup shows: overview, queue, a task, a night, a task that ran, room
  to run, settings, the form, and the decisions' own screens. Screens and states the mockups don't show,
  such as a notice, "Checking GitHub…", a refusal or an empty queue, follow the same look.
- Rows get their facts and, when there is one, their type tag.
- The running task's panel shows its text and, when the page knows them, its repo, its start, who leads
  it, its subagents and its cost so far.
- On the settings screen the side shows each limit with its marks. The rest works as today: a changed
  setting is marked, and the bar counts and saves.
- On the form, "Run after", "Start before it is merged", and the model and effort if the form has them,
  are in one section that folds, and its line says what is chosen. The three starts of a text are three
  cards at the top. A press on one does what choosing it does today.
- Still as today: rows open the task's screen, the report is lines that unfold, dragging and the arrow
  keys reorder what is next, Escape and left and right move as before, and what is typed stays.

### Phase 2: unfolding, quick controls and tabs

- **A row unfolds in place** on the overview and on the queue. The unfolded part shows what the task's
  screen shows first: the question and the recommendation, or what was built, or the task's text. Under
  it are that task's main actions, which do what they do on its screen, and "Open". One row is unfolded
  at a time, and it stays so when the page refreshes. Enter and Space on a row unfold it too. The lines
  in the side still go straight to the task.
- **Dragging stays.** A row of Next has its handle at the left, also while it is unfolded, and all of
  today's rules for it hold.
- **Quick controls** are a panel with "Wait until I'm away", "Pause when I'm back", "Start before the
  earlier task is merged", the model and the effort, and a link to all settings. A change is sent at
  once, alone, and the line at the bottom says "Saved." A refusal puts the control back and says why.
  While the settings screen holds an unsaved change to the same setting, the control shows that value,
  is disabled, and says "Changed in the settings, not saved yet".
- **The marks on a room card** are fields. A changed one is sent when the field is left or Enter is
  pressed, with the same answers as a quick control. The refusal for a pause mark under its start mark
  shows under that card.
- **The report is tabs**: It needs your answer, Left for you, Decisions, What changed, Checks, Noticed
  and Run details. A tab has its count, and Checks says in amber or red what did not pass. A part with
  nothing in it has no tab. The first tab is open, and the one chosen stays when the page refreshes.
  Left and right go on moving between the side's lines, so a tab is reached with Tab and opened with
  Enter or Space. "Run details" goes on holding everything it holds today.

## Acceptance checks

- [x] Given a running task, 2 that need you, 24 queued and a 1280 × 900 window, when the page opens, then
      the top, the menu, the three panels and the whole side show without scrolling.
- [x] Given any address of the table, then the menu marks where you are, and the side holds what the
      table says.
- [x] Given 375 px, 800 px and 1440 px windows, then no screen scrolls sideways, in dark and in light,
      and every text has a contrast of at least 4.5 to 1.
- [ ] After phase 1, each of these works as before, by mouse and by keyboard only: the switch, pausing
      and taking a pause back, adding and editing a task, reordering by dragging and by the arrow keys,
      the search and the repo buttons, "Let it go on", the theme button, merging, and the decisions.
- [x] Phase 2: given the overview, when you click a task that needs you, then its question shows under
      its row and its buttons work there. When the page refreshes, it is still unfolded.
- [x] Phase 2: given "Wait until I'm away" is on, when you switch it off in the quick controls, then
      `local/config.json` has it off without another press, and the settings screen shows it off.
- [x] Phase 2: given a 5-hour start mark of 70 and a pause mark of 85, when you set the pause mark to 60
      on its card, then it is refused under that card and the field is 85 again.
- [x] Phase 2: given a finished task with a failed check, then its Checks tab says so in red before it
      is opened, and a part with nothing in it has no tab.

**Verify with:** `python3 tests/test_autopilot.py`, then the page on a throwaway `AUTOPILOT_HOME` with a
stand-in for `AUTOPILOT_CLAUDE`, looked at in a browser on every address of the table, dark and light.

## Out of scope

- The search in the top, the chips for one state on the queue, and the cost of a night.
- The night's strip: [its own spec](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-night-timeline-design.md) builds it. A night's screen
  keeps room for it between the summary and the rows.
- Types themselves: the field, the form's choice and what follows a merge are in
  [task types](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-task-types-design.md). This spec only gives a type its tag.
- Anything new from the server, except what "Agent may decide" allows.
- The menu's entry "Ideas" and its screen: [their own spec](2027-01-01-ideas-design.md) adds them.
- The two other looks on the canvas, "Workspace" and "Board".

## Decided already

- The three parts and the menu, the addresses, the fonts and the colours, as in the mockups.
- No framework, no build step, only the standard library. `page/` stays where it is, and the retry in
  `page/page.html` for a page that was just updated stays.
- The fonts come from Google Fonts, as B612 does today, with a system font behind each.
- The confirmation before "Run now" stays the browser's own.
- Dark is the first look. The theme button and the Mac's setting still choose.

## Agent may decide

Exact sizes and wording, the light theme's exact colours, how the page's files are split, and which
actions an unfolded row shows when a task has many. It may add a fact to what `/queue` or `/nights`
returns if a row needs one the server already knows, and says so in the PR. A fact the server doesn't
know is left out, not made up. It may renew the two pictures in `docs/images/`, or say that it
couldn't.

## Needs

Nothing.

## Decided while building

### In phase 1

Riskiest first. Phase 2 has since replaced the first two.

1. **Quick controls show, and don't change yet.** The side of the overview and the queue has the panel the table
   names, with the five settings as they are now. A press on one goes to that setting on the settings screen.
   Changing them in place is phase 2. The other way is to leave the panel out until then.
2. **The marks on a room card are text.** Fields there are phase 2. A link in the side goes to the settings.
3. **A row of Next says when it starts, not who leads it.** That is "starts in 36 min" for the first one and "after"
   the one before it for the rest, and nothing while autopilot is off. Who leads it is on the task's screen.
4. **`/queue` says since when a task needs you**: `at` on each entry of `needs`, which is when its last run ended. The
   server knew it, and the rows of Needs you show it as "2 h ago". A stuck task without a result has none.
5. **The menu's count for Queue** is every task that isn't done: those that need you, and those in line. How many
   need you stands before it in amber, and how many run in green if it is more than one. The room's count is the fullest limit. These replace the tiles.
6. **`#add`, `#edit` and the decisions mark Queue** in the menu, as their tasks are in the queue. An address that
   doesn't exist marks nothing.
7. **The form's cards are the five types**, which today's form chooses between. The three starts of a text this spec
   names were replaced by types before this was built.
8. **The running task has no cost so far.** The server knows a run's cost only once it ended, so the panel leaves it
   out, as a fact that isn't known. Subagents show once there is one.
9. **Running keeps its own panel on the queue**, with its Pause button, and Paused and Waiting stay two groups, so
   that the links of the overview still go to each.
10. **The section "When and how it runs" is folded at first**, as its line says what is chosen.
11. **Under 900 px the menu's row has no recent nights.** They are one press away, under Nights. Under 700 px the
    top shows the icon without the name, so that the theme button stays beside "Add a task".
12. **A notice has a coloured dot**, not a coloured edge, as no panel has one.
13. **The screenshots got a fourth look**, `tablet`, 800 px wide, for the width where the menu is a row. The two
    pictures in `docs/images/` are new, from `tests/shots.py`.

### In phase 2

Riskiest first. The last sentence of each is what changes if you disagree.

1. **The unfolded part has all the buttons of the task's screen**, also "Merge", "Remove" and "Resolve conflicts", with
   the same questions before them. Only "Move to the top" and the like could go to the task's screen alone. Then
   `front` in `page/task.js` leaves them out.
2. **Rows of Next can be dragged on the overview too**, as its mockup shows. It has only the first three, so the arrow
   key stops there and says to open the queue. Without it, the overview's rows lose their handle.
3. **The mark of the Fable limit stays text.** It is not one of the settings the page can change, and this spec asks for
   nothing new from the server. As a field, it needs an entry in `core/settings.py`.
4. **Unfolding a row doesn't ask GitHub about the task**, as opening it does. Only a PR that waits for review is read,
   for its "Merge". Asking for each would make the queue be read again at every press.
5. **Two parts of a report have a tab that this spec doesn't name**: Conflicts, before "Left for you", and Tasks, for a
   group, after it. Several runs of a task are lines that unfold in "Run details".
6. **Model and effort are lists to choose from**, as on the settings screen, not the mockup's row of buttons. There are
   up to five to choose from, which don't fit beside the name.
7. **The running tasks' rows unfold too.** Their "Pause" stays beside the row. The one that runs alone on the overview
   shows its text already, so it has only "Open".
8. **What is unfolded and which tab is open also stay when the page is loaded again**, until its tab in the browser is
   closed. They are kept in the browser.
9. **A long text is cut after eight lines** in an unfolded row. "Open" shows the rest.
