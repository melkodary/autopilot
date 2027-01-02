---
name: queue
description: Queue a task for autopilot, the user's unattended worker that does work while they are away and hands back a PR. A task can research a question, turn an idea into a spec with mockups, build an approved spec, review and fix a PR, or do something else you describe. Use when the user says "queue it", "queue this idea", "look into this overnight", "queue this spec", "queue a review of this PR", "send it to autopilot" or types /queue. Also use, to ask once whether to queue, right after the user approves a finished spec in a repo listed by `cat ~/.claude/skills/queue/../../local/config.json`. Not for work to be done now in this session.
---

# Queue a task for autopilot

A task is a type, an instruction and the sources that describe the work. Its result is one PR the user
reviews, new or existing, or for some custom tasks only a report. This skill's folder is a link into the autopilot folder, two levels up.

Only the user decides to queue. If they approved a spec without saying so, ask once "Queue this
for autopilot?" and stop until they answer. That is a `build`. If they pass over the question, don't ask
again.

1. **Look for a ready-made one.** If what the user asks for, with no more to it, is in the list of
   `python3 ~/.claude/skills/queue/../../autopilot.py ready-made`, queue that and tell them so. Skip the steps up to the last:

   ```
   python3 ~/.claude/skills/queue/../../autopilot.py add --repo <repo> --ready-made <id> [--model <m>] [--effort <e>]
   ```

   Its file has the text. If they want something else than that says, write a task of your own instead.
2. **Choose the type.** Never ask which it is. Tell the user the type with the task's name, so a wrong one
   is quickly said.

   | `--type` | What it gives | Use it when |
   |---|---|---|
   | `research` | One file in `docs/research/`: what was found, and where | The user asks for research, or what they want is still a question |
   | `spec` | A spec file, with mockups if it has a screen | They have an idea that is clear |
   | `build` | The working change | They approved a spec |
   | `review` | Fixes pushed to the branch of an open PR | It is about a PR |
   | `custom` | What the task says | Anything else, also a change with no spec |

3. **Find where the work is described.** Those are the sources: a file in the repo, such as a
   spec or its list of ideas, or a link, such as a PR, an issue or a web page. The worker can open
   public pages and what `gh` can reach, not Google Drive or anything else behind a login. An idea
   said only in chat goes in the instruction, in the user's own words.
4. **Check that it can be done without them.** Nobody answers questions while it runs.
   - To build: if the spec leaves open something critical, or has no way to check the result,
     settle that with the user first. The worker decides small gaps and logs them. If the
     spec's header or the code says it is already built, say so instead of queueing it.
   - A PR to review must be open on GitHub by now.
   - An idea needs nothing settled: the worker assumes the answers and lists them. Don't
     interview the user.
5. **Decide the tasks.** One task is one PR, unless the user groups them (see below). A spec is one task, also with
   several phases: its lead divides them. Name a phase only if the user wants just that one. If one spec says that
   another has to be merged first, give it `--after` with that one's task. It then waits for the user to merge that one, or
   starts from its open PR if they set that as the default on the page. Add `--stack` or `--no-stack` only
   if they ask for one of them. `stack` in the answer says which it is. Specs that only make sense together go in one
   task. A spec task ends at the spec. Building it is a new task, once the user has approved it.
6. **Write the instruction**: only what the type doesn't say already, such as which part of the sources, any
   limit the user named, or their idea in their own words. A build, a review and a spec with sources can do
   without `--task`. A `custom` task says what the result should be.
7. **Choose who leads.** The worker plans, decides and hands the work to agents it picks. If the spec names
   who leads, take that model and effort, unless the user says otherwise. Else use
   `--effort medium` for a detailed spec, and `--effort high` for an idea or a spec that leaves real
   design open. Leave out `--model` for the default, use `--model fable` when the design is hard or
   the work is large (Fable 5.2 then only leads, and agents of other models implement), and a smaller model when it is mechanical.
8. **Queue it.** File paths are from the repo's root; run it from the checkout you are in. Start the
   id with the repo's name.

   ```
   python3 ~/.claude/skills/queue/../../autopilot.py add \
     --repo <repo> --id <repo>-<short-name> --type <type> [--source <path or link>]... \
     [--after <task> [--stack | --no-stack]] [--model <m>] [--effort <e>] [--task "$(cat <<'TASK'
   <instruction>
   TASK
   )"]
   ```

   Keep the quotes around `'TASK'`: without them the shell changes any `$` or backtick in it.

   If it refuses, tell the user why. Don't write the task file by hand to get past it.
9. **Tell the user** in a line or two: each task's name, its type, model and effort, and anything
   it waits for. `waits_for_main` means it starts only once that file is on `main` on GitHub.

## One PR for several tasks

Group only when the user says so, such as "queue these three as one PR" or "group them", and don't suggest it.
`add` each task, then group them, all in one shell command, so that none starts in between:

```
python3 ~/.claude/skills/queue/../../autopilot.py group <name> <name> [<name>...] [--task <what holds for all of them>]
```

The names are those that `add` answered with, in the order to do them. One worker then does them all and hands back
one PR. Pass on any `warnings` it answers with. If it refuses, say why: the tasks stay queued on their own.
`ungroup <name>` breaks a group up, or takes one task out of it.

Don't commit, push or merge a file just to get it queued, unless the user asks or that is
how the repo works.
