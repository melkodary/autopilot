# A task that merges by itself

**Status:** draft of 1 January 2027, not built. The owner asked to have it built after its review. Open the
[mockups](mockups/2027-01-01-auto-merge.html) in a browser. Where they differ, this spec is right.

Some tasks don't need the owner's review. A switch on such a task lets autopilot merge its PR when nothing speaks against it.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `opus` | `medium` | A mistake here puts code on `main` that nobody saw |
| All of it | Review: can anything merge that shouldn't? | `opus` | `high` | A miss is not undone by a later fix |

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | CI that passed is enough, also if `main` moved since it ran. "Merge" does the same | A rule on GitHub can demand an up-to-date branch, and then nothing merges by itself | Only a PR that is up to date with `main` merges |
| 2 | Merging pulls `main` into your checkout, as "Merge" does. In autopilot's own repo that code then runs | The switch says you don't review it | Autopilot's own repo never merges by itself |
| 3 | Anything under `left`, a check that failed or was not run, or a `large` decision waits for you. **It will then merge rarely:** of 40 past results, 3 had only passed checks | Those are for you to read | Only failed checks hold it |
| 4 | A stacked task and a group never merge by themselves, nor does a task you sent changes or conflicts to | Each needs more care, and you are looking at it anyway | Each is a later change |
| 5 | It merges only while the page's switch is on | Off should mean that nothing happens by itself | It goes on while `watch` runs |
| 6 | What merged by itself is in the list of what was merged lately, with "Merged by itself". A separate panel for the last 7 days, shown in an early picture, is left out | One list of what landed, and less to build | The panel is added to the overview |

## Behaviour

### The switch

- "Merge by itself when clean" is under "When and how it runs", off by default. Under it: "Merged into main without your
  review, once CI passes and the worker left nothing for you. Otherwise it waits for you."
- It is there for `build`, `custom`, `review` and tasks without a type. For `research` and `spec` it is hidden, and the
  server drops it: merging one of those says that you approved it.
- **It is a line in the ledger, not a field of the task file:** `{"type": "auto_merge", "task", "on", "of"}`, where `of` is a
  hash of the file's `queued`, `type`, `task` and `sources`. The latest line of a task counts, and only while `of` matches.
  So a changed text, also by `edit` or by hand, turns it off, and an old line says nothing about a new task of the same
  name. Changing the model or effort keeps it.
- **Only the page writes that line.** `autopilot.py` gets no flag. An `edit` there that turns it off says so.
- A claim that finds it on puts `"auto_merge": true` into its `claim` line, and the result has it. A run that goes on after a
  pause, a follow-up, and `tidy` for a run that was killed keep what the earlier line had. A worker that edits its task file
  can only turn it off. One that writes the ledger itself is not stopped: this guards against mistakes, as the rule on
  merging does, and is not a sandbox.
- For a finished task that has not merged, "Don't merge by itself" writes the line with `"on": false`, which always counts.
- A group's form has no switch, and a group has no tag. Its tasks keep their lines, and have the switch again when the
  group is broken up.

### The tag

A task with the switch on has the tag "Auto-merge" beside its type: in every list, on its screen, unfolded, and in "Where
it lands". It stays when the task didn't merge, and after it did.

### When it merges

`watch` looks every five minutes, after `stacking.catch_up`, while the switch is on and autopilot has not stopped itself.
It merges a task's PR only if all of this holds. The text is what the page says otherwise. "Each" means the latest result of
this task and of every other task whose result has the same PR, with links compared in lower case.

| Holds | Else | Can it change? |
|---|---|---|
| The result has `auto_merge`, and no later line turned it off | Nothing | No |
| Each is `done`, not `partial` | It is only partly done. | No |
| Each has no `misfit` | The `misfit` text | No |
| Each has an empty `report.left` | The worker left something for you. | No |
| Each has at least one entry in `report.checks`, and all are `passed` | The worker's check "X" didn't pass. (or: wasn't run.) / The worker reported no check. | No |
| No decision in any `report.decisions` has size `large` | It made a large decision without you. | No |
| For a task that works on a PR from its sources, `report.noticed` is empty | It noticed a problem it didn't fix. | No |
| None is of a group, and none is stacked (`stacking.built_on`) | It is part of a group. / It is stacked on another PR. | No |
| No changes or conflicts were sent to any of their sessions, not counting ones taken back before they began | You sent it changes. | No |
| No task in the queue has this PR in its sources | Another task is queued for this PR. | Yes |
| The result is at least 5 minutes old | Waits for CI. | Yes |
| `merging.about()` says `can` | Its text | Yes |
| The PR's head is the result's `pr_head` | Something was pushed to it since the worker finished. | No |
| The PR changes nothing under `.github/`, also not a renamed file's old path | It changes what CI runs. | No |
| The PR is not from a fork | It comes from a fork. | No |
| CI's checks are `passed`, and at least one is `SUCCESS`, not only skipped or neutral | What `merging.checks()` says, such as "No checks ran on it." / Every check was skipped. | Yes |

- `pr_head` is new in the result: the PR's `headRefOid` as GitHub has it when the run ends. A review's local branch often
  isn't the PR's, so `head` won't do. For a task that opened its own PR, `pr_head` must also equal `head`, or commits were
  left unpushed.
- If the PR's files can't be read, it waits.
- A merge is `merging.merge()` with the head it looked at and `failed=False`. Inside its lock, and just before the merge,
  it looks again at the switch of the task, the switch of the page, and that a check is `SUCCESS` and none runs. The `merge`
  line gets `"auto": true`, and `"not_pulled"` with the reason if `main` could not be pulled. You get a notification:
  "<task> was merged by itself".
- The rows that need no GitHub are looked at first. A PR that `github.known()` has as merged, or that was seen closed, is
  not asked about again.
- The call checks `history.stopped_itself()` and the page's switch itself, as `Watch.decide` only looks at the first later.
- A refusal or an error of one task is printed and doesn't stop the others or `watch`. The next look tries again.
- The page and `watch` are two programs, so `merging.one_at_a_time` becomes a lock on a file in `local/`.
- A repo without a remote, and a task without a PR, never merge by themselves.

### What the report says

Workers now write "Review and merge the PR" under `left`, so nothing would ever merge. For all tasks:

- `core/worker.py` (the description of `left`) and "Report" in `agents/worker.md`: never list reviewing or merging the PR, as
  the page shows that.
- `agents/types/review.md` and `custom.md`: a problem in the PR you work on that you didn't fix goes in `left`.

### What the page says

- On a task that waits for review, above the "Merge" button:
  - While checks run or the five minutes aren't over: "Merges by itself once CI passes."
  - For a reason that can't change, or a failed check: "Didn't merge by itself", and every such reason.
  - Else: "Doesn't merge by itself now:" and the reason.
  - While the switch of the page is off, instead of the first: "It would merge by itself, but autopilot is switched off."
- "Merge" works as before.
- A row of what was merged lately says "Merged by itself" instead of "Merged". If `main` was not pulled, the task says why.

## How it is built

- **`core/auto_merge.py`**, new: the ledger line, what holds a result back without GitHub, and the look that merges.
- **`core/merging.py`**: `about()` also returns how the checks ended and whether one is `SUCCESS`. The file lock, the look
  again inside it, and a docstring that says who calls it.
- **Carrying the flag**: `core/worker.py` (`claim`, `result`, `pr_head`, and the fixed list of keys in `tidy`),
  `history.whole()` (which keeps only some keys of the first result), `GoesOn` and `FollowUp` in `core/kinds.py`.
- **`core/always.py`**: `Watch.decide` calls the look beside `catch_up`.
- **`.github/`**: the renamed file's old path is `previous_filename` of `pulls/N/files --paginate`. The tests' stand-in for
  `gh` must give it, which it doesn't now.
- **`page/`**: the switch in `form.js`, the tag, the reason in `merge.js`, "Merged by itself", the turn-off action, and the
  new fields in `server.d.ts`. `queued.editable()` and `about()` must return the switch, or saving the form turns it off.
  Build on the page as it is then. If [the React page](2027-01-01-react-design.md) is merged, the same goes into `page/src/`.
- **Docs**: `README.md` says "you merge everything" in its first lines and under "You decide what lands". Also
  "Merging from the page" and the task file in the README and `docs/how-it-works.md`.

## Acceptance checks

With the tests' stand-ins for `gh` and Claude, in a new group `AutoMerge`.

- [ ] Given a `build` task with the switch, a result `done` with one `passed` check and empty `left`, six minutes old, and a
  PR with one green CI check: one look merges it, and the `merge` line has `auto`.
- [ ] The same with each row of the table above broken, one at a time: no merge, and the page's text for that row.
- [ ] A result 4 minutes old is not merged. No CI checks, or one still running: not merged, and merged by a later look once green.
- [ ] Switch of the page off, or autopilot stopped itself: no merge.
- [ ] A task without `auto_merge`, with everything else clean: no merge.
- [ ] A worker that writes `auto_merge` into its own task file, is stopped and runs again: no merge.
- [ ] A task with the switch, paused, its script killed, then run on: it still has the switch.
- [ ] A review that changes nothing, of a PR with green CI, merges. One with `noticed` filled doesn't.
- [ ] A clean review with the switch, of the PR of a build that left something for you: no merge.
- [ ] A PR whose only check was skipped: no merge.
- [ ] `autopilot.py edit` with a new text on a task with the switch turns it off. With only a new model, it stays.
- [ ] After "Don't merge by itself", no look merges it.
- [ ] While the test holds the lock file, a merge from another process waits until it is freed.
- [ ] `add` of a `spec` task with the switch from the page writes no `auto_merge` line.
- [ ] A task with the switch shows the tag in the queue and on its screen, and one without doesn't.

**Verify with:** `python3 tests/test_autopilot.py AutoMerge Merging Queue Rules`, `python3 tests/check_types.py`, and
`python3 tests/shots.py '' '#queue' '#add'`. CI runs the rest.

## Out of scope

- A default per repo or for all tasks.
- Auto-merge for research, specs, groups and stacked PRs.
- GitHub's own auto-merge, which knows nothing of the worker's report.

## Decided already

- The owner chose a switch per task, and a tag on a task that has it.

## Agent may decide

- Names in the code and the ledger that are not given here, and the tag's colour.

## Needs

Nothing to build it. Whether the new words make real workers leave `left` empty shows only in a real run, which uses your
plan. Look at the first tasks that have the switch.
