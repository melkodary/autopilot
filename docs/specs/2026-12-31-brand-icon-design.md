# An icon for autopilot

**Status:** built on 31 December 2026. The [mockup](mockups/2026-12-31-brand-icon.html) shows the four
candidates at real sizes. The owner chose **A, Horizon**.

## Why

The page's tab has the browser's blank icon, so it is hard to find among others, and the name at the
top is plain text. One icon should stand for autopilot everywhere.

## Behaviour

- **One file**, `page/icon.svg`, is the only drawing: a 64 × 64 square with its own dark ground, so it
  reads on light and dark. No text elements, fonts or outside files in it.
- **Browser tab:** the page uses it as its icon.
- **Top of the page:** it sits left of AUTOPILOT at 24 px, inside the same link to home. It is
  decoration there, so a screen reader still says only "Autopilot".
- **README:** it sits beside the title, at 64 px.

## Acceptance checks

- [x] Given the page is running, when `/icon.svg` is opened, then it is served as `image/svg+xml`, and
      any other file that is not part of the page is still not found.
- [ ] Given the page in Chrome and Safari, dark and light, then the tab and the top show the icon.
- [x] Given a 375 px window, then the top doesn't scroll sideways.
- [x] Given the icon changes on disk, then the running page notices, as for its other files.
- [x] At 16 px it matches the chosen candidate in the mockup and is still readable.

**Verify with:** `python3 tests/test_autopilot.py`, then the page in a browser on a throwaway
`AUTOPILOT_HOME`.

## Out of scope

A new name, new colours or a new font for the page, a Mac app, PNG sizes, and the icon in Mac
notifications: those come from `osascript`, which can't set one.

## Decided already

- The colours are the deck's own: its dark ground, amber, green and blue.
- The mockup's drawing is copied as it is, not drawn again.

## Agent may decide

The exact spacing beside the name, and where the README puts it.

## Needs

Nothing.
