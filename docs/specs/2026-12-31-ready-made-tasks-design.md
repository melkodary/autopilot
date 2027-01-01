# Ready-made tasks

**Status:** draft, written by a worker on 31 December 2026. Not approved and not built.

On 1 January 2027 the owner chose [the console](2027-01-01-console-design.md) as the page's look. Open the
[mockups](mockups/2027-01-01-ready-made-tasks-console.html) in that look in a browser. The yellow bar switches between the
screens, their states, and dark and light. Queueing, "Undo", adding, editing and removing really work there. They are the
reference for the look and for where each part stands, and this spec for the behaviour. The rest of the page in them is
only there to show the place, and its state "Buttons in every state" has made-up names. The
[first mockups](mockups/2026-12-31-ready-made-tasks.html) show the page as it was before, and aren't a reference any more.

It needs phase 1 of [task types](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-task-types-design.md), which is built. So a check that finds nothing has no PR, and waits
under "Needs you" as "To read" until you press "Got it".

## Assumed, for you to check

These were open. Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | One press queues at once, for the repo that is chosen above the buttons. The page remembers that repo. "Undo" takes the task back until it starts | You asked for one click. The line after it names the repo, so a wrong one is noticed | Each press asks for the repo. Two clicks, and no wrong repo |
| 2 | "Stale branches" only lists what can go, with the commands to remove it. It deletes nothing | Work that was only on this Mac is hard to get back, and a worktree can hold some that was never committed | Its text says to delete the safe ones. No code changes |
| 3 | "Doc survey" corrects the docs in a PR, instead of only reporting | A report would be one more document to act on, and the PR shows each correction | Its text asks for a report, or its type becomes `research` and it adds a file |
| 4 | "Dependency check" makes one PR with the security fixes and the minor and patch updates. Major ones are only named. It leaves Dependabot's own PRs alone | One PR to check instead of many. Dependabot closes its own once the update is on `main` | Another text, such as "Only tell me" or "Go through Dependabot's PRs" |
| 5 | Only `research`, `spec` and `custom` can be ready-made | A build needs a spec and a review needs a PR, and those differ each time | The button for those two opens the form. One more kind of button |
| 6 | One at a time for each repo: until the last one is done and you dealt with it, its button opens that task | Two dependency checks at once would make two PRs with the same changes | The button always queues, and you may get doubles |
| 7 | An example that you edit is yours from then on. A better text in a later version doesn't reach that one | Else an update would change your words | The page says when the example is newer than yours. One more line on its screen |
| 8 | Each works for every repo | Nothing to set up. What fits only one repo can say so in its name | A field `repos`, and the panel hides the others |
| 9 | The panel is on the overview only, last in its main part. Its buttons are a grid, two beside each other on a phone | It is where the first mockups had it, and a grid stays short with many of them | It is on the queue too, or a row for each, as in the other panels |
| 10 | The menu gets no entry. `#ready` and its forms mark "Overview", and the trail says "Overview", then "Ready-made tasks" | You get there from the overview's panel | An entry "Ready-made" in the menu |
| 11 | Beside the list are "Quick controls" and "Room to run", as beside the queue. Beside its forms are the ready-made tasks, with the open one marked | The side holds what belongs to what is open, and "Your default" is set in the quick controls | Another choice of panels, such as "Next" |
| 12 | On the list, "Queue" is a plain button, and only "New ready-made task" is green | A green button in every row is loud | "Queue" is green too |
| 13 | The form is like "Add a task", with the type's cards at the top. Model and effort show without unfolding | There are only those two to fold away | They are in a folded section, as on "Add a task" |
| 14 | "Keep this as a ready-made task" is on its own line under the buttons of "Add a task". "Made from" is the last of the facts on a task's screen | Neither is used often | Another place in the same screens |

## Why

Your words: "sometimes I just want to launch a dependabot check or something. would be nice if there is like pre-built
custom tasks that I can click it gets queued."

Today that takes the form or a chat, and the same words written again. Good words also matter more here than for a one-off
task, since they are used again and again: see [what the trials changed](#what-was-looked-at).

## Behaviour

### On the overview

A panel "Ready-made" in the main part, under "Needs you" and "Next", with a button for each, in the order of their names.
There is no limit: remove what you don't use.

- **The repo** is chosen in the panel's head. This browser remembers it. The first time none is chosen, unless you have
  only one. A press then queues nothing, says "Choose a repo first." and goes to that choice.
- **Under each name** is what it gives you, or for this repo when it last ran, or where it is now:

| For this repo | The button says | A press |
|---|---|---|
| Never ran | What you get, such as "One PR with the safe updates" | Queues it |
| Ran, and you merged it, closed it or pressed "Got it" | "Last ran 3 Dec" | Queues it |
| In the queue | "Next, number 3", "Waiting" or "Paused" | Opens that task |
| Runs | "Running" | Opens that task |
| Needs you | The page's own word for it: "Review", "To read", "Question", "Failed" and so on | Opens that task |

- **After a press**, a line under the buttons says "Queued “Doc survey” for my-app. It is number 3 in line.", with "Undo"
  and "Open it". The focus goes to "Undo". The line stays until the next press, another repo or another screen.
- **If it can't start yet**, that line gives the reason instead of a number: "Queued “Doc survey” for my-app. It waits: 2 results
  in my-app wait for your review." That holds for any task there, also one that makes no PR. The button says "Waiting".
- **"Undo"** removes the task, as "Remove" does, and the button is as before.
- **It may start within seconds**, if you count as away and your usage allows it. Then the line says "“Doc survey” runs in
  my-app now, so it can't be taken back. You can pause it there."
- **If it is refused**, the reason stands there instead and nothing is queued. For example, a repo's guide may not let the
  chosen model work on it.
- **It waits its turn** like any other task: behind the ones you put in order. If it ends in a PR, that counts for the two
  results that may wait for your review.

### The screen "Ready-made tasks"

"Change them" opens it, at `#ready`. It lists each one with its type, what you get, its model and effort, and:

- **"Queue"**, or where it is now, as on the overview.
- **"Adjust first"** opens "Add a task" with everything filled in, for this one time. What comes out is an ordinary task without `ready_made`. So
  assumption 6 doesn't hold it back, and "Last ran" doesn't count it. If a new task is being written there already, the page asks which to keep.
- **Edit**, at `#ready/<name>`, and **Remove**, which asks first. Tasks that are queued already keep the text they got.
- **"New ready-made task"**, at `#ready/new`. The form has the name, what you get, the type, the text, the sources, the model
  and the effort. "Your default" follows your settings.
- **"Put back 2 examples you removed"**, only when you removed some. They come back as you left them.

"Add a task" gets one link at its end, "Keep this as a ready-made task". It opens the form for a new one with what is
typed. A build or a review becomes `custom` there. That doesn't queue the task itself.

What is typed in these forms stays until you save or discard it, as in the others. If the file was changed elsewhere
meanwhile, saving is refused and says so.

### The files

One file for each, in `local/ready-made/`, such as `dependency-check.toml`:

```toml
name = "Dependency check"                  # at most 40 characters
gives = "One PR with the safe updates"     # optional, at most 60
type = "custom"                            # or research, or spec
task = """
Check what this repo depends on, and open one PR with the updates that are safe.
…"""
sources = []                               # optional

[orchestrator]                             # optional, and so is each of the two
effort = "medium"
```

- **The examples** are in the repo, in `ready-made/`. Both folders are read, and yours wins for a name that is in both. So editing
  an example writes your own copy, and the others follow the updates.
- **The rules** are those of `taskfile.py`, plus: only the three types, and `task` can't be empty. One that breaks a rule has
  no button on the overview, only "1 more can't be used". The list says why, with "Open the file".
- **The file's name** stays when you change the name, so "Last ran" stays right. A new one gets it from its name, with "-2"
  if that is taken; `new` is taken, because of the address. Removing one moves it to `local/ready-made/removed/`,
  or copies it there if it is an example. An example whose name is in there isn't shown, until you put it back or have one of
  your own by that name.

### The task it queues

It is an ordinary task file, with the text copied and one more field, `ready_made = "dependency-check"`. The ledger gets it
too, in each claim and result, as with `type`.

- **Its name** is the name with the day: "Dependency check 31 dec". A second one that day gets "-2". If a long repo name
  makes it too long, the name is cut and not the day.
- **"Last ran"** is the day of the latest result with this `ready_made` and this repo.
- Editing the queued task keeps the field. Its screen says "Made from: Dependency check".

### The commands and the queue skill

- `autopilot.py ready-made` lists them.
- `autopilot.py add --repo my-app --ready-made dependency-check` queues one. It takes `--after`, `--stack`, `--model` and
  `--effort` too. With `--id`, `--type`, `--task` or `--source` it is refused, since those come from the file.
- It refuses when one for that repo is in the queue. The page uses the same command, so that holds in both. The rest of
  assumption 6, a result that waits for you, only the page checks: finding out asks GitHub, which takes seconds.
- The queue skill gets one step: if what the user asks for is in that list, use it and say so.

## The examples

Two of the texts below were changed after a [trial](#what-was-looked-at). All three are `custom`: none makes a document worth
keeping on `main`. "Accessibility check" in the mockup shows one that you added.

**Dependency check.** One PR with the safe updates. Your default model, medium effort.

```
Check what this repo depends on, and open one PR with the updates that are safe.

Look at known security problems, at packages that are out of date, and at the versions its workflows and images use. For security problems use GitHub's Dependabot alerts if gh can read them, else the package manager's own audit. Say which one you used.
Put in the PR: each security fix, and the minor and patch updates, as long as no check fails that passed before. Leave out a version that is less than 3 days old, unless it fixes a security problem. Leave major updates out too, also when one is the only fix for a security problem. Name each in `noticed` with what it would break here, those fixes first.
Leave Dependabot's own PRs as they are. Name the ones that this PR makes unnecessary.
If there is nothing to update, open no PR and say what you checked.
```

**Doc survey.** One PR that corrects the docs. Your default model, medium effort.

```
Compare this repo's docs with its code, and correct the docs that are wrong, in one PR.

Docs are the README, the guides for people and agents, and help texts. Look for statements that the code contradicts, facts that are written in more than one place and disagree, and paths, links and commands that no longer work. Check a command by reading the code. Don't run it to test it, unless it only reads.
Leave dated records alone, such as specs, decisions, research and changelogs: they say what was true then. A list that leaves something out is wrong only if it claims to be complete.
Change docs only, and only what the code proves. Don't restyle, and add no new docs. A mistake in the code goes in `noticed`, and so does a case where you can't tell which side is right.
If nothing is wrong, open no PR and say what you compared.
```

**Stale branches.** A list. Deletes nothing. Sonnet, medium effort.

```
Find the branches of this repo that can go, on this Mac and on GitHub. Delete nothing, change nothing and open no PR: the answer is your report.

Ask GitHub itself which branches and PRs it has. What this Mac remembers of them may be old.
A branch can go when its PR was merged into main and it has no commit that came after, or when it has no commit that isn't on main. Git doesn't see a squashed branch as merged, so compare it with the last commit of its PR.
A branch stays when it has work that is nowhere else, when its worktree has files that aren't committed or a session at work in it, or when it has no PR and is less than 7 days old. Files that git ignores count too, unless they are caches.
Leave out main, the branch you work on, protected branches, any branch that an open PR comes from or goes into, and any that a workflow, a deployment or the docs name, such as production.
Say in `built` how many can go and how many stay. Name in `noticed` each one that stays, with what is on it. Give in `left` one command for this Mac and one for GitHub that remove the ones that can go, worktrees first. Leave out a command that has nothing to remove.
```

## Acceptance checks

With the tests' stand-ins and a temporary `AUTOPILOT_HOME`:

- [ ] Given no `local/ready-made/`, then the three examples are listed and nothing is written. Given one edit or a file of your
      own, then the folder holds only that one, and the examples are still listed. Given a removed example, then it stays away
      after an update, until it is put back.
- [ ] Given a press, then one task file holds the text, the type, the model, the effort and `ready_made`, and the claim and
      the result hold `ready_made` too.
- [ ] Given two results in the repo that wait for review, then a press queues it and the line says what it waits for.
- [ ] Given two presses at the same moment, or a press and the command, then one task is queued.
- [ ] Given one in the queue, stuck, running, or done and waiting for you, then its button opens it for that repo and queues
      for another one. After a merge, a close or "Got it" it queues again and says when it last ran.
- [ ] Given "Undo" before it started, then the queue is as before. Given "Undo" after it started, then the task runs on and
      the page says why.
- [ ] Given a file with type `build`, an unknown field or no text, then it can't be queued, the list says why, and the others
      work.
- [ ] Given a model that the repo doesn't allow, or a source that the repo doesn't have, then nothing is queued and the reason
      shows.
- [ ] Given `/ready-made` or a press sent without an `Origin`, as a worker's `curl` would, then it is refused.
- [ ] Given "Adjust first" with a changed text, then the queued task has it, and the ready-made one is as it was.
- [ ] The rule tests check that each example follows the rules.
- [ ] In a browser: every screen and state of the mockup, by mouse and by keyboard only, at 375, 1000 and 1280 px, dark and
      light. A refresh of the page moves neither the focus nor the repo.
- [ ] By hand, with the real Claude on a throwaway repo: each example once, and once where there is nothing to do.

**Verify with:** `python3 tests/test_autopilot.py`, then the browser and the real runs by hand.

## Phases

1. **Queueing them**: the files, the examples, the commands, `ready_made` in the ledger, the panel with "Undo", the skill and
   the docs. "Change them" isn't there yet. Your own are files that you write.
2. **Changing them on the page**: the screen, its forms, "Adjust first" and "Keep this as a ready-made task".

Phase 1 gives you the one click, and is useful alone.

## Later: on a schedule

Left out, as you said. It would take about one more PR, because most parts are there by then:

- **What to run when**: a list of ready-made task, repo and interval, with a choice for it on the screen.
- **Something that looks**: `watch` already looks every 5 seconds. It would queue what is due through the same `add`. It has to
  keep when it last did. "Last ran" isn't enough: one that you remove before it ran would come back at once. It works only
  while autopilot is on.
- **A rule for missed days**: queue it once, however many were missed. Claude's desktop app does the same.
- **No pile**: assumption 6 covers most of it. `watch` would also have to check for a result that waits for you.
- **Less noise**: a check that finds nothing each week shouldn't wait under "Needs you" each week. The worker would have to
  say "nothing found" in a field of its report.
- **Whose turn it is**: after everything you queued yourself, or it uses the plan before your own tasks do.
- **A changed promise**: today only you decide to queue. The queue skill says so.

With phase 1, a line in `cron` that runs the `add` command already does the basics.

## Out of scope

Schedules. Ready-made tasks for one repo only. One press for several repos at once. Fields to fill in at the press. Sharing
them with others. Suggesting them. Making one from a finished task. Your own order for the buttons.

## Decided already

By the owner, as a leaning: presets on the page, where one click queues one for a chosen repo; a few examples come with it;
you can add your own; no schedules yet.

From how the code works:

- **Pressing sends `ready_made` and `repo` to `/add`**, and the server reads the file. If the page sent the text, a tab that
  was open for long could queue an old one.
- **Saving, removing and putting back** is one new address, `/ready-made`. It and a press need an `Origin`, as merging does:
  these texts become orders to later workers, so a worker must not change them with `curl`. A worker can still write the
  file. That is the same as for the queue today.
- **Two presses at once**: looking for one in the queue and writing the task happen under one lock, `local/ready-made.lock`.
- **`/queue` gets the list**, with where each is for each repo. That comes from what it works out already.
- **An update meets the old version still running.** An old `watch` calls `ready_made` an unknown field and lets the task wait
  until it has started again, some seconds later.
- **With the other drafts**: in a [group](2026-12-31-group-tasks-design.md) or
  [next to another task](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-run-alongside-design.md), it is a task like any other.

## Agent may decide

Wording outside the examples, the names of functions, and how the panel's parts are split over the scripts.

## Needs

Nothing new. For security problems, the dependency check is better where Dependabot alerts are switched on in the repo's
settings on GitHub.

## What was looked at

- **Trials of two examples**, by Sonnet at medium effort, told to change nothing. They were agents of the session that wrote
  this, not real autopilot tasks. The texts were changed after them and after a review, and the new ones were not tried again:
  - *Stale branches* took 74 seconds. The text now says what makes a branch stay, that GitHub itself has to be asked since a
    checkout may list branches that are gone there, and that ignored files count.
  - *Doc survey* took 79 seconds. The text now says that help texts are docs, that a list may be incomplete, and that no
    command may change anything.
  - *Dependency check* was not tried, for lack of a repo with packages. Where alerts are off, `gh` answers "Dependabot alerts
    are disabled for this repository". So the text has a second way.
- **Dependabot**, from GitHub's documentation, read on 31 December 2026:
  - It [closes its PR](https://docs.github.com/en/code-security/dependabot/troubleshooting-dependabot/troubleshooting-dependabot-errors)
    once the update is on the default branch, with rare exceptions.
  - It [stops rebasing a PR](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/managing-pull-requests-for-dependency-updates)
    that somebody else pushed to. So the check makes its own PR.
  - It [waits 3 days](https://docs.github.com/en/code-security/dependabot/working-with-dependabot/dependabot-options-reference)
    with a new version, but not with a security fix. The check does the same. Dependabot can also run on a schedule and
    group its updates, so for only that you may not need autopilot.
  - Reading [its alerts](https://docs.github.com/en/rest/dependabot/alerts) needs the scope `security_events`, or
    `public_repo` for a public repo.
- **Other tools**, from search summaries of their documentation, not tried:
  - [Claude's desktop app](https://code.claude.com/docs/en/desktop-scheduled-tasks) can keep a task that runs only when you
    press "Run now", and makes up for missed runs with one.
  - [Devin](https://docs.devin.ai/product-guides/creating-playbooks) has playbooks, which are reusable prompts, and is moving
    them to skills. Its [automation templates](https://docs.devin.ai/automation-templates/index) are ready-made and take a
    few clicks.
  - [Jules](https://jules.google/docs/scheduled-tasks/) has scheduled tasks for upkeep, and
    [suggests tasks](https://jules.google/docs/suggested-tasks/) from what it finds in the code.
