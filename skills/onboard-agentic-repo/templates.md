# Templates

Adapt names, commands, and paths to the repo. Delete any section that would be empty.

## Root AGENTS.md

For a small repo (one package and a short README), this is the whole file:

````markdown
# <Project>, for agents

- **<The trap.>** <What goes wrong, and what to do instead.>

## Settled, so leave these alone unless asked

- <The decision>, because <the recorded reason, or "no reason was recorded">.

## Verify

<The command, and any check an agent would not think of.>
````

For a larger repo, take only the sections whose lines pass the test in the skill:

````markdown
# AGENTS.md

Guide for model sessions in this repository. <One or two sentences on what the project is and who owns what.>

Project status lives only in [<status file>](<path>). [README.md](README.md) describes how the product behaves. When a doc disagrees with the tree, follow the tree and fix the doc.

## Leave these alone unless the task says so

- <The thing an agent would be tempted to do> ([ADR NNNN](docs/adr/NNNN-....md)).
- <...> ([ADR NNNN](docs/adr/NNNN-....md)), checked by [<name>.test.ts](<path>).
- <A principle the repo already states> ([<principles doc>](<path>#<anchor>)).
- New features and work that [<status file>](<path>) marks held. When a task starts one, it updates `<status file>`.

To change an ADR, write a new ADR that supersedes it.

## Repo map

<One sentence on the layout: workspace tool, naming, how packages import each other.>

| Package | Agent notes |
| --- | --- |
| `<pkg>` | [AGENTS.md](packages/<pkg>/AGENTS.md) |
| `<pkg>` | |

## How to run and verify

```bash
<install>
<test>
<typecheck>
<dev server>
```

Run one test file with `<command>`. <Any non-obvious flag and why it is needed.>

Run `<test>` and `<typecheck>` for a code change. <Extra steps for UI changes, or a link to the package guide.> Do not claim a check passed without running it. Never print or commit secrets.

PR bodies follow [.github/pull_request_template.md](.github/pull_request_template.md), which `gh pr create --body` skips.

Update the doc a change makes stale in the same PR. Add a line here only if an agent would get it wrong without it.
````

## Package AGENTS.md

```markdown
# <pkg>

<One sentence on what the package owns.>

- <Invariant or trap, and the file it lives in.>
- <Files that must change together.>
- <The obvious edit that is wrong, and the right one.>

Tests: `<command for this package>`.
```

## ADR README

````markdown
# Architecture decision records

Each file records one architecture decision: why it was made, what it is, and what follows from it. Agents read these before changing anything a decision covers.

## What gets an ADR

Write an ADR only when all three hold:

- It decides how this codebase is built: its boundaries, where code and data live, or what may depend on what. It does not describe what the product does.
- Its opposite looks reasonable. An agent working from the code alone would likely do the opposite, and keep doing it.
- It applies to more than one package.

Everything else goes elsewhere:

- A product principle goes in <principles doc>.
- Product behavior goes in the README.
- A rule inside one package goes in that package's `AGENTS.md`.
- Project status goes in `<status file>`.

## Rules

- Do not edit the Decision of an accepted ADR. To change a decision, add a new ADR and set the old one's status to `Superseded by [ADR NNNN](NNNN-title.md)`.
- Typos, broken links, and added Consequences may be fixed in place.
- Number ADRs in order. Name the file `NNNN-short-title.md`.
- `Date` is when the decision was made, not when it was written down.
- Add every ADR to the index below.
- Do not invent a reason. If the reason was not recorded, say so.
- Do not cite where an ADR came from. Git blame and the PR record that.

## Template

```markdown
# NNNN. Title

Status: Proposed | Accepted | Superseded by [ADR NNNN](NNNN-title.md)
Date: YYYY-MM-DD

## Context

## Decision

## Consequences
```

## Index

| ADR | Decision |
| --- | --- |
| [0001](0001-....md) | <Decision as a short statement> |
````

## Boundary test

A Vitest version. Port it to the repo's runner and language.

```ts
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

/** Import rules between workspace packages. The dependency direction is ADR NNNN (docs/adr/NNNN-....md). */

const ROOT = fileURLToPath(new URL('<path to repo root>', import.meta.url));
const SCOPE = '@<scope>/';
const PACKAGES = readdirSync(join(ROOT, 'packages')).filter((name) => existsSync(join(ROOT, 'packages', name, 'package.json')));

/** The packages each package may depend on at runtime. */
const ALLOWED: Record<string, string[]> = {
  // core: [],
  // app: ['core'],
};

function sources(dir: string): string[] {
  const out: string[] = [];
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) out.push(...sources(full));
    else if (/\.tsx?$/.test(name)) out.push(full);
  }
  return out;
}

const isTest = (file: string) => /\.test\.tsx?$/.test(file);
const read = (file: string) => readFileSync(file, 'utf8');

function manifest(pkg: string) {
  const json = JSON.parse(read(join(ROOT, 'packages', pkg, 'package.json'))) as Record<string, Record<string, string> | undefined>;
  const scoped = (deps: Record<string, string> = {}) =>
    Object.keys(deps).filter((n) => n.startsWith(SCOPE)).map((n) => n.slice(SCOPE.length));
  return { dependencies: scoped(json.dependencies), devDependencies: scoped(json.devDependencies) };
}

const imports = (text: string) => [...text.matchAll(/(?:from|import)\s*\(?\s*['"]([^'"]+)['"]/g)].map((m) => m[1]);

describe('package boundaries', () => {
  it('lists every package in the dependency map', () => {
    expect([...PACKAGES].sort()).toEqual(Object.keys(ALLOWED).sort());
  });

  it('points runtime dependencies one way, and test-only ones make no cycle', () => {
    const reaches = (from: string, to: string): boolean => from === to || ALLOWED[from].some((d) => reaches(d, to));
    for (const pkg of PACKAGES) {
      const { dependencies, devDependencies } = manifest(pkg);
      for (const dep of dependencies) expect(ALLOWED[pkg], `${pkg} depends on ${dep}`).toContain(dep);
      for (const dep of devDependencies) expect(reaches(dep, pkg), `${pkg} dev-depends on ${dep}`).toBe(false);
    }
  });

  it('imports only declared packages, with dev dependencies in tests only', () => {
    for (const pkg of PACKAGES) {
      const { dependencies, devDependencies } = manifest(pkg);
      for (const file of sources(join(ROOT, 'packages', pkg, 'src'))) {
        const allowed = new Set([pkg, ...dependencies, ...(isTest(file) ? devDependencies : [])]);
        for (const spec of imports(read(file))) {
          if (spec.startsWith(SCOPE)) expect(allowed.has(spec.slice(SCOPE.length).split('/')[0]), `${relative(ROOT, file)} imports ${spec}`).toBe(true);
        }
      }
    }
  });
});
```

## Repo skill

```markdown
---
name: <verb-noun>
description: <What it changes, in which files>. Use when <the task trigger>. <When not to use it, e.g. held in the status file.>
---

# <Title>

<One or two sentences of context, with ADR links.>

## Steps

1. **<Area>**: [<file>](<relative path>). <What to add or change.>
2. ...

## Check

Run the repo's checks for every package this touches. <The manual pass: which page or command shows the change.>
```

## PR template

```markdown
## Summary

<!-- What the change lets someone do, in short present-tense sentences. -->

## Test plan

<!-- The commands you ran and any manual pass. Say what you did not check. -->

- [ ] Updated the package `AGENTS.md`, an ADR, or the status file if this change made one stale.
```

## CI

```yaml
name: CI
on:
  pull_request:
  push:
    branches: [main]
concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 22
          cache: npm
      - run: npm ci
      - run: npm run typecheck
      - run: npm test
      - run: npm run build
```
