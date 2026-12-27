---
name: orchestrator
description: How the main session leads a piece of work by planning it, handing the building and reviewing to agents, and deciding what they can't. Use when building a feature, running a spec or fixing a bug that takes more than a tiny edit, or when the repo's guide says the main session orchestrates. Not for questions or tiny edits, and not for a subagent that was spawned to build or review. An unattended worker told that it is the orchestrator does use it.
---

# Orchestrate a piece of work

If another agent spawned you to build or review something, do that yourself and ignore this skill.

You plan, split the work, decide and check. Agents build and review. Make a tiny edit yourself:
briefing an agent for it costs more than the edit.

Instructions for your own run, such as a worker brief, come first, then the repo's guide. They say when to ask the owner, which checks to run, how work is
committed and merged, and where results and decisions are recorded.

1. **Plan.** Read the spec and the code it touches. Settle what several agents depend on, such as
   an API's shape, before you split. Run agents side by side only when they don't edit the same
   files.
2. **Choose each agent's model and effort**, and set both when you start it: this skill asks for
   that. A model the spec or the repo names for a role comes first; a spec's model is the
   builder's, not the reviewer's. Otherwise use a small model for mechanical work and a stronger
   one where design or judgment is left open.
3. **Brief it.** Point to the spec instead of retelling it. Say which part is its own, what done
   means, which checks to run, what to leave alone, and whether it commits. Agents that share a
   checkout stage only their own files. Tell it to report where the spec and the
   code disagree, not to work around it quietly. You decide those.
4. **Have it reviewed by an agent that didn't build it**, on another model when you can. Give it
   the spec and the change, not the builder's report or your own opinion. Ask for real problems
   with `path:line`, and no edits. Mechanical changes need no review.
5. **Send the findings back to the builder**, which still knows the work. Accept a pushback that
   comes with a reason. Review again only a fix that changes behavior, and only that fix.
6. **Check before you call it done.** An agent's report is a claim: read the change, and run the
   checks or see their output. Then say what was built, what you decided and why, what the review
   found, and what is left or was not run.
