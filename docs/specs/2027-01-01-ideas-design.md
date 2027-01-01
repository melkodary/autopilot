# Ideas: every spec that isn't built yet

**Status:** the owner asked for this on 1 January 2027 and chose what it lists: every spec file, not only
the results of autopilot's own tasks. It is built, the same day, with the six assumptions as written: see
[Decided while building](#decided-while-building). Open the [mockups](mockups/2027-01-01-ideas.html) in a
browser: the screen, and the overview with what is new on it. The mockups are the reference for the look,
and this spec for the behaviour.

It is built on two others: [task types](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-task-types-design.md), for the type `build` and the
step after a merge, and [the console](2027-01-01-console-design.md), for the menu and the look.

## Assumed, for you to check

Riskiest first. The last column says what changes if you disagree.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | "Build this" on a draft approves it. There is no separate "Approve" | Approving on the page would have to change a file on `main`. The build's PR can say it instead | Drafts only have "Read it", and you approve them by editing the file |
| 2 | A spec's state is read from its status line, and from the queue when it has none | This repo's specs say "draft", "not built" or "built" in their first lines. Other repos may say nothing | Only the queue counts, and a spec whose phase 2 isn't built looks built |
| 3 | Specs are the `.md` files in `docs/specs/`, and research the ones in `docs/research/`, in every repo. A repo can name other folders in `config.json` | That is where they are in the repos so far | Another default, or a folder per repo on the settings screen |
| 4 | A file no task produced is built as one task. Phases are only known for a result of a spec task | Autopilot would have to guess phases from prose | The page reads headings that start with "Phase" |
| 5 | "Not now" hides an entry for 14 days | Long enough to be quiet, short enough to come back | Another number, or a choice of three |
| 6 | An entry's age counts from the last commit that changed its file | It is the one date every file has | From when it first got on `main` |

## Why

A finished spec is easy to forget. Its task is done, its PR is merged, and nothing on the page says that
nobody built it. Task types keeps a merged result in sight, but only a result of a typed task. A spec
written in a session, or before types existed, has no such result.

## Behaviour

### What is listed

Every spec and research file on `main`, in every repo of the config, that isn't built and that you didn't
leave. A file is in one of these states, by the first rule that fits:

| State | When |
|---|---|
| Left | You pressed "Leave it" on it |
| On its way | A task that has the file as a source is queued, runs, is paused, or has a result that waits for you |
| To approve | Its status line says "draft" or "not approved" |
| Ready to build | Its status line says "not built", or it has no status line and no finished build has it as a source |
| Built | Anything else |

A research file has two states of its own in place of the last three: "Ready to spec" until a spec task
has had it as a source, then built.

- The status line is the first line in the file's first 15 that starts with `**Status:**` or `Status:`.
  Capitals don't matter. "Not built" wins over "built", so "phases 1 and 2 were built, phase 3 is not
  built" is ready to build.
- An entry for a result that task types also offers is one entry, not two. It shows that result's phases
  and corrections, and its button does what that spec's panel does.
- A file that is added, changed or removed on `main` shows so the next time the repos are read.

### The screen, at `#ideas`

- **Groups**, in this order: Ready to build, To approve, Ready to spec. A group with nothing in it is
  left out. With nothing at all: "Nothing waits. Every spec on main is built, on its way, or left."
- **A row** has the file's title, which is its first heading, one line from the file, its type tag, its
  repo and how long it has waited. Over 7 days, the age is amber. The line is the status line when there
  is one, else the first sentence after the title.
- **Unfolded**, a row shows the file's path, what is known of its phases, and its buttons:
  - **"Build this"** or **"Spec this"** queues a task of that type with the file as its only source,
    your default model and effort, and the text task types writes for it. It asks nothing, since a queued
    task can be removed. For a draft, the text also says "The owner approved this draft on" and the date,
    so the build's PR updates the status line. The row then moves to "On its way".
  - **"Read it"** opens the file on GitHub in a new tab.
  - **"Not now"** moves it under "Not now" for 14 days. "Bring it back" undoes that.
  - **"Leave it"** moves it under "Built or left". "Bring it back" undoes that too.
- **Repo buttons** show one repo, as on the queue, once more than one repo has an entry.
- **Two folded lines** under the groups: "Not now", with when the first one comes back, and "Built or
  left", with a count. Unfolded, each lists its files.
- **The side** has "Already on their way", a line per file in that state that opens its task, and "Where
  these come from", the folders read in each repo and when.
- A refused "Build this" says why beside the button, as other refusals do.

### Elsewhere

- **The menu** has "Ideas" between Queue and Nights, with the count of Ready to build, To approve and
  Ready to spec together, in amber. Without any, it has no count.
- **The overview** has one line at the end of Needs you once an entry has waited more than 7 days: "2
  ideas have waited more than a week to be built". It opens `#ideas`. Without Needs you, it is a panel of
  its own with that one line.
- **The queue's group** "Ready to spec or build" from task types stays. The tile that spec gives it in
  the side is not built, or is taken out: the menu's count is in its place.

### Reading the repos

- The server lists the two folders of each repo on `main` and reads the first 15 lines of each file,
  through `gh`, the way it already asks GitHub about PRs. It does so when the page asks and the last
  reading is older than 10 minutes, and never more than one reading at a time.
- `/queue` does not wait for it. The page asks `/ideas`, which answers with the last reading and its
  time, and with "reading" while a new one is made.
- A repo that can't be read shows its last reading with "Can't read my-app now. This is from 14:02."
  Before any reading: "Reading the repos…".
- "Not now" and "Leave it" are lines in the ledger: the repo, the file's path, and until when. A file that
  is moved counts as a new one.

## Acceptance checks

- [ ] Given a repo with a spec on `main` whose status says "approved, not built" and no task for it, then
      `#ideas` lists it under Ready to build, and the menu counts it.
- [ ] Given that entry, when you press "Build this", then one task of type `build` is queued with the
      file as its only source, and the entry is under "Already on their way" with a link to it.
- [ ] Given a spec whose status says "draft", when you press "Build this", then the task's text says that
      the owner approved the draft, with today's date.
- [ ] Given a status line "Phases 1 and 2 were built. Phase 3 is not built.", then the file is Ready to
      build. Given "built on 31 December", then it is not listed.
- [ ] Given an entry, when you press "Not now", then it is gone from its group and from the count, it is
      listed under "Not now", and it is back after 14 days or after "Bring it back".
- [ ] Given a merged result of a spec task and its file on `main`, then the file is listed once, and its
      button queues what the task's own screen would.
- [ ] Given `gh` fails for one repo, then the other repos' entries show, and that repo's last reading
      shows with when it was made.

**Verify with:** `python3 tests/test_autopilot.py`, then the page on a throwaway `AUTOPILOT_HOME` whose
`root` holds a repo with four files: a draft, an approved one, a built one, and one without a status
line. `gh` gets a stand-in on the `PATH`, as the tests already do for it.

## Out of scope

- Ideas that are not a spec or research file: an issue, a line in chat, or an entry in
  [the list of ideas](../ideas.md). They become a file through a spec task.
- Changing a file's status line from the page.
- Queueing anything by itself. Every build is one press of yours.
- A bell or another notice outside the page.

## Decided already

- It lists every spec file, not only results of autopilot's tasks.
- The states and their order, and that the status line wins over the queue.
- The menu entry and its count, as in the mockup.
- Only the standard library and `gh`.

## Agent may decide

Exact wording, how long a reading is kept, how the ledger's lines are named, and whether `/ideas` is its
own address or a part of another answer.

## Decided while building

Riskiest first.

1. **The status "line" is its whole paragraph**, within the first 15 lines. Most specs wrap it, and this one had "Not built yet" on its
   second line. It ends at an empty line, a heading, a list, a table or a line such as `Date:`. The other way is to read one line only.
2. **More words count as "not built"**: "isn't built", "not yet built" and "phases 2 and 3 are not". Else a spec whose status
   says the last would be missing from the list.
3. **"Approved" alone counts as built**, as the table says "anything else". Write "approved, not built".
4. **Leaving the next step of a finished task is one thing in both places.** "Leave it" here also takes it out of "Ready to spec or
   build", and "Bring it back" puts it back there. "Not now" only hides it here.
5. **A draft that is also the next step of a task** is under To approve. Its tasks have the text of the task's own screen, and then the
   sentence that the owner approved the draft.
6. **A file whose build was merged after the last reading** stays under "Already on their way", as "Merged", until its repo is read
   again, within about a minute. Else it would be offered again for up to 10 minutes.
7. **A repo without a remote** is read with git, from its own `main`. It has no "Read it".
8. **The last reading is kept** in `local/ideas.json`. A repo that can't be read is tried again after a minute.
9. **Other folders** are `specs` and `research` of a repo in `config.json`, each one folder or a list.
10. **Two things in the mockup are not there**: "written in a session" and "with mockups" on an unfolded row. Neither can be told for sure
    from the file.

11. **"Build this" asks GitHub first.** If the task that wrote the file was merged there and the page didn't know yet, it is refused once, and
    the row then has that task's phases and your changes. While changes are being made to the file, it is under "Already on their way".

## Needs

Task types, phases 1 and 2, and the console's phase 1, built and on `main`.
