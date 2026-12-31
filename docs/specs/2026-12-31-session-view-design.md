# The session view, and a live check

**Status:** draft, written by a worker on 31 December 2026. Not approved and not built. Open the
[mockups](mockups/2026-12-31-session-view.html) in a browser: the yellow bar switches between the screens, their
states, and dark and light. The mockups are the reference for the look, and this spec for the behaviour.

## Assumed, for you to check

These were open. Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | Autopilot keeps no copy of a session. It can be read until Claude Code deletes it, after 30 days by default | The page shows a task's runs only for the latest 14 nights, so nearly all of them are younger than that. A copy would keep secrets for longer, and in your backups | [A copy](#keeping-it) is a small phase of its own: about 0.2 MB for each session |
| 2 | Known kinds of keys and passwords are hidden, with no button to show them. The page says that others can still show | Your page is easily shared or seen on a screen. The file itself stays open to you | A button needs a second kind of answer from the server, and a rule for when it may be used |
| 3 | The command on the page always opens a copy of the session (`--fork-session`), never the session itself | Opening a paused session itself made it impossible for autopilot to go on with it. See [Opening it](#opening-it-in-claude-code) | Only a session that has ended can safely be opened itself. That would be a second command |
| 4 | Phase 1 is the live check with the session ID and that command. The full view is phase 2 | The command alone already gives you everything a session holds, but it is no use for a quick look | Phases 1 and 2 as one PR, about twice as large |
| 5 | The live check shows only on the running task's own screen, not on the home screen | You asked for it there | One more line in the home screen's Running panel, from the same answer |
| 6 | The worker's brief asks for a short description with each command | Only 17 of 610 commands had one. Without it, the page has to work out "Running the tests" from the command | That line in the brief goes, and more steps show as a bare command |
| 7 | The worker's own to-do list is a later phase, to be tried first | It can give "step 3 of 6", but it is switched off in the models your workers use, and nobody knows yet how good their lists are | It moves into phase 1: one variable, one line in the brief, one line on the page |

## Why

While a task runs, the page says only for how long. You can't see whether it gets anywhere. When it is over, you see
what the worker says it did, but not what it did.

## What a session holds

Measured on the 9 worker sessions on this Mac, with Claude Code 2.1.358, on 31 December 2026.

**Small enough to show as it is.** The worker itself made 27 to 81 steps in a session, and wrote 3 to 17 short
texts, the longest 712 characters. So no grouping or summary is needed. The files are much larger, 1.4 to 9 MB
with the subagents, because most of it repeats: each result is there up to three times, and images are in it.
Reading a whole session takes 5 to 26 ms.

**Results are what is long.** Half of them are over 2,300 characters, a tenth over 22,000, and the longest was
49,000. A longer one is cut by Claude Code, which puts the whole of it in a file beside the session.

**What it thought is not there.** All 281 thoughts were empty: Claude Code keeps only how long they took. So
"everything Claude wrote" is its texts, its steps and their results. The page says so.

**Subagents** have a file each, in a folder named after the session. A small file beside it has the role, the
model and the effort, and names the step that started it. That held for all 14.

**The format is not a promise.** Claude Code's documentation calls it
[internal, and says that it changes between versions](https://code.claude.com/docs/en/sessions). So the page
must go on when it can't read one.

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

**Quiet is normal.** Half of the steps took 2.3 seconds, but 22 of 757 took more than 2 minutes. The longest
time with nothing new in any file of a session was over 5 minutes in 5 of the 9: 5 to 11 minutes in four of them, and 9 hours in
one, on a night when the Mac may have slept. So a fixed time can't tell stuck from busy.

## Behaviour: the live check

On the running task's screen, a panel "Now" comes right under the buttons.

**What it does now**, in one line, with how long that has taken:

| The worker's file ends with | The line |
|---|---|
| A step without a result | That step, such as "Running the tests", with the command under it |
| Several without a result | The first of them, and "2 more after it": they may run one after the other |
| Only subagents that it waits for | "Waiting for 2 subagents" |
| A result, or the task itself | "Thinking, or writing its next step" |
| Its report | "Finishing" |

- **How a step is called.** With a description from the worker, that is the line. Else a small list in the code
  covers the usual ones: reading, editing, writing and searching files, the web, starting a subagent, loading a
  skill, tests, commits, pushes and PRs. Anything else is "Running" with the command itself. The command
  always shows too, so a wrong guess can be seen.
- A `cd … &&` at the start of a command is left out: half of the commands begin with it. Paths are shown from the
  worktree, or with `~`. A line is cut at 100 characters, always after hiding secrets, because half
  a key isn't recognised any more.

**How long nothing new has come.** The newest line of any of the session's files counts, also a subagent's. Up to
a minute it says when the last step ended. From then on: "Nothing new for 8 min." From 5 minutes it adds that a long
command or answer is quiet too. It never says "stuck", and never turns amber or red. Time in which the Mac slept
counts, because the page can't tell.

**The last five steps**, the latest at the bottom: when each began, its line, whether it failed, and how long it took.
Only the worker's own steps. From phase 2 on, a link to the full view is under them.

**Subagents at work**: the role, the model, and its own line for now. One counts as at work until its file ends with its
report, or the worker's file says that it ended or was stopped. A command that runs in the background gets a
line here too, until the worker's file says that it ended.

**Refreshing.** The page asks every 5 seconds, only while this screen is open and the tab is in front. The times
count on in between. What you selected or focused stays.

**No bar and no time left.** Nothing in a session says how much is left.

### Its own to-do list, later

Claude Code has tools for a to-do list, and they give real progress: each item is there with its state, in
the same file. But they are
[off by default in newer models](https://code.claude.com/docs/en/tools-reference), and none of the 9 workers used
them. With `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` they work with `claude -p`, which was tried here.

Phase 3 switches them on, asks for a short list in the brief, and shows "Step 3 of 6 on its own list: …". It says
"its own list" because a worker can add items or forget to tick them. Without a list the line isn't there. Try
it on five tasks first, and drop it if the lists don't fit what was done.

## Behaviour: the full view

**Where.** Each run in "Run details" gets its session ID and "Everything it wrote and ran". That opens
`#session/<id>`, under the task in the trail. A subagent is one level deeper, `#session/<id>/<subagent>`. The side
lists the worker and its subagents, and the task's other sessions. The arrow keys go through that list.

**A task can have several sessions.** One that was paused went on in the same session, so its runs open the same view,
with a line at each pause: when, why, and when it went on. A retry has a session of its own.

**What shows at first**, the oldest first:

- Each text that the worker wrote, in full.
- Each step on one line, folded: when, what, whether it failed, how long.
- A subagent on one line, with its model and number of steps. It opens its own view.
- The task it was given, folded.
- A thought of 30 seconds or more, as "Thought about it", with its length.

**What unfolds.** A step shows what was asked, such as the whole command or the old and new text of an edit, and
what came back. The first 40 lines come first, and "Show the other 212 lines" loads the rest. For a result that Claude Code
cut, the rest comes from the file beside the session, up to 200 KB. Images are named, not shown.

**What never shows**: what Claude Code adds for itself, such as its own instructions, lists of tools and
copies of requests. "Only what it wrote" leaves just the texts.

**Long and running sessions.** The page gets one short line for each step, and reads the inside of one only when you
unfold it. So 300 steps are about 100 KB. It draws the last 200, with "Show the steps before these" above. A
finished session opens at its start, and a running one at its end. There new steps are added every 5 seconds. If you are at the end, it
follows. If you scrolled up, nothing moves, and a button says "3 new steps". What you unfolded stays open.

**When there is nothing to show:**

| What happened | It says |
|---|---|
| Claude Code deleted it | That it is gone, and that the report and the PR are still there |
| It holds no line that the page knows | That Claude Code may have changed its format, with the command to open it |
| It has just started | "It is starting", and looks again |

A line of a kind it doesn't know is passed over. A mistake here never stops the rest of the page, or the worker.

## Opening it in Claude Code

"Copy the command to open a copy" gives this, with the task's worktree, or the repo's folder when that is gone:

```
cd <the worktree> && claude --resume <session> --fork-session
```

While the task runs or is paused, `--permission-mode plan` is added, because the copy starts in the
worker's folder and could change its files.

Tried on throwaway sessions, with `claude -p` and Haiku:

| Opened | While it ran | While it was paused |
|---|---|---|
| The session itself | No warning. Both wrote to one file, in two branches. The visitor was told that the running step was interrupted. The worker finished | **The task could not go on**: "No deferred tool marker found". Autopilot would start it again from its branch, without what it knew |
| A copy | Fine. The file stayed the worker's alone | Fine. It went on where it paused |

Claude Code's documentation warns of the first case too:
[messages from one of the two can be missing](https://code.claude.com/docs/en/sessions). A copy begins in the
folder where you start it, so the command goes there first. A copy opened in the worktree doesn't count
as you being at work, like every session there today.

**Is this alone enough as a first phase?** For looking back, nearly: it needs no reading of sessions
at all. But you need a terminal on this Mac, and it doesn't answer whether a task gets anywhere. So it comes
with the live check, not instead of it.

## Keeping it

Claude Code deletes a session's file, its subagents and its long results together, 30 days after they last changed by default.
`cleanupPeriodDays` in your Claude settings changes that, for all of your sessions. They take 5.5 GB on this Mac now, so 90 days could take
three times that.

| Keep | For each session | For 300 tasks |
|---|---|---|
| Nothing (assumed) | 0 | 0 |
| Texts, steps and results, packed | 0.1 to 0.4 MB | about 70 MB |
| Everything, packed | 0.3 to 5.2 MB | about 700 MB |

**With the statistics idea**, one rule for both: numbers are kept, words are not. When a run ends, that idea copies its cost and
its subagents into the ledger, which stays. What was said stays with Claude Code and goes when it goes. The
ledger already has the session ID, so nothing new is saved here. If you want a copy after all, it is made at that same
moment, with secrets hidden before it is written, and in `local/sessions/`, not in the ledger.

"Run details" says until when a session is kept, from its last change and your setting.

## Secrets and privacy

A session holds what the worker read and what its commands printed, unencrypted. That
[is so by design](https://code.claude.com/docs/en/claude-directory): only the file's permissions protect it. The page
runs on this Mac only, but a screen can be shared.

**Only sessions of workers.** The server answers only for session IDs in the ledger. Your own sessions can't be
opened, whatever address is typed. If you open an ended worker's session itself in a terminal, what you say there does show.

**Hidden before it leaves the server**, in every line, text and result:

- keys with a known beginning, such as those of GitHub, Anthropic, OpenAI, AWS, Google, GitLab and Slack
- private keys, signed tokens (`eyJ…`), what follows `Bearer`, and passwords in links
- the value after a name with `token`, `secret`, `password` or `api key` in it, in code, JSON and commands

A search with such rules found no known key in the 9 sessions, and 19 values after such a name, which were
counted but not looked at. It took half a second for 15 MB, so hide only in what is asked for. Hiding too
much is the safe side: it shows as "hidden", so you see that something was there.

**It can't be complete.** A password in plain words isn't recognised. The view says so above the steps.

**Nothing in it can run:**

- Everything goes into the page as text, with `el()`, never as HTML. Markdown stays as it is written. Links are
  not made clickable.
- Control characters are taken out, such as colour codes. Characters that turn the direction of text are shown as a mark, so a
  command can't look like another one.
- The name of a tool is never passed to `icon()`, which writes HTML.
- The page gets a `Content-Security-Policy` that allows only its own scripts, by hash for the one in `page.html`,
  and the font it has now. If something slips through, it still doesn't run.
- The new answers are JSON with `nosniff`, and are refused when another website asks (`Sec-Fetch-Site`), beside
  today's check of the host.
- A session or subagent in an address is matched against the ledger and the folder's own list. It never becomes
  part of a path.

**Never kept in the browser.** The live lines aren't part of `/queue`, which the page saves in the browser.

### What the docs should then promise

`docs/how-it-works.md` says that autopilot reads the times in transcripts, "not what was said". That stays
true for telling whether you are away. A new section "What it reads of your sessions" says the rest:

> - **Of your own sessions** it reads times, token counts, their name and their folder, to tell whether you are away and to
>   stop one that uses too much. Never what was said.
> - **Of a worker's session** the page also shows what it wrote and ran, when you open that task. It reads this
>   from Claude Code's own file each time, keeps no copy and sends it nowhere.
> - **Known kinds of keys are hidden** there. Others can still show, so look before you share your screen.
> - **Claude Code deletes a session** after 30 days by default. Then it is gone here too.

The README gets one line under "One page for it all": see what a worker does now, and everything it wrote and ran.
The words at the top of `owner.py` and in `Meter` stay true. Those in `ui.py` and `spent.py` need the change.

## How it is built

- **`core/transcript.py`**, new: finds a session's files, and reads what is new in one: whole lines
  only, from where it stopped, and from the start again if the file became shorter. `Meter` in `brake.py` does this
  now, and then uses it too. The code is shared, not what was read: `brake.py` runs in other processes than the
  page. `Meter` keeps starting near a file's end, which this must allow. `spent.py` finds the files with it.
- **`page/session.py`**, new: turns lines into steps, for the live check and the full view alike, and hides
  secrets. It reads a session once, then only what is new, and forgets it after ten minutes without a question.
- **Answers**, each a new address: `/live?session=`, `/session?id=&agent=&after=` for the short lines, and
  `/step?id=&agent=&n=` for the inside of one. The server that still runs the old code says 404 for some seconds after an update. The
  page then shows nothing new yet.
- **A step's number** is its place in the file, which only grows. So it stays the same between two questions.
- `put()` in `dom.js` draws again what differs, and would close what you unfolded. The view keeps the
  elements it made and only adds to them.
- The running task and each run get `session` in `/queue` and `/nights`. They have none today.

## Acceptance checks

With the tests' stand-ins and made-up sessions in a throwaway `AUTOPILOT_TRANSCRIPTS`:

- [ ] Given a session that ends with a test command without a result, then the live check says "Running the tests", the
      command and since when. When the result is added, it says "Thinking, or writing its next step", and the step is
      the last of the five.
- [ ] Given two subagents at work and one that ended, then two show, each with its own line. Given one that the
      worker stopped, then it doesn't show.
- [ ] Given a last line of 8 minutes ago, then it says "Nothing new for 8 min", with the sentence on long commands.
      Given a subagent's line of 10 seconds ago, then it doesn't.
- [ ] Given a last line that is half written, then it is left out, and there once it is whole.
- [ ] Given a paused, continued and retried task, then both sessions are listed, and the first shows its pause.
- [ ] Given each kind of secret listed above in a command, a result, a text and a one-line step, also where the line is
      cut, then none of the answers holds it.
- [ ] Given `<script>`, `<img onerror>`, colour codes and turned text in a command, a result, a role and a
      tool's name, then they show as text and nothing runs. Given a script put into the page by hand, then the policy stops it.
- [ ] Given the ID of a session that isn't in the ledger, `../` in either part, or a request from another website, then
      nothing is given.
- [ ] Given a deleted session, an empty one, and one with only unknown lines, then each says what the table says,
      and the rest of the page works.
- [ ] Given 2,000 steps and a file of 50 MB, then the view opens within a second, and a refresh reads only what is new.
- [ ] Given a running session with a step unfolded and text selected, when steps are added, then both stay and
      nothing jumps.
- [ ] The tests of the brake still pass with the shared reader.
- [ ] By hand, in a terminal: copy the command for a running, a paused and an ended throwaway task. The copy opens, and the
      paused task then goes on in its own session. Only `claude -p` was tried for this spec.
- [ ] In a browser on a throwaway `AUTOPILOT_HOME`: every screen and state of the mockup, by mouse and by keyboard
      only, at 1280 px and 375 px, dark and light.

**Verify with:** `python3 tests/test_autopilot.py`, then the checks by hand.

## Phases

1. **The live check**: "Now", the last steps, subagents, the session ID and the command, the shared reader, hiding secrets,
   the policy for scripts, the line in the brief and the docs.
2. **The full view**: `#session/…`, unfolding, following, pauses and several sessions.
3. **Its own to-do list**, tried on five tasks first.

Phase 1 is useful alone. It already shows commands, so all of "Secrets and privacy" belongs to it, except what is about results.

## Out of scope

A progress bar or time left. A warning when a task is quiet for long. Searching in sessions. Your own sessions. Sending something to a
running worker. A copy of sessions. Costs for each step.

## Decided already

By you: a task shows its session ID and a readable view of everything Claude wrote and ran, which updates while it works;
the live check comes first; no progress bar and no time left; it never claims that a task is stuck.

From how the code works:

- **No hooks for the live check.** A hook would tell the start of each step a moment earlier, but runs a program for
  each one. The file is fast enough.
- **`--output-format json` stays.** With `stream-json` the worker could tell more while it writes, but the script that reads its
  report would change, for a few seconds' gain.

## Agent may decide

Wording, names of files and functions, the list of usual commands, the exact rules for secrets beyond those listed,
and how the page keeps its place.

## Needs

Nothing new.

## Not certain

- **From one Mac and one version of Claude Code.** Another version may write steps sooner, later or differently.
- **What deletes a session** goes by its last change. The documentation doesn't say that for this file, only that it is
  deleted after `cleanupPeriodDays`.
- **Why one night was quiet for 9 hours** wasn't looked into.
- **How good the descriptions and to-do lists of workers will be** shows only once they are asked for.
