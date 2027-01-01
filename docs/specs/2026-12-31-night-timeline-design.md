# The shape of a night, in one strip

**Status:** built on 1 January 2027, after the owner approved it on 31 December 2026. The
[mockup](mockups/2026-12-31-night-timeline.html) shows four nights, at desktop and phone width, dark
and light. It is the reference for the look, and this spec for the behaviour.

## Why

A night's screen lists its tasks, but doesn't show the shape of the night: when autopilot worked, when
it sat still, and where something went wrong. The bar that was there before is gone, because it had
no hours, didn't say what its gap was, and its numbers had to be matched to the rows. This strip fixes
those three.

## Behaviour

- **Where.** Only on a night's screen (`#nights` and `#nights/<night>`), between the summary line and
  the rows. The rows stay as they are. A night with fewer than two rows has no strip: its row says it all.
- **The axis.** Time runs left to right in proportion. It is divided in steps of 15 or 30 minutes, or 1, 2, 3, 6 or
  12 hours: the smallest step that needs at most 6 of them, or at most 3 under 700 px. It starts at the
  last step at or before the first task, and ends at the first step at or after the last one. Each step but
  the end is labelled with its time, in local time and also past midnight.
- **A bar per row**, from its start to its end, and at least 4 px wide. Its colour is that of the row's
  status. The task's name is inside when it fits whole, and left out otherwise, never cut. A running
  task's bar ends now, and grows as the page refreshes. A task that was paused and went on has a bar
  for each part, as it has a row for each. If two overlap, also
  because of the 4 px, the shorter one is on top.
- **A gap** of 30 minutes or more between two bars says "Nothing ran · 3 h 2 min" when that fits
  whole. Shorter gaps, and the space before the first bar and after the last, say nothing. It gives no
  reason, because the page doesn't know it.
- **Pointing** at a bar or at a row highlights both. The summary line then says that task's name, start,
  length and status, on one line, and goes back when you leave. Nothing moves when it changes. Focusing
  a row with the keyboard does the same.
- **Clicking a bar** opens that task, as its row does. Closing the task then gives the focus back to
  its row.
- **Without a mouse.** The rows already hold everything, so the bars are out of the tab order and
  hidden from screen readers.
- **Refreshing.** The page's own refresh keeps what is highlighted.

## Acceptance checks

- [ ] Given tasks at 09:05 for 5 min, 12:12 for 46, 12:58 for 26 and 13:24 for 16, when the night opens at
      1280 px, then the axis is labelled 09:00 to 13:00 by the hour, the gap says "Nothing ran · 3 h 2 min",
      and only bars that hold their whole name show it.
- [ ] Given that night, when you point at the third bar, then its row is highlighted too, the summary line says
      its name, "12:58", "26 min" and "Done", and nothing moves. Leaving brings the summary back.
- [ ] Given that night, when you press Tab to a row, then its bar is highlighted, and Tab never stops on a bar.
- [ ] Given that night, when you click a bar, then its task opens, and Escape goes back with the focus on its row.
- [ ] Given a night with a question, a failed and a paused task, then their bars have the colours of
      their rows' statuses.
- [ ] Given a night of 14 tasks, one of 1 minute, then every bar can be seen, and no text overlaps or is cut.
- [ ] Given a night from 22:40 to 03:10, then the labels go on past midnight in the right order.
- [ ] Given a running task, then its bar ends at the right end of what has run, and is longer after a minute.
- [ ] Given a night with one task, or with none, then there is no strip.
- [ ] Given a 375 px window, then nothing scrolls sideways, the labels don't overlap, and a tap on a
      bar opens its task, in dark and in light.

**Verify with:** `python3 tests/test_autopilot.py`, then the page on a throwaway `AUTOPILOT_HOME` with a
stand-in for `AUTOPILOT_CLAUDE`, with the nights above written in its ledger, in a browser.

## Out of scope

A strip on the home screen or in the side, why nothing ran, zooming, and any change to what `/nights`
returns: `from`, `to` and `status` are enough.

## Decided already

- One strip above the list, not a bar in each row.
- No numbers on the bars.
- `flight-deck-design.md` says that a night has no timeline. The PR corrects that line and links here.

## Agent may decide

How to find out whether a text fits, the size of the strip, and which file its code is in.

## Needs

Nothing.
