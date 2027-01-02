# Keep where each session's time went

**Status:** approved by the owner on 2 January 2027, with the assumptions as written. Not built yet.

[More in Statistics](2027-01-02-statistics-design.md) will show where the work went: tests, subagents, waiting and so on.
`page/used.py` works that out for one session, from Claude Code's files, which are deleted after about 30 days. This saves
it for every session, and names commands so that the list of slow ones says something. You see no new screen.

**It has a date.** The oldest sessions go from 29 January 2027 on, so it should be on `main` before that.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `sonnet` | `medium` | One small file that calls what `used.py` has, and one rule for names |
| All of it | Review: is anything saved wrong, or an entry lost or replaced by a poorer one? | `opus` | `medium` | What is saved wrong can't be worked out again once the session is deleted |

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | The page's server saves it, not the worker. If the page is off, it is saved when that is on again | The code that splits the time is in `page/`, and `core/` can't use that. There are 30 days to catch up | The code moves to `core/`, a much larger change |
| 2 | One entry for each session, not for each run. A pause is in no part of the time | Few sessions have more than one run | An entry for each run |
| 3 | It goes in a file of its own, `local/worked.json`, and is never removed | The ledger is read as a whole many times a minute | Old entries are dropped |
| 4 | Commands get their new names on the screen of a session too | One rule for both | The old names stay there |

## What it does

**`page/worked.py`** has `save()`. For each session in `history.runs()` whose last run has a result and that isn't
running, it adds an entry, unless there is one with as many runs:

```json
{"<session>": {"runs": 1, "at": "<when its last result came>", "repo": "my-app", "worked": 1680000,
  "time": [{"kind": "tests", "ms": 610000}],
  "agents": [{"id": "a1", "role": "Review the change", "time": 420000, "parts": [{"kind": "thinking", "ms": 300000}]}],
  "commands": [{"name": "npm test", "ran": 4, "failed": 1, "ms": 540000}]}}
```

- The figures come from `used.Read`, `summed` and `commands`, and `worked` is the sum of `time`. Of the commands, the 30 longest.
- An agent's `role` is the `line` that `used.Read` gives, where secrets are hidden. Its own `role` there is the raw text, which must not be kept.
- It makes its own `session.Session` and lets go of it. `session.opened` would keep each one in memory for 10 minutes.
- A session whose file is gone or can't be read gets no entry, and the one it had stays. An error in one session is
  printed without what was read, and the next goes on.
- `store.write_whole` writes the file, only if something was added.
- `serve()` in `page/ui.py` starts a daemon thread that calls it at once and then every 10 minutes. An error never ends the page.

**Names of commands**, in `command()` in `page/session.py`. Today a command is named after its first word, so `cat notes; npm
test` is `cat`. Instead:

1. If a part of it makes it a test, a build or waiting for CI, it is named after that part: `npm test`. With several,
   the sort that it is counted as decides, and then the first in the command.
2. Else the first part that isn't only reading, a loop's or a condition's own words, or what only prepares, such as `D=$(mktemp -d)`.
3. Else the first part that reads, as today. A loop that only waits is `a loop`.

The sorts stay as they are, so no time moves from one kind to another.

Tried on 2 January 2027, on a copy of the real ledger with 58 ended sessions: all could be read, in 4 seconds together and 0.3 for
the slowest, and the entries were about 70 KB with 12 commands each. With a first version of rule 1, the tests counted under
their own name went from 2 hours to almost 10, and `cat`, `grep` and `sed` left the top of the list.

**Docs**, in `docs/how-it-works.md`: `local/worked.json` in the list of what is kept, the line on how a command is named, and `worked.py` in "The code".

## Checks

A new group `Worked` in `tests/test_worked.py`, built on `Made` from `tests/test_session.py`:

- Given an ended session, when `save()` runs, then its entry has the same time as `used.used()` gives. Run again, the file isn't written.
- Given that session's file is deleted, then its entry stays. Given it went on and ended again, then the entry has both runs.
- Given a session that runs, one without a file and one that can't be read, beside one that is fine, then only the last has an entry.

And in `Used.test_how_commands_are_sorted_and_named`, which is there: add `cat a; npm test` as `npm test`,
`for f in a b; do ./x.sh $f; done` as `./x.sh`, and `until grep -q x y; do sleep 5; done` as `a loop`. `cat a && ./deploy` becomes `./deploy`.

To verify, before the push. CI runs the rest, and must pass. Nothing is checked by hand.

```
python3 tests/test_autopilot.py Worked Used.test_how_commands_are_sorted_and_named Rules
```

## Not in this spec

Showing any of it. CPU and memory: their peaks are in the ledger already.
