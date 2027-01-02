# Talk about a decision

**Status:** approved by the owner on 1 January 2027, with the assumptions as written. Not built yet. Open the [mockup](mockups/2027-01-01-control.html#inbox) in a browser: the card in the
middle of its screen 3 is this spec. Everything in it is invented. Where the two differ, this spec is right, and
[what the mockup shows that this leaves out](#not-in-this-spec) is listed.

In the owner's words: "why not just a simple conversation with the agent? but with quick actions like the ones in the mockup.
if its a question the agent will respond without changing anything. if its a request to change the agent will change."
Today the card of a decision has one field and two buttons, "Ask the session" and "Do it like this", so the owner says which
of the two it is.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `sonnet` | `medium` | One more field in an answer that is there, a mark that is there, and one card of the page |
| All of it | Review: a message that is read the wrong way, and every case where nothing can be asked | `sonnet` | `medium` | A wrong reading can be taken back, and changes no code until the owner sends the choices |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-talk --type build --source docs/specs/2027-01-01-talk-design.md --model sonnet --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | Every message is read by the copy of the session, also "make it blue". The first one reads the session again, which costs what the card says today | Only it can tell a question from a request. "The other way" and "Keep it" stay free | A switch in front of the field, Ask or Tell it, and only Ask costs |
| 2 | A request it takes as your choice is marked at once, with no "are you sure" | Nothing changes until you send your choices, and "I was only asking" undoes it | It only suggests, and you press "Do what it suggests", as today |
| 3 | A request on a decision that is marked already replaces that mark | It is the last thing you said | It is refused until you undo the mark |
| 4 | The three quick questions are the same for every decision | The report has no questions of its own. Adding them would make every worker write more | A field in the report, in a spec of its own |

## What it does

- **One field and one button, "Send"**, under "Keep it" and "The other way". Its placeholder is "Ask, or say how you want
  it". Enter sends, and Shift with Enter makes a new line.
- **What was said shows above it as a talk**: the owner's words at the right, the session's at the left, oldest first.
- **A question gets an answer**, and the decision stays as it was.
- **A request gets "Taken as your choice"**, with the change in the session's own words, and the decision is marked to
  change to that. Two buttons are under it: "Next decision", and "I was only asking", which opens the decision again. What the line
  says later depends on the decision's mark:

| The decision now | The line |
|---|---|
| Marked to change, to these words | "Taken as your choice", with the two buttons |
| Open | "Taken back", with no buttons |
| Anything else: kept, changed to other words, sent, made, not made, or in a new task | "Taken as your choice", with no buttons |

- **An answer that only suggests a change** keeps "It suggests" and "Do what it suggests", as today. That button is the mockup's
  quick action "Do what you suggest": it shows where there is something suggested, and not above the field.
- **Quick questions** are above the field while the decision is open and nothing is being answered: "Why this way?",
  "What would the other way change?" and "What could go wrong?". The second shows only if the decision has another way.
  Pressing one sends it.
- **While it answers**, the talk says "Reading the session" or "Answering" with the seconds and "Stop", as today.
- **One ⓘ beside the heading "Or talk to it"** holds what the small text under the field says today: that a question changes
  nothing, that a request becomes your choice, and what the first message costs. The notes on a worktree or branch that is
  gone stay under the field, as they say what the answer can't see.

### When it can't be asked

| When | The card |
|---|---|
| Claude Code deleted the session | The button says "Do it like this" and marks the words as the change, as today. The sentence that says why stays |
| The usage is too close to its limit, or the question is refused for another reason | What was refused shows under the field, as today, with a link "Do it like this" that marks the words as they are |
| The changes were sent, or its PR is merged | Only the talk, as today |

## How it is built

- **`core/asking.py`**: `ANSWER` gets a third field, `took`: "choice" if the owner asked for it to be done another way, else
  "answer". `answer_one` returns `took: true` with the answer only if it is "choice" and `change` isn't empty. `answer()` marks the decision
  with `decisions.decide(task, session, number, "change", change)` only once it has seen that the question is still open, and
  outside `decisions.keeping`, which takes the same lock. If the owner stopped the question, nothing is marked. If `decide` is
  refused, the answer is kept without `took`, so it shows as a suggestion.
- **`agents/question.md`** says how to tell the two: a message that asks, wonders or compares is a question. One that tells
  it what to do, or agrees to what it suggested, is a choice. In doubt it is a question. For a choice, `answer` says in one
  sentence what it understood, and `change` is the instruction.
- **`page/src/screens/decisions/Card.tsx`**: `Talk` gets the one button, the talk as two sides, the quick questions and the
  ⓘ. `Answered` shows a line with `took` as the table above says. "I was only asking" is `decide(c, 'open')`.
- **`page/src/api/server.ts`**: `took` on a line of the thread.
- The ⓘ is the part `page/src/parts/Info.tsx`, a button that shows its text on hover and on focus, as in the mockup.
  It is there already, from [Go on in the same session](https://github.com/melkodary/autopilot/blob/db19a531bee3bbd5c04a17952eb39cdd47ba12dd/docs/specs/2027-01-01-go-on-design.md).

## Not in this spec

The list at the left of the mockup's screen 3, the keys (1, 2, J, K, H, Z), "Later", "Keep both as it chose", the chips
with the diff and the checks, and that a choice moves on to the next card by itself.

## Checks

- **Given** an open decision, **when** the owner sends "What does it change for phones?" and the copy answers with `took`
  "answer", **then** the decision is still open and the talk has the answer with no buttons.
- **Given** the copy answers "ok, remember it for each device" with `took` "choice" and a `change`, **then** the decision is
  marked "change" with that `change` as what is wanted, and the talk says "Taken as your choice".
- **Given** that, **when** the owner presses "I was only asking", **then** the decision is open, and the line says "Taken
  back".
- **Given** `took` is "choice" and `change` is empty, **then** nothing is marked, and it shows as an answer.
- **Given** a decision marked "kept", **when** a request is taken as a choice, **then** its mark is "change".
- **Given** the changes were sent while it answered, **then** the question says "You stopped it.", as today, and nothing is
  marked.
- **Given** the owner pressed "Stop" before the copy's answer with `took` "choice" came, **then** nothing is marked.
- **Given** a choice that was taken, sent and made, **then** its line says "Taken as your choice" with no buttons, and not
  "Taken back".
- **Given** a session that Claude Code deleted, **then** the button says "Do it like this", and pressing it marks the words
  without starting anything.
- **Given** an answer from before this change, which has no `took`, **then** it shows as it did.
- **Given** a decision with no other way, **then** two quick questions show, not three.

## Verify

```
python3 tests/test_autopilot.py Answers Unanswered Copies Decisions Page
python3 tests/check_types.py
python3 tests/shots.py /decisions/one-dark/1
python3 tests/test_autopilot.py Rules
```

The screenshots need a made-up answer with `took` in `tests/shots.py`. Then the PR, and CI on its last commit.
