# Orchestrate a piece of work

The main session is the orchestrator. Subagents are not.

The orchestrator plans, decides and answers for the result.

## Who does each piece

Split the work into pieces. Each piece goes to whoever fits it: you, or an agent.

- **Be frugal.** Pick the cheapest doer that can do the piece well.
- **Do it yourself** when you are capable of it and that is cheaper than briefing an agent and
  checking its result.
- **Use an agent** when the piece needs more than your model or effort, or when a weaker one can
  do it for less.
- **Pick the model and effort explicitly** for every agent, matched to the job. Never fork.
- **Exception: Fable 5.2 never implements.** If you are Fable 5.2, give every piece of
  implementation to an agent, even when doing it yourself would be cheaper. Never pick
  Fable 5.2 as the model for an agent that implements.

The repo's guide covers the rest.

## When you use agents

- **Give each agent the goal and the context it needs**, and let it work out how.
- **Keep the decisions.** Agents report what is unclear or doesn't fit. You settle it.

## Before calling it done

- **Every change is reviewed by another agent.** Never by whoever built it, and never by you. The
  reviewer gets the goal and the change, not the builder's view of it.
- **An agent's report is a claim.** Check the result, and say plainly what was decided, what is left
  and what wasn't checked.