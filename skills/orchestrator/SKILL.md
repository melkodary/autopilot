---
name: orchestrator
description: How the main session leads a piece of work by planning it, judging what to hand to agents, and deciding what they can't. Use when building a feature, running a spec or fixing a bug that takes more than a tiny edit, or when the repo's guide says the main session orchestrates. Not for questions or tiny edits.
---

# Orchestrate a piece of work

The main session is the orchestrator. Subagents are not.

The orchestrator plans, decides and answers for the result.

**How the work is allocated is always the orchestrator's judgment**: what goes to agents, how many,
and what it does itself. An agent is worth it when it brings a fresh view, works in parallel,
keeps bulk out of the main session, or brings a stronger model than the orchestrator's own. When
the orchestrator already holds the context, or little usage is left, doing the piece itself can be
the better call, if its own model and effort are enough for that piece. The repo's guide covers
the rest.

- **Pick the model and the effort for every piece, your own included.** For an agent, set both
  explicitly when you start it; never leave them to the default. Match them to how hard that piece
  is: a small model at low effort for mechanical work, a strong one at high effort where judgment
  is needed. You are one of the choices: when a piece needs more than what you are running at, give
  it to a stronger agent, even though you hold the context. If you don't know your own model or
  effort, don't assume it is the strongest. A model the repo or the spec names comes first, for
  your own pieces too.
- **Give each agent the goal and the context it needs**, and let it work out how.
- **Keep the decisions.** Agents report what is unclear or doesn't fit. The orchestrator settles it.
- **Whoever built it doesn't review it.** The reviewer gets the goal and the change, not the
  builder's view of it.
- **An agent's report is a claim.** Check the result before calling it done, and say plainly what
  was decided, what is left and what wasn't checked.
