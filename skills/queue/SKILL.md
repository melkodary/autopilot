---
name: queue
description: Queue a task for autopilot, the user's unattended worker that does work while they are away and hands back a PR. A task can build an approved spec, or turn a rough idea into a researched spec with mockups. Use when the user says "queue it", "queue this idea", "queue this spec", "send it to autopilot" or types /queue. Also use, to ask once whether to queue, right after the user approves a finished spec in a repo listed by `cat ~/.claude/skills/queue/../../local/config.json`. Not for work to be done now in this session.
---

# Queue a task for autopilot

A task is an instruction, plus the files that describe the work. Its result is one PR the user
reviews. This skill's folder is a link into the autopilot folder, two levels up.

Only the user decides to queue. If they approved a spec without saying so, ask once "Queue this
for autopilot?" and stop until they answer. If they pass over the question, don't ask again.

1. **Find where the work is described.** That is the file: a spec, or wherever the repo keeps
   its ideas. An idea said only in chat goes in the instruction, in the user's own words. So does a
   link, such as an issue.
2. **Check that it can be done without them.** Nobody answers questions while it runs.
   - To build: if the spec leaves open something critical, or has no way to check the result,
     settle that with the user first. The worker decides small gaps and logs them. If the
     spec's header or the code says it is already built, say so instead of queueing it.
   - An idea needs nothing settled: the worker assumes the answers and lists them. Don't
     interview the user.
3. **Decide the tasks.** One task is one PR. For a spec with several phases, make one task per
   phase, with `--after` naming the task before it. Specs that only make sense together go in one
   task. An idea's task ends at the spec. Building it is a new task, once the user has approved it.
4. **Write the instruction**: which part of the files, what the PR should hold, and any limit
   the user named. For example "Build phase 1 only.", or "Research the 'saved searches' idea
   and write a spec with mockups. Don't build it." How to work is in the worker's own brief.
5. **Choose who leads.** The worker plans, decides and hands the work to agents it picks. Use
   `--effort medium` for a detailed spec, and `--effort high` for an idea or a spec that leaves real
   design open. Leave out `--model` for the default, use `--model fable` when the design is hard or
   the work is large, and a smaller model when it is mechanical.
6. **Queue it.** File paths are from the repo's root; run it from the checkout you are in. Start the
   id with the repo's name.

   ```
   python3 ~/.claude/skills/queue/../../autopilot.py add \
     --repo <repo> --id <repo>-<short-name> [--file <path>]... \
     [--after <task>] [--model <m>] [--effort <e>] --task "$(cat <<'TASK'
   <instruction>
   TASK
   )"
   ```

   Keep the quotes around `'TASK'`: without them the shell changes any `$` or backtick in it.

   If it refuses, tell the user why. Don't write the task file by hand to get past it.
7. **Tell the user** in a line or two: each task's name, its model and effort, and anything
   it waits for. `waits_for_main` means it starts only once that file is on `main` on GitHub.

Don't commit, push or merge a file just to get it queued, unless the user asks or that is
how the repo works.
