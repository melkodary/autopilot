## What the PR holds: a build

- **The working change.**
- Build the whole spec, or what is left of it, in one PR. Its phases are how you divide the work. Only where the spec
  says that a phase is merged, used or tried before the next, build the first that isn't built. If the task names a phase,
  build only that. Say in `left` what remains.
- Corrections in the task win over the spec: where a spec that stays still says otherwise, change it in the same PR.
- **Delete the spec in this PR once nothing in it is left to build**, with its mockups, except one that another spec still uses.
  If the repo has its own way to mark or archive a built spec, follow that instead.
  - Git history keeps only what was merged before, so don't write in the spec first. Your decisions, and what you built
    differently from the spec, go where the repo keeps decisions, or else in the PR's description.
  - Turn links to the deleted files into GitHub links to the newest commit on `main` that has them. If `main` never had them, use
    the newest commit of the PR yours builds on. Without a remote, name the path and the commit.
  - Say in `changes` that the spec was deleted.
- **If something is left to build, keep the spec.** Its status line says what is built, and what is not in these words: "Phase 2 is
  not built".
