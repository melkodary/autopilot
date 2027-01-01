# Stacked PRs on the page

**Status:** draft of 1 January 2027, not approved and not built. Open the [mockup](mockups/2027-01-01-stacked-prs.html) in a browser. Its yellow bar switches between
screens and states, and everything in it is invented. Where the two differ, this spec is right.

In the owner's words: "can there be an indication in in the tool showing which prs / tasks are actually stacked?" and "if prs are stacked, it should utilize github stacking
feature, such that its just one merge." Today only a sentence on the task says that it is built on another, and you merge them one by one.

A stack comes about as today: from a task with "Start before it is merged". Nothing here makes more of them.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `opus` | `medium` | It merges several PRs into `main` with one press, through a part of GitHub that is new here. That can't be taken back with a press |
| All of it | Review: can it merge something the page didn't show, or say "merged" of something that isn't? | `opus` | `medium` | The stand-in for GitHub only does what we think GitHub does, and a miss lands on `main` |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-stacked-prs --type build --source docs/specs/2027-01-01-stacked-prs-design.md --model opus --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | GitHub may often refuse a stack. Then you merge one by one, as today | It wants "a fully linear history", which is lost ["when the trunk moves ahead"](https://docs.github.com/en/pull-requests/reference/stacked-pull-requests#linear-history). So any other merge to `main` may be enough, and the merge commits that autopilot updates with may be too. It wasn't tried | Autopilot merges them itself after one press: the lowest, then it updates the next, and so on. That always works without force, but not through GitHub's stacks |
| 2 | Autopilot doesn't rebase a stack to make GitHub take it | It never rewrites a branch: the session of a PR would no longer fit it | "Merge all" always works, but autopilot pushes with force to its own branches |
| 3 | The stack is made on GitHub only when you press "Merge", with just the PRs that are merged then | GitHub rewrites the branches that stay in a stack after a merge. So the others aren't in it | GitHub shows the stack earlier. Then rewritten branches have to be handled |
| 4 | A stack with a group of tasks in it is merged one by one | A group is merged in its own way, to keep its tasks' commits. GitHub takes one way for a whole stack | The group is squashed with the rest |
| 5 | The overview highlights a stack too, without the button | It lists the same rows, and at most a few | Only the queue does |

## What it does

### In the queue

- **PRs that are built on each other are together under "Needs you"**, on a light blue ground with a blue edge, once at least two of them wait there with an open PR. They
  stand in the order they are merged. With only one there, it is a normal row. They have to follow each other: if the middle one of three was sent changes and isn't there now, the other two are normal rows.
- **Over them**: "3 stacked PRs", a sentence, and the button. The rows are today's. Under the name stands "Built on Saved carts" instead of "Ready to review". Another
  thing that is said there today, such as "Left for you", comes first: "Left for you · Built on Saved carts".
- **They stand where the first of them would.** All of them count under "Needs you", as today.
- **If two are built on the same PR**, the one that finished first is in the stack. The other is a normal row with its "Built on".
- **The button comes when GitHub was asked**, which takes a moment. Until then it says "Checking the PRs…".
- **The overview** lists its first few rows as today. A stack that is cut off there still says how many it has.
- **While a search or a repo hides one of them**, those left are normal rows without the button.
- "Running", "Next", "Waiting" and "Recently done" stay as they are.

### On a task

- **A tag** beside its type: "Stack 2 of 3". A merged PR keeps its number while others of its stack are open.
- **"Stack"**, a panel under the one with the buttons: each PR with its number, what it is built on and how it is. Each leads to its task.
- **The button merges this PR and those below it**: "Merge these 2". "Merge all 3" is beside it, if all can be merged.

### What can be merged

From the lowest open PR up, until one that can't be:

| The PR | It says | What can be merged |
|---|---|---|
| Fine | Ready | Up to this one. A failed or running check is a warning, as today |
| Conflicts | Conflict | Only those below it. Its own screen has "Resolve conflicts" |
| Doesn't have the latest of the one below | Updating | Only those below it. `catch_up` does that within minutes |
| Goes into another branch than that of the one below, or is being pointed there | Goes elsewhere | Only those below it |
| Draft, partly done, being worked on, or can't be read | What is said of it today | Only those below it |
| Above one of these | Waits | Nothing |

The button names what it does: "Merge all 3", "Merge these 2", or "Merge Saved carts" for one. If not even the lowest can be merged, there is none.

### The merge

1. It asks first. It names the PRs in order, says of each whether its checks passed, and how GitHub merges them: squashed, each is a commit of its own on `main`. What today's question says for one PR, it says for each: changes you haven't
   sent, a result that doesn't fit the task, and that merging a spec or research approves it.
2. Everything is read again. If anything was pushed since the page read it, nothing is merged.
3. GitHub merges them. Then `main` is pulled once, and it says "All 3 are merged, and main is up to date in your checkout."

- **If GitHub refuses the stack** and nothing was merged, the page says so with GitHub's words: "GitHub can't merge this stack in one go, so merge it one by one." The button is
  then for the lowest PR only. That holds until one of these PRs or `main` changes, and for an hour at most.
- **If it stops partway**, what was merged shows as merged. The page says where it stopped and why, in GitHub's words, and the button is "Try the other 2 again".
- **If it takes over 2 minutes**, the page says "GitHub is still merging these", without a button, and looks again each time it reads the PRs.
- **If its answer is lost**, each PR is looked up. What can't be told is called that: "It may be merged or not. Open the PR to see."

## How it is built

- **Which are together** is worked out in `page/cards.py`, from the `base` of the results, where `base["session"]` is still the latest of that task. Each card gets `stack`: the ids in
  order. A task of a group stands for its group's row, through `of`. It asks GitHub nothing. `page/queue.js` and `page/home.js` draw them with one function, and `row` in
  `page/unfold.js` stays as it is. `page/merge.js` reads `/pr` only for a task that is on the screen: the top PR of a stack that is drawn in the queue counts as that too.
- **`merging.about_stack(config, task)`**, new, gives each PR's state, its commit, and up to where it can be merged. `merging.about` says "can't" of every PR that doesn't go into `main`, before it
  looks at drafts and checks. So that part moves into a function both use. `/pr` gives both answers for a stacked task.
- **`merging.merge_stack(config, task, heads, failed, how)`**, new, merges up to this task. `heads` is {task: the commit the page showed}, and `failed` is {task: whether the page said that a
  check failed}: one for all would hide a check that failed since. For one PR it is today's `merge`, unless it is in a stack on GitHub. It holds `one_at_a_time`, and
  `stack.lock`, so that `watch` pushes nothing meanwhile.
- **On GitHub**, with `gh api` and the header `X-GitHub-Api-Version: 2026-03-10`:
  1. `GET repos/{repo}/stacks?pull_request={number}`. Today's `/merge` doesn't work for a PR that is in a stack there. One that autopilot left behind is undone first, as in 6. If you made it yourself, it isn't
     touched: "Merge all" is refused with that reason, and the lowest PR alone is merged with 4 and 5.
  2. [`POST repos/{repo}/stacks`](https://docs.github.com/en/rest/pulls/stacks) with `pull_requests`, from the lowest up. They have to be numbers: `-F 'pull_requests[]=61'`, not `-f`.
  3. Its answer has the commit of each PR. If one isn't that in `heads`, it is undone and nothing is merged: `sha` in the next call guards only the top one. A worker pushes without asking for `stack.lock`.
  4. [`PUT repos/{repo}/pulls/{top}/merge-async`](https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request-asynchronously) with `sha`, `merge_method` and `merge_action=direct_merge`. If its answer is lost, ask again: 409 brings the
     `uuid` of the one that runs, and 200 says that it is merged.
  5. `GET repos/{repo}/pulls/{top}/merge-async/{uuid}` every 2 seconds, until `status` isn't `pending`, for 2 minutes at most.
  6. If it ended without merging all: `POST repos/{repo}/stacks/{number}/unstack`, so that GitHub leaves the rest alone. Never for a stack that you made, nor while it is `pending`.
- **The ledger knows a merge that isn't over**: a `stack_merge` line with the stack's number, before 4, then the `uuid`, and one when it is over. Until then `catch_up` leaves these PRs alone, none of them can be
  merged, and nothing goes to their sessions. Whoever reads them next goes on with 5 and 6, also after the page was restarted. GitHub forgets the `uuid` after 24 hours. Then the PRs are looked up.
- **Each PR is then looked up**, whatever GitHub said: its docs call the merge atomic, and elsewhere say that it can stop partway. Each that is merged gets its `merge` line in the ledger and is kept with
  `github.remember` as merged into `main`, also if GitHub still names the branch below. Its docs don't say which. Otherwise `github.ground` calls it "stranded", and the next PR is never pointed at `main`.
- **A refusal is kept** in the page's program with the commits of the PRs and of `main`.
- **If GitHub rewrote a branch** before the unstack, the worktree of its session is behind. So before a follow-up starts, `follow_up.py` moves the worktree to GitHub's branch, only if nothing in it is uncommitted, its
  commit is the `head` of its last result, and GitHub's branch doesn't have that commit. If it can't be
  moved, the follow-up doesn't start, and says: "Its branch was rewritten on GitHub, and its worktree has changes that aren't committed."
- **`page/merge.js`** has the button, the question and the sentences. Two tabs, or a press on two buttons, merge once.
- **The tests' stand-in for `gh`** in `tests/base.py` takes every `api -X` call for a merge, and any other `api` call for the PR itself. It has to know the calls
  above, refuse numbers that are sent as text, leave an upper PR's base on the branch below when it is merged, and play a refusal, a stop partway, a long wait and a lost answer. `tests/shots.py` gets a stack.
- **`docs/how-it-works.md`**: "Stacked PRs" and "Merging from the page".

## Acceptance checks

- [ ] Given three open PRs on each other and one on its own, then the three are together in merge order with "3 stacked PRs", and the other is a normal row.
- [ ] Given only the lowest is done and the next one runs, then nothing is highlighted. When that one is done too, then both are.
- [ ] Given a search that hides the second of three, then there is no highlight and no button.
- [ ] Given two PRs on the same PR, then the stack is of two, and the other is a normal row with its "Built on".
- [ ] Given "Merge all 3", then GitHub gets the three numbers from the lowest up and one merge of the top one. `main` has three new commits, the ledger has three `merge` lines, and `main` is pulled once.
- [ ] Given "Merge these 2" of three, then only two numbers are sent, and the third PR has the same commit as before. `catch_up` then points it at `main`, also if GitHub still names the first's branch as the base of the second.
- [ ] Given something is pushed to the lowest PR after the page read it, then nothing is merged, and no stack was made.
- [ ] Given something is pushed to the lowest PR after everything was read again and before the stack is made, then the stack is undone and nothing is merged.
- [ ] Given the second conflicts, then the button is "Merge Saved carts". Given it lacks the latest commit of the first, then it says "Updating".
- [ ] Given a failed check on the second, then the question says so. Given the first had failed when the page read them, and the second fails after that, then nothing is merged.
- [ ] Given the third goes into `main` because the owner pointed it there, then the button is "Merge these 2".
- [ ] Given a change that wasn't sent on the lowest PR, then the question for all three says so.
- [ ] Given GitHub refuses the stack, or the merge with nothing merged, then the page has GitHub's words and the button for one. After a push to one of the PRs or to `main`, "Merge all 3" is there again.
- [ ] Given it stops after the first, then that one is merged with its line in the ledger, the stack is undone on GitHub, and the button is "Try the other 2 again".
- [ ] Given GitHub takes longer than 2 minutes, then nothing is undone, there is no button, and `catch_up` pushes nothing. When it is done, all three show as merged, also if the page was restarted.
- [ ] Given the owner made a stack of them on GitHub, then it is still there after "Merge Saved carts", and that PR is merged. Given `unstack` fails, then the next press undoes the stack first.
- [ ] Given the answer is lost and all three are merged, then it says that they are. Given GitHub can't be read after that either, then it says that it can't tell.
- [ ] Given GitHub rewrote the branch of a PR, when changes are sent to its session, then its worktree is on GitHub's commit. Given an uncommitted file in it, then nothing in it is moved and the follow-up doesn't start.
- [ ] Given a PR that is built on one of a group, then both are together, and they are merged one by one.
- [ ] Given a worker that tries to make, change or undo a stack with `gh api`, then `agents/guard.py` refuses it, as it does `merge-async` already. Then try the hook live, as `AGENTS.md` says.
- [ ] `python3 tests/shots.py '#queue'` and a stacked task: as in the mockup, in dark, light, on a tablet and a phone. Nothing scrolls sideways.
- [ ] By the owner, with the first real stack: press "Merge all". It tells whether GitHub takes the stack. Write what came out in `docs/how-it-works.md`.

**Verify with:** `python3 tests/test_autopilot.py Forks Pulling Refusing StackKeptUp StackOddly StackedChanges Guard Page Shots Rules`, and a new group for this, then the two screenshots, and the full run in CI.

## Out of scope

Rebasing or pushing with force. Making, changing or showing stacks on GitHub other than for a merge. GitHub's merge queue and auto-merge. Showing stacks before there are PRs. Stacking PRs by itself because they conflict: the owner turned that down.

## Decided already

By the owner: a stack shows only under "Needs you", once PRs are ready for review, with the tasks highlighted together. Nothing changes for tasks that are in line or running. GitHub's own stacks do the merge, in one press. The
look is the one in the mockup. The test in a throwaway repo was skipped for the design.

**One thing turned out otherwise.** GitHub doesn't squash a stack into one commit. [Each PR becomes one](https://docs.github.com/en/pull-requests/reference/stacked-pull-requests#merge-methods), so "Merge all 3" puts three on `main`.

## Agent may decide

Names in the code, small changes in wording, the icon, and the exact tint, as long as the text on it can be read.

## What was looked up

On 1 January 2027: stacks are [generally available](https://github.blog/changelog/2026-10-06-stacked-pull-requests-generally-available) on all plans since October 2026. `GET repos/{this repo}/stacks` answers with an empty list. Nothing was made or merged with it.
