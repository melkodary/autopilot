# Ready-made tasks, in one click

**Status:** draft of 31 December 2026, revised on 1 January 2027 for the console look. Not approved and not built. Open the
[mockup](mockups/2027-01-01-ready-made-tasks-console.html) in a browser: its screens "The overview" and "The task it queued" are this spec, and the yellow bar
switches their states, and dark and light. All tasks in it are invented. It is the reference for the look and the place of
each part. Where the two differ, this spec is right.

The mockup's other screens, its "Ready-made" in the menu, its link "Change them" and the state "All removed" are
[the next spec](2027-01-01-ready-made-screen-design.md), which is built after this one. Leave them out here.

In the owner's words: "sometimes I just want to launch a dependabot check or something. would be nice if there is like
pre-built custom tasks that I can click it gets queued." Today that takes the form or a chat, and the same words again.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `opus` | `medium` | A new field goes through the task file, the claims and the results, which every part of autopilot reads |
| All of it | Review: is the field kept in a group, a follow-up, an edit and a run that was cut off? Can one be queued twice? | `opus` | `medium` | A lost field shows a wrong button and nothing fails, so the tests may miss it |

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | One press queues at once, for the repo chosen above the buttons. "Undo" takes the task back until it starts | You asked for one click. The line after it names the repo, so a wrong one is noticed | Each press asks for the repo. Two clicks, and no wrong repo |
| 2 | "Stale branches" only lists what can go, with the commands. It deletes nothing | Work that was only on this Mac is hard to get back | Its text says to delete the safe ones |
| 3 | "Doc survey" corrects the docs in a PR, instead of only reporting | A report would be one more document to act on | Its text asks for a report |
| 4 | "Dependency check" makes one PR with the security fixes and the minor and patch updates. It installs them to run the checks, so their install scripts run on this Mac. Major ones are only named | One PR to check instead of many | Its text says "Only tell me" |
| 5 | Only `research`, `spec` and `custom` can be ready-made | A build needs a spec and a review needs a PR, and those differ each time | The button for those two opens the form |
| 6 | One at a time for each repo: until you dealt with the last one, its button opens that task | Two dependency checks at once would make two PRs with the same changes | The button always queues |
| 7 | Each works for every repo | Nothing to set up | A field `repos`, and the panel hides the others |
| 8 | The panel is on the overview only, last in its main part, as a grid of buttons | A grid stays short with many of them | It is on the queue too, or has a row for each |

## What it does

### The panel on the overview

A panel "Ready-made" under "Needs you" and "Next", with a button for each, in the order of their names.

- **The repo** is chosen in the panel's head, and this browser remembers it. The first time none is chosen, unless you have
  only one. A press then queues nothing, says "Choose a repo first." and goes to that choice.
- **Under each name** is one line, for the chosen repo:

| For this repo | The button says | A press |
|---|---|---|
| Never ran | What you get (`gives`), or nothing if the file doesn't say | Queues it |
| Ran, and you merged it, closed it or pressed "Got it" | "Last ran 3 Dec" | Queues it |
| In the queue | "Next, number 3", "Waiting" or "Paused" | Opens that task |
| Runs | "Running" | Opens that task |
| Needs you | The page's own word for it: "Review", "To read", "Question", "Failed" and so on | Opens that task |
| In a group | What the group is, in the same words | Opens the group |

- **After a press**, a line under the buttons says "Queued “Doc survey” for my-app. It is number 3 in line.", with "Undo"
  and "Open it". The focus goes to "Undo". The line goes at the next press, another repo or another screen.
- **If it can't start yet**, the line has the reason instead of a number: "Queued “Doc survey” for my-app. It waits: 2 results
  in my-app wait for your review."
- **"Undo"** removes the task, as "Remove" does. If it started meanwhile, the line says "“Doc survey” runs in my-app now, so it
  can't be taken back. You can pause it there."
- **If it is refused**, the reason stands there instead, and nothing is queued.
- **A file that breaks a rule** has no button. Under the buttons it says "1 more can't be used", with its name and why.

### The files

One file for each. The examples are in the repo, in `ready-made/`, and yours are in `local/ready-made/`. Both folders are read, and yours
wins for a file name that is in both. In this step you write and change yours by hand.

```toml
name = "Dependency check"                  # at most 40 characters, with a letter a-z or a digit in it
gives = "One PR with the safe updates"     # optional, at most 60
type = "custom"                            # or research, or spec
task = """
Check what this repo depends on, and open one PR with the updates that are safe.
…"""
sources = []                               # optional

[orchestrator]                             # optional, and so is each of the two
effort = "medium"
```

The rules are those of `core/taskfile.py`, plus the limits above, and `task` can't be empty. An unknown field breaks a rule too.

### The task it queues

An ordinary task, with the text copied and one more field: `ready_made = "dependency-check"`, which is the file's name.

- **Its id** is `<repo>-<name>-<day>`, so the page shows "Dependency check 31 dec". A second one that day gets "-2", which the page shows as
  "Dependency check 31 dec 2". If it gets too long, the name is cut and not the day.
- **"Last ran"** is the day of the latest result with this `ready_made` and this repo.
- Editing the queued task keeps the field. Its screen says "Made from: Dependency check", last of its facts.

### The commands and the queue skill

- `autopilot.py ready-made` lists them, with what is wrong with one that can't be used.
- `autopilot.py add --repo my-app --ready-made dependency-check` queues one. It takes `--after`, `--stack`, `--no-stack`, `--model` and
  `--effort` too. With `--id`, `--type`, `--task` or `--source` it is refused, as those come from the file. So `--id` is needed only without it.
- The queue skill gets one step: if what the user asks for is in that list, use it and say so.

## How it is built

- **A new `core/readymade.py`** reads the two folders and gives each one's fields or its problem, and where it is for a repo.
- **`tasks.add()` queues it**, from the command and from the page. Looking for one that is there and writing the file happen under one lock,
  through `store.alone`. Only a ready-made one takes that lock: `decisions.hand_over()` calls `add()` while it holds another. It refuses while one is in the queue, or has a result that waits for the owner.
- **What waits is known without GitHub**, by the same reading as `/queue`, where a PR is as it was last seen. One that was merged on GitHub says "Review" until its
  task is opened, which the button does.
- **The page sends `ready_made` and `repo` to `/add`**, not the text, so a tab that was open for long can't queue an old one. `add_task()` in
  `page/actions.py` takes that form too. The name has to be one in the list, so `../x` is refused.
- **`/queue` gets the list**, with where each is for each repo.
- **The field has to get through each of these**, as `task_type` does:
  - the known fields, `load_tasks()` and `write_task()` in `core/taskfile.py`. The last two have a fixed list of keys
  - `pick()` in `core/tasks.py`, which hands a run a fixed list of keys, for the task and for each task of a group
  - the claim in `core/worker.py`, and for a group a map beside `types`, which `history.of_group()` reads for each task's own result
  - the result of a run that was cut off: `tidy()` in `core/worker.py` copies a fixed list of keys
  - a follow-up, whose result takes the place of the task's own
- **An update meets the old version still running.** An old `watch` calls `ready_made` an unknown field and lets the task wait until it has started again. An
  old page server gives no list in `/queue` and can't take the press. So without that list, the panel isn't shown.
- **The Origin that every press needs** stops other websites and a plain `curl`. It doesn't stop a worker that sends the header or writes the file, which
  is so for the queue today too.
- **`docs/how-it-works.md`** gets the files, the command and the field in the ledger.

## The examples

All three are `custom`: none makes a document worth keeping on `main`. They are used as they stand here.

**Dependency check.** "One PR with the safe updates". Your default model, medium effort.

```
Check what this repo depends on, and open one PR with the updates that are safe.

Look at known security problems, at packages that are out of date, and at the versions its workflows and images use. For security problems use GitHub's Dependabot alerts if gh can read them, else the package manager's own audit. Say which one you used.
Put in the PR: each security fix, and the minor and patch updates, as long as no check fails that passed before. Leave out a version that is less than 3 days old, unless it fixes a security problem. Leave major updates out too, also when one is the only fix for a security problem. Name each in `noticed` with what it would break here, those fixes first.
Leave Dependabot's own PRs as they are. Name the ones that this PR makes unnecessary.
If there is nothing to update, open no PR and say what you checked.
```

**Doc survey.** "One PR that corrects the docs". Your default model, medium effort.

```
Compare this repo's docs with its code, and correct the docs that are wrong, in one PR.

Docs are the README, the guides for people and agents, and help texts. Look for statements that the code contradicts, facts that are written in more than one place and disagree, and paths, links and commands that no longer work. Check a command by reading the code. Don't run it to test it, unless it only reads.
Leave dated records alone, such as specs, decisions, research and changelogs: they say what was true then. A list that leaves something out is wrong only if it claims to be complete.
Change docs only, and only what the code proves. Don't restyle, and add no new docs. A mistake in the code goes in `noticed`, and so does a case where you can't tell which side is right.
If nothing is wrong, open no PR and say what you compared.
```

**Stale branches.** "A list. Deletes nothing". Sonnet, medium effort.

```
Find the branches of this repo that can go, on this Mac and on GitHub. Delete nothing, change nothing and open no PR: the answer is your report.

Ask GitHub itself which branches and PRs it has. What this Mac remembers of them may be old.
A branch can go when its PR was merged into main and it has no commit that came after, or when it has no commit that isn't on main. Git doesn't see a squashed branch as merged, so compare it with the last commit of its PR.
A branch stays when it has work that is neither on main nor in a merged PR, when its worktree has files that aren't committed or a session at work in it, or when it has no PR and was made less than 7 days ago, which is not the date of its last commit. Files that git ignores count too, unless they are caches.
A reason to stay wins over a reason to go. A branch of a worktree that autopilot made (worktree-...) also stays while it is less than 7 days old, with or without commits.
Leave out main, the branch you work on, protected branches, any branch that an open PR comes from or goes into, and any that a workflow, a deployment or the docs name, such as production.
Say in `built` how many can go and how many stay. Name in `noticed` each one that stays, with what is on it. Give in `left` one command for this Mac and one for GitHub that remove the ones that can go, worktrees first. Each command names the commit that you saw and removes nothing if the branch has moved since, and none forces the removal of a worktree. A branch that a worktree still has checked out is not removed either, so a worktree that could not be removed keeps its branch. Leave out a command that has nothing to remove.
```

## Acceptance checks

With the tests' stand-ins and a temporary `AUTOPILOT_HOME`:

- [ ] Given no `local/ready-made/`, then the three examples are listed and nothing is written. Given a file of yours named `doc-survey.toml`, then yours is
      used, and the other two examples are still listed.
- [ ] Given a press, then one task file holds the text, the type, the model, the effort and `ready_made`, and the claim and the result hold `ready_made` too.
- [ ] Given a ready-made task that is edited, then its file still has `ready_made`.
- [ ] Given one that ran in a group, one whose run was cut off, and one that got changes sent, then the latest result of each has `ready_made`.
- [ ] Given one in a group that is next, then its button opens the group, and a second press of it doesn't queue another.
- [ ] Given two results in the repo that wait for review, where that is the limit, then a press queues it, and the line says what it waits for.
- [ ] Given two presses at the same moment, or a press and the command, then one task is queued.
- [ ] Given one that is queued, stuck, running, or done and waiting for you, then its button opens it for that repo and queues for another one. After
      "Got it", a merge or a close it queues again, and says when it last ran.
- [ ] Given "Undo" before it started, then the queue is as before. Given "Undo" after, then the task runs on and the page says why.
- [ ] Given no repo chosen, then a press queues nothing, and the focus is on the choice.
- [ ] Given a file with the type `build`, one with an unknown field and one with no text, then none can be queued, the panel and the command say why, and the others work.
- [ ] Given `ready_made` as `../x`, or a name that isn't in the list, then `/add` and the command refuse it.
- [ ] Given `--ready-made` with `--task` or `--type`, then it is refused.
- [ ] Given a name of 40 characters, a long repo name and a second one that day, then the task's name still has the day, and "-2".
- [ ] Given a model that the repo doesn't allow, or a source that the repo doesn't have, then nothing is queued and the reason shows.
- [ ] Given a `/queue` without the list, then the overview is as before, without the panel.
- [ ] The rule tests check that each example follows the rules.
- [ ] Every button of the panel works by keyboard alone.
- [ ] Each state of "The overview" in the mockup but "All removed", without what the next spec adds, as `tests/shots.py` takes it: nothing sticks out, and nothing is told by colour alone. A refresh of the page
      moves neither the focus nor the repo.

**Verify with:** `python3 tests/test_autopilot.py ReadyMade Queue Groups Rules`, where `ReadyMade` is a new group, and the changed tests in `Page` by name. Then
`python3 tests/shots.py '' '#queue'`, and the full run in CI. `tests/shots.py` needs a ready-made task that ran and one that waits.
Check the presses, the focus and the keyboard with its `--js`. It has two repos, so none is chosen at first.

**Left to the owner:** each example once with the real Claude, after the merge. A worker can't do that, so the PR says it wasn't done.

## Out of scope

Changing them on the page, which is the next spec. Schedules. One for some repos only. One press for several repos. Fields to fill in at the press. Your own
order for the buttons.

## Decided already

By the owner: presets on the page, where one click queues one for a chosen repo. A few examples come with it, you can add your own, and there are no schedules yet.
The panel is on the overview, also once the menu has an entry.

## Agent may decide

Names in the code, and small changes in wording outside the examples.

## What was tried

On 31 December 2026, by Sonnet at medium effort, told to change nothing:

| Tried | What happened |
|---|---|
| "Stale branches", 74 seconds | The text now says what makes a branch stay, and to ask GitHub itself |
| "Doc survey", 79 seconds | The text now says that help texts are docs, and that no command may change anything |
| "Dependency check" | Not tried, for lack of a repo with packages. Where alerts are off, `gh` says so, and the text has a second way |

None of the texts was tried again after these changes, nor "Stale branches" after its rules on moved branches and on autopilot's own worktrees.
