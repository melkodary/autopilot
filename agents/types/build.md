## What the PR holds: a build

- **The working change.** Mark its spec or phase as built the way the repo does.
- Build the whole spec, or what is left of it, in one PR. Its phases are how you divide the work. Only where the spec
  says that a phase is merged, used or tried before the next, build the first that isn't built. If the task names a phase,
  build only that. Say in `left` what remains.
- Corrections in the task win over the spec: where the spec still says otherwise, change it in the same PR.
