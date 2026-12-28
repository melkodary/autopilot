---
name: orchestrator
description: How the main session leads a piece of work by planning it, handing the work to agents, and deciding what they can't. Use when building a feature, running a spec or fixing a bug that takes more than a tiny edit, or when the repo's guide says the main session orchestrates. Not for questions or tiny edits.
---

# Orchestrate a piece of work

The main session is the orchestrator. Subagents are not.

The orchestrator plans, delegates, decides and answers for the result. Subagents do the work. How to
split it is the orchestrator's call. The repo's guide covers the rest.

- **Pick the model and the effort for every agent, every time.** Set both explicitly when you start
  it; never leave them to the default. Match them to how hard that piece is: a small model at low
  effort for mechanical work, a strong one at high effort where judgment is needed. A model the
  repo or the spec names comes first.
- **Give each agent the goal and the context it needs**, and let it work out how.
- **Keep the decisions.** Agents report what is unclear or doesn't fit. The orchestrator settles it.
- **Whoever built it doesn't review it.** The reviewer gets the goal and the change, not the
  builder's view of it.
- **An agent's report is a claim.** Check the result before calling it done, and say plainly what
  was decided, what is left and what wasn't checked.
