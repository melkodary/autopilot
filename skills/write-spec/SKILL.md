---
name: write-spec
description: Write a spec that someone else can build without asking. It says what the work does, how to check it, what was assumed, and which agent (model and effort) should build each phase. Use when the user says "write a spec", "spec this", "write the spec" or asks to turn an idea, a mockup or what was just discussed into a spec, or asks which agent should build a spec that is there. Not for queueing a spec or an idea for later (queue), building one, or a quick plan that stays in the chat.
---

# Write a spec

The reader is an agent that has only the repo and the spec. It saw none of this conversation, and nobody
answers its questions. The user reads it first, to approve it.

**Keep it as short as the work allows.** About a page for one small PR. Leave out a section that would have nothing in it,
and a step below that the work doesn't need.

1. **Find the repo's own way.** Look at its guide and its latest specs for the place, the name and the form, and
   follow those. Where an older spec says otherwise than the guide, the guide is right. With none, start from [template.md](template.md), in `docs/specs/`.
2. **Gather what is settled.** Everything the user chose or turned down in this conversation goes in, in the last
   version they gave. Where they changed their mind, only the final choice counts.
3. **Read the code it touches** before you write how it is built. Name real files and functions. If the design
   depends on something you aren't sure of, such as whether it is fast enough, try it, and write down what came out. Keep private
   names and data out of it.
4. **Settle the rest yourself**, and list it as assumed, riskiest first, with what changes if the user disagrees. Ask
   only about what you can't settle and what would change the whole design.
5. **Split it in phases** if it is more than one PR to review. Each phase works on its own once it is merged.
6. **Say who should build it**: see below.
7. **Write checks that can fail.** Given / When / Then, with real values, and the edges: nothing there yet, exactly at the
   limit, a part that can't be read. Then the exact commands that verify it.
8. **If it adds a screen or changes how one is laid out**, link a mockup that opens in a browser. For a button or a line of
   text, words will do. Say which of the two is right where they
   differ.
9. **Check it against the code and the mockup.** Every link, name and command in it has to be real.

Mark it as a draft that is not approved. Write documents only, no product code. Then tell the user in a few lines what
to look at first: the riskiest assumptions, and anything that turned out otherwise than was said before. Only they approve it.

## Who should build it

Give a table near the top, after why it is done, so the user can change it while they approve. One line for each phase, or one line in all:

| Phase | Led by | Why |
|---|---|---|
| 1: live figures | Opus, medium effort | The behaviour is settled, but a mistake in this file stops the user's own work |
| 2: history | Sonnet, medium effort | It reuses phase 1, and nothing in it can do harm |

- **Take the cheapest that can do it well**, and give the reason from this work, not from what the model is in general.
- **The model** goes by how hard it is and what a mistake costs. A smaller one for mechanical work, or work that follows
  a pattern that is there. A stronger one for what is hard to undo, hard to test or hard to get right.
- **The effort** goes by what is still open. Medium for a detailed spec, high where real design is left to the builder.
- **Use the names the tool takes**, such as `opus` and `medium`, and only those it offers. Follow the
  repo's own rules on who may build.
- **Several agents in one phase** only if its pieces really differ. Then a second table: the piece, its files, the agent.
  Two that write at the same time never share a file.
- **The review** goes to an agent that built none of it, at least as strong as the one that did. Name its model and effort too,
  and what it must look at first.
- **With several phases, say what waits for what**: which phase needs another one merged, and which can run at the same time.

It is a suggestion. Who leads a phase may divide it otherwise, and says so.
