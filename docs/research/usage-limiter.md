# A limiter that leaves the owner room to work

Research for [this spec](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-27-usage-limiter-research.md), done on 30 December 2026 with
Claude Code 2.1.358. The draft spec that follows from it is
[here](https://github.com/melkodary/autopilot/blob/1691179cf5ad6336bc5417f64bffa81b570aad62/docs/specs/2026-12-30-usage-limiter-design.md).

## Recommendation

**Build a small one, with three rules.** No tool found does all of it, and each rule is little code.

1. **Yield to the owner.** Start a task only when the owner hasn't used Claude Code for 30 minutes
   and usage is under the marks autopilot already has (70% of the 5-hour limit, 80% of the week).
2. **Pause a running worker early.** Do it at 85% of the 5-hour limit or 90% of
   the week. Do it sooner if the owner is
   back and the last hour's rate would use up the limit before it resets.
3. **Pause at the main session's next step.** A hook defers its next tool call. Subagents finish what
   they are doing, the session ends cleanly, and the same session goes on later.

Read the percentages from Claude Code itself (`claude -p "/usage"`), as the page already does. Don't
estimate them from tokens.

**Leave out:** learning by hour and weekday, forecasting the week, choosing cheaper models, a message
that asks the worker to stop, and freezing the process. The reasons are below.

## 1. Is there a tool for this already?

Several show usage, a few warn, and none found both yields to the owner and pauses a `claude -p`
worker with its subagents. This is from their own documentation. None was installed.

| Tool | Numbers from | Projects | Acts | License, last push |
|---|---|---|---|---|
| [ccusage](https://github.com/ccusage/ccusage) | Local transcripts | [Current rate](https://ccusage.com/guide/blocks-reports), against a token limit you give or your largest past window | No | MIT, Dec 2026 |
| [Claude Code Usage Monitor](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor) | Official percentages through the status line, else local estimates | Yes | No, but has exit codes for scripts | MIT, Dec 2026 |
| [ccburn](https://github.com/JuanjoFuchs/ccburn) | Official percentages through the status line, or the account's usage API | Pace against the clock | No, but gives JSON | MIT, Dec 2026 |
| [claude-pacer](https://github.com/drpwchen/claude-pacer) | Official percentages through the status line | Go, pace or stop | Tells Claude to wrap up at 85% and 93% | MIT, Dec 2026 |
| [claude-powernap](https://github.com/asiagenawi/claude-powernap) | An unpublished usage API, else local estimates | Current rate | Warns the session at 90%, then resumes it after the reset | MIT, Oct 2026 |
| [sleepless-agent](https://github.com/context-machine-lab/sleepless-agent) | `claude /usage` | No | Starts no new tasks past a day mark and a night mark | MIT, Mar 2026 |

**Verdict: build, and borrow two ideas.** claude-powernap and claude-pacer are the closest: both act
before the limit, through a hook. Neither's documentation mentions
telling the owner's work from a worker's. Both rely on Claude
following a message, which subagents ignored in the trials below. claude-powernap also reads the
sign-in token to call an API that its own documentation calls a grey area. Both are small projects.

## 2. What can be measured?

| Source | Gives | Good for |
|---|---|---|
| `claude -p "/usage"` | Percent and reset time for each limit | **The limiter.** The page already reads it. It is plain text, so it can change |
| `claude -p` with `stream-json` | `rate_limit_event`: percent and reset for both limits, while a worker runs | A later improvement. [Documented](https://code.claude.com/docs/en/agent-sdk/python#ratelimitevent) for changes of status only, and the part with both limits isn't documented |
| [Status line](https://code.claude.com/docs/en/statusline) | The same percentages, documented | Sessions in a terminal. Not a program that runs by itself |
| Local transcripts | Time, model and tokens of each request | Who is working now |
| A worker's result | Its tokens and an [estimated cost](https://code.claude.com/docs/en/headless) | Learning what a task costs |

- **Owner or worker?** Yes, on this Mac. Each request in the transcripts carries its session and how it
  was started, `sdk-cli` for `claude -p`. Autopilot also records its workers' session ids.
- **Tokens to percent?** Not well enough. Claude Code records when a limit is hit, so past 5-hour
  windows that reached 100% could be compared. Priced at the
  [API's rates](https://platform.claude.com/docs/en/about-claude/pricing), their use was typically a
  sixth from the middle one, and up to two fifths. By the week it was worse: one week held more than
  twice the use that had filled an earlier one. The cause can't be seen from here.
- **What is missed?** The percentages cover the account. The transcripts miss claude.ai, the phone and
  other computers, so the owner can look idle while working there.

## 3. How should it project?

Each method was run over the 5-hour windows in seven weeks of history on this Mac, using only what was
known at that moment. Errors are in parts of a full 5-hour limit.

| Method | 1 hour in | 2 hours | 3 hours | 4 hours |
|---|---|---|---|---|
| Nothing more is used | 0.49 | 0.36 | 0.22 | 0.10 |
| Rate of the last hour | 0.39 | 0.27 | 0.14 | 0.06 |
| Usual use at these hours | 0.41 | 0.31 | 0.19 | 0.09 |
| Half rate, half usual | **0.28** | **0.22** | **0.12** | **0.06** |

- **No method is good early.** Even the best is off by more than a quarter of the limit after an hour.
- **Projecting warns too often.** Every method that saw all the real limit hits coming also warned in
  a third or more of the windows that never got there. That is fine for pausing a worker, which costs
  little, and only when the owner is there to be protected.
- **Weekday habits made it worse** than plain habits: too little history.
- **A reserve from past use is too small when it matters.** Set to cover the owner 8 times in 10, it
  covered them about 7 in 10, and early in a window it had to be so large that a worker would rarely start.
- **Being idle tells more than any forecast.** After 30 idle minutes, the owner used about a fifth of
  what they used when active, and in most cases nothing more in that window.
- **A plain mark gives time to act.** Before the real hits, use passed 85% at least 10 minutes earlier.
  Checking every 5 minutes is enough for the owner's use alone. A worker on top shortens that.
- **The week can't be forecast early.** On its first day, every method was off by most of a week's use
  or more. Only on the last day or so was one close.

**With little history** the rate needs an hour, being idle needs none, and habits need weeks. **On an
unusual day** habits fail, and the rate and being idle still follow what happens.

## 4. What should it do, and when?

Tried on real `claude -p` sessions with Haiku, in throwaway repos. Each did six small steps, and the
pause came at the third tool call.

| Way | What happened | Verdict |
|---|---|---|
| Don't start the next task | Works today | **Use first** |
| Smaller task or cheaper model | Not tried. A task has no size, and the owner chose its model | Leave out |
| Ask the worker to stop, by a hook's message | The main session finished its step, committed, stopped, and went on later (2 of 2). With a subagent at work, all six steps ran anyway (2 of 2), also when the subagent got the message | Unreliable |
| Defer every tool call | Without subagents, it went on exactly where it was (2 of 2). A subagent was cut off, its report was lost, and a new one had to be started | Too abrupt |
| **Defer only the main session's calls** | Subagents finished, then the main session stopped before its next step. On resuming it ran that step, and nothing was lost (2 of 2: one subagent in the foreground, two in the background) | **Use this** |
| Hold the tool call inside the hook | Works, also in a subagent. But the process has to stay alive, and a hook is [cut off after 10 minutes](https://code.claude.com/docs/en/hooks#timeouts) unless set otherwise | For short waits only |
| Stop with SIGTERM, then resume | The step under way was lost. The session noticed and did it again | Last resort |
| Freeze with SIGSTOP | Went on after 25 seconds. A long freeze during a request wasn't tried | Leave out |

About [deferring](https://code.claude.com/docs/en/hooks#defer-a-tool-call-for-later):

- The result says `stop_reason: "tool_deferred"` and has no report. Autopilot would call that a failure
  today, so it must learn the difference.
- Resume with `--resume` and **no prompt**, and pass the permission mode and settings again.
- The hook must let `StructuredOutput` through. In one trial it held back a finished worker's report.
- In auto mode the deferred call is refused once on resuming ("no verdict"), and Claude makes it again.
- The pause isn't instant: it waits for a long subagent or command to end.

**What it costs.** The main session's prompt cache [lasts an hour](https://code.claude.com/docs/en/prompt-caching#cache-lifetime)
on a subscription. After a longer pause, the whole conversation is written to the cache again, which on
Opus 5.6 [costs 40 times](https://platform.claude.com/docs/en/about-claude/pricing) as much as reading
it. That happens once per long pause, so pausing often in short bursts is the thing to avoid. How the
plan's limits weigh this isn't published.

## 5. What does the owner see and control?

- **One line on the page:** "Paused: you're working. Goes on when you've been away for 30 minutes", or
  "Paused at 85% of the 5-hour limit. Goes on after 22:10."
- **Two buttons:** "Keep going" ignores the owner being active until the next reset, but not the marks.
  "Pause autopilot" pauses now and starts nothing until it is pressed again.

## Tried, and only read

- **Tried:** the six ways to pause a running worker, in twelve short sessions; the projection
  methods; comparing tokens with limits; `/usage`; the events in `stream-json`.
- **Only read:** everything about the outside tools, how long the cache lasts, and prices.

## Still uncertain

- **Real workers are bigger.** The trials used Haiku, tiny tasks and pauses of seconds. A pause of hours
  on a long Opus session in auto mode wasn't tried.
- **What a task costs is unknown,** because no autopilot worker has finished one yet.
- **The history has no worker use in it**, few limit hits, and window starts that were partly worked out.
  Most of those that could be checked were exact, and the worst was 50 minutes off.
- **The history is in priced tokens**, which section 2 shows to be a rough stand-in for percent.

## For the owner to decide

1. Is 30 minutes away the right time before workers start? Shorter gets more done, longer interrupts less.
2. May workers use the week up to 80% whenever you're away, or should they also stay under an even pace
   (no more than half by midweek)? That protects late-week work, and leaves more unused.
3. Is it fine that a pause can take a while, because running subagents finish first?
