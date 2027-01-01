# Research: a limiter that leaves the owner room to work

This is research. The result is a document with a recommendation, not a change to autopilot.

## Why

Autopilot is moving from one nightly run to a program that is always running and starts a task as
soon as one is ready. Workers would then share the plan's limits with the owner during the day,
and could use them up while the owner is planning or building. Today the only brake is a fixed
mark: no new task starts past 70% of the 5-hour limit or 80% of the weekly one. That ignores how
fast usage is growing, when the limit resets, and how much the owner usually needs before then.

The owner wants a limiter that watches the rate of use, learns from past use, projects where it
will end up, and slows or pauses the workers in time, without cutting them off abruptly.

## Questions to answer

1. **Is there a tool for this already?** Look for tools that track, project or limit Claude Code
   usage, such as `ccusage` and Claude Code usage monitors, and for schedulers that pace agents by
   quota. For each serious one: what it measures, whether it projects, whether it can act or only
   shows, how it gets its numbers, its license, and whether it is still maintained. Say plainly
   whether to use one, borrow from one, or build.
2. **What can be measured?** At least: `claude -p "/usage"` (percent and reset time, no tokens, but
   plain text), the token counts per request in Claude Code's local transcripts, and what a worker
   reports when it ends. Can owner use and worker use be told apart? Can tokens be turned into
   percent of a limit well enough to be useful? What is missed, such as use on claude.ai or
   another computer?
3. **How should it project?** Compare two or three simple methods, for example the recent rate,
   the owner's usual use by hour and weekday, and a reserve kept for the owner until the reset.
   Prefer the simplest that works. Say how each does with little history and on an unusual day.
4. **What should it do, and when?** Weigh these from gentle to abrupt: don't start the next task;
   start only small tasks or a cheaper model; ask the running orchestrator to finish its step,
   commit and stop; hold its next tool call in a hook; stop it and resume the same session later;
   freeze the process. For each: does it work with `claude -p` today, what happens to its
   subagents, and what does pausing and resuming cost, for example in a lost prompt cache?
5. **What does the owner see and control?** The least they need: why work is paused, when it is
   expected to go on, and a way to say "keep going" or "leave it all to me".

## What to deliver

`docs/research/usage-limiter.md`, short enough to read in ten minutes:

- the recommendation first, with the simplest version worth building and what to leave out
- the answers above, with a link for every claim about an outside tool
- what was tried and what it showed, kept apart from what was only read
- what is still uncertain, and the decisions that are the owner's

Then a draft spec for the simplest version, in `docs/specs/`, from
[the template](../../skills/write-spec/template.md). Its first line says "Draft, not approved".

## Acceptance checks

- [ ] Every question has an answer, or says what stopped it from being answered.
- [ ] At least two projection methods were run over the owner's past use, and the document says how
      far off each was, without giving the owner's figures.
- [ ] At least one gentle way to pause was tried on a real `claude -p` session in a throwaway repo,
      including going on afterwards, and the document says what happened.
- [ ] Nothing in the repo changed outside `docs/`.

**Verify with:** `python3 tests/test_autopilot.py`

## Out of scope

Building the limiter or the always-on program, changing how tasks are picked, and paid plans or
API billing.

## Decided already

- One owner, one Mac, one plan. No server, no message broker.
- Only Python's standard library in anything autopilot runs. A separate tool may be recommended if
  it is clearly better, with the cost of depending on it.
- The owner's own work comes first. When the projection is unsure, workers wait.
- **This repo is public.** The owner's usage figures, hours, repo names and transcript text stay out
  of files, commits and the PR. Describe results relatively, such as "off by a fifth". Anything
  that needs a real figure goes in the worker's own report, which stays on the owner's Mac.
- The transcripts in `~/.claude/projects` may be read for this, but only the time, model, token
  counts, session id and working folder of each request. Not the messages.
- Keep the research cheap: small models for trials, and a handful of short trial sessions.

## Agent may decide

Which tools deserve a closer look, which methods to compare, and how to test them.

## Needs

Web search, and Claude Code signed in on this Mac.
