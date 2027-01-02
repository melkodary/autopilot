"""What each run cost, read from what the agent keeps of its session, and saved in the ledger before that is deleted.

Claude Code deletes a session after a while (30 days, unless the owner set another time). So `save()` adds a line of type
`spent` for each run that has ended: its cost, its tokens and its subagents, and nothing that was said but what each
subagent was for. page/spent.py puts it into words, and asks here too about a run that has no line yet.
"""
from datetime import datetime
from typing import NamedTuple

import agent
import brake
import history
import store
from agent import UNKNOWN, Total

PARTS = ("cost", "in", "write", "write_1h", "read", "out")  # what a `spent` line says of a model, as in agent.Total
TOKENS = ("in", "write", "read", "out")  # those that make up all of them: `write_1h` is a part of `write`


class Priced(NamedTuple):
    at: datetime
    model: str
    cost: float
    tokens: dict  # as in PARTS


def priced(r, prices):
    return Priced(r.at, r.model, brake.cost(r, prices), {"in": r.input, "write": r.cache_write + r.cache_write_long, "write_1h": r.cache_write_long,
                                                 "read": r.cache_read, "out": r.output})


def later(old, new):
    """A request has a line for each part of its answer. It was made at the first one, and the largest has all its tokens."""
    return new if not old else old if old.cost >= new.cost else new._replace(at=old.at)


def part(main, agents, start, end, prices=None):
    """What a `spent` line says of the part of this session from `start` until `end`, when it went on after that, or None for
    no end. None if nothing in the files tells it. It is `told`, or `least`, only once Claude Code wrote down a cost. `prices` are the owner's own."""
    def inside(at):
        return at >= start and (not end or at < end)
    if not main.began:
        return None
    requests = {}  # {id: (whose, Priced)}. Each counts once, for the first who has it
    for who, file in enumerate((main, *(a.file for a in agents))):
        for r in file.requests:
            whose, old = requests.get(r.id, (who, None))
            requests[r.id] = whose, later(old, priced(r, prices))
    mine = [(who, r) for who, r in requests.values() if inside(r.at)]
    counted = {}
    for _, r in mine:
        of = counted.setdefault(r.model, dict.fromkeys(PARTS, 0))
        for name, n in {"cost": r.cost, **r.tokens}.items():
            of[name] += n

    how, cost, models = "counted", sum(of["cost"] for of in counted.values()), counted
    before, now = [t for at, t in main.told if at < start], [t for at, t in main.told if inside(at)]
    was = before[-1] if before else Total(0, False, {})
    if now and now[-1].cost >= was.cost:  # the total so far, so it can't go down
        now = now[-1]
        how, cost = "least" if now.least else "told", now.cost - was.cost
        models = more(now.models, was.models)
    elif any(inside(at) for file in (main, *(a.file for a in agents)) for at in file.odd):
        raise ValueError("an answer without tokens that can be read")

    def share(model):
        """How much of what was counted for this model is so, by what Claude Code told of it."""
        if how == "counted":
            return 1
        told, sums = (models.get(model, {"cost": 0}), counted[model]["cost"]) if models else ({"cost": cost}, sum(of["cost"] for of in counted.values()))
        return told["cost"] / sums if sums else 0

    def spent_by(who):
        return round(sum(r.cost * share(r.model) for whose, r in mine if whose == who), 4)

    def tokens_of(who):
        return sum(r.tokens[name] for whose, r in mine if whose == who for name in TOKENS)
    at_work = {who for who, _ in mine}
    # One that never got an answer is in the part that it began in.
    listed = [(a.file.began, who, a) for who, a in enumerate(agents, 1) if a.about and a.file.began
              and (who in at_work or not a.file.requests and inside(a.file.began))]
    return {"cost": round(cost, 4), "how": how, "models": {m: of | {"cost": round(of["cost"], 4)} for m, of in models.items()},
            "lead": spent_by(0), "lead_tokens": tokens_of(0),
            "agents": [{"id": a.id, **a.about, "cost": spent_by(who), "tokens": tokens_of(who)} for _, who, a in sorted(listed, key=lambda one: one[:2])]}


def more(now, was):
    """{model: what it used since then}, of those that did."""
    found = {}
    for model, used in now.items():
        since = {name: used[name] - was.get(model, {}).get(name, 0) for name in PARTS}
        if any(since.values()):
            found[model] = since
    return found


# Saving it

def save():
    """Adds a line for each run that has ended and has none, as long as something tells what it cost. A mistake here must
    not cost a run anything."""
    try:
        saved, runs = store.spent(), history.runs()
        prices = store.load_config().get("prices")
        latest = {run.claim["task"]: n for n, run in enumerate(runs)}
        # Without a result it has ended too once its task began again: its script died, and nobody wrote one.
        missing = [n for n, run in enumerate(runs) if key(run) not in saved and (run.result or latest[run.claim["task"]] != n)]
        if not missing:
            return
        for n in missing:
            run = runs[n]
            session, since = key(run)
            try:
                earlier = [r for r in runs[:n] if r.claim["session"] == session]
                if line := line_of(run, earlier, saved, prices):
                    store.append({"type": "spent", "task": run.claim["task"], "repo": run.claim["repo"], "session": session, "since": since, **line})
                    saved[session, since] = line
            except Exception as err:
                wrong(f"can't save what {run.claim['task']} cost: {err!r}")
    except Exception as err:
        wrong(f"can't save what the runs cost: {err!r}")


def key(run):
    return run.claim["session"], run.claim["at"]


def line_of(run, earlier, saved, prices):
    """What to save of this run, or None if nothing tells it."""
    total = session_cost(run)
    if total == 0:  # Claude wasn't started
        return {"cost": 0, "how": "told", "models": {}, "lead": 0, "lead_tokens": 0, "agents": []}
    found, start, end = None, datetime.fromisoformat(run.claim["at"]), run.went_on and datetime.fromisoformat(run.went_on)
    session, by = run.claim["session"], agent.behind(run.claim)
    try:
        recorded = by.recorded(session)
        found = part(*recorded, start, end, prices) if recorded else None
    except UNKNOWN as err:
        wrong(f"can't read all of the session of {run.claim['task']}, so only its whole cost is saved, if that was told: {err!r}")
        found = told_alone(by, session, start, end)
    if found and found["how"] != "counted":
        return found
    before = told_before(earlier, saved) if total is not None else None
    if before is not None and total >= before:
        return {"cost": round(total - before, 4), "how": "told"}
    return found


def told_alone(by, session, start, end):
    """What the session's own file tells when one of a subagent can't be read. Who spent it can't be worked out then."""
    try:
        line = part(*by.recorded(session, subagents=False), start, end)
    except UNKNOWN:
        return None
    return {k: line[k] for k in ("cost", "how", "models")} if line and line["how"] != "counted" else None


def session_cost(run):
    """What `claude -p` said that the whole session cost, at the end of this run, or None. Until 1 January 2027 it was called `cost`."""
    result = run.result or {}
    return result.get("session_cost", result.get("cost"))


def told_before(earlier, saved):
    """What Claude Code had told of the session in these runs, or None if that isn't known. What it never told is not in any
    later total either."""
    known = 0
    for run in earlier:
        total, line = session_cost(run), saved.get(key(run))
        if total:
            known = total
        elif total is None and not line:
            return None
        elif total is None and line["how"] != "counted":
            known += line["cost"]
    return known


def wrong(text):
    """In the log of `watch`, whoever found it: that of `work` is gone with the next task."""
    try:
        with (store.LOCAL / "watch.log").open("a") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M} {text}\n")
    except OSError:
        pass
