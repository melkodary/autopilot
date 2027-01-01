# A bell: what happened since you last looked

**Status:** draft of 1 January 2027, not approved and not built. Open the
[mockups](mockups/2027-01-01-bell.html) in a browser and press the bell. The yellow bar switches the
states, the two looks, light and a narrow window. Where they differ, this spec is right.

The idea, in the owner's words: "maybe a notification icon clicking dropsdown the notifications - like how
its in apps where there is a bell icon". It is meant to save opening each night to learn what happened.

## Assumed, for you to check

Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | Opening the list marks everything in it as seen. Nothing is marked row by row | You asked for "since I last looked", and that is one mark. What needs you stays under "Needs you" anyway | A row is read once its task is opened, and the list needs "Mark all as read" |
| 2 | A task has one row: how its latest run ended, also when that run made changes you sent. A task that runs again has none until that ends | A task can pause many times in a night. Each pause as a row would bury the result | Every ending has its own row, and the count is of endings |
| 3 | A pause counts as new, unless you pressed Pause yourself | You named it. The Mac's notification leaves pauses out, because the task only waits | Pauses are in the list, but not in the count |
| 4 | Starts, merges and other presses of yours have no row | What runs now is at the top of the page, and the rest you did yourself | Each gets a row that is never counted |
| 5 | What was seen is kept in `local/`, not in the browser | It then holds in every tab and browser on this Mac | `localStorage`, and a second browser counts everything again |
| 6 | The first time, everything from before counts as seen | Otherwise the bell starts with your whole history | The last night is new |
| 7 | While the list is open, it doesn't change. What ends meanwhile adds to the count | Rows that move under the pointer open the wrong task | New rows appear at the top at once |
| 8 | It works in today's look, and doesn't wait for [the console](https://github.com/melkodary/autopilot/blob/6d4e66de28f20aef219bdc0a254b5beb7d4c8107/docs/specs/2027-01-01-console-design.md) | Only the top of the page is touched | It is built after the console's phase 1 |

## What the ledger already tells

`local/ledger.jsonl` has nearly all of it. This was tried on a made-up ledger with today's `core/`.

| What happened | In the ledger today? | What it takes |
|---|---|---|
| A task is done, partly done, failed, asks something or used too much too fast | Yes, a `result` line with its status and report | Nothing |
| A task hit a usage limit, was stopped or paused | Yes. `by_owner` says that you paused it | Nothing |
| A follow-up or a group ended | Yes, a `result` with `round` or `group` | Nothing |
| Autopilot stopped itself | Not as a line, but it follows from the results: `history.stopped_itself()` is true from one line on, and false again from a later one | The same rule, asked after each line instead of only for now |
| One of your own sessions was stopped for using too much too fast | Yes, a `brake` line | Nothing |
| A session uses a lot and can't be stopped, or goes on after it was | Yes, the same kind of line | Nothing |
| What you have seen | **No** | A new file, `local/bell.json` |

**The mark must not be a line in the ledger.** `watch` looks at the whole queue again, and asks GitHub,
whenever the ledger changes. Each time you open the bell would cause that.

**The mark is a place in the ledger, not a time.** Times there are in whole seconds, and two lines can have
the same one.

## Behaviour

### The bell

- It is in the top on every screen, right of "Add a task", as the first of the icons.
- With something new, it has a count of the new rows in an amber pill, "99+" above 99. With nothing new it
  has no pill. It doesn't move, flash or make a sound.
- Its name for a screen reader has the count too: "What happened: 5 new".
- The count follows within ten seconds while the page is visible, like the sentence at the top.

### The list

- Pressing the bell drops it down. "New" comes first, then "Earlier", each with the latest first.
- Everything new is in it. "Earlier" fills it up to 20 rows. Both only go back as far as the nights the
  page keeps, which are the latest 14. The count is of the rows under "New".
- **A row** has what happened as a coloured word, the name, when, and one line that is cut off after two
  lines of text. The time is "04:03" for today, "Thu 23:51" for the last six days, else "28 Dec 04:12".
- Opening it takes the count away. The rows that were new keep their dot and stay under "New" until it is
  closed. The next time they are under "Earlier".
- Without anything new, it says "Nothing new since you last looked." above "Earlier". Without any row at
  all: "Nothing has happened yet. What a task did shows here once it ends."
- It closes when you press the bell again, press Escape, press a row or anything outside it, or move the
  focus out of it. Escape puts the focus back on the bell, and doesn't also go up a level on the page. Left
  and right do nothing while the focus is in the list.
- In a window under about 700 px it takes the full width under the top. It scrolls inside itself.

### What gets a row

| Row | The line under it | Opens |
|---|---|---|
| **A task**, with its status as the page names it: Done, Partly done, Question, Failed, Too fast, Hit a usage limit, Stopped, Paused | What the Mac's notification says: the question, what was built, or what went wrong. For a pause: why | The task |
| **A group**, named "Offline mode, and 2 more". It says Question if one of its tasks has one | "2 done, 1 question". Without a report: what went wrong, or why it paused | The first of its tasks with a question, else the group |
| **Changes you sent**, named "Dark mode: 2 changes". It says Done if there is a report, else its status | "1 changed, 1 not changed", or what went wrong, or why it paused | The task they were for |
| **Autopilot**, Stopped itself | "Two tasks in a row failed." While that still holds, also "Nothing starts until you switch it on." | The night of the last result before it stopped |
| **One of your sessions**, Stopped, Still going or Using a lot | "Your session." and what it used. For Still going and Using a lot, also what the notification says to do | The notice that has "Let it go on", if the session is still stopped. Else the row is only text |

- **A task's row goes** when the task runs again, and the next ending brings a new one. So the count can go
  down by itself. A pause by you hides the row in the same way.
- **The same task** means the same task id. Changes you sent run under the id of their task, so their row takes
  the place of the task's own. A group has an id of its own. When it starts, the earlier rows of the tasks in
  it go too. One that runs alone after that has its own row again, beside the group's.
- **Colours** are the page's for each status. Stopped itself, Still going and Using a lot are red, as Stopped is.
- **A run that was cut off**, such as by a restart of the Mac, gets its row once autopilot finds it. Its time is
  when that was.
- **A session has one row**, for the last thing that happened to it. Autopilot has one for each time it
  stopped itself.
- **A row says what happened, not how it is now.** A question that you answered still says Question. Its
  task's screen says how it is now.
- **Where the row of a task, a group or changes goes:** to `/queue/<task>` if the page still has the task there, which is where you
  can answer, review and merge. Else to that run on its night, `/nights/<night>/<n>`. That is needed: the
  queue shows only the last five merged or closed tasks, and the address of an older one says "That task
  isn't in the queue any more".
- Pressing the row of a stopped session closes the list and puts the focus on its notice.

### What is kept

- **`local/bell.json`** holds how many lines of the ledger you have seen, counted as `store.events()` gives
  them. A row is new if its line comes after that.
- Opening the list sends how far the list that is shown goes, not "everything until now". What ended in
  between stays new. The number never goes down, so a tab that was open for long can't undo another one.
- If the file isn't there, the page's server writes it with how long the ledger is now, when it starts. So the
  night after the update counts, also if you don't open the page before it.
- If the ledger is shorter than the number, because you put back an old copy, the number becomes the ledger's
  length. A number that a tab sends is never taken as more than that either.
- **A line in the ledger**, which is there already, written by `watch` each time it notifies you of a session: type `brake`, the
  session, its title, in `what` whether it was "stopped", "goes on" or "uses a lot", and what it used. The brake and
  the notification come first. A line that can't be written is only logged, and the other sessions are still
  looked at.
- A session that was stopped before this is built gets no row. Its notice still shows.

### Between the page and the server

- The page asks `/bell` along with `/program`, and shows no bell until it has answered once. A server from
  before the update doesn't know it, so a page that is newer than its server works as it does today.
- If `/bell` fails later, the count stays as it was. Opening the list then says "What happened can't be read
  now. It is tried again by itself." and marks nothing as seen.
- Marking as seen is a press of yours, so it is refused without an `Origin`, as merging is. A worker can't
  do it with `curl`.
- `/bell` reads only files in `local/`. It never asks git or GitHub.

## Acceptance checks

- [ ] Given no `local/bell.json` and a ledger with ten results, when the page opens, then the bell has no
      count and the list has all ten under "Earlier".
- [ ] Given you looked, when one task ends as done and another with a question, then the count is 2 within ten
      seconds. When you press the bell, then both are under "New", the latest first, and the count is gone,
      and within ten seconds in another tab. When you open it again, then both are under "Earlier".
- [ ] Given a task that paused for a usage limit, then it has a row Paused. When it goes on, then it has none.
      When it is done, then it has one, Done. A task that you paused has none.
- [ ] Given a group of two tasks that both ended with a question, then it has one row, Question, and pressing it
      opens the first of them, where it can be answered.
- [ ] Given two tasks that failed in a row with autopilot on, then there are three rows, with "Stopped
      itself" first, and it opens their night. After you switch autopilot on, its row no longer says that
      nothing starts.
- [ ] Given a session that the brake stopped, then it has a row, and pressing it puts the focus on its notice.
      After "Let it go on", the row is still there and can't be pressed.
- [ ] Given a done task that is under "Needs you", then its row opens the task's screen. Given one that was
      merged before the last five, then its row opens its run on its night.
- [ ] Given the open list on a task's screen, when you press Escape, then the list closes, the task stays
      open, and the focus is on the bell.
- [ ] Given the open list, when a task ends, then no row moves and the count is 1. After closing and opening,
      it is under "New".

**Verify with:** `python3 tests/test_autopilot.py` with the names of the new tests, then
`python3 tests/shots.py / /queue --js '$("bell").click()'`, if `bell` is the button's id. The made-up home
of that script needs a `bell.json` with a low number, or nothing in it is new. Then the full run in CI.

## Out of scope

- The Mac's notifications. They stay as they are, and so does the notice for a stopped session.
- A count in the tab's title, a sound, and anything on a phone.
- A screen with everything that ever happened. The nights are that.
- Choosing what gets a row, and removing one.
- A PR that autopilot could not update for you, and an idea that waits. Both are states that the page already
  shows or [has a spec for](https://github.com/melkodary/autopilot/blob/6d4e66de28f20aef219bdc0a254b5beb7d4c8107/docs/specs/2027-01-01-ideas-design.md).

## Decided already

- A bell at the top with a count, which drops down a list. A row opens its task.
- Only the standard library, and no new package.

## Agent may decide

Exact wording and sizes, the names in the new file and line, whether the list is a native `popover` or the
page's own, and how the answer is kept between two looks at the same ledger. `docs/how-it-works.md` gets a
line on the bell, and one on `local/bell.json`.

## Needs

Nothing. It is one PR. If [running next to another task](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-run-alongside-design.md) is merged
first, nothing here changes: each task still has its own row.

## Where this comes from

Read on 1 January 2027, except for the files of this repo.

- **Opening clears the count, apart from reading each one.** Atlassian does it so: "Clearing the count is tied
  to opening/viewing notifications—not to marking each one 'read'"
  ([Atlassian](https://support.atlassian.com/atlassian-cloud/kb/overview-of-in-app-notifications-in-atlassian-cloud-products/)).
  Wix keeps the two apart as well: seen when the list was opened, read when one was clicked
  ([Wix](https://dev.wix.com/docs/api-reference/business-management/notifications/notifications-feed/members-viewer-feed-notification-v1/introduction)).
  This spec takes only the first of the two, because "Needs you" already is the list of what is open.
- **Escape closes the list and puts the focus back on its button**
  ([W3C](https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/examples/disclosure-navigation/)). It is a button
  that shows and hides links, not a menu.
- **The browser's own `popover`** closes on Escape and on a press outside, and is in all main browsers since
  27 January 2025. Before Safari 18.3, a press outside did nothing on iPhones and iPads
  ([web.dev](https://web.dev/blog/popover-baseline)). The page's own Escape must still be held back.
- **In this repo:** `core/always.py` (the notifications, and when `watch` looks again), `core/history.py` (when
  autopilot stopped itself), `core/brake.py` (stopped sessions), `page/cards.py` (the last five) and
  `page/src/parts/Screen.tsx` (the page's keys).
