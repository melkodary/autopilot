# The session view, and a live check

**Status:** approved by the owner on 1 January 2027, with the assumed answers as written. Written by a worker
on 31 December 2026. Phases 1 and 2, the live check and the full view, are built: see
[Decided while building](#decided-while-building). Phase 3 is not. Open the
[mockups](mockups/2026-12-31-session-view.html) in a browser: the yellow bar switches between the screens, their
states, and dark and light. The mockups are the reference for the look, and this spec for the behaviour. They show
fewer steps than a real session has.

On 1 January 2027 the owner chose [the console](2027-01-01-console-design.md) as the page's look. The same two
screens in that look are in [a second mockup](mockups/2027-01-01-session-view-console.html): the live check and the
full view. Where the two mockups differ in look, the second one is right. The behaviour is still this spec's.

## Assumed, for you to check

These were open. Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | Autopilot keeps no copy of a session. It can be read until Claude Code deletes it, after 30 days by default | The page shows a task's runs only for the latest 14 nights, so nearly all of them are younger than that. A copy would keep secrets for longer, and in your backups | [A copy](#keeping-it) is a small phase of its own: about 0.2 MB for each session |
| 2 | Known kinds of keys and passwords are hidden, with no button to show them. The page says that others can still show | Your page is easily shared or seen on a screen. The file itself stays open to you | A button needs a second kind of answer from the server, and a rule for when it may be used |
| 3 | The command on the page always opens a copy of the session (`--fork-session`), never the session itself, and the copy starts in plan mode | Opening a paused session itself made it impossible for autopilot to go on with it. In plan mode the copy changes no files. See [Opening it](#opening-it-in-claude-code) | Only a session that has ended can safely be opened itself. That would be a second command |
| 4 | Phase 1 is the live check with the session ID and that command. The full view is phase 2 | The command alone already gives you everything a session holds, but it is no use for a quick look | Phases 1 and 2 as one PR, about twice as large |
| 5 | The live check shows only on the running task's own screen, not on the home screen | You asked for it there | One more line in the home screen's Running panel, from the same answer |
| 6 | The worker's brief asks for a short description with each command | Workers described only 14 of their 306 commands, and their subagents none of 266. Without it, the page has to work out "Running the tests" from the command | That line in the brief goes, and more steps show as a bare command |
| 7 | The worker's own to-do list is a later phase, to be tried first | It can give "step 3 of 6", but it is switched off in the models your workers use, and nobody knows yet how good their lists are | It moves into phase 1: one variable, one line in the brief, one line on the page |

## Why

While a task runs, the page says only for how long. You can't see whether it gets anywhere. When it is over, you
see what the worker says it did, but not what it did.

## What a session holds

Measured on the 9 worker sessions on this Mac, with Claude Code 2.1.358, on 31 December 2026.

**Small enough to show as it is.** The worker itself made 27 to 81 steps in a session, about as many again came
from its subagents, and it wrote 3 to 17 short texts, the longest 712 characters. So no grouping or summary is
needed. The files are much larger, 1.4 to 9 MB with the subagents, because most of it repeats: each result is there
up to three times, and images are in it. Reading a whole session takes 5 to 26 ms.

**Results are what is long.** Half of them are over 2,300 characters, a tenth over 22,000, and the longest was
49,000. A longer one is cut by Claude Code, which puts the whole of it in a file beside the session.

**What it thought is not there.** All 281 thoughts were empty: Claude Code keeps only how long they took. So
"everything Claude wrote" is its texts, its steps and their results. The page says so.

**Subagents** have a file each, in a folder named after the session. A small file beside it has the role, the model
and the effort, and names the step that started it. That held for all 14.

**The format is not a promise.** Claude Code's documentation calls it [internal, and says that it changes between
versions](https://code.claude.com/docs/en/sessions). So the page must go on when it can't read one.

### How soon a step gets there

Measured by watching this task's own session ten times a second, while it ran a command of 40 seconds and a
subagent worked beside it.

| What | When it is in the file |
|---|---|
| A step begins, also a long command | Once Claude has written its whole answer: 0.1 to 3.5 seconds after the last step in it was written, in 12 answers. The first of several steps was up to 14 seconds old by then |
| Claude thinks, or writes a long answer or file | Only when the answer is complete. Until then nothing shows, up to 3 minutes for one thought |
| What a command prints | Only when it ends. Then within 0.3 seconds, in 25 results |
| A step of a subagent | The same as for the worker, in the subagent's own file |
| A subagent ends | At once: its last step is its report, `SubagentHandback` |

So the live check can say what runs now, some seconds after it began. It can't say how far a command is, or tell
thinking from writing.

**Quiet is normal.** Half of all steps, subagents included, took under 2.3 seconds, but 22 of 757 took more than 2
minutes. The longest time with nothing new in any file of a session was over 5 minutes in 5 of the 9: 5 to 11
minutes in four of them, and 9 hours in one, on a night when the Mac may have slept. So a fixed time can't tell
stuck from busy.

## Behaviour: the live check

On the running task's screen, a panel "Now" comes right under the buttons.

**What it does now**, in one line, with how long that has taken:

| The worker's file ends with | The line |
|---|---|
| A step without a result | That step, such as "Running the tests", with the command under it |
| Several without a result | The first of them, and "2 more after it": they may run one after the other |
| Only subagents that it waits for | "Waiting for 2 subagents" |
| A result, a text or the task itself, with nothing at work in the background | "Thinking, or writing its next step" |
| The same, with a subagent or command at work in the background | "Waiting for 2 subagents", or "Waiting for `npm run dev`". It may also be thinking, which can't be seen |
| Its report | "Finishing" |

- **How a step is called.** With a description from the worker, that is the line. Else a small list in the code
  covers the usual ones: reading, editing, writing and searching files, the web, starting a subagent, loading a
  skill, tests, commits, pushes and PRs. Anything else is "Running" with the command itself. The command always
  shows too, under the line, so a wrong guess can be seen.
- A `cd … &&` at the start of a command is left out: half of the commands begin with it. Paths are shown from the
  worktree, or with `~`. A line is cut at 100 characters, always after hiding secrets, because half a key isn't
  recognised any more.

**How long nothing new has come.** The newest line of any of the session's files counts, also a subagent's. Up to a
minute it says when the last step ended. From then on: "Nothing new for 8 min." From 5 minutes it adds that a long
command or answer is quiet too. It never says "stuck", and never turns amber or red. Time in which the Mac slept
counts, because the page can't tell.

**After a pause**, all times count from when the task went on, at the earliest: the session goes on with the very
step it paused at, so that step can be hours old. If the pause or a stop cut the worker off, a subagent or a
background command that has had no new line since counts as interrupted, not as at work. So does a step, if it has
no result and isn't the one it went on with.

**The last five steps**, the latest at the bottom: when each began, its line, whether it failed, and how long it
took. Only the worker's own steps. From phase 2 on, a link to the full view is under them.

**Subagents at work**: the role, the model, and its own line for now. One counts as at work until its file ends
with its report, or the worker's file says that it ended or was stopped. A command that runs in the background gets
a line here too, until the worker's file says that it ended.

**Refreshing.** The page asks every 5 seconds, only while this screen is open and the tab is in front. The times
count on in between. The panel keeps its elements and changes only the words that differ, so what you selected or
focused stays. `put()` alone would draw the whole panel again each time.

**A line on secrets** stands at the bottom, because commands show here too: "Known kinds of keys are hidden. Others
can still show."

**No bar and no time left.** Nothing in a session says how much is left.

### Its own to-do list, later

Claude Code has tools for a to-do list, and they give real progress: each item is there with its state, in the same
file. But they are [off by default in newer models](https://code.claude.com/docs/en/tools-reference), and none of
the 9 workers used them. With `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` they work with `claude -p`, which was tried here.

Phase 3 switches them on, asks for a short list in the brief, and shows "Step 3 of 6 on its own list: …". It says
"its own list" because a worker can add items or forget to tick them. Without a list the line isn't there. Try it
on five tasks first, and drop it if the lists don't fit what was done.

## Behaviour: the full view

**Where.** Every task that has run gets a section "Session" on its screen, next to "Run details" and open from the
start: the session ID, until when it is kept, the command, and "Everything it wrote and ran". With several runs,
the latest is open and the others are folded. A night's task shows the same. The link opens `#session/<id>`. In the
trail that is under the task while the queue still shows it, else under the latest night's run of it: older tasks
have no screen in the queue any more. A subagent is one level deeper, `#session/<id>/<subagent>`. The side lists
the worker and its subagents, and the task's other sessions. The arrow keys go through that list.

**A task can have several sessions.** One that was paused went on in the same session, so its runs open the same
view, with a line at each pause: when, why, and when it went on. A retry has a session of its own.

**What shows at first**, the oldest first:

- Each text that the worker wrote, in full.
- Each step on one line, folded: when, what, whether it failed, how long. One without a result says "Running" while
  the worker is at it, "Goes on after the pause" for the step it paused at, and else "Didn't finish": workers are
  also stopped from outside.
- A subagent on one line, with its model and number of steps. It opens its own view.
- The task it was given, folded.
- A thought of 30 seconds or more, as "Thought about it", with its length.

**What unfolds.** A step shows what was asked, such as the whole command or the old and new text of an edit, and
what came back. The first 40 lines come first, and "Show the other 212 lines" loads all of it. For a result that
Claude Code cut, the rest comes from the file beside the session, up to 200 KB. Images are named, not shown.

**What never shows**: what Claude Code adds for itself, such as its own instructions, lists of tools and copies of
requests. "Only what it wrote" leaves just the texts.

**Long and running sessions.** The page gets one short line for each step, and reads the inside of one only when
you unfold it. So 300 steps are about 100 KB. It draws the last 200, with "Show the steps before these" above. A
finished session opens at its start, and a running one at its end. There new steps are added every 5 seconds, and a
step that was running gets its result in place. If you are at the end, it follows. If you scrolled up, nothing
moves, and a button says "3 new steps". What you unfolded stays open.

**When there is nothing to show:**

| What happened | It says |
|---|---|
| Claude Code deleted it | That it is gone, and that the report and the PR are still there |
| It holds no line that the page knows | That Claude Code may have changed its format, with the command to open it |
| It has just started, and has no file yet | "It is starting", and looks again |

A line of a kind it doesn't know is passed over. A mistake here never stops the rest of the page, or the worker.

## Opening it in Claude Code

"Copy the command to open a copy" gives this, with the task's worktree, or the repo's folder when that is gone:

```
cd <the worktree> && claude --resume <session> --fork-session --permission-mode plan
```

- **Plan mode**, also after the task has ended: the worker's own mode and its guard against pushing to `main` don't
  fit a session of yours, and the copy sits in the worker's files or in your checkout. In plan mode it could not
  write a file when asked to. You can leave that mode in the session, as always.
- **The server makes the whole command**, with the path quoted, from the claim: the worktree is named after the
  claim's `branch`. The one in a result may be a name that the worker chose.

Tried on throwaway sessions, with `claude -p` and Haiku:

| Opened | While it ran | While it was paused |
|---|---|---|
| The session itself | No warning. Both wrote to one file, in two branches. The one that opened it was told that the running step was interrupted. The worker finished | **The task could not go on**: "No deferred tool marker found". Autopilot would start it again from its branch, without what it knew |
| A copy | Fine. The file stayed the worker's alone | Fine. It went on where it paused |

Claude Code's documentation warns of the first case too: [messages from one of the two can be
missing](https://code.claude.com/docs/en/sessions). A copy begins in the folder where you start it, so the command
goes there first. A copy opened in the worktree doesn't count as you being at work, like every session there today.

**Is this alone enough as a first phase?** For looking back, nearly: it needs no reading of sessions at all. But
you need a terminal on this Mac, and it doesn't answer whether a task gets anywhere. So it comes with the live
check, not instead of it.

## Keeping it

Claude Code deletes a session's file, its subagents and its long results together, 30 days after they last changed
by default. `cleanupPeriodDays` in your Claude settings changes that, for all of your sessions. They take 5.5 GB on
this Mac now, so 90 days could take three times that.

| Keep | For each session | For 300 tasks |
|---|---|---|
| Nothing (assumed) | 0 | 0 |
| Texts, steps and results, packed | 0.1 to 0.4 MB | about 70 MB |
| Everything, packed | 0.3 to 5.2 MB | about 700 MB |

**With the statistics idea**, one rule for both: numbers are kept, words are not. When a run ends, that idea copies
its cost and its subagents into the ledger, which stays. What was said stays with Claude Code and goes when it
goes. The ledger already has the session ID, so nothing new is saved here. If you want a copy after all, it is made
at that same moment, with secrets hidden before it is written, and in `local/sessions/`, not in the ledger.

The section "Session" says until when a session is kept, from its last change and your setting.

## Secrets and privacy

A session holds what the worker read and what its commands printed, unencrypted. That [is so by
design](https://code.claude.com/docs/en/claude-directory): only the file's permissions protect it. The page runs on
this Mac only, but a screen can be shared.

**Only sessions of workers.** The server answers only for session IDs in the ledger. Your own sessions can't be
opened, whatever address is typed. If you open an ended worker's session itself in a terminal, what you say there
does show.

**Hidden before it leaves the server**, in every line, text and result:

- keys with a known beginning, such as those of GitHub, Anthropic, OpenAI, AWS, Google, GitLab and Slack
- private keys, signed tokens (`eyJ…`), what follows `Bearer` and `Basic`, passwords in links, and `-u
  name:password` for `curl`
- the value after a name with `token`, `secret`, `password` or `api key` in it, or that ends in `_KEY`, in code,
  JSON and commands

A search with such rules found no known key in the 9 sessions, and 19 values after such a name, which were counted
but not looked at. That took half a second for the 15 MB of texts, steps and results without images, so hide only
in what is asked for. Hiding too much is the safe side: it shows as "hidden", so you see that something was there.

**First hide, then cut**, everywhere: for a line, for the first 40 lines and for the 200 KB. Half a key isn't
recognised. Where Claude Code itself cut a result, the last 200 characters before the cut are left out, unless the
whole result is read from its file.

**It can't be complete.** A password in plain words isn't recognised. Both the live check and the full view say so.

**Errors say nothing.** Today an error goes to the page and the log word by word. The new addresses answer with a
fixed text instead, since an error can hold a part of the line it failed on.

**Nothing in it can run:**

- Everything goes into the page as text, with `el()`, never as HTML. Markdown stays as it is written. Links are not
  made clickable.
- Control characters are taken out, such as colour codes. Characters that turn the direction of text are shown as a
  mark, so a command can't look like another one.
- The name of a tool is never passed to `icon()`, which writes HTML.
- `page.html` gets a `Content-Security-Policy` in a `<meta>`, so it comes with the page also while the old server
  still runs. It allows the page's own files, the two small scripts in `page.html` by their hashes (with
  `'unsafe-hashes'`, because one is an `onerror`), styles in the elements, which the meters need, and Google's
  font. This was tried on a copy of `page.html`: the page worked, and code that was put into it did not run. A test
  works out the hashes, so a changed script can't be forgotten.
- The new answers are JSON with `nosniff`, and are given only to the page itself: `Sec-Fetch-Site` must be
  `same-origin`, beside today's check of the host. Another program's page on `localhost` counts as another website.
- A session or subagent in an address is matched against the ledger and the folder's own list. It never becomes
  part of a path.

**Never kept in the browser.** The live lines aren't part of `/queue`, which the page saves in the browser.

### What the docs should then promise

`docs/how-it-works.md` says that autopilot reads the times in transcripts, "not what was said". That stays true for
telling whether you are away. A new section "What it reads of your sessions" says the rest, here as it is after
phase 2. After phase 1 the second point says "what it does now and its last steps, commands included".

> - **Of your own sessions** it reads times, token counts, their name and their folder, to tell whether you are
>   away and to stop one that uses too much. Never what was said.
> - **Of a worker's session** the page also shows what it wrote and ran, when you open that task. It reads this
>   from Claude Code's own file each time, keeps no copy and sends it nowhere.
> - **Known kinds of keys are hidden** there. Others can still show, so look before you share your screen.
> - **Claude Code deletes a session** after 30 days by default. Then it is gone here too.

The README gets one line under "One page for it all": see what a worker does now, and from phase 2 on everything it
wrote and ran. The words at the top of `owner.py` and in `Meter` stay true. Those in `ui.py` and `spent.py` need
the change.

## How it is built

- **`core/transcript.py`**, new: finds a session's files, and reads what is new in one: whole lines only, from
  where it stopped. `Meter` in `brake.py` does this now, and then uses it too. If a file became shorter, each
  begins anew in its own way. The code is shared, not what was read: `brake.py` runs in other processes than the
  page. `Meter` begins near a file's end and the page at its start, so the reader takes the place to begin.
  `spent.py` finds the files with it.
- **`page/session.py`**, new: turns lines into steps, for the live check and the full view alike, and hides
  secrets. It reads a session once, then only what is new, and forgets it when nobody has asked for it in ten
  minutes.
- **Answers**, each a new address: `/live?session=`, `/session?id=&agent=&after=` for the short lines, and
  `/step?id=&agent=&n=&all=` for the inside of one. `/session` also gives the outcome of earlier steps that have
  ended since `after`. The server that still runs the old code says 404 for some seconds after an update. The page
  then shows nothing new yet.
- **A step's number** is its place in the file, which only grows. So it stays the same between two questions.
- `put()` in `dom.js` draws again what differs, and would close what you unfolded. The view keeps the elements it
  made, adds new ones, and changes only the row of a step that has ended.
- The running task and each run get `session` and the command in `/queue` and `/nights`. They have neither today.

## Acceptance checks

With the tests' stand-ins and made-up sessions in a throwaway `AUTOPILOT_TRANSCRIPTS`. The number is the phase that
a check belongs to:

- [x] (1) Given a session that ends with a test command without a result, then the live check says "Running the
      tests", the command and since when. When the result is added, it says "Thinking, or writing its next step",
      and the step is the last of the five.
- [x] (1) Given two subagents at work and one that ended, then two show, each with its own line. Given one that the
      worker stopped, then it doesn't show.
- [x] (1) Given a last line of 8 minutes ago, then it says "Nothing new for 8 min", with the sentence on long
      commands. Given a subagent's line of 10 seconds ago, then it doesn't.
- [x] (1) Given a last line that is half written, then it is left out, and there once it is whole.
- [x] (1) Given a task that paused at a test command and went on two hours later, then the live check counts from
      when it went on. Given one that was cut off with a subagent at work, then that subagent doesn't show as at
      work.
- [x] (2) Given a step that runs when the view opens, when its result is added, then its row shows the outcome and
      can be unfolded. Given a session that was stopped during a step, then that step says "Didn't finish".
- [x] (2) Given a merged task that the queue no longer shows, when its session is opened from its night and closed,
      then you are back at that night's run.
- [x] (2) Given a paused, continued and retried task, then both sessions are listed, and the first shows its pause.
- [x] (1) Given each kind of secret listed above in a command, a result, a text and a one-line step, also where the
      line is cut, and in an error, then none of the answers holds it, and neither does the log. Phase 2 repeats
      this for results.
- [x] (1) Given `<script>`, `<img onerror>`, colour codes and characters that turn the direction of text in a
      command, a result, a role and a tool's name, then they show as text and nothing runs. Given a script put into
      the page by hand, then the policy stops it, and the meters still have their colours.
- [x] (1) Given the ID of a session that isn't in the ledger, `../` in either part, or a request from another
      website, then nothing is given.
- [x] (2) Given a deleted session, an empty one, and one with only unknown lines, then each says what the table
      says, and the rest of the page works.
- [x] (2) Given 2,000 steps and a file of 50 MB, then the view opens within a second, and a refresh reads only what
      is new.
- [x] (2) Given a running session with a step unfolded and text selected, when steps are added, then both stay and
      nothing jumps.
- [x] (1) The tests of the brake still pass with the shared reader.
- [x] (1) By hand, in a terminal: copy the command for a running, a paused and an ended throwaway task. The copy
      opens in plan mode, and the paused task then goes on in its own session. Only `claude -p` was tried for this
      spec.
- [ ] (1, 2) In a browser on a throwaway `AUTOPILOT_HOME`: every screen and state of the mockup, by mouse and by
      keyboard only, at 1280 px and 375 px, dark and light.

**Verify with:** `python3 tests/test_autopilot.py`, then the checks by hand.

## Phases

1. **The live check**: "Now", the last steps, subagents, the section "Session" with the ID and the command on every
   task that has run, the shared reader, hiding secrets, the policy for scripts, the line in the brief, and its
   part of the docs.
2. **The full view**: `#session/…` and the links to it, unfolding, following, pauses, several sessions, and the
   rest of the docs.
3. **Its own to-do list**, tried on five tasks first.

Phase 1 is useful alone. It already shows commands, so all of "Secrets and privacy" belongs to it, except what is
about results.

## Out of scope

A progress bar or time left. A warning when a task is quiet for long. Searching in sessions. Your own sessions.
Sending something to a running worker. A copy of sessions. Costs for each step.

## Decided already

By you: a task's session can be seen in detail, with its ID and all that Claude wrote; the page shows what the
worker does now.

You leaned to this, and the spec follows it: the ID and a link on the task's screen, a view that updates while it
works, the live check as phase 1 with what it shows, no progress bar and no time left, and never saying that a task
is stuck.

From how the code works:

- **No hooks for the live check.** A hook would tell the start of each step a moment earlier, but runs a program
  for each one. The file is fast enough.
- **`--output-format json` stays.** With `stream-json` the worker could tell more while it writes, but the script
  that reads its report would change, for a few seconds' gain.

## Agent may decide

Wording, names of files and functions, the list of usual commands, the exact rules for secrets beyond those listed,
and how the page keeps its place.

## Needs

Nothing new.

## Not certain

- **The copy in a terminal.** All of it was tried with `claude -p`, not in a terminal, so phase 1 checks it by
  hand.
- **From one Mac and one version of Claude Code.** Another version may write steps sooner, later or differently.
- **What deletes a session** goes by its last change. The documentation doesn't say that for this file, only that
  it is deleted after `cleanupPeriodDays`.
- **Why one night was quiet for 9 hours** wasn't looked into.
- **How good the descriptions and to-do lists of workers will be** shows only once they are asked for.

## Decided while building

Phase 1, on 1 January 2027. None of it was settled above.

| Decided | Why | If you disagree |
|---|---|---|
| The section "Session" is a panel at the side, under "This run", not a part of the report | In the console the report is tabs, where only one is open. At the side it is always open, as the second mockup has it | It becomes a tab beside "Run details", closed until you press it |
| A command is cut at 100 characters too, also the one under "Now" | The rule for lines, and a long script would fill the screen | One number in `session.py` for that one place |
| The steps beside the one a task paused at say "didn't finish" | Claude Code marks them as failed, but they never ran | They show as failed |
| A subagent that was sent another message after its end counts as at work again | It does work again, in the same file | It stays away once it ended |
| A hidden value shows as `[hidden]`, and everything up to its end goes, also the quotes around it | Hiding too much is the safe side | A mark of its own look needs more than plain text from the server |
| Also hidden: keys of Stripe, npm, PyPI and Hugging Face, cookies, and the rest of an `Authorization` line | They are as easily recognised | Fewer rules in `hide.py` |

Phase 2, on 1 January 2027:

| Decided | Why | If you disagree |
|---|---|---|
| Of a long finished session the last 200 lines show first too, from the top of those | The spec says both "the last 200" and "opens at its start" | It draws the first 200, with a button for the later ones under them |
| A pressed "Show the steps before these" shows all of them | One press is enough, and 2,000 lines are no problem | It shows 200 more each time |
| A follow-up with your changes, and a stop, get a line like a pause | The session stood still there too, and the next steps make no sense without it | Only pauses get a line |
| What Claude Code cut out of the middle of a result also loses the first 200 characters after the cut | The rest of a key can stand there | Those characters show, and a part of a key may too |
| The first part of a text is at most 8,000 characters, also if it has fewer than 40 lines | One line can be very long | One number in `inside.py` |
| The arrow keys also go through the task's other sessions | They are in the same side list | They stay within one session |
| What a worker was told later, such as your changes, shows folded as "What it was told next" | It explains what comes after it | It is left out |
