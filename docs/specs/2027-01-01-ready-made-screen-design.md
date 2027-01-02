# The screen for ready-made tasks

**Status:** draft of 1 January 2027, not approved and not built. Open the [mockup](mockups/2027-01-01-ready-made-tasks-console.html) in a
browser: its screens "Ready-made tasks", "A new one", "Edit one" and "Add a task" are this spec, and so are the
menu and the overview's state "All removed". All tasks in it are invented. It is the
reference for the look and the place of each part. Where the two differ, this spec is right.

[Ready-made tasks, in one click](https://github.com/melkodary/autopilot/blob/7150efa24e18bb5abf1b2db0ce4642c0f2363573/docs/specs/2026-12-31-ready-made-tasks-design.md) has to be merged first, in the PR that
deleted that spec. It has the panel on the overview, the files and the command. There you change a ready-made task by editing its file. This adds a screen for it.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `opus` | `medium` | The page writes and moves files by a name it is sent, and the new forms share `form.js` with "Add a task", where typed text can get lost |
| All of it | Review: names that lead out of the folder, a file that changed meanwhile, and typed text that is lost | `opus` | `medium` | These texts become orders to later workers, and lost text isn't seen in a screenshot |

## Assumed, for you to check

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | An example that you edit is yours from then on. A better text in a later version doesn't reach it | Else an update would change your words | The page says when the example is newer than yours |
| 2 | Removing keeps the file, in `local/ready-made/removed/` | A text you wrote is hard to get back | It is deleted |
| 3 | The menu's entry has no number | How many you have says nothing about what to do | It has their number |
| 4 | Beside the list are "Quick controls" and "Room to run". Beside the forms are the ready-made tasks, with the open one marked | The side holds what belongs to what is open | Another choice of panels |
| 5 | On the list, "Queue" is a plain button, and only "New ready-made task" is green | A green button in every row is loud | "Queue" is green too |

## What it does

### The list

"Ready-made" in the menu opens it, right after "Queue", and so does "Change them" on the overview's panel. It is at `/ready`, and its forms mark
that entry too. The repo is chosen in its head, and is the same choice as on the overview. Each row has the name, the type, what you get, the model and effort, when it last ran, and:

- **"Queue"**, or where it is now, as on the overview. The line after a press is the same one, with "Undo".
- **"Adjust first"**, which opens "Add a task" with everything filled in, for this one time. What comes out is an ordinary task without `ready_made`, so "Last
  ran" doesn't count it. If another filled-in task is being written there, the page asks which to keep, as it does today. It has an address of its own, not one under
  `/add/<id>`, which is for changes to a task.
- **Edit**, at `/ready/<name>`.
- **Remove**, which asks first. Tasks that are queued already keep the text they got.

Under the list are **"New ready-made task"**, at `/ready/new`, and **"Put back 2 examples you removed"**, only when you removed some. They come back as you left them.
With all of them removed, the overview's panel says so and keeps "Change them", as in the mockup.
A file that can't be used has a row with the reason and "Open the file".

### The forms

- They have the name, what you get, the type, the text, the sources, the model and the effort. "Your default" follows your settings.
- What is typed stays until you save or discard it, as in the others. If the file was changed elsewhere meanwhile, saving is refused, says so, and keeps what you typed.
- **"Keep this as a ready-made task"** is on a line of its own under the buttons of "Add a task". It opens the form for a new one with what is typed there. A
  build or a review becomes `custom`, and the model and effort are "Your default" unless they were changed there. If another new one is half written, the page asks which to keep. That doesn't queue the task, and what was typed in "Add a task" stays there.

## How it is built

- **`/ready-made`** is one new address in `page/actions.py`, for saving, removing, putting back and opening the file. It is refused without an `Origin`, as all presses are.
- **A name that is sent has to be one in the list**, or for a new one is made from its name with `tasks.slug()`. So nothing outside the folders is written, moved or opened.
- **The file's name stays** when you change the name, so "Last ran" stays right. A new one gets "-2" if its name is taken, also by one in `removed/`. `new` counts as taken, because of the address.
- **Editing an example** writes your copy to `local/ready-made/`. The one in the repo is never changed, as the checkout may be the live one.
- **Removing** moves your file to `removed/`, or copies the example there. It never overwrites one that is there: the older one gets the date in its name, as `put_out()` in `core/tasks.py` does. An example whose file name is in there isn't shown, in the panel and the command too, until you put
  it back or have one of your own by that name.
- **Putting back** a copy that equals the example deletes the copy, so the example goes on following updates.
- **Whether a file changed meanwhile** is told by `stamp()`, as in `edit_task()`.
- **The menu** is in `page/src/shell/Menu.tsx`: a place `ready`, with a new icon that isn't the one of the type `custom`. Without the list in `/queue`, as from an older server, it isn't there.
- **`docs/how-it-works.md`** gets the screen and `removed/`.

## Acceptance checks

With the tests' stand-ins and a temporary `AUTOPILOT_HOME`:

- [ ] Given the menu, then "Ready-made" is between "Queue" and "Ideas", and is marked at `/ready`, `/ready/new` and `/ready/doc-survey`.
- [ ] Given an example that you edit and save, then `local/ready-made/` has only that one, the file in the repo is as it was, and a press queues your text.
- [ ] Given "Doc survey" with a new name, then its file is still `doc-survey.toml`, and "Last ran" is as before.
- [ ] Given a new one called "New" and a second "Doc survey", then their files are `new-2.toml` and `doc-survey-2.toml`.
- [ ] Given a removed example, then the list, the panel and `autopilot.py ready-made` don't have it, also after the page started again. Put back, it has the text it had.
- [ ] Given an example that was removed unedited and put back, then `local/ready-made/` has no copy of it.
- [ ] Given a removed "Doc survey" and then a new one with that name, then the new file is `doc-survey-2.toml`. Given the same one removed, put back, changed and removed again, then
      no text in `removed/` was overwritten.
- [ ] Given a half-written new one, when "Keep this as a ready-made task" is pressed, then the page asks, and "Cancel" leaves it as it was.
- [ ] Given all of them removed, then the overview's panel says so, and "Change them" still works.
- [ ] Given a file that changed after the form was opened, then saving is refused, the file is as it was, and what you typed is still there.
- [ ] Given `/ready-made` with the name `../x`, or without an `Origin`, then it is refused, and no file is written, moved or opened.
- [ ] Given "Adjust first" with a changed text, then the queued task has it and no `ready_made`, and the ready-made one is as it was.
- [ ] Given "Keep this as a ready-made task" on a half-written build, then the form has its text and the type `custom`, and "Add a task" still has what was typed.
- [ ] Given another repo chosen on the list, then the overview has the same one.
- [ ] Every button and field works by keyboard alone.
- [ ] Each of these screens and states of the mockup, as `tests/shots.py` takes it: nothing sticks out, and nothing is told by colour alone. A refresh moves neither the
      focus nor what is typed.

**Verify with:** `python3 tests/test_autopilot.py ReadyMade Rules` and the changed tests in `Page` by name. Then `python3 tests/shots.py /ready /ready/new /ready/doc-survey /add`, and the full
run in CI. Check the presses, the focus and the keyboard with `--js`.

## Out of scope

Schedules. Sharing them with others. Suggesting them. Making one from a finished task.

## Decided already

By the owner: you can add your own. The screen has an entry in the menu, called "Ready-made", and the panel on the overview stays.

## Agent may decide

Names in the code, the exact icon, and small changes in wording.
