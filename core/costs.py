"""What each run cost, read from what Claude Code keeps of its session, and saved in the ledger before that is deleted.

Claude Code deletes a session after a while (30 days, unless the owner set another time). So `save()` adds a line of type
`spent` for each run that has ended: its cost, its tokens and its subagents, and nothing that was said but what each
subagent was for. page/spent.py puts it into words, and asks here too about a run that has no line yet.
"""
import json
from datetime import datetime
from typing import NamedTuple

import brake
import history
import owner
import store

UNKNOWN = (OSError, ValueError, KeyError, TypeError, AttributeError)  # Claude Code may change what it keeps
# What a `spent` line says of a model, by Claude Code's names. `write` is all that was written to the cache, and `write_1h` the
# part of it that is kept for an hour.
TOLD = {"cost": "costUSD", "in": "inputTokens", "write": "cacheCreationInputTokens", "write_1h": "cacheCreationEphemeral1hInputTokens",
        "read": "cacheReadInputTokens", "out": "outputTokens"}
TOKENS = ("in", "write", "read", "out")  # those that make up all of them: `write_1h` is a part of `write`


class Request(NamedTuple):
    at: datetime
    model: str
    cost: float
    tokens: dict  # as in TOLD


class File(NamedTuple):
    """What the file of a session, or of a subagent, says."""
    began: datetime | None
    told: list  # (when, what Claude Code says the whole session cost until then), one for each time it ended
    requests: dict  # {id: Request}
    odd: list  # when there was an answer whose tokens can't be read


class Agent(NamedTuple):
    about: dict  # its role, kind, model and effort. Empty if it isn't one that the worker started
    file: File
    id: str = ""  # what Claude Code calls it


def request(entry, at):
    message = entry["message"]
    used = message["usage"]
    tokens = {"in": used.get("input_tokens") or 0, "write": used.get("cache_creation_input_tokens") or 0,
              "write_1h": (used.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0,
              "read": used.get("cache_read_input_tokens") or 0, "out": used.get("output_tokens") or 0}
    return message["id"], Request(at, message.get("model") or "", brake.cost(message), tokens)


def read(path):
    began, told, requests, odd, at = None, [], {}, [], None
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"timestamp"' not in line and '"cost-state"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue  # being written now, or cut off
            if entry.get("type") == "cost-state" and at:
                if type(entry["totalCostUSD"]) not in (int, float):
                    raise ValueError("a cost that is no number")
                told.append((at, entry))
            if entry.get("timestamp"):
                at = datetime.fromisoformat(entry["timestamp"])
                began = began or at
                if entry.get("type") == "assistant":
                    try:
                        name, new = request(entry, at)
                    except UNKNOWN:
                        odd.append(at)
                        continue
                    if new.model != "<synthetic>":  # an error that Claude Code wrote down as an answer
                        requests[name] = later(requests.get(name), new)
    return File(began, told, requests, odd)


def later(old, new):
    """A request has a line for each part of its answer. It was made at the first one, and the largest has all its tokens."""
    return new if not old else old if old.cost >= new.cost else new._replace(at=old.at)


def about(path):
    """What the worker started this subagent for, or {}."""
    meta = path.with_name(f"{path.stem}.meta.json")
    said = json.loads(meta.read_text()) if meta.exists() else {}
    return {"role": said["description"], "kind": said.get("agentType"), "model": said.get("model"), "effort": said.get("effort")} if said.get("description") else {}


def files(path, read=read):
    """(the session's own File, its Agents). The oldest first, because a copy of an agent has the requests of the first one too."""
    def born(file):
        stat = file.stat()
        return getattr(stat, "st_birthtime", stat.st_mtime)
    return read(path), [Agent(about(p), read(p), p.stem.removeprefix("agent-")) for p in sorted(path.with_suffix("").glob("subagents/**/*.jsonl"), key=born)]


def part(main, agents, start, end):
    """What a `spent` line says of the part of this session from `start` until `end`, when it went on after that, or None for
    no end. None if nothing in the files tells it. It is `told`, or `least`, only once Claude Code wrote down a cost."""
    def inside(at):
        return at >= start and (not end or at < end)
    if not main.began:
        return None
    requests = {}  # {id: (whose, Request)}. Each counts once, for the first who has it
    for who, file in enumerate((main, *(a.file for a in agents))):
        for name, r in file.requests.items():
            whose, old = requests.get(name, (who, None))
            requests[name] = whose, later(old, r)
    mine = [(who, r) for who, r in requests.values() if inside(r.at)]
    counted = {}
    for _, r in mine:
        of = counted.setdefault(r.model, dict.fromkeys(TOLD, 0))
        for name, n in {"cost": r.cost, **r.tokens}.items():
            of[name] += n

    how, cost, models = "counted", sum(of["cost"] for of in counted.values()), counted
    before, now = [t for at, t in main.told if at < start], [t for at, t in main.told if inside(at)]
    was = before[-1] if before else {"totalCostUSD": 0}
    if now and now[-1]["totalCostUSD"] >= was["totalCostUSD"]:  # the total so far, so it can't go down
        now = now[-1]
        how, cost = "least" if now.get("hasUnknownModelCost") else "told", now["totalCostUSD"] - was["totalCostUSD"]
        models = more(now.get("modelUsage") or {}, was.get("modelUsage") or {})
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
        since = {name: (used.get(of) or 0) - (was.get(model, {}).get(of) or 0) for name, of in TOLD.items()}
        if any(since.values()):
            found[model] = since
    return found


# Saving it

def save():
    """Adds a line for each run that has ended and has none, as long as something tells what it cost. A mistake here must
    not cost a run anything."""
    try:
        saved, runs = store.spent(), history.runs()
        latest = {run.claim["task"]: n for n, run in enumerate(runs)}
        # Without a result it has ended too once its task began again: its script died, and nobody wrote one.
        missing = [n for n, run in enumerate(runs) if key(run) not in saved and (run.result or latest[run.claim["task"]] != n)]
        if not missing:
            return
        there, seen = {p.stem: p for p in owner.TRANSCRIPTS.glob("*/*.jsonl")}, {}
        for n in missing:
            run = runs[n]
            session, since = key(run)
            try:
                earlier = [r for r in runs[:n] if r.claim["session"] == session]
                if line := line_of(run, earlier, saved, there.get(session), seen):
                    store.append({"type": "spent", "task": run.claim["task"], "repo": run.claim["repo"], "session": session, "since": since, **line})
                    saved[session, since] = line
            except Exception as err:
                wrong(f"can't save what {run.claim['task']} cost: {err!r}")
    except Exception as err:
        wrong(f"can't save what the runs cost: {err!r}")


def key(run):
    return run.claim["session"], run.claim["at"]


def line_of(run, earlier, saved, path, seen):
    """What to save of this run, or None if nothing tells it. `seen` keeps the files of a session that were read already."""
    total = session_cost(run)
    if total == 0:  # Claude wasn't started
        return {"cost": 0, "how": "told", "models": {}, "lead": 0, "lead_tokens": 0, "agents": []}
    found, start, end = None, datetime.fromisoformat(run.claim["at"]), run.went_on and datetime.fromisoformat(run.went_on)
    if path:
        try:
            if path not in seen:
                seen[path] = files(path)
            found = part(*seen[path], start, end)
        except UNKNOWN as err:
            wrong(f"can't read all of the session of {run.claim['task']}, so only its whole cost is saved, if that was told: {err!r}")
            found = told_alone(path, start, end)
    if found and found["how"] != "counted":
        return found
    before = told_before(earlier, saved) if total is not None else None
    if before is not None and total >= before:
        return {"cost": round(total - before, 4), "how": "told"}
    return found


def told_alone(path, start, end):
    """What the session's own file tells when one of a subagent can't be read. Who spent it can't be worked out then."""
    try:
        line = part(read(path), [], start, end)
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
