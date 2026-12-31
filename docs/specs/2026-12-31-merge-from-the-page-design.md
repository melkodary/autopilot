# Merge a PR from the page

**Status:** built on 31 December 2026, after it was approved the same day. Open the [mockup](mockups/2026-12-31-merge-from-the-page.html)
in a browser for the look and the texts. This spec decides the behaviour.

## Why

Each result ends in a PR, and merging it means going to GitHub and then pulling `main` in the
checkout by hand. One button should do both.

## Behaviour

**Where.** The screen of a task from the queue whose kind is Review, and whose PR is open. "Merge" is
the main button there and "Open the PR" sits beside it. The home screen and the lists get no button, so
you merge with the report in front of you. Partly done results get none either.

**Before.** When the screen opens, the page asks GitHub about that one PR, and says "Checking the PR…"
until it knows. `/queue` does not get slower for it. One line then says what it found:

| GitHub says | The page |
|---|---|
| It can be merged, the checks passed or there are none | "Merge" |
| Checks are running or failed | "Merge", and an amber or red line that says which. The confirmation says so too |
| It is a draft, has conflicts, or a rule of the repo blocks it | No "Merge", and the reason |
| It goes into another branch than `main` (a stacked PR) | No "Merge". The text that says what to merge first stays as it is |
| A running task works on this PR | No "Merge", and which task |
| It can't be read, or GitHub hasn't worked out yet if it can be merged | No "Merge", why, and "Check again" |

**Merging.** The browser's own confirmation names the PR, how it is merged and what happens after. The
method is the repo's default on GitHub for this account (squash, merge or rebase). The server checks
the table above again, and merges only the commit the page showed: if something was pushed since, it
refuses and says so. Whether the branch is deleted is left to the repo's setting on GitHub.

**Pulling `main`.** Right after the merge, in the owner's checkout of that repo. It only ever moves
`main` forward, and never stashes, resets, switches branches or makes a merge commit.

| The checkout | What happens |
|---|---|
| Is on `main` | Fetch, then a fast-forward. Unsaved edits stay. If they are in the way, git refuses and nothing changes |
| Is on another branch, or on none | Local `main` moves forward. The files and the current branch stay as they are |
| Can't be moved forward: local commits on `main`, edits in the way, or `main` is open in another worktree | Nothing changes, and the page says why |

**After.** The task becomes "Merged" on the same screen, and one line says "Merged, and `main` is up to
date in your checkout." If pulling failed, the merge still counts: an amber line says "Merged, but
`main` was not pulled", with the reason, and stays until you leave the screen. A refused merge says GitHub's own
reason beside the button. If the answer from GitHub gets lost, the server looks whether the PR is merged
before it says anything.

**Stacks and waiting tasks** need nothing new. The PR above is pointed at `main` and brought up to date
as it is today, and a task that waits for this merge gets ready.

## Acceptance checks

With the tests' stand-in for `gh` and real throwaway git repos:

- [x] Given an open PR into `main` with passed checks and a clean checkout on `main`, when `/merge` is sent,
      then the PR is merged with the repo's default method, the checkout's `main` equals
      `origin/main`, and `/queue` lists the task as merged.
- [x] Given the checkout is on another branch with unsaved edits, when a PR is merged, then local `main` equals
      `origin/main`, and the branch, its commit and the edits are the same as before.
- [x] Given a local commit on `main`, or an unsaved edit in a file the PR changes, when it is merged,
      then the checkout is exactly as before, and the answer says it is merged but not pulled, and why.
- [x] Given a commit was pushed after the page read the PR, then `/merge` refuses and nothing is merged.
- [x] Given each "No Merge" row of the first table, then there is no button, and `/merge` refuses
      when it is sent anyway.
- [x] Given a `/merge` without an `Origin` header, or from another website, then it is refused.
- [x] In a browser on a throwaway `AUTOPILOT_HOME`: merge by mouse and by keyboard only, at 1280 px
      and 375 px, dark and light, with the texts of the mockup.

**Verify with:** `python3 tests/test_autopilot.py`, then the last check by hand. Never merge a real PR
to try it.

## Out of scope

Closing a PR, merging several at once, merging by itself once checks pass, a command for it, solving
conflicts, deleting branches or worktrees, and pulling `main` after a merge made on GitHub.

## Decided already

- Only the owner merges, by pressing the button. Workers still can't: `agents/guard.py` stays as it is.
  There is no command, because a worker could run it. `/merge` needs the page's own `Origin`,
  which a plain `curl` doesn't send. Like the guard, that stops mistakes: a worker that sets the header on
  purpose gets past it.
- The PR must be in the GitHub repo of the task's own checkout. The link comes from the worker's report,
  and its word is not enough to merge on.
- Failed or running checks warn and don't block. A repo that wants them to block has a rule on GitHub.
- Use GitHub's merge endpoint through `gh api`, with the commit's `sha`. `gh pr merge` can also turn on
  auto-merge or touch the local checkout.
- Merging autopilot's own PR also updates the running autopilot, since it runs from the checkout. That
  is wanted. The pull comes last, so the page answers before it starts again.
- The README changes with it: the step on merging, the table under "Use", and what the pull does.

## Agent may decide

The names of the endpoints and files, how often to ask again while GitHub is working it out, and small
changes to the wording.

## Needs

Nothing new: `gh` is already signed in, and the tests bring their own stand-in.
