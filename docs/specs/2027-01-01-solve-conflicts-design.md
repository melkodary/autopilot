# Resolve conflicts, in the session that made the PR

**Status:** a draft, written and built in the same PR on 1 January 2027. You haven't approved the answers below yet. Open the
[mockup](mockups/2027-01-01-solve-conflicts.html) in a browser for the texts and what goes where. It has
[the console look](2027-01-01-console-design.md), as the page does. This spec decides the behaviour.

## Assumed, for you to check

These were open. Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | If one conflict is left to you, nothing is merged or pushed, also not the others | A merge commit can't hold half a merge, and a PR with a guess in it looks resolved | It pushes its best guess, and the report marks it. The prompt and one text on the page change |
| 2 | You answer such a conflict in a field above the button, and press it again | Without an answer the session would come to the same question, and cost the same again | No field: you resolve it by hand or queue a task |
| 3 | After a squash below, the worker gets a command that compares from the last commit both sides share | A plain merge shows each change of the lower PR as a conflict. It was tried: only the real one is left | It works that out by itself, and may resolve conflicts that aren't any |
| 4 | "Resolve conflicts" starts at once, also [next to a running task](2026-12-31-run-alongside-design.md), and "Queue it" waits | The same two ways as for changes to decisions | One button |
| 5 | Changes to decisions that you didn't send don't go along | You press this to get the PR merged. What you marked may still be half thought out | Both go in one run |
| 6 | A run that fails is not tried again by itself | The same as for changes | It gets a second attempt |
| 7 | Only a finished task has the button, not a partly done one | A partly done task has no "Merge" either, and its session has no way to go on | Following up on partly done tasks has to be built first |

## Why

Your idea: "in a finished task whose PR has conflicts, resume its session and ask it to resolve the conflicts". Until now the
page said to queue a task that links the PR. That one has to find out first what the PR wanted, which the session that
made it already knows.

## Behaviour

**Where.** In the panel that has "Merge", on the task's screen and after its last decision. It is there when:

| The PR | How it is known |
|---|---|
| Goes into `main` and conflicts with it, also as a draft | GitHub says so |
| Is built on another PR, and conflicts with that one or with `main` after that was merged. Also on the screen of a task that only reviewed it | `git merge-tree`, from the commit that both sides share. GitHub alone can be wrong here after a squash |

A PR from a fork has no button, because autopilot pushes nothing there.

**The button.** The browser asks first, as for "Run now", and says so if another task runs then. It is refused next to a task
that works on the same PR. Under it stands what reading the session again costs at API prices. The server
looks at the PR again, and refuses if it has no conflict any more.

**The run.** One more kind of follow-up: the same session, worktree, branch and PR, in its place before new tasks. It can be
paused and taken back. Its prompt is [conflicts.md](../../agents/conflicts.md), followed by what to merge. That is worked
out when the run starts, because the other side may have changed while it waited.

- It only merges and adds commits.
- It reads the commits and the PRs of the other side before it resolves anything.
- It runs the tests of what the merge touched, and then pushes.

**While it waits or runs**, the PR can't be merged here, and the decisions can only be read.

**After it**, the report is on the whole PR, with a section "Conflicts": what each one was about and how it was resolved. The task
says "2 conflicts resolved". A stacked PR, and those built on it, are brought up to date at once.

**Where the two sides want opposite things**, the worker doesn't pick. It undoes the merge, pushes nothing and says what each
side wants and what it recommends. The task says "1 conflict for you to decide", with a field for your answer. Both stay when you send changes
to decisions first, and your answer stays when the run fails or you take it back.

**When the session can't go on**, the page says why, and to queue a task that links the PR. That is so when Claude Code deleted the
session, its branch is gone, or its task file is. If its branch is open in your checkout, the button waits until you switch.

## What was tried

In a throwaway repo with git 2.54: a PR on top of another one, which was squashed into `main`, and one line that really conflicts.

| Tried | What happened |
|---|---|
| `git merge origin/main` | Two conflicts. One was the lower PR's own change, seen twice |
| `git merge --no-commit --no-ff -s ours`, then `git merge-recursive <last shared commit> -- HEAD origin/main` | Only the real one. The commit has both parents, and everything new on `main` |
| `git merge --abort` in the middle of that | Everything was as before |

Committing after only the first of the two commands would drop what is new on `main`. So they are joined, and do nothing once `main` is
merged. If a run ended in the middle of a merge, the next one is told to undo that first, also when it only makes changes to decisions.

## Acceptance checks

With the tests' stand-ins for `claude` and `gh`, and real throwaway git repos:

- [x] Given a finished task whose PR conflicts with `main`, when `/solve` is sent and the run ends, then the same session was resumed, the
      branch holds its old commits and `origin/main`, and the report names each conflict.
- [x] Given a stacked PR that conflicts with the branch below, then the session is told to merge that branch, and the page stops
      calling it a conflict right after the run.
- [x] Given the lower PR was squashed, then the page offers nothing where git can merge by itself, and the worker sees only the real conflict.
- [x] Given the report leaves a conflict to the owner, then the page says so, and the owner's answer reaches the session.
- [x] Given another running task, when `/solve` is sent to start now, then it runs next to that one.
- [x] Given no conflict, a fork, an older report, a deleted session or something sent already, then `/solve` refuses.
- [x] Given a merge that an earlier run left half done, then the next run is told to undo it first.
- [x] Given changes that were marked but not sent, then they are still there after it.
- [x] Given a `/solve` without an `Origin` header, then it is refused.

**Verify with:** `python3 tests/test_autopilot.py Solving SolvingAlongside Unsolvable StackSolving`, and CI for the rest.

## Out of scope

Resolving conflicts without a press, doing it from the command line, a PR that no task made, partly done tasks, and filling in the
form of the new task when the session can't go on.

## Decided already

From the idea: a button and nothing automatic, merge and never rebase, read the other side first, leave opposite wishes to the
owner, and keep the queued task as the fallback.
