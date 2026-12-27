---
name: docs-guardrails
description: Turn a repo's written rules for agents into checks that run, and keep its agent guides and docs from growing back. Use when the user wants guardrails, hooks or size limits for AGENTS.md or docs, when a written rule keeps being broken, or when an agent guide has become too long. Not for writing the first guide of a repo (onboard-agentic-repo) or for removing repeated facts (apply-doc-survey).
---

# Guardrails for agent guides and docs

A written rule costs tokens in every session and is still forgotten halfway through a task. A
check costs nothing to read and can't be skipped. So a rule that can be checked becomes a check,
and the guide keeps one line for it.

## Steps

1. **List the rules** in the guides, and which were broken before: search the history for reverts,
   fixes and "never" or "always". Show the user which rules you would check, how, and which stay
   prose. Wait for a yes. Skip a rule that nobody has broken and that would do little harm.
2. **Pick the lightest check that works**, in this order:
   - the linter the repo already runs
   - a test or script in the command the repo already uses to verify, and in CI
   - a Claude Code hook, only when it must stop something before it happens, such as staging another
     agent's files, or say so at once, before more is built on it
3. **Write it** by the rules below.
4. **Prove it.** Break the rule and see it caught. Then do the ordinary thing next to it and see it
   pass. For a hook, both must be real tool calls in a new session, also from a worktree: piping
   JSON into the script proves the script, not that it is connected.
5. **Shorten the guide.** Leave one line per checked rule, saying what to do and that it is checked.
   The reason goes where the repo records decisions. Rules no check can express stay as they are.

## Checks that pay off

- **Size of what an agent loads whole.** Copy [check_sizes.py](check_sizes.py) into the repo's
  scripts and set its limits. It counts guides, skills and the docs agents read from start to end.
  Leave out files that are only searched. A file already over gets its own limit at today's size, so
  it can shrink but not grow. The way out is to split it or move detail, never to squeeze the words.
- **Shape of records.** Decisions, one file each, have a title, a known status and the sections
  agents search for. A small script lists them, so nobody reads them all to find one.
- **Files with one writer**, such as generated files or a ledger that a script maintains. Block
  edits by hand and name the script to use.
- **Links** between docs still resolve, if they have broken before.

Don't check wording, section names or word counts.

## Writing a hook

- **Commit what connects it.** Hooks in `.claude/settings.json` that git ignores are missing from
  every clone and worktree, so agents there run without them. Check with
  `git ls-files .claude/settings.json`.
- **Decide inside the script** whether a file is its business, and exit 0 at once if not.
- **Cover every way in.** A guard on `Edit|Write` alone is open to `sed -i` and `>` in Bash. In a
  Bash command, match what it does, not a word in a commit message, and allow reading.
- **Say when it couldn't check.** A missing tool is reported as "not checked", never passed over
  and never shown as a failure.
- **Name the way forward** in the message: what to do instead, not only what is wrong.
- **Fix false alarms first.** A guard that stops ordinary work gets switched off.
