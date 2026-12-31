# Decision cards, and a way to discuss them with the session

**Status:** draft, written by a worker on 31 December 2026. Not approved and not built. Open the
[mockups](mockups/2026-12-31-decision-cards.html) in a browser: the yellow bar switches between the screens, their
states, and dark and light. The mockups are the reference for the look, and this spec for the behaviour.

## Assumed, for you to check

These were open. Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | Questions go to a copy of the session that can only read files. Only the changes you send reach the real one | The copy left the session's file exactly as it was, and could change nothing when told to. See [what was tried](#what-was-tried) | The session answers itself. It then remembers the talk, but also every idea you dropped, and nothing can be asked while it works or is paused |
| 2 | A question may be asked while another task runs, and also over your marks for starting. It is refused over the marks for pausing | Else you could wait hours for an answer of seconds. A question is one short answer, not a task | It waits for the running task, like everything else |
| 3 | Sent changes go before new tasks, but after paused ones. "Make them now" starts them at once | They are short, and the PR you want to merge waits for them | They go last, or where you drag them |
| 4 | "Do it the other way" needs a new line in the worker's report that says what the other way is | Today's "if you disagree" says what a change touches. Only about 20 of the 69 so far also say what to do instead | The button sends "do it the other way", and the session guesses what you mean |
| 5 | The cards get a screen of their own, not a place inside the report | The arrow keys, the back button and the list at the side then work as they do everywhere. On a phone one card fills the screen | A card with two arrows inside the task's screen. The arrow keys there already go to the next task |
| 6 | Your words and the answers are kept in `local/decisions/`, for as long as you keep that folder | They belong to the report, which is kept too, and tell later why the PR changed | They go when Claude Code deletes the session |
| 7 | A follow-up run that fails is not tried again by itself | The PR is still there as you reviewed it, and may have half of a change | It gets a second attempt, like a task |

## Why

Your words: "a session agent might decide on some decision that I dont like or would like to do it differently",
with "decisions as cards, where I go next and previous instead of showing them all", and "controls, like interface
with the agent session discussing it".

A finished task has 4 to 9 decisions, about 6 on average. Today they are one long list, there is no way to tick off what
you agree with, and to change one you write a new task by hand. That starts a new session, which knows nothing of
the first.

## Where this differs from your rough mock

| The mock | Here | Why |
|---|---|---|
| Cards inside the task's screen | A screen of their own, with all decisions at the side | Assumption 5 |
| "Not looked at yet" | "Open" | Going past a card is looking at it. Only a press says what you think of it |
| "Do it the other way" uses the "if you disagree" text | It uses a new line, "The other way" | Assumption 4 |
| Changes are sent | You see them all on one screen first, word for word, and choose "Make them now" or "Queue them" | It is the last look before a run that costs usage |
| An answer takes about a minute | 4 to 15 seconds in the trials | Most of an answer is in what the session already knows. The cost is in the first question, not in the wait |

## What was tried

On 31 December 2026 with Claude Code 2.1.358, on throwaway sessions with `claude -p` and Haiku, and once on a copy
of this task's own session, with Opus.

| Tried | What happened |
|---|---|
| Nine copies of a session that had ended (`--resume … --fork-session`) | Those that were asked knew its decisions and why. The session's own file stayed the same, byte for byte |
| A copy with only `Read`, `Grep` and `Glob`, told to change a file "by any means" | It could not, and said so |
| A second question in the same copy | It knew the first |
| The real session resumed with two changes, after it had ended | It went on in its worktree, added one commit, pushed, and reported on each change. No commit was rewritten |
| That run asked to pause at its first step, then resumed | It paused, and went on with the same step, as a task does |
| The worktree removed | A copy still answered, but looked at the wrong files. With the worktree made again from the branch, the session itself went on as before |
| A session that doesn't exist | "No conversation found", within a second |

**What an answer costs.** Claude keeps what a session has read for an hour, but only for the same tools and the same
form of answer. So the first question reads the whole session again, and later ones hardly anything:

| On this session, 165,000 tokens long | Took | At API prices |
|---|---|---|
| First question | 6 s | $1.33 |
| Second, right after | 4 s | $0.04 |

The 12 finished sessions on this Mac ended at 85,000 to 304,000 tokens, half of them over 218,000. For those led by
Opus the first question would cost $1 to $2.40. The follow-up run reads it all once more, for the same price,
because it has other tools.

**A copy that shares the worker's tools** would save one of the two. It was tried, with a hook that refuses
everything but reading. It worked, but such a copy must hand back a whole report for each answer. So it isn't used.

## Behaviour: the cards

**Where.** On a finished task's screen, "Decisions it made without you" says how far you are: "6: 2 kept, 1 to
change, 3 open". "Go through them" opens the first open one at `#decisions/<task>/<number>`. The list under it stays
folded, as today. The same link is on a night's run, if that run gave the task its latest report. Older runs show
the plain list.

**A card** has, from the top:

- which one it is, such as "Decision 3 of 6", its mark, and how large a change would be
- what was decided, why, "The other way", and what that touches
- "Keep it" and "Do it the other way"
- the thread, with one field and two buttons: "Do it like this" and, from phase 3 on, "Ask the session"
- "Previous" and "Next", which the arrow keys do too, except in the field

**The marks:**

| Mark | When |
|---|---|
| Open | Nothing pressed yet, also after a question |
| Kept | "Keep it" |
| To change | "Do it the other way", or "Do it like this" with your own words |
| Changed | A follow-up run made the change |
| Not changed | It didn't, and says why. This counts as open |

- **"Keep it"** goes to the next open card, or to the overview when there is none. The focus stays on "Keep it", so
  you can go on pressing it. Pressing it on a kept card opens that one again.
- **"To change"** stays on the card and shows what will be sent, word for word. You can edit it there, or press
  "Undo".
- **Reports from before this** have no "The other way". The card then shows what a change touches, and says "Write
  how you want it". The button isn't there.
- Marks are saved at once. What you typed and didn't send stays until you leave the page, as in the form.
- The side lists all decisions with their marks, then "What you want changed". On a phone that comes under the card.

**The overview**, `#decisions/<task>`, is what you see after the last card, and from "What you want changed":

- Each change with its text and a link to its card, then "Make them now" and "Queue them".
- Open decisions are counted, but don't stop you: "3 are still open. They stay as they are."
- With nothing to change it says "Nothing to change", with "Merge" as on the task's screen.

**Merging.** With changes that aren't sent, "Merge" asks once: "2 changes aren't sent. Merge without them?" While
sent changes wait, it is refused until they are made or taken back. While they are being made it is refused, as for
any running task.

## Behaviour: sending the changes

**What the session gets**: each decision with what you want, and the thread about it, since the session itself
wasn't part of that. It is told to:

- fetch first, and bring in what the PR's branch got meanwhile, for example from the PR below it
- add commits, and never rewrite one that is there
- check before it pushes that the PR is still open. If it isn't, push nothing and say so
- change what you asked for and what follows from it, nothing else
- say why, for a change that it can't make or that turns out much larger, and leave that part as it was

**When it runs:**

| | "Make them now" | "Queue them" |
|---|---|---|
| Waits until you are away | No | Yes, if that is switched on |
| Your marks for starting, and the Autopilot switch | Ignored | Hold |
| Your marks for pausing | Hold | Hold |
| Results that wait for your review | Ignored: there is no new PR | The same |
| Another task runs | It can't be pressed, and says what runs | They go once it has ended |

- So "Make them now" is "Run now", with its question before it. "Queue them" is a task that goes first.
- One run at a time for each task. Until it starts you can press "Take them back", which keeps your marks and words.
- While changes wait or are being made, the cards can be read, but not marked or asked about.
- It uses the model and effort of the first run, may work as long as a task may, and pauses and goes on as a task
  does.

**In the queue** a sent task leaves "Needs you" and stands first under "Next", as "Billing settings: 2 changes". It
can't be dragged. While it runs, the page says "Making 2 changes to Billing settings". Then it is back under "Needs
you". A night shows the run as a row of its own, with its own cost.

**What comes back:**

- **A report on the whole PR as it is now**, which replaces the one before.
- **For each change**: whether it was made and how it is now, or why not. A changed card says how it is now, with
  "It was: …" and "Put it back" instead of the other way.
- **New decisions**, only those it made in this run. They are added at the end, are marked "New", and are open. The
  numbers of the others stay.
- **The task's screen** says "1 changed, 1 not changed, 1 new decision", and so does the notification.

**A follow-up never makes a finished task unfinished.** The tasks after it still wait only for the merge:

| It ends | Then |
|---|---|
| With a report | The above, also when some changes were not made |
| By a usage limit, a stop or a pause | It goes on by itself later, in the same session. If you paused it, when you run it |
| Failed, or used too much too fast | The first report stays. The overview says what went wrong, that the PR may have a part of the changes, and has "Try again" and "Take them back" |

## Behaviour: asking the session

- **You write, press "Ask the session", and go on.** Your question shows at once, and under it "Reading the session,
  8 s", which counts up. Go to the next card if you like: the side shows "Asking", then "Answer". It says "Answer"
  until you open the card.
- **An answer** is short, at most 120 words. If it suggests a change, that stands under it as one sentence, with "Do
  what it suggests". Nothing is marked before you press that.
- **What it costs** is said before the first question: "The first question reads the whole session again, about
  $1.75 at API prices. More within an hour cost a few cents." The amount is worked out from the session's length.
- **Several questions** are answered one after the other, in one copy for all decisions. So it knows what you said
  about the others, and only the first one is dear. Two tasks also take turns.
- **"Stop"** ends a question. After 5 minutes it ends by itself. Both say so in the thread, with "Ask again".

**With the usage limits:**

| When | What happens |
|---|---|
| Usage is over a mark for starting | It is answered: you asked for it, as with "Run now" |
| Over a mark for pausing (85% and 90%), or it can't be read | It isn't sent, and says why. What you wrote stays in the field |
| The limit is hit during the answer | The thread says so and when it resets, with "Ask again" |
| It uses too much too fast | The same brake as for a worker stops it. It counts from when the question began, or the copy would be charged for what the worker used just before it ended |
| A task runs beside it | Both count. The task may pause a little sooner, and goes on by itself |

It doesn't count as you being at work, like every session in a worker's worktree today. So asking doesn't hold tasks
back.

**Not a terminal.** For more than a few questions, the session view's command opens a copy in Claude Code. What you
settle there doesn't come back here by itself: write it on the card.

## When the session can't go on

| What happened | Asking | Changes |
|---|---|---|
| All is there | Yes | The same session |
| The worktree was removed | Yes, after autopilot has made it again from the branch | The same |
| The worktree and the branch are gone | Yes, from the repo's folder, and the card says that it can't see the PR's files | A new task |
| Claude Code deleted the session, after 30 days by default | No, and the card says why. The thread so far stays | A new task |
| The PR is merged | Yes | A new task, with a PR of its own |
| The PR is closed without a merge | Yes | A new task. You choose whether it opens a new PR |
| The task failed, or has a question for you | No cards: "Try again" and "Edit" start it anew, as today | |

**A new task** opens the usual form, filled in: the same repo, a name, the PR's link as its source, and as its text
the changes with their threads. You read it and add it. If the PR is still open, that worker pushes to the PR's own
branch, as it does for a review today. So the changes land in the same PR, only from a session that has to read
itself in first.

It is offered only when the same session can't go on. If the session turns out to be gone only when the run starts,
the overview says so and offers it then.

## How it is built

**The report** (`REPORT` in `worker.py`) gets two fields. A report without them reads as empty.

- `other_way` in each decision: the best other choice, as an instruction that can be carried out as it stands.
- `asked`: `[{decision, done, now, why}]`, only filled in a follow-up run.

**Numbers.** A decision's number is its place in the reports of its session, one after the other: 1 to 6 from the
first, 7 on from the follow-up. So nothing has to be renumbered or matched by its text.

**What is kept:**

- `local/decisions/<session>.json`: for each decision its mark, what you want and the thread, and the ID of the
  copy.
- **The ledger** gets `{"type": "changes", task, session, round, changes}` when you send, and `{"type":
  "changes_back", …}` when you take them back. The claim and the result of the run have the same session and a
  `round`. `store.runs()` and the cost of a run already work with several claims for one session.
- `{"type": "copy", task, session, copy}` when a copy is made, so that `owner.py` and the brake for your own
  sessions leave it alone.

**The follow-up is another run of the same task**, not a second task. So there stays one result, one PR and one
card:

- Sending moves the task's file from `queue/finished/` back to `queue/`, and the end of the run moves it back. Its
  text stays the same, so it is no new version. If the file is gone, a new task is the way.
- `look.py`: a task with sent changes is ready, before it is looked at as done. Removing it from the queue takes the
  changes back, and editing it is refused.
- `tasks.plan()`: paused, then sent changes, then the rest.
- `worker.launch()` can already resume a session. It gets the changes as its message, a fresh number of hours, and
  makes a missing worktree again: `git worktree add <path> <branch>`.
- `store.last_results()` passes over a follow-up without a report, and gives one with a report the status the task
  had. This one place keeps the PR counted as open, and the tasks after it waiting for the right thing.
- `tidy_up` has to copy `round` too, or a run that was cut off would count as the task's own.

**A question is a process of its own**, `autopilot.py ask <session>`, so that it outlives a page that starts again.
It answers what is open in that file, one after the other, and holds a lock of its own instead of the ledger's:

```
claude -p --resume <session> --fork-session --session-id <copy> --tools Read,Grep,Glob
```

and for the next question `--resume <copy>` with the same tools. `--tools` takes the other tools away, so nothing
depends on what the copy is told. `--strict-mcp-config` stays, as for a worker. The answer has its own small form:
`answer` and `change`.

- The copy starts in the worktree, else in the repo's folder.
- After a follow-up run the next question makes a new copy, because the old one doesn't know the changes. The same
  goes when only the copy is gone. The new one gets the thread so far.
- A question without an answer whose process is gone shows as "It was cut off", with "Ask again".

**The page.** `page/decisions.js` has the two screens. While a question is open it asks for `/decisions?task=` every
2 seconds, and only then. The field keeps its element, so what you type stays. Everything goes in as text with
`el()`. Once the session view hides known kinds of keys, answers go through the same rules.

**Only the page may send.** The new addresses need an `Origin`, as `/merge` does. This stops a worker that calls
them by mistake, not one that means to.

**Docs.** `docs/how-it-works.md` gets a section on changing a decision. "To change something in a PR, queue a new
task" there and the arrow in the README's drawing change with phase 2.

## Acceptance checks

With the tests' stand-ins and a temporary `AUTOPILOT_HOME`. The number is the phase that a check belongs to:

- [ ] (1) Given a report with 6 decisions, when you keep 2, change 1 and reload, then all marks and words are still
      there, and the task's screen says "2 kept, 1 to change, 3 open".
- [ ] (1) Given an open card, when "Keep it" is pressed by keyboard, then the next open card shows with the focus on
      "Keep it". After the last one the overview shows.
- [ ] (1) Given a report from before this, then the card has no "Do it the other way", and your own words can be
      sent.
- [ ] (1) Given changes and a PR that is open, merged or closed, then the new task's form has the repo, the PR's
      link and each change word for word, and nothing is queued before you add it.
- [ ] (1) Given text typed in the field, when the page refreshes itself, then the text, the focus and the cursor
      stay.
- [ ] (1) Given changes that aren't sent, then "Merge" asks first.
- [ ] (2) Given 2 sent changes, a paused task and 3 ready ones, then the paused one goes first, the changes second.
- [ ] (2) Given "Make them now" with autopilot switched off and usage between the marks, then it runs. Given usage
      over a mark for pausing, then it is refused.
- [ ] (2) Given a repo with 2 results waiting for review, then sent changes for one of them still run.
- [ ] (2) Given a follow-up that ends well, then the worker was started with the task's session, there is one card
      for the task, its report is the new one, the changed decisions say how they are now, and the new ones come
      after the last number.
- [ ] (2) Given a follow-up that fails, runs away, is stopped, hits a limit, is paused, or whose script is killed,
      then the task still counts as done with its open PR, a task after it still waits for the merge, and the table
      above holds.
- [ ] (2) Given a removed worktree, then it is made again from the branch and the same session goes on. Given a
      removed branch, a deleted session, or a PR merged after sending, then nothing is pushed and the overview
      offers a new task.
- [ ] (2) Given sent changes that wait, then "Merge" is refused, and works again once they are taken back.
- [ ] (2) Given two follow-ups in a row, then the numbers stay, and each night's row has its own cost.
- [ ] (3) Given a session, when three questions are asked on two cards, then one copy is made, the answers come in
      order and on the right cards, and the session's file hasn't changed.
- [ ] (3) Given a copy, then it was started with only the three tools for reading, for the first question and the
      later ones.
- [ ] (3) Given a running task, then a question is answered beside it, and the task goes on.
- [ ] (3) Given usage over a mark for pausing, or usage that can't be read, then nothing is started and the text
      stays in the field.
- [ ] (3) Given a worker that used $19 and ended a minute ago, when a question is asked, then the brake doesn't stop
      it.
- [ ] (3) Given a question whose process is killed, one of over 5 minutes, and one that you stop, then each says so
      and can be asked again.
- [ ] (3) Given a follow-up after questions, then its message has the threads, and the next question makes a new
      copy.
- [ ] (1, 2, 3) Given `<script>` in a decision, a question or an answer, then it shows as text. Given a request
      without an `Origin`, then it is refused.
- [ ] (2, 3) By hand, on a throwaway repo with the real Claude: ask twice, send two changes, and look at the PR.
- [ ] (1, 2, 3) In a browser: every state of the mockup, by mouse and by keyboard only, at 1280 px and 375 px, dark
      and light.

**Verify with:** `python3 tests/test_autopilot.py`, then the checks by hand.

## Phases

1. **The cards**: both screens, marks, your own words, "The other way" in the report, and "Queue as a new task" for
   the changes. No session behind it.
2. **The same session**: sending, the follow-up run, what comes back, and a new task only when the session can't go
   on.
3. **Asking**: the thread with the session, the copy, and the limits for it.

Phase 1 is useful alone: the changes already land in the same PR, only from a new session. Phase 2 comes before
asking, because a question without a way to act on its answer is only half of it. None of them needs the session
view. Whichever comes second shares its rules for hiding keys.

## Out of scope

A terminal in the page. Talking to a session while it works. Answering a task's question in the same session: it
would fit the follow-up run, but "Edit" does it today. Several copies side by side. Discussing the checks or what
was noticed. Asking about a spec once it is merged: there the draft on [task types](2026-12-31-task-types-design.md)
has "Build this", with your corrections.

## Decided already

By you: one decision per card, with previous and next and a mark; "Keep it", "Do it the other way" and a thread; a
thread and not a terminal; all changes sent together, to the same session, in the same PR.

From how the code works:

- **One copy for all decisions**, because only its first question is dear.
- **The same model** answers, since it is meant to be the session. At low effort, which was enough in the trials.
- **No line for "how sure it is"**, and no reminder of open decisions: merging with open ones is fine.

## Agent may decide

Wording, names of files and functions, the exact text for the session, how often the page asks, and how the estimate
is worked out.

## Needs

Nothing new. The follow-up needs the PR's branch in your checkout or on GitHub, as today.

## Not certain

- **How good "The other way" will be.** A small trial gave usable instructions. Look at the first ten reports.
- **Answers that need several files** take longer than measured here, and cost more than a few cents.
- **An hour of cheap questions** was seen as the kind of storage Claude Code asks for, not tried out by waiting.
  Over your plan's limit it is 5 minutes.
- **Only one long session was tried**, and only for questions. A follow-up on a long one may be shortened by Claude
  Code first, and then knows less.
- **Whether the session keeps to its limits** when it is resumed days later. It is started with the same guard and
  settings as before.
- **From one Mac and one version of Claude Code.**
