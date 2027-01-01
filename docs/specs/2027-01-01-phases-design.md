# The phases of a task, and who works on them

**Status:** draft of 1 January 2027, not approved and not built. Open the [mockup](mockups/2027-01-01-phases.html) in a
browser: the yellow bar switches the cases, and dark and light. Where the two differ, this spec is right.

A spec says who builds and reviews each part, in a table of agents. The page shows none of it: a task in the queue only says
who leads. This shows the plan before the task runs.

**Nothing else changes**: not how a task is queued, who leads it, or how it runs. One spec stays one task, and its lead may divide
the work otherwise.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `sonnet` | `medium` | It reads one table and adds one panel, both after patterns that are there, and the tests can show all of it |
| All of it | Review: tables that are almost right, and a page that shows less when one is | `sonnet` | `medium` | A table that is read wrongly looks right on the page |

## Assumed, for you to check

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | The spec is read from `main` each time the queue is worked out, and nothing is kept with the task | The panel then never shows an older plan than the one the worker reads | It is kept in the task's file when you queue it, and gets old when the spec changes |
| 2 | Fable 5.2 as a builder is a red line on the page. The task can still be queued and run | The worker's brief already forbids it. A task that won't start at night costs more | `add` refuses it, and so does "Run now" |
| 3 | Specs without the table show "No phases found in its spec". Phases aren't guessed from headings | The older specs here each do it in their own way | It reads headings that start with "Phase", without agents |

## What it does

A panel "Phases" on the screen of a task of type `build`, between what the task is and its facts. It is there while the task is next,
waiting, running or paused.

- **Each phase** has its number, its name and a row for each agent: the work as the spec says it, and the model and effort, as
  "Opus, medium". They are in the order of the table, with "All of it" at the end.
- **The number beside "Phases"** counts those with a number. With only "All of it" there is none.
- **Fable 5.2 as a builder** is red, with "Fable 5.2 must not build. Change this in the spec." That is a row whose model has `fable`
  in it and whose work isn't a review or only `Lead`.
- **No table**: "No phases found in its spec. The worker decides who does what."
- **A table that isn't in the right form**: "The table of agents in its spec can't be read: row 2 has the model "gpt"." No row is
  shown then, as half a plan looks like a whole one.
- **A spec that isn't on `main` yet**: "Its spec isn't on main yet, so its phases can't be read."
- **No panel** if no source is a `.md` file in the repo, or in a group. A task whose text names one phase still shows them all.

## How it is built

- **A new `core/plan.py`** reads the text of a spec. It gives the phases with their agents, nothing if there is no table, or what is wrong with it.
- **The form is the one in [the write-spec skill](../../skills/write-spec/SKILL.md)**: a heading `## The agents`, and the first table under it, before
  the next heading. The columns are Phase, Work, Model, Effort and Why, in that order. Headings in a code block don't count.
- **What it lets pass**: capitals, backticks, spaces, `\|` in a cell, and a link as the phase, of which the text counts.
- **What is wrong**: other columns, a row with more or fewer cells, an empty cell other than Why, a model or an effort that
  `taskfile.model_problem()` doesn't know, or a phase that is neither `All of it` nor a number, a colon and a name. The first one
  that is found is said, with its row.
- **The spec is the first source** that is a `.md` file and has the heading. If none has it, there is no table.
- **`about()` in `page/queued.py`** adds the phases to what it says of a task. It reads the file with `shell.git(repo, "show", …)` from what
  `github.main_ref()` gives. So the page that shows what is known, without git, has them too. A file that can't be read for
  another reason than not being on `main` shows no panel, and never costs the rest of the queue.
- **The panel is in `page/task.js`**, in the screens `next`, `waiting`, `running` and `paused`, before `about()`. Its styles are at the end of the
  mockup's own, under "What this adds".
- **`tests/shots.py`** gets a spec with two phases for one of its made-up tasks.

## Acceptance checks

- [ ] Given a build of a spec with phases 1 and 2 and a review of all of it, then the panel has 1, 2 and "All of it" in that order, each
      with its agents, and says 2 beside "Phases".
- [ ] Given a table that has "All of it" first, then it is still last in the panel.
- [ ] Given a spec with only "All of it", then there is no number.
- [ ] Given `fable` in a row that says "Build", "Lead and build" or "Lead and build: the page", then that row is red. Given "Lead" or
      "Review: forks", then it isn't.
- [ ] Given a spec without the heading, or with it only in a code block, then it says that no phases were found.
- [ ] Given the model `gpt`, the effort `huge`, a row of four cells, or columns in another order, then it says what is wrong, and shows no row.
- [ ] Given a cell with `\|`, then the row is whole. Given the phase `[1: live](#live)`, then it says "live".
- [ ] Given a spec that is only on a branch, then it says that the spec isn't on main. Once it is, the panel has the phases.
- [ ] Given a spec that changes on `main`, then the panel shows the new plan without the task being edited.
- [ ] Given a build whose only source is a link, a `research` task, or a group, then there is no panel.
- [ ] Given a spec that git can't read, then the other tasks are shown as before.
- [ ] Each case of the mockup, as `tests/shots.py` takes it: nothing scrolls sideways, and nothing is told by colour alone.
- [ ] The two specs of the brake in this repo, `2027-01-01-brake-design.md` and `2027-01-01-brake-history-design.md`, can be read.

**Verify with:** `python3 tests/test_autopilot.py Plan Page`, where `Plan` is the new tests, then `python3 tests/shots.py '#queue/one-keys'`, and the
full run in CI.

## Out of scope

- Changing an agent from the page, and a task for each phase. Both are in [ideas.md](../ideas.md).
- Which agents a run really started. Its run details show that already.

## Decided already

By the owner: autopilot takes the phases out of the spec and shows which agents work on them. A spec is one complete task, and the lead
agent divides it. Fable 5.2 never implements. A label for costly tasks is for later.

## Agent may decide

Names in the code, and small changes in wording.
