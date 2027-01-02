"""What a worker cost and which subagents it started, in words.

That is saved in the ledger when a run has ended. Until then it is read from what Claude Code keeps of the session, as core/costs.py
knows it. What a worker does now, and everything it wrote and ran, is in session.py.
"""
import costs
import transcript

PLAIN = ("general-purpose", "claude", "fork")  # kinds of agent that say nothing about the role
ABOUT = {"told": "", "least": "At least ", "counted": "About "}
known = {}


def model_name(model):
    """claude-opus-5-6 is Opus 5.6, and opus is Opus."""
    family, _, number = model.removeprefix("claude-").partition("-")
    return f"{family.capitalize()} {number.replace('-', '.')}".strip()


def cached(path):
    """What this file says, read again only when it has grown."""
    stat = path.stat()
    size = stat.st_size, stat.st_mtime_ns
    if known.get(path, (None,))[0] != size:
        known[path] = size, costs.read(path)
    return known[path][1]


def spent(line, session, start, end):
    """The cost and the subagents of the part of this session that began at `start`. `line` is what was saved of it, if it was.
    `end` is when it went on after a pause, or None. The cost is empty until the worker ends, and the subagents are None
    if nothing tells them."""
    if line:
        return said(line)
    try:
        path = transcript.of(session)
        line = path and costs.part(*costs.files(path, cached), start, end)
    except costs.UNKNOWN:  # the page must go on
        line = None
    return said(line) | ({"cost": ""} if line["how"] == "counted" else {}) if line else {"cost": "", "agents": None}


def so_far(session, went_on):
    """What this session cost until now, such as "about $1.80", or nothing. `went_on` is when each run in it began. What Claude Code told counts
    only until the end of a run, so each is worked out for itself."""
    try:
        path = transcript.of(session)
        found = path and costs.files(path, cached)
        cost = sum((costs.part(*found, start, end) or {"cost": 0})["cost"] for start, end in zip(went_on, [*went_on[1:], None], strict=True)) if found else 0
    except costs.UNKNOWN:
        return ""
    return f"about ${cost:,.2f}" if cost >= .005 else ""


def said(line):
    agents = line.get("agents")
    return {"cost": f"{ABOUT[line['how']]}${line['cost']:,.2f} at API prices",
            "agents": None if agents is None else [{"role": a["role"], "on": on(a)} for a in agents]}


def on(agent):
    """What it ran on."""
    kind, model, effort = agent["kind"], agent["model"], agent["effort"]
    return ", ".join(filter(None, [kind if kind not in PLAIN else None, model_name(model) if model else None, f"{effort} effort" if effort else None]))
