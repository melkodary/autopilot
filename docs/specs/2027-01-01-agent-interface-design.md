# One interface to the agent, with Claude Code behind it

**Status:** approved by the owner on 2 January 2027, with the assumptions as written. Not built yet.

Others may want to run autopilot through an AI gateway, or later with another provider. Autopilot never calls a model: it starts
an agent's command line (`claude -p`) and relies on its sessions, hooks and files. What it knows of those is spread over a
dozen modules. This puts it behind one interface, `Agent`, with Claude Code as the only one for now. It also makes autopilot usable
without a Claude plan, such as with a gateway.

**For an owner with a Claude plan, one thing changes**: a worker whose use can't be read for 10 minutes is stopped.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build | `opus` | `medium` | The design is settled, but it moves the code that starts, guards and stops workers. A slip there is found at night |
| All of it | Review: does each command still carry the guard, and does the brake still stop what it stopped before? | `opus` | `medium` | The tests use a stand-in for Claude, so they can't show all of it, and a miss is costly |

To queue it, once this is approved and on `main`, for `python3 autopilot.py`:

```
add --repo autopilot --id autopilot-agent-interface --type build --source docs/specs/2027-01-01-agent-interface-design.md --model opus --effort medium --task "Build it"
```

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | A worker whose use can't be read for 10 minutes is stopped and counts as failed. In the conversation it was to be paused | A paused one goes on by itself, and would run another 10 minutes without a brake, again and again. Two failures in a row already stop autopilot and tell you | It pauses until you run it again. The next tasks still start, each for 10 minutes |
| 2 | "I have no plan" is a setting, and isn't noticed by itself | Claude Code gives the same answer without a plan as when it is signed out ([tried](#what-was-tried)). Guessing would drop your limits whenever you are signed out | Nothing else tells the two apart today |
| 3 | The screens that show what a worker wrote and ran go on reading Claude Code's files directly | They are over 600 lines about one format. A second agent first has to show what it keeps at all | A much larger change, designed for a format nobody has seen yet |
| 4 | Claude Code goes on making the worktree of a new task | It may do more than `git worktree add`, such as copying files that git ignores. Doing it ourselves could change what workers find | Autopilot makes each worktree, as it does for stacked tasks. Then that has to be compared first |
| 5 | Your own sessions get no such check. The brake passes them over if their use can't be read, as now | The format is the same, so a worker finds out soon | `watch` needs a rule for which quiet session is a fault |

## What it does

### Without a plan

- **A new setting, first under "When a task may start"**: "Follow my Claude plan's limits", on by default. Its note: "Switch this off if you
  pay per use or go through a gateway. Then only the dollar limit stops a task that uses too much."
- **With it off**, `claude /usage` is never started. No percentage makes a task wait or pause, also not the one for Fable, and the 5-hour rate
  doesn't either. All else holds: waiting until you are away, the brake, the longest time, and the hour's wait after a task hit a usage limit.
- **Questions about a decision** are sent without looking at the usage.
- **"Room to run"**, on its screen and in the panels, says: "Plan limits are switched off in Settings. The dollar limit still holds." No number is
  shown in the menu, and no old reading.
- **A task that runs already** keeps to the setting it started with, as with the other limits.
- The settings for percentages stay where they are, and do nothing meanwhile.

### When a worker's use can't be read

- It has worked for 10 minutes and not one request with tokens was read since this run began. Then it is stopped, like a runaway. The result is
  `failed`, with: "autopilot can't read how much it uses, so the brake can't hold. Claude Code may have changed its files, or your gateway gives no token counts".
- **One readable request is enough** for the rest of the run. So a long command after it never counts.
- **A paused task that goes on with the step it paused at has 30 minutes.** That step comes before any new request, and may be a long test run.
- A request with 0 tokens in all doesn't count as read: that is what a gateway without counts leaves behind.
- On any session that goes on, only requests since it went on count.
- This holds too while looking at the files fails with an error, which is only printed today.

### Prices

- `local/config.json` may have `"prices"`, in dollars per million tokens: `{"corp/big-one": [4, 5, 8, 0.2, 20]}`. The order is that of `PRICES` in
  `brake.py`: input, written to the cache for 5 minutes, for an hour, read from it, output.
- They are looked at before the built-in ones, in the same way: the first name that is part of the model's name counts.
- **One that isn't five numbers above 0 is passed over**, and the built-in ones decide. A slip there must not switch the brake off.
- A model that no name fits counts as the dearest, as now.
- They also hold for what the page says a question or a follow-up costs to begin (`follow_up.reading`).
- `SHORT_PRICES` is used only when the built-in table gave the price. It must not replace one of the owner's.
- `brake.Meter`, `costs.py` and `page/spent.py` take the `prices` from `store.load_config()`.

## How it is built

Do it in this order, with a commit for each, so that the review can look at the first one as a pure move.

### 1. The move, with no change in what autopilot does

**`core/agent.py`** has the interface, and nothing about Claude:

- `Request`: `id, session, subagent, at, model, input, cache_write, cache_write_long, cache_read, output, fast, cost`. `subagent` is empty for the main
  session. `cost` is in dollars if the agent says it, else `None`. `cache_write` is without `cache_write_long`, so the ledger's `write` is the two
  added, and its `write_1h` is `cache_write_long`.
- `Total`: `cost, least, models`. What the agent itself said a session had cost, up to some moment. `least` is true if that leaves out a model.
  `models` is `{model: {"cost", "in", "write", "write_1h", "read", "out"}}`, by the names that the ledger uses.
- `File`: `began, told, requests, odd`, what one file of a session says, as `costs.File` does now. `told` is a list of `(when, Total)`, `requests` a list of
  `Request`, one for each line that has one, and `odd` the times of the answers whose tokens can't be read.
- `Subagent`: `about, file`, as `costs.Agent` is now.
- `Result`: `report, models, cost, error, paused, lost, gone, limited, resets`. `resets` is when the limit in the error resets, or `None`. The four before it are
  true or false, and several can be true at once. `lost` is an answer of a resumed worker that isn't JSON, or one whose `stop_reason` is `tool_deferred_unavailable`, which is JSON. `gone` is only the text "No conversation found".
- `Agent`, an abstract class. What is **required** is abstract, so an agent without it can't be made:

| Method | Gives | Today in |
|---|---|---|
| `work(job)`, `ask(job)` | the command for a worker, and for a question about a decision | `worker.launch`, `asking.run` |
| `env(worker=False)` | the environment for it. For a worker also the hour that agents in the background get | `shell.clean_env`, and `WAIT` in `worker.launch` |
| `result(out, err, code, resumes)` | a `Result` | `worker.launch`, `asking.run`, `USAGE_LIMIT`, `GONE`, and `reset_time` in `asking.in_words` |
| `guard(session)` | what blocks merges and pushes to `main`, and pauses. `work` has to use it | `worker.worker_settings` |
| `runs(command, session)` | whether this line of `ps` is that worker | `worker.stop_session` |
| `reader()` | an object whose `new(since, session=None)` gives the `Request`s that are new since its last call, of one session or of all. Its `names` is `{session: (title, folder)}`, as far as the lines it read said | `brake.Meter.read`, `begins`, `look`, `session_of`, `transcripts`, `named`, and `peaks.Month.seen` |

- What is **optional** has a default that says nothing is known. For `last_active` that is raising `OSError`, which counts as "they may be working". `None`
  would mean that the owner is away, and tasks would start while they work:

| Method | Gives | Today in |
|---|---|---|
| `usage(now)` | `(limits, None)` or `(None, why not)` | `usage.read`, `parse`, `reset_time` |
| `last_active(since, workers)` | when the owner last used it | `owner.active`, `last_request` |
| `remembers(session)`, `last_request(session)`, `title(session)` | whether it still has the session, its last `Request`, and `(title, folder)` | `follow_up.remembered`, `reading`, `brake.Titles` |
| `recorded(session, subagents=True)` | `(File, [Subagent])`, the oldest first, or `None` if it has no such session. Without `subagents` the list is empty | `costs.read`, `request`, `about`, `files` |
| `open_sessions()` | `(list, None)` or `(None, why not)` | `sessions.read` |
| `connected()`, `connect(yes)` | the hook that stops the owner's own sessions | `brake.py`, with `command` and `others` |
| `knows(model)`, `MODELS`, `EFFORTS`, `PROGRAM` | what can be chosen, and the command that has to be on the `PATH` | `taskfile.py`, `always.on` |

- `of(name="claude")` gives the agent, and imports its module only then. It keeps one instance for each name, as what `title` and `recorded` read is
  kept in it. Without that, each request of the page would read large files again.

**`core/claude.py`** has `class Claude(Agent)`, which takes over the code named above, with its comments. `TRANSCRIPTS` moves from `owner.py` to
`transcript.py`, which stays the one place that knows where the files are. `transcript.py` and `claude.py` import neither `brake`, `worker`, `usage`, `owner`
nor `sessions`. For that, a few names move too:

- `STOPPED` goes from `brake.py` to `store.py`, beside `PAUSES`. The hook's command needs it, and so does what stays in `brake.py`.
- `SETTINGS` goes to `claude.py`. `hook` in `autopilot.py` and `days_kept` in `page/session.py` read it too. The second one catches `AttributeError`, so
  if it is missed there, the page says 30 days without any error.
- The labels in `/usage`, such as "Current session", go from `usage.LIMITS` to `claude.py`, by key. `LIMITS` then has four fields, and `always.Watch.over` and
  `usage.usage` unpack it.
- `USAGE` and `OWN`, the names of autopilot's own sessions, go from `sessions.py` to `agent.py`.

**Also to move or to change**, or the new `Rules` test fails or a screen breaks:

- `shell.claude()` goes to `claude.py`, as it names `AUTOPILOT_CLAUDE`.
- `costs.save` asks `recorded()` for each session instead of looking through `TRANSCRIPTS`. `line_of` and `told_alone` take the session, not a path.
- `page/data.py` reads `sessions.OWN`, which is then in `agent.py`.
- `brake.connect` in `autopilot.py` and `brake.connected` in `page/climbs.py` become the agent's.

**What stays where it is:**

- `worker.py`: starting the process, the loop that watches it, the time limit, stopping it with what it started, and the ledger.
- `brake.py`: `PRICES`, `cost(request, prices)`, the 10 minutes, adding up, and what to do then. `Meter` only takes `Request`s. A cost that
  the agent gives counts before the prices. `called()`, which words a session's name, stays too.
- `costs.py`: `part`, `more`, `line_of`, `told_alone` and saving to the ledger, which keeps its format. It prices each `Request` with `brake.cost`, and
  only then keeps the dearest line of each, as `later()` does. `Request`, `File` and `Agent` go from it to `agent.py`, the last as `Subagent`.
- `usage.py`: the marks, the rate, and what is saved. `sessions.py`: sorting the list out.
- `agents/guard.py` and `agents/stopped.py`: not touched.

**What reads the files through the brake or `costs.py`** goes through the agent too:

- `page/peaks.py`: `Month` goes. It is a `Meter` with a window of 30 days, and the names come from `meter.reader.names`. A kept name still counts for more
  than the folder's. `highest()` counts subagents by `Request.subagent`, not by file.
- `page/climbs.py`: `meter.look()` without a list of files, and `agent.title()` for `brake.Titles`, which moves to `claude.py` with `named`.
- `page/spent.py`: `agent.recorded()` for `costs.files` and `transcript.of`. Keeping what was read of a file until its size changes moves into `claude.py`.
- `Meter.look(session=None)` asks its reader. `Meter.used` and `helped` tell subagents apart by `Request.subagent`.

**Rules that are easy to lose in the move:**

- `reader.names` is read from a session's own file only, not from those of its subagents, which have a folder too.
- `last_request` takes the last answer with its use, also one of `<synthetic>`, as `follow_up.reading` does. `reader` and `recorded` go on as their code does today.
- `worker.tidy` copies a fixed list of the claim's keys into its result. `agent` is one of them.
- A request has a line for each part of its answer. The dearest counts, and its time and session are those of the first line that was seen.
- Of several files, the oldest is read first, or a fork would pay for what it copied.
- A `lost` follow-up whose text also names a usage limit ends as `limited`, as in `how_it_ended`.
- `asking.py` makes a new copy, and says that Claude Code deleted the session, only if the answer is `gone`. Every question resumes a session, so with
  `lost` each crash would pay for a new copy.
- `follow_up.reading` prices the whole session as written to the cache for an hour. It makes a `Request` of its own for that: all input tokens of the last one in
  `cache_write_long`, no output, `fast` false and `cost` `None`.
- `worker_settings()` is called in the check in `AGENTS.md`. Change that line to the new place.

**The ledger** gets `"agent": "claude"` on each claim and result, also on those that `worker.tidy` writes. Whatever looks at a session asks
`agent.of(event.get("agent", "claude"))`. Older lines have none, and are Claude's. `follow_up.remembered` and `reading` get only a session ID from their callers
in `decisions.py`, `asking.py`, `page/cards.py` and `page/nights.py`. They go on with `agent.of()` until there is a second agent.

### 2. Without a plan

- `tick(START, "follow_plan", True, …)` in `core/settings.py`. `usage.followed(config)` reads it, and is asked before each reading: in `always.Watch`
  (`decide`, `after_a_limit`), `pausing.Pause.check`, `asking.full`, `asking.in_words`, `worker.work` and `usage.usage`.
- No reading because it is off isn't a failed one: nothing is logged, and `unread` stays 0.
- `usage.usage()` gives `{"live": false, "limits": [], "saved": null, "plan": false}`, and `"plan": true` otherwise. `page/src/screens/room/Room.tsx` shows the sentence only if `plan` is `false`:
  `useUsage` in `page/src/api/queries.ts` makes up an answer without it when the request is refused.
  The panels in `page/src/parts/Room.tsx` would call empty limits "Usage unknown": `missing()` there looks at `plan === false` first. `Usage` in
  `page/src/api/server.ts` gets `plan?: boolean`. What the screen says of the amber and red marks then goes, also in `may()`.
- `save_settings` in `page/actions.py` forgets the kept `/usage` also when this setting changes. Today it does so only for `limits.stop_at_…`.

### 3. The brake that can't see

- `brake.Worker` remembers whether it read a request with tokens that is no older than this run. It asks this also when reading failed.
  It notes when this run began by itself, when it is made. Its `since` won't do: it is 0 for a new task and one that goes on, and for a
  follow-up it can be from before a pause. `Meter` keeps for each request whether it had tokens, as its cost alone doesn't tell.
- The 10 minutes are `BLIND = float(os.environ.get("AUTOPILOT_BLIND", 600))`, by `time.monotonic()`, so that a sleeping Mac doesn't count.
  It is three times that if the run got no message, which is when it goes on at a step (`kind.message()` is empty).
- `worker.launch` has to tell it from a `Runaway`, as its result is `failed`.

### The docs

`docs/how-it-works.md` gets the setting, what happens when the use can't be read, `prices`, the new modules, and a short part on gateways:

- Put `ANTHROPIC_BASE_URL` and the key under `env` in `~/.claude/settings.json`. Variables from your shell don't reach autopilot once macOS runs it.
- If the gateway has names of its own, set `ANTHROPIC_DEFAULT_OPUS_MODEL` and the like there too. Tasks go on saying `opus`.
- Switch the new setting off, and give `prices` for those names.

## Acceptance checks

The move:

- [ ] Given the stand-in for Claude, when a new task, a stacked one, one about a fork's PR, a paused one and a question run, then the arguments are the
  same as on `main` before this, apart from session IDs and folders. Write the expected lists out in the test, taken from `main`.
- [ ] Given a class that has all required methods but `guard`, or all but `reader`, when it is made, then Python refuses with a `TypeError`.
- [ ] `Rules` has a new test: `TRANSCRIPTS`, `CLAUDE_CODE_`, `"cost-state"`, `AUTOPILOT_CLAUDE`, `structured_output`, `tool_deferred`, `--resume` and `/usage"` are in no file of `core/` but
  `claude.py` and `transcript.py`. `always.on` may name `AUTOPILOT_CLAUDE`, which it passes on. It fails on `main` as it is now.
- [ ] Given a ledger whose lines have no `agent`, when the owner sends changes to a finished task, then its session goes on.
- [ ] Given a copy that answers a question and ends with other text than JSON, such as "Segmentation fault", then no new copy is made, and the page shows that text.
- [ ] The tests in `tests/test_brake.py`, `test_page.py`, `test_costs.py`, `test_peaks.py` and `test_climbs.py` expect the same numbers, names and times as
  before. Only how they call the code may change.

Without a plan:

- [ ] Given the setting is off and the stand-in says the weekly limit is 95% used, when `watch` runs, then the task starts and ends as `done`, and the stand-in never got `/usage`.
- [ ] Given the setting is on and the answer has no percentages, then it says "can't read your usage" and nothing starts, as now.
- [ ] Given it is off and `usage.json` holds an old reading of 99%, then a running task doesn't pause, a question is answered, and the page shows the sentence and no number.
- [ ] Given it is switched on again on the page, then the next answer of `/usage` has the limits, without a wait of 3 minutes.

The brake:

- [ ] Given `AUTOPILOT_BLIND=1` and a worker whose file has no readable request, then the result is `failed` with the reason above. The same with a request of 0 tokens, and with no file at all.
- [ ] Given the same and one request with 1 token since the run began, then it goes on to `done`.
- [ ] Given a task that was paused at a step, with readable requests from before the pause only, when it goes on, then it still runs after 2 seconds, and is stopped
  after 3. One that was cut off, and so gets a message, is stopped after 1.
- [ ] Given `"prices": {"corp/big-one": [1, 1, 1, 1, 1]}` and a million tokens of output of `corp/big-one`, then that cost $1. With `[1, 1]`, `"cheap"` or a 0 in it, it cost $50.

**Verify with:**

```
python3 tests/test_autopilot.py Braking Pausing PausingByHand GoingOn Starting Holding Surviving OnAndOff Answers Unanswered Copies
python3 tests/test_autopilot.py Running AnUpdate Sending Ending Hindered Sessions Session Settings Guard GuardPauses Page
python3 tests/test_autopilot.py Saving Reading Peaks Climbing
python3 tests/test_autopilot.py Rules
python3 tests/shots.py --help
```

Then look at "Room to run", the settings, the brake and Statistics with `shots.py`, and try the guard live as `AGENTS.md` says. CI runs all tests on the PR.

## What was tried

With Claude Code 2.1.358 on 1 January 2027, a throwaway settings folder, and a stand-in for a gateway on this Mac:

- **The address under `env` in the settings is enough**, also with `--setting-sources user`, which workers on a fork's PR get.
- **`claude -p /usage` gives the same text without a plan and signed out**: "Estimated cost: $0.0000" and no percentages. With a plan it
  begins "You are currently using your subscription".
- **The session's file has the model's name as the gateway knows it**, such as `corp/big-one`, and its token counts.
- **`ANTHROPIC_DEFAULT_OPUS_MODEL` works**: `--model opus` asked the gateway for `corp/big-one`.
- **A gateway that gives no counts** leaves 0 for each of them, so the brake would see $0 whatever is used.

No real gateway was tried.

## Out of scope

- A second agent, a setting to choose one, and a list of what an agent can do. With one agent, nothing would use them.
- What `page/session.py` and `page/inside.py` read, and the command on the page that opens a copy of a session. They only follow `TRANSCRIPTS` and `SETTINGS`.
- Measuring the use at a gateway, or with OpenTelemetry.
- Other words on the page that name Claude.

## Decided already

- The interface is to an agent's command line, not to a model. A gateway is no agent of its own: it is Claude Code with another address.
- The use comes from the agent, not from a gateway. For Claude that is its files, because the brake also looks at the owner's own sessions, which live output doesn't have.
- The brake counts dollars, not tokens, with one table of prices for all agents.
- Blocking merges and giving the use while it runs are required of every agent.
- Workers go on starting with `claude -p`.

## Agent may decide

The form of `job`, where the tests go, and how `claude.py` is ordered. Also names, if one is taken. If `claude.py` gets over about 450 lines, part of it may go into `transcript.py`.

## Needs

Nothing new. [The brake on the page](https://github.com/melkodary/autopilot/blob/a02faa380ef4d6ecbfa1dc10fdf4dfa4f2c9c2e2/docs/specs/2027-01-01-brake-design.md), which is built, and the dropped spec for [statistics](https://github.com/melkodary/autopilot/blob/6d4e66de28f20aef219bdc0a254b5beb7d4c8107/docs/specs/2027-01-01-statistics-design.md) read the same files and prices.
None has to come first, but whichever is built later has to follow the other.
