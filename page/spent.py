"""What a worker cost and which subagents it started, read from what Claude Code keeps of its session.

Claude Code deletes that after a while (30 days, unless the owner set another time). Then nothing is known.
"""
import json
from datetime import datetime

import always

PLAIN = ("general-purpose", "claude", "fork")  # kinds of agent that say nothing about the role
known = {}


def lines(path):
    """What the transcript's lines hold, without those that are cut off or have neither a time nor a cost."""
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"timestamp"' in line or '"cost-state"' in line:
                try:
                    yield json.loads(line)
                except ValueError:
                    pass  # being written now


def time_of(line):
    return datetime.fromisoformat(line["timestamp"]) if line.get("timestamp") else None


def totals(path):
    """[(when, the session's cost until then, whether that is all of it)], one for each time it ended."""
    found, at = [], None
    for line in lines(path):
        if line.get("type") == "cost-state" and at:
            found.append((at, line["totalCostUSD"], not line.get("hasUnknownModelCost")))
        at = time_of(line) or at
    return found


def model_name(model):
    """claude-opus-5-6 is Opus 5.6, and opus is Opus."""
    family, _, number = model.removeprefix("claude-").partition("-")
    return f"{family.capitalize()} {number.replace('-', '.')}".strip()


def agent(meta):
    """(when it started, its role, what it ran on), or None if it isn't one the worker started."""
    about = json.loads(meta.read_text())
    if not about.get("description"):
        return None
    at = next(filter(None, map(time_of, lines(meta.with_name(meta.name.replace(".meta.json", ".jsonl"))))), None)
    kind, model, effort = about.get("agentType"), about.get("model"), about.get("effort")
    on = [kind if kind not in PLAIN else None, model_name(model) if model else None, f"{effort} effort" if effort else None]
    return at and (at, about["description"], ", ".join(filter(None, on)))


def cached(make, path):
    """The answer for this file, worked out again only when the file has grown."""
    stat = path.stat()
    size = stat.st_size, stat.st_mtime_ns
    if known.get(path, (None,))[0] != size:
        known[path] = size, make(path)
    return known[path][1]


def spent(session, start, end):
    """The cost and the subagents of the part of this session that began at `start`. `end` is when it went
    on after a pause, or None. The cost is empty until the worker ends, and the subagents are None if
    nothing is left to read."""
    try:
        path = next(always.TRANSCRIPTS.glob(f"*/{session}.jsonl"), None)
        if not path:
            return {"cost": "", "agents": None}
        costs = cached(totals, path)
        agents = [cached(agent, m) for m in path.with_suffix("").glob("subagents/**/*.meta.json")]
        return part(costs, agents, start, end)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"cost": "", "agents": None}  # Claude Code may change what it keeps, and the page must go on


def part(costs, agents, start, end):
    before = [c for c in costs if c[0] < start]
    until = [c for c in costs if not end or c[0] < end]
    cost = ""
    if len(until) > len(before):
        dollars = until[-1][1] - (before[-1][1] if before else 0)
        cost = f"{'' if until[-1][2] else 'At least '}${dollars:,.2f} at API prices"
    return {"cost": cost, "agents": [{"role": role, "on": on} for at, role, on in sorted(filter(None, agents))
                                     if at >= start and (not end or at < end)]}
