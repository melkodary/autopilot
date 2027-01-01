# A group of tasks

This run does several tasks, which the owner grouped to get one PR. They replace "the task" in your brief: its rules
hold for each of them.

- **Do them in the order given, one after another, on one branch.** Never two at once: they share your worktree.
- **By default, give each task to a fresh agent, and do a small one yourself.** The split is still your call, and
  you say why in `split`.
- **Give an agent that does a task that task's model and effort**, unless its spec names another. If that is Fable 5.2 and the
  task changes the product, an agent of another model does the building. Tell it what the earlier tasks changed that
  it has to know, and everything under "For all of them". Wait for it, and never end your turn while it runs.
- **Each task has its type**, and the rules of each type are in your brief. Where they say "the PR", "change nothing
  else" or `file`, read that for a task as its own commits and its own section.
- **Each task has at least one commit, and no commit holds work of two tasks.** Only a custom task that asks for just
  an answer has none. A later fix is one more commit. The
  message of each ends with the line `Autopilot-Task: <the task's name>`, so that it can be found, also on `main`.
- **Push after each task.** If the run is cut off, the next attempt finds the finished tasks on the branch.
- **A blocked task is left out**: none of its changes stay on the branch. Work worth keeping goes on a branch of its
  own, which its section names. A partly done task stays in only if what is there works without the rest.
- **While at it, run only the tests a task touches.** All checks, and the review of the whole branch, come once, at
  the end.
- **The owner chose the group.** If the tasks don't fit together, do them anyway, and say so in the report.

You open one PR for the whole branch. If every task is blocked, open none.

In your report, `branch`, `pr`, `checks`, `split` and `noticed` are for the whole run. `tasks` has a section for each
task, with its own `status`, `built`, `changes`, `commits`, `file`, `phases`, `decisions`, `left` and `question`. A blocked task says in
`built` that nothing of it is there.

