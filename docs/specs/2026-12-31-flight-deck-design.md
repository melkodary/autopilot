# The page as a flight deck

**Status:** built on 31 December 2026, after it was approved the same day. Open the
[mockups](mockups/2026-12-31-flight-deck.html) in a browser. The yellow bar switches between the
nine screens, four states of the home screen, and dark and light. The mockup is the reference for
the look, and this spec for the behaviour. Changed the same day: the home screen's Last night panel
and the night's bar are gone, which the mockup still shows.

## Why

The page shows everything at full detail at once: a long list with a panel beside it, and Nights in
a tab of its own. The owner wants to see everything briefly first, then open one thing and have the
rest of the page step back, and get there and back quickly.

## The model

The page is one deck with three parts, and it has no tabs.

- **Top**, always the same: the name, the on/off switch, one sentence on what autopilot does now,
  "Add a task", Settings and the theme button. Under it a trail shows where you are, with "Close".
- **Main**: the home screen's panels, or the one thing that is open.
- **Side**: everything that is not open, in brief. Each of its lines is a link.

Opening anything puts it in the main part. The four home panels (Running, Needs you, Next, Room to
run) then shrink to one-line tiles in the side, and the side also lists what is next to the open
thing, with it marked. The latest run has a tile too, where the side doesn't list the nights.

| Address | Main | Side |
|---|---|---|
| none | Running, Needs you, Next | Room to run, the last nights, Recently done |
| `#queue` | Running, then every group of the queue, with the search | Tiles, the last nights |
| `#queue/<task id>` | That task, with its actions | The queue as short lines, then tiles |
| `#nights`, `#nights/<night>` | That night: a row per task | The nights, then tiles |
| `#nights/<night>/<n>` | The task that ran, its report folded | That night's tasks, then tiles |
| `#room` | Each limit in full | Tiles, the last nights |
| `#settings` | The settings, by group | Tiles |
| `#add`, `#edit/<task id>` | The form | Next, with the new task's place, then tiles |

A tile is left out while its panel's content is open: Running, Needs you and Next on the two
queue addresses, Room to run on `#room`. "Latest run" is left out on the night addresses and wherever
the side lists the nights. `#nights` alone is the
latest night. The trail has no level for "Nights": a night's parent is home, and a task's is its
night or the queue.

## Behaviour

- **Home.** Each panel shows names only and at most three rows, then how many more there are.
  Running has its Pause button here, with the same states and texts as today's ("Keep it paused",
  "Don't pause"). A heading or a tile of Needs you, Next or Recently done opens `#queue` with that
  group scrolled into view and its heading focused, and a row opens that task. A group with nothing
  in it is left out, except Next, which says that nothing is ready, also when the queue is empty.
- **The nights** are listed in the side, newest first, also one that is still going. Each has its
  label, such as "Wed 30 Dec, by hand", and how all its tasks ended, such as "1 done, 1 paused".
  The home screen has no panel for the latest one, because it only repeated its line there.
- **Moving.** Every address works when opened directly, and the browser's back button goes one step
  back. Escape and "Close" go up one level of the trail, as a new step in the history. Left goes to
  the line above the open one in the side's list and right to the line below. Neither key acts while a field has the focus, a task is being dragged, a
  modifier key is held, or a native confirmation is open. Opening something moves the focus to its
  heading, closing gives it back to the row that was opened, and the page's own refresh keeps the
  focus and the scroll position.
- **Opened directly.** Until the fresh queue is read, a task's address shows the last known task
  with "Checking GitHub…", and says it is gone only after that. An unknown address, a night or a
  task number that isn't there, `#edit` of a task that can't be edited, and settings that can't be
  read all show one kind of screen: what is wrong in a sentence, and a link home.
- **Queue.** The groups, the search, the repo buttons, "Show 12 more", dragging and the arrow keys
  stay as they are, and so do "No task matches" with "Clear the filter", and the grey lines before
  the first queue is read. The running task is a group of its own at the top. A row now opens the
  task in the main part, not in a panel beside the list.
- **The side's list for a task from the queue** has, in this order, Needs you, Running, Paused,
  Next and Waiting, whatever the filter is. Past 12 lines it shows the ones around the open task
  and a link to the queue.
- **A task from the queue.** Its text, facts and the same actions as today: Run now with its
  confirmation, Pause, Edit, Move to the top, Remove, Try again, Open its files, Open the PR. What
  needs you shows the question and the recommendation first, in an amber panel. A refused action
  says why beside its button, as today. If the task is gone, the main part says so and links to
  the latest night.
- **A night.** Each task is a row with its name, one line of result, its start and its length.
  Twelve tasks are twelve readable rows. Above them, one strip shows
  [the shape of the night](2026-12-31-night-timeline-design.md).
- **A task that ran.** Its status, what it built, "Open the PR", then the report as lines that
  unfold. "It needs your answer" and "Left for you" start open and the rest folded, and a line
  opened or closed by hand stays so when the page refreshes. Subagents move from the popover into
  "Run details". "No nights yet" and a night without tasks say so, as today.
- **Room to run.** Each limit with how much is used, its start mark from `/usage`, its pause mark
  from `/settings` where there is one, and when it resets. "Reading usage", "Usage unknown" and
  "from the last run" stay as today.
- **Settings and the form** are screens, not dialogs. A changed setting is marked, and a bar that
  stays in view counts the changes, with "Save settings" and "Discard". A refusal shows in the
  screen, as today.
- **What is typed stays.** The page keeps one new task being written, one edit, and the changed
  settings against the values first read, until each is sent or discarded. They survive moving
  between screens. The queue, the nights and the usage go on refreshing on every screen, without
  redrawing a field that holds something unsent. The page does not reload itself after an update
  while anything is unsent. Closing or reloading the tab asks first, and loses them. If a task
  changed on disk while its edit was open, the form says so and keeps what was typed.
- **After sending.** Adding or saving a task opens that task's screen. Saving or discarding the
  settings, and discarding a task, go back to the screen you came from, or home.
- **Notices** sit under the top on every screen: the queue can't be loaded, the usage warning, and
  each stopped session with "Let it go on". What was just done is said in a line at the bottom.
- **Look.** B612 and B612 Mono. Panel headings are small capitals. Green is Running and Done, amber
  is Question, blue is Review and the usage meters, grey is Paused and Partly done, and red is
  Failed, Stopped, Too fast and Hit a usage limit. Dark is the first look, and the theme button and the Mac's
  setting still choose, as today.
- **Narrow.** Under about 700 px the side goes below the main part, and nothing scrolls sideways.
- **Before the queue is read**, the home panels show the last known queue and "Checking GitHub…",
  as today.

## Acceptance checks

- [x] Given a running task, 2 that need you, 24 queued and a 1280 × 900 window, when the page opens,
      then every home panel and the whole side show without scrolling.
- [x] Given the home screen, when you open the latest night in the side, then its first task, then press Escape
      twice, then you are at the night and then at home, and the browser's back button then goes
      to the night again.
- [x] Given any open screen, then the side has the one-line tiles listed under the table, and each tile opens what it names.
- [x] Given `#queue/<id>` of a queued task, then Run now, Edit, Move to the top and Remove do what
      they do today, and Remove returns to `#queue`.
- [x] Given two changed settings, when you open the queue and come back, then both are still
      changed and unsaved, and "Save settings" sends only those two.
- [x] Given a 375 px window, then no screen scrolls sideways, in dark and in light.
- [x] Given `#queue/<id>` opened in a new tab, then it shows "Checking GitHub…" and not "gone"
      before the queue is read.
- [ ] Each of these still works, by mouse and by keyboard only: the switch, also when autopilot
      isn't set up; pausing and taking a pause back; adding and editing a task; reordering by
      dragging and by the arrow keys; the search and the repo buttons; "Let it go on"; the theme
      button; and opening a PR.

**Verify with:** `python3 tests/test_autopilot.py`, then the page on a throwaway `AUTOPILOT_HOME`
with a stand-in for `AUTOPILOT_CLAUDE`, looked at in a browser on every address above.

## Out of scope

New things the server can do: answering a question from the page, undoing Remove, estimates of when
a task starts, how many more tasks there is room for, and usage or cost per night. No change to
what `/queue`, `/program`, `/usage` and `/settings` return, except the two below.

## Decided already

- The three parts, the addresses and the colours, as in the mockup.
- `/nights` gives each night an `id`, its run's id, for the address.
- `/queue` gives what needs you its task's name beside the question, so a screen can show both.
  Today a question replaces the name.
- The `COLOUR` table stays in `page/dom.js`, and the retry in `page/page.html` for a page that was
  just updated stays.
- No framework, no build step, only the standard library. `page/usage.py` stays where it is.
- The confirmation before "Run now" stays the browser's own.

## Agent may decide

Exact sizes and wording, how the page's files are split, the light theme's exact colours, how many
nights the side lists, and whether the top shows the time.

## Needs

Nothing.

## Decided while building

Riskiest first.

1. **One edit at a time.** Opening the edit of a second task while the first holds something unsaved
   shows a choice: go to that edit, or discard it. The spec keeps one edit and never loses it silently.
2. **A task that changed on disk while it was edited** gets a button that keeps the fields you
   changed and takes the rest from the new file. Without it, saving would be refused for good.
3. **`/add` answers with the new task's id**, so the page can open it. The server may add a number to
   a name that is taken, so the page can't work it out.
4. **Escape does nothing in a field either**, as left and right don't. In a search field it clears it.
5. **The new task's place** in line is the last one, and the form says "about": the server decides.
6. **`#add` and `#edit` keep the Next tile**, since the table leaves it out on the queue addresses only.
