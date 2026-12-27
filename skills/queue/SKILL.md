---
name: queue
description: Queue an approved spec for autopilot, the user's overnight runner that builds specs while they are away. Use when the user says "queue it", "queue this spec", "send it to autopilot" or types /queue. Also use, to ask once whether to queue, right after the user approves a finished spec in a repo listed by `cat ~/.claude/skills/queue/../../local/config.json`. Not for work to be built now in this session.
---

# Queue a spec for autopilot

This skill's folder is a link into the autopilot folder, two levels up. A task file there says
which specs to build and which model orchestrates. Only the user decides to queue: if they
approved a spec without saying so, ask once "Queue this for autopilot?" and stop until they
answer. If they pass over the question, don't ask again.

1. **Check that it can be built without them.** Nobody answers questions overnight. If the
   spec leaves open something critical, or has no way to check the result, settle that with
   the user first. Small gaps are fine: the orchestrator decides those and logs them. If the
   spec's header or the code says it is already built, say so instead of queueing it.
2. **Decide the tasks.** One task is one PR the user can review. For a spec with several
   phases, make one task per phase, with `--notes "Phase 1 only."` and `--after` naming the
   task before it. Specs that only make sense together go in one task.
3. **Choose the orchestrator.** Its job is to split the work and decide when the spec and
   the code disagree; agents build and review, and it picks them. Use `--effort medium` for
   a detailed spec, and more only when the spec leaves real design open. Leave out `--model`
   for the default, use `--model fable` when real design is left open or the work is large,
   and a smaller model when it is mechanical.
4. **Queue it.** Spec paths are from the repo's root; run it from the checkout you are in.

   ```
   python3 ~/.claude/skills/queue/../../autopilot.py add \
     --repo <repo> --spec docs/specs/<file>.md [--spec <another>] \
     [--id <short-name>] [--after <task>] [--notes "<text>"] [--model <m>] [--effort <e>]
   ```

   If it refuses, tell the user why. Don't write the task file by hand to get past it.
5. **Tell the user** in a line or two: each task's name, its model and effort, and anything
   it waits for. `waits_for_main` means it starts only once that spec is on `main` on GitHub.

Don't commit, push or merge the spec just to get it queued, unless the user asks or that is
how the repo works.
