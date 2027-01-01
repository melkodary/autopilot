# Ideas

Things autopilot could do that nobody has specced yet. No order. Each entry keeps enough to pick it up
later: what it is, what is already known, and what it would be built on.

- An idea that gets a spec leaves this file, and the spec says where it came from. Git keeps the entry.
- An idea that is dropped leaves too, with the reason in the commit message.
- To spec one, queue it as an idea with this file as the source, and name the entry.

## Working with a running task

Today you can pause a running task, and nothing else. [The session view](specs/2026-12-31-session-view-design.md)
would let you watch it, and [decision cards](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-31-decision-cards-design.md) let you ask a
session questions once it is done. The owner wants the session view first. These three go further, from
the cheapest to the riskiest, and all of them sit on top of it.

- [ ] **Tell a running task something.** A field on the running task's screen. The worker reads the note
  at its next step and goes on, without stopping. The note shows in the session view with when it was
  read, and the report lists it under "You told it", so a review shows what was steered.
  *Not known yet:* whether the worker's hook, which already runs at every tool call, can hand a note to
  the session while it works. That is the first thing to find out. If it can, workers go on starting
  with `claude -p`.

- [ ] **Pause and talk.** Pause the task, write a message, and the same session goes on with your words.
  Pausing exists, and so does sending something to the same session, for changes to a decision. This
  joins them on one screen. It is turn by turn, not live.

- [ ] **Take a task over.** Autopilot hands the session to you in Claude Code and marks the task "With
  you". "Give it back" lets the worker go on.
  *The risk:* the session view's research found that opening a paused session itself made it impossible
  for autopilot to go on with it, which is why that spec only ever opens a copy.

## The page

Left out of [the console](specs/2027-01-01-console-design.md) and [Ideas](specs/2027-01-01-ideas-design.md),
to keep them small.

- [ ] **Find anything from the top.** One field, opened with a key, that finds a task, a night, a setting
  or an idea by name and goes there. The console's mockups show it in the top.

- [ ] **Show one state of the queue.** Buttons for Needs you, Running, Next, Paused and Waiting beside
  the repo buttons. The console's queue mockup shows them.

- [ ] **What a night cost.** The sum of its tasks' costs, on the night's screen and in the list of
  nights. Each task already has its cost.

- [ ] **Change an agent of a phase from the page.** Another model or effort for a row of the panel that
  [the phases of a task](specs/2027-01-01-phases-design.md) adds, before the task runs. The change is kept
  with the task and told to the worker, and the spec stays as it is.

- [ ] **Split a task by its phases.** One task for each phase, each with its own PR, for a spec whose owner
  would rather review it in parts. One spec is one task today, and its lead divides it.

- [ ] **Say which tasks will be costly.** A "Costly" label on a task before it runs, from what similar tasks
  really cost, not from a guess by whoever wrote the spec. It needs phase 1 of
  [the Statistics spec](specs/2027-01-01-statistics-design.md), which saves what each run cost, and then
  enough runs to compare with.
  *Not known yet:* what makes two tasks similar. The type, the repo and who leads are known before a run.

- [ ] **List this file on the Ideas screen.** Each open entry here as a row under "Ready to spec", with
  "Spec this". The Ideas spec lists spec and research files only, so an idea that is only a line here
  stays invisible on the page.

- [ ] **Write the page in TypeScript, and maybe React.** The page is about 3,600 lines of plain JS in 30
  modules, loaded as they are. Nothing checks that it and the server agree on a task's fields, so a
  renamed one shows as nothing. TypeScript would check that. React would take over what `el()`, `put()`
  and `draw()` do by hand, and is worth it only if the page gets much more to click and drag.
  *Already decided:* if it is built, it is built where it runs, at the start and after an update, and CI
  builds it too. Nothing built is committed. A build that fails leaves the last good one in place.
  *The doubt:* it brings a build step and packages from npm, and each package is something to keep
  checked and up to date. Today the page has none, and "nothing to install" is a rule in `AGENTS.md`.
  *A smaller step:* keep the `.js` files, write the fields down as JSDoc types, and let `tsc --checkJs`
  read them in CI only, as `ruff` does. That is one tool in CI and nothing where autopilot runs.
