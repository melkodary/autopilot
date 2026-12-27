---
name: onboard-agentic-repo
description: Onboard a repository for agent-driven work. Splits a large AGENTS.md or CLAUDE.md into a short root guide plus per-package guides, records the few architecture decisions an agent would get wrong as ADRs, turns key rules into code tests, adds skills for multi-step recipes, a PR template, and CI. Use when the user asks to onboard a repo for agents, make a repo "agentic", or clean up a sprawling agent guide.
---

# Onboard a repo for agents

The goal is a repo where a fresh agent session can find the rules it would otherwise break, verify its own work, and keep the docs current. Every file you add must earn its place. Prefer one enforced test over three paragraphs of prose.

Splitting an existing guide is a restructuring. The same rules end up in new homes, plus a few doc fixes. Nothing is dropped unless the user agrees to drop it.

## Principles

- **Write only what an agent would get wrong without being told.** Do not restate what the code, `package.json`, or a linter already says. An agent opens a file when it needs it, so a fact does not need a copy or a pointer line wherever it might be relevant.
- **One home per fact.** Status and roadmap live in one place (a status file, issue tracker, or README section), never in `AGENTS.md`, a README or a design doc. Product behavior goes in the README. Principles stay where the repo already keeps them (a vision page, a proposal). Package rules go in the package's `AGENTS.md`. Only architecture decisions go in ADRs. Commands, env and layout go in the package README. Delete the other copies outright; do not leave "see X" lines in their place. Copies drift: a README that still says "no backend yet" after the backend ships is the usual result.
- **Guardrails live in `AGENTS.md`.** `AGENTS.md` loads every session; other files load only when an agent knows to open them. So a rule an agent must not break (a privacy rule, generated files, contract first) is written in `AGENTS.md` and not restated as a rule elsewhere. A design doc may still explain the design behind it.
- **Process is not status.** How work gets done (review workflow, which agent model to use) does not go in the status file or the design docs.
- **Be conservative with ADRs.** Few, uncontroversial ADRs draw fewer review comments than many. When in doubt, a rule goes in a package guide or links to the doc that already states it.
- **Enforce, don't describe.** If a rule can be checked by code (import direction, banned dependency, storage-key stability), write a test. The test is a code test, not a doc test. Do not test the docs themselves (word counts, link lists, section names).
- **Minimal.** No word or line targets to write to (a size limit that only stops a guide from growing back is the `docs-guardrails` skill's job), no notes about one machine's local quirks (a Node version or OS path that only fails locally). If CI disagrees with local, trust CI and say so.
- **Never invent a reason.** Look for a recorded reason (commit bodies, a proposal or design doc) first. An ADR whose reason was not recorded says so instead of guessing. ADRs do not cite their sources (commit, PR, old file); git blame and the PR record that. Put the source trail in the PR description instead.
- **Follow the repo's voice.** Match the existing commit and copy style. If there is none, use short, plain, present-tense declarative sentences. Rephrase any line a reader could not act on.

## Workflow

Run the phases in order. Stop after phase 1 and agree the plan with the user before writing anything.

### 1. Survey (read-only)

Gather facts, then present a short plan.

- Agent docs: `AGENTS.md`, `CLAUDE.md`, `.cursor/rules`, `.cursorrules`, `.github/copilot-instructions.md`, `CONTRIBUTING.md`, README. Note their size and what overlaps. Note which docs already hold principles, status, and behavior, so rules can link there.
- Layout: workspaces or packages, entry points, build tools, test runner, the exact commands to install, test, typecheck, lint, build, and run. Run them once to learn which pass locally.
- Existing CI (`.github/workflows`), PR template, and branch protection hints.
- History: `git log --oneline -200`, and `gh pr list --state merged --limit 50` if available. Look for:
  - Rules: "don't", "never", "always", "instead of", reverts, removals, renames. Each needs a home. Only the ones that pass the ADR tests in phase 4 become ADRs.
  - Recipes: sets of files that change together again and again (`git log --name-only`). These become skills.
  - Commit subject style.
- Dependencies between packages or top-level modules, to find a dependency direction worth enforcing.
- Redundancy and drift across every doc, not only the agent docs: facts written in more than one place (status, commands, env, endpoint and event lists, limits, rules), copies that already disagree, docs that disagree with the code, and framework boilerplate (for example a generated `AGENTS.md` whose commands the repo does not use). On a large repo, send a read-only agent for this and have it list disagreeing copies first. Once the plan is agreed, the `apply-doc-survey` skill applies this part and has it reviewed.

The plan lists: the proposed root guide sections, which packages get their own `AGENTS.md`, the ADR titles (expect two to four, or none in a small repo), where each other rule goes, the single home for each repeated fact, the tests, the skills, and the PR stack. Ask which items to drop.

### 2. Root AGENTS.md (short)

Every line must pass one test: **without it, an agent would get this wrong, even after reading the files it opens for the task.** A trap that is visible in some file the agent has no reason to open still counts. Having something to say is not a reason to say it.

These stay even if they are written elsewhere, as briefly as possible: guardrails (then the other copy goes), settled decisions that an agent would be tempted to reverse, the command that runs the checks, and the repo map when there are nested guides.

**Small repo** (one package and a short README): no sections to fill in. Write one short list of traps, the settled decisions with their reasons, and any check that is not obvious. Skip nested guides, ADRs, repo skills and the PR template unless something clearly calls for one, and say so in the plan.

**Larger repo**: use [templates.md](templates.md#root-agentsmd). Take a section only if its lines pass the test:

1. One-paragraph purpose, and where the sources of truth live (status, behavior, principles). "When a doc disagrees with the tree, follow the tree and fix the doc."
2. **Leave these alone unless the task says so**: one line per thing an agent would be tempted to do, each linked to the doc that states it: an ADR, the principles page, the proposal, or the status file. Name the test that enforces it, if any.
3. **Repo map**: one row per package, linking its `AGENTS.md`. Only if there are nested guides.
4. **How to run and verify**: the exact commands, how to run one test file, non-obvious flags, which checks to run for which change. "Do not claim a check passed without running it." Secrets rule if relevant.

Add these only for a real trap, never by default:

- **Names**: an old name to keep out of new copy, or a term that means something else in the code. Not a glossary.
- **Writing style**: a rule that recent commits and copy do not already show.
- **Keeping these docs current**: a home for a fact that an agent would guess wrong, such as status, or when a change needs a new ADR. In a larger repo with nested guides or ADRs, always keep one line: update the doc a change makes stale in the same PR, and add only lines that pass the test above.

No "read first" list. The repo map and links already do that job.

If the repo has a `CLAUDE.md`, merge it into `AGENTS.md` and delete `CLAUDE.md`, so there is one file to maintain. Do not add a `CLAUDE.md` pointer file.

### 3. Nested AGENTS.md per package

Only for packages with traps: invariants, generated files, ordering rules, files that must change together, hidden coupling, places where the obvious edit is wrong. A package with nothing surprising gets no file and an empty cell in the repo map. Move package-specific text out of the root rather than duplicating it. Keep the specifics (which file, which function, which fields); a vague summary of a rule loses the rule. Remove framework boilerplate from generated guides when it contradicts the repo's own scripts.

### 4. ADRs

An ADR is only for an architecture decision that passes all three tests:

- It decides how the codebase is built: boundaries, where code and data live, what may depend on what. Not what the product does.
- Its opposite looks reasonable, so an agent working from the code alone would likely do the opposite.
- It applies to more than one package.

Conventions, product behavior, code-organization rules inside one package, held scope, and principles fail these tests. Put them in a package guide, the README, the status file, or link the doc that already says them. Merge two decisions that are one decision seen from two sides.

Write `docs/adr/README.md` with the tests, rules, template, and index (see [templates.md](templates.md#adr-readme)), then one file per decision, `NNNN-short-title.md`. `Date` is when the decision was made: find it with `git log --reverse -S '<key term>'`, never the day you write the ADR. Number ADRs in date order. Keep each one to Context, Decision, Consequences, with no citation in the file. Superseding, not editing, is how a decision changes.

### 5. Tests that enforce rules

Pick the two or three rules most likely to be broken by an agent and cheapest to check:

- Import or dependency direction between packages (allowed map, plus a test that every package appears in the map). See [templates.md](templates.md#boundary-test).
- Banned imports in a layer (UI framework outside the UI package, Node-only code in the browser bundle, a compiler in the client).
- Stable persisted keys, schema versions, or legacy identifiers that must not be renamed.
- Read-only surfaces staying read-only.
- An invariant checked on every response in the integration tests, for example a privacy rule walked over each API response body.

Each test names the doc that states its rule (an ADR or a package guide) in a comment. Drop any check that only restates the docs or would pass trivially. Run the full suite.

### 6. Skills for recipes

A skill is worth it when a task touches four or more files in a fixed order and history shows agents or humans missing a step. Put them in `.claude/skills/<name>/SKILL.md` in the repo. Each skill: a description that says when to use it (and when not, e.g. scope held by the status file), numbered steps with linked files, and a Check section with the manual pass. Do not copy the check commands into the skill; they have one home. See [templates.md](templates.md#repo-skill).

### 7. PR template

`.github/pull_request_template.md` with Summary, Test plan, and one checklist line about stale docs. Add one line to the root `AGENTS.md` pointing at it, because `gh pr create --body` skips the template. See [templates.md](templates.md#pr-template).

### 8. CI

`.github/workflows/ci.yml` running install, typecheck, tests, and build on every pull request and on pushes to the default branch, with concurrency cancel. Pin the runtime to the version the repo is tested with. Base this PR on the default branch, not on the docs stack, so it lands first and covers everything after.

## PR stack

Keep each PR reviewable on its own and squash-mergeable:

1. Docs only: ADRs, root split, nested guides, README fixes.
2. Stacked on 1: enforcing tests and repo skills.
3. Stacked on 2: PR template and its `AGENTS.md` line.
4. Separate, on the default branch: CI.

If the repo commits straight to the default branch, ask once whether to follow that instead of a PR stack. Confirm with the user before pushing or opening PRs. Use the repo's commit style and the PR template for every body.

Before a PR is in review you may rebase. Once it is in review, never force-push: fix review comments with new commits, and carry changes up the stack by merging the base into each branch, not rebasing. When the default branch moves, merge it into the bottom PR, then merge each PR into the one above it. If the default branch edited the old guide, resolve the conflict by keeping the split, and move that edit to the fact's new home.

When ADRs are cut, merged, or renumbered in PR 1, grep every branch above it for the old numbers (tests, skills, guides) and fix the references in the same merge.

### PR descriptions

- Describe the final state against the default branch. No PR history ("the first draft had…", "after review…").
- Summary, then a short ADR table (ADR | where the decision came from), then one paragraph on where the other rules went, then README changes and the test plan. Prefer prose to more tables.
- Use absolute GitHub URLs; relative links resolve against the compare page and break. Add `?plain=1` before `#L…` for line links into Markdown. Link lines of a file the PR replaces through a commit-SHA permalink, not a branch.

## Before you finish

- Read each line of every `AGENTS.md` you wrote and ask: would an agent get this right without it, from the files it opens for the task? If yes, delete the line, unless phase 2 says it stays. A rule carried over from an old guide goes only with the user's OK. Do this before the first push, and tell the user the final line count.
- Audit against the default branch: every rule in the old guide is in a new guide or ADR, or is already in the README, the status file, the principles doc, or the code. List what was dropped and confirm each drop with the user.
- `npm test` / the repo's equivalent, typecheck, and build all run. Report failures with output. To tell which failures are pre-existing, check out the default branch in the same checkout and run the suite again; a worktree that shares `node_modules` can resolve workspace packages to the wrong tree.
- Every link in the new docs resolves, including heading anchors (check with a quick script, do not add a test for it).
- Run the redundancy audit again over every doc (the survey step of `apply-doc-survey`): each fact in one place, no copies that disagree, no status outside the status file, no doc that contradicts the code.
- No secrets printed or committed.
- Tell the user what was left out and why, in one line each.
