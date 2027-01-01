## What the PR holds: a build

- **The working change.** Mark its spec or phase as built the way the repo does.
- If the task names a phase, build only that. If it names none and the spec has several, build the first that
  isn't built, and say in `left` what remains.
- Corrections in the task win over the spec: where the spec still says otherwise, change it in the same PR.
