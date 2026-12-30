# The page with many tasks

**Draft, not approved.** Open the [mockups](mockups/2026-12-30-page-for-many-tasks.html) in a
browser. The yellow bar switches between three layouts and 0, 4, 24 or 50 tasks.

## Answers assumed, riskiest first

1. **Opening the page, you first want what needs you and what is next, not last night.** So the
   queue comes first and the nights move to a tab, with last night's result in one line on top.
2. **One order across all repos matters more than a view per repo**, because one task runs at a time.
3. **You can have dozens of tasks**, from about five repos. Hundreds are out of scope.
4. **You use it on a computer first**, and now and then in a narrow window.

## Why

The page draws every task in full in a narrow column. With 24 tasks, 3 to review and a 1280 px
window, it is 4,284 px tall: the queue starts at 657 px, "Recently done" at 3,600 px, and the wide
column is empty for most of that. Nothing finds or filters a task. A night with many tasks draws
bars too narrow to hold a name.

## Layouts compared

| | Good | Bad |
|---|---|---|
| **A. One list, with a panel** (recommended) | One line per task. The order is plain, and details and actions have room | An action takes one more click |
| B. A board by repo | Shows best which task waits for which | The order across repos is hard to see and to change. Many repos scroll sideways |
| C. Today's page, tighter | The smallest change | No place for details, and still no way to find a task |

A takes one thing from B: a waiting task names the task it waits for.

## Behaviour

- **Top.** Tabs for Queue and Nights, room to run, and "Add a task". Under it, one line: what runs
  now, the next run, last night. Choosing the running task opens it in the panel. A usage warning
  shows here.
- **List.** Needs you, Next run, Waiting, Recently done. A group with nothing in it is left out,
  except Next run, which says that nothing is ready.
- **Long groups.** Next run shows 10 and Waiting 6, then "Show 12 more". A group is never cut to
  hide only one or two. What was opened stays open when the page refreshes.
- **Panel.** Choosing a task shows its text, sources, model, what it waits for and why, with its
  actions as icons with words: Run now, Edit, Move to the top, Remove. For what needs you, it shows
  today's card. Under 860 px it is a sheet from the bottom, and Escape or Close shuts it.
- **Finding.** From 10 tasks on, a search field and a button per repo with its count. They filter
  every group. No match says so, with a button that clears the filter.
- **Order.** Dragging by the dots and the arrow keys work as today. While a filter is on, the dots
  are gone, because a place among some of the tasks doesn't say where the others go. "Move to the
  top" always works.
- **Refresh.** It keeps the chosen task, the filter, the scroll position and the focus. If the chosen
  task is gone, the panel says so.
- **Nights.** The nights on the left with their result, then one row per task with its bar on a
  shared time axis, so its name is always readable. Choosing one shows today's details.

## Acceptance checks

- [ ] Given 24 tasks and a 1280 × 900 window, when the page opens, then what needs you and the first
      task of the next run show without scrolling, and the page is under 1,800 px tall.
- [ ] Given 50 tasks, when you type part of a name, then only matching tasks show, in every group.
- [ ] Given a filter, when you look at Next run, then there are no dots, and "Move to the top" puts
      the task first in `autopilot.py order`'s list.
- [ ] Given a chosen task and an opened group, when the page refreshes, then both stay as they were.
- [ ] Given a night with 12 tasks, when you open it, then all 12 names can be read.
- [ ] Given a 375 px window, then nothing scrolls sideways, and the panel opens as a sheet.
- [ ] Everything the page can do today still works, by mouse and by keyboard.

**Verify with:** `python3 tests/test_autopilot.py`, then the page on a throwaway `AUTOPILOT_HOME`.

## Phases

Two PRs, each useful alone: **1.** the top, the list, the panel and finding. **2.** the Nights tab.
Until 2 lands, the Nights tab shows today's timeline.

## Out of scope

Changing several tasks at once, tags, priorities other than the order, a dark theme, and stopping a
running task.

## Decided already

- Icons for actions, and dragging to reorder, not arrow buttons.
- The colours and the typeface stay.
- One HTML file, no build step, only the standard library.

## Agent may decide

Exact sizes, wording, and how the page keeps its state between refreshes.

## Needs

Nothing.
