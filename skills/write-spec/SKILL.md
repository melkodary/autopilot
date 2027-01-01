---
name: write-spec
description: Write a spec that someone else can build without asking. It says what the work does, how to check it, what was assumed, and which agents (model and effort) build and review each phase. Use when the user says "write a spec", "spec this", "write the spec" or asks to turn an idea, a mockup or what was just discussed into a spec, or asks which agent should build a spec that is there. Not for queueing a spec or an idea for later (queue), building one, or a quick plan that stays in the chat.
---

# Write a spec

The reader is an agent that has only the repo and the spec. It saw none of this conversation, and nobody
answers its questions. The user reads it first, to approve it.

**Keep it as short as the work allows.** If a sentence or two say the whole change, it needs no spec: give the change, a
check, who builds it and who reviews it in the chat. If the user still wants a file, those four are all of it. Otherwise aim
for about a page for each PR, and leave out what would be empty. The table of agents always stays, also where
the repo's own form has no place for it.

1. **Find the repo's own way.** Look at its guide and its latest specs for the place, the name and the form, and
   follow those. With none, start from [template.md](template.md), in `docs/specs/`.
2. **Gather what is settled.** Everything the user chose or turned down in this conversation goes in, in the last
   version they gave.
3. **Read the code it touches** before you write how it is built. Name real files and functions. If the design
   depends on something you aren't sure of, such as whether it is fast enough, try it, and write down what came out. Keep
   private names and data out of it.
4. **Settle the rest yourself**, and list it as assumed, riskiest first, with what changes if the user disagrees. Ask
   only about what you can't settle and what would change the whole design.
5. **Keep it in one phase**, unless it is too much to review well as one PR, or one part must be merged and used before
   the next can be right. Each phase costs a new start and a review of its own, and works on its own once it is merged.
6. **Name the agents**: see below.
7. **Write checks that can fail.** Given / When / Then, with real values, and the edges: nothing there yet, exactly at the
   limit, a part that can't be read. Then the exact commands that verify it.
8. **If it adds a screen or changes how one is laid out**, link a mockup that opens in a browser, and say which of the
   two is right where they differ. For a button or a line of text, words will do.
9. **Have another agent review the spec**, once, before the user gets it. Every spec, also a short one.
   - It gets the spec, what the user asked for and chose, and the repo. Not your reasons.
   - Ask only for what would make the build go wrong: something the code contradicts, a choice of the user's that is
     missing, a link, name or command that isn't real, a check that can't fail, an agent too weak or too dear.
   - `sonnet`, `medium` is enough where the work follows a known pattern. `opus`, `medium` where the design is new or a
     mistake is costly.
   - Fix what is right. Review again only if the design changed.

Mark it as a draft that is not approved. Write documents only, no product code. Then tell the user in a few lines what
to look at first: the riskiest assumptions, anything that turned out otherwise than was said before, and what the review
found that you left as it is. Only they approve it.

## The agents

One table near the top, after why it is done, so the user can change it while they approve:

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| 1: live figures | Lead and build | `opus` | `medium` | The behaviour is settled, but a mistake here stops the user's own work |
| 1 | Review: does it still stop what it stopped before? | `opus` | `medium` | The tests can't show all of it, and a miss is costly |
| 2: history | Lead and build | `sonnet` | `medium` | It follows phase 1, and nothing in it can do harm |
| 2 | Review: an empty history, a file that is cut short | `sonnet` | `low` | The checks catch most of it |

- **Each phase has one row with "Lead"**, for the agent that runs it, **and one with "Review"**. Work that goes to another
  agent has its own row, with its files. Two that write at the same time never share a file.
- **Fable 5.2 never implements.** Never name it for work that changes the product, its tests or its settings, nor for the fixes
  after a review. It may write a spec, review, or lead a phase where other agents in the table do all of that.
- **One agent builds the whole phase, unless splitting is cheaper.** Each extra one has to be briefed, reads the code
  again and has to be checked. Give work away only if a cheaper model can do a good part of it from a short brief, or
  if it needs a stronger one than the rest. That it is another kind of work, or would be done sooner, is not enough.
- **Take the cheapest model that is sure to be enough**, with the reason from this work. A cheap one that fails costs more than
  the right one.
  - `haiku`: edits that are fully spelled out, such as a rename, where a command shows that they are right.
  - `sonnet`: work that follows a pattern in the repo and has good tests.
  - `opus`: work that is hard to test or to undo, or that has no pattern to follow.
- **Effort**: `low` when the steps are spelled out, `medium` when the builder works them out, `high` when it still has to
  design something. Higher only with a reason from this work.
- **Every implementation is reviewed**, also a change of one line, by one agent that built none of it. Once, for the whole phase,
  before its PR is called ready.
  - It gets the spec and the change, not the builder's account. The row says what to look at first.
  - Choose it by what a missed mistake costs, not by who built it.
  - The builder fixes what is right. Only a fix that changes the design is reviewed again.
- **Say which phase needs another one merged first.** The others can go in any order.
- Write the names as above, and only those that are on offer. If the repo's guide limits who may build, that holds too.

Once approved, the table holds. Whoever leads may change who builds something when the work turns out otherwise, and
says why. The review and the rule on Fable 5.2 always stay.
