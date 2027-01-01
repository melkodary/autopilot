# A task that merges by itself

**Status:** approved on 1 January 2027, and being built. The owner then made it simpler: with the switch on, it merges. Open the
[mockups](mockups/2027-01-01-auto-merge.html) in a browser. Where they differ, this spec is right.

Some tasks don't need the owner's review. A switch on such a task lets autopilot merge its PR once CI is through.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `opus` | `medium` | A mistake here puts code on `main` that nobody saw |
| All of it | Review: can anything merge that shouldn't? | `opus` | `high` | A miss is not undone by a later fix |

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | What the worker reports doesn't hold a merge back: a check that failed or wasn't run, something left for you, a large decision, or files that don't fit the type | You asked to keep it simple: with the switch on, it gets merged | Some of these wait for you |
| 2 | A check of CI that failed or still runs does hold it back. A repo without CI, or with only skipped checks, merges | CI is the only look at the code that is left | A failed check doesn't count either |
| 3 | CI that passed is enough, also if `main` moved since it ran. "Merge" does the same | A rule on GitHub can demand an up-to-date branch, and then nothing merges by itself | Only a PR that is up to date with `main` merges |
| 4 | Merging pulls `main` into your checkout, as "Merge" does. In autopilot's own repo that code then runs | The switch says you don't review it | Autopilot's own repo never merges by itself |
| 5 | It merges only while the page's switch is on | Off should mean that nothing happens by itself | It goes on while `watch` runs |
| 6 | What merged by itself is in the list of what was merged lately, with "Merged by itself". A separate panel is left out | One list of what landed, and less to build | The panel is added to the overview |

## Behaviour

### The switch

- "Merge by itself" is under "When and how it runs", off by default. Under it: "Merged into main without your review, once no
  CI check fails or still runs. What the worker reports doesn't hold it back."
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
- For a task that runs, is paused or is finished and has not merged, "Don't merge by itself" writes the line with `"on": false`, which always counts.
- A group's form has no switch, and a group has no tag. Its tasks keep their lines, and have the switch again when the
  group is broken up.

### The tag

A task with the switch on has the tag "Auto-merge" beside its type: in every list, on its screen, unfolded, and in "Where
it lands". It stays when the task didn't merge, and after it did.

### When it merges

`watch` looks every five minutes, after `stacking.catch_up`. It merges a task's PR only if all of this holds:

| Holds | Else the page says |
|---|---|
| The result has `auto_merge`, and no later line turned it off | Nothing |
| The result is `done`, not `partial` | Nothing |
| The page's switch is on, and autopilot has not stopped itself | It would merge by itself, but autopilot is switched off. (Only for the switch: the page says elsewhere that it stopped.) |
| `merging.about()` says `can`: no conflict, draft or rule against it, no worker at the PR, no changes sent and not done, and it goes into `main` | Doesn't merge by itself now: its text |
| No check of CI failed | Didn't merge by itself: which one |
| No check of CI still runs | Merges by itself once CI passes. |
| The result is at least 5 minutes old, and so is what autopilot last brought into a stacked PR, so that CI had time to begin | The same |

- A stacked PR goes into another PR, so it waits until that one is merged and autopilot has moved it to `main`.
- A merge is `merging.merge()` with the head it looked at and `failed=False`. Inside its lock, and just before the merge, all of
  the above is looked at again. The `merge` line gets `"auto": true`, and `"not_pulled"` with the reason if `main` could not
  be pulled. You get a notification: "<task> was merged by itself".
- A PR that `github.known()` has as merged, or that was seen closed, is not asked about again.
- A refusal or an error of one task is printed and doesn't stop the others or `watch`. The next look tries again.
- The page and `watch` are two programs, so `merging.one_at_a_time` becomes a lock on a file in `local/`.

### What the page says

- On a task that waits for review, above the "Merge" button: the text of the table.
- "Merge" works as before.
- A row of what was merged lately says "Merged by itself" instead of "Merged". If `main` was not pulled, the task says why.

## How it is built

- **`core/auto_merge.py`**, new: the ledger line, what it waits for, and the look that merges.
- **`core/merging.py`**: `about()` also returns how the checks ended. The file lock, the look again inside it, and a docstring
  that says who calls it.
- **Carrying the flag**: `core/worker.py` (`claim`, `result`, and the fixed list of keys in `tidy`), `history.whole()` (which
  keeps only some keys of the first result), `GoesOn` and `FollowUp` in `core/kinds.py`.
- **`core/always.py`**: `Watch.decide` calls the look beside `catch_up`.
- **`page/`**: the switch in `form.js`, the tag, the reason in `merge.js`, "Merged by itself", the turn-off action, and the
  new fields in `server.d.ts`. `queued.editable()` and `about()` must return the switch, or saving the form turns it off.
  Build on the page as it is then. If [the React page](2027-01-01-react-design.md) is merged, the same goes into `page/src/`.
- **Docs**: `README.md` says "you merge everything" in its first lines and under "You decide what lands". Also
  "Merging from the page" and the task file in the README and `docs/how-it-works.md`.

## Acceptance checks

With the tests' stand-ins for `gh` and Claude, in `tests/test_auto_merge.py`.

- [ ] Given a task with the switch, a result `done`, six minutes old, and a PR with one green CI check: one look merges it, and
  the `merge` line has `auto`.
- [ ] The same when the worker left something, reported a failed check, noticed something or made a large decision.
- [ ] No CI checks, or only a skipped one: merged.
- [ ] A check that runs, or a result 4 minutes old: not merged, and merged by a later look.
- [ ] A failed check, a conflict, a draft, a rule against it, a PR not into `main`: no merge, and the page says which.
- [ ] Turned off while it runs or is paused: no merge after it.
- [ ] `partial`: no merge.
- [ ] Switch of the page off, or autopilot stopped itself: no merge.
- [ ] A task without `auto_merge`, with everything else clean: no merge.
- [ ] A worker that writes `auto_merge` into its own task file doesn't get the switch.
- [ ] A task with the switch, paused, its script killed, then run on: it still has the switch. So has one after a follow-up.
- [ ] `autopilot.py edit` with a new text on a task with the switch turns it off. With only a new model, it stays.
- [ ] After "Don't merge by itself", no look merges it.
- [ ] Switched off, pushed to or CI started again between the look and the merge: no merge.
- [ ] While the test holds the lock file, a merge from another process waits until it is freed.
- [ ] `add` of a `spec` task with the switch from the page writes no `auto_merge` line.
- [ ] A task with the switch shows the tag in the queue and on its screen, and one without doesn't.

**Verify with:** `python3 tests/test_autopilot.py MergesByItself Switch Forks Pulling Queue Rules`, `python3 tests/check_types.py`, and
`python3 tests/shots.py '' '#queue' '#add'`. CI runs the rest.

## Out of scope

- A default per repo or for all tasks.
- Auto-merge for research, specs and groups.
- GitHub's own auto-merge, which a repo has to allow, and which doesn't pull `main`.

## Decided already

- The owner chose a switch per task, and a tag on a task that has it.
- "Keep it simple: if auto-merge is on then it gets merged." So no rules about what the worker reports.

## Agent may decide

- Names in the code and the ledger that are not given here, and the tag's colour.

## Needs

Nothing.
