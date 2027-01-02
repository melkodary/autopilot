"""What a session used: where its time went, which commands it ran, what it took from this Mac, and how that compares with similar ones.

The steps come from the `Session` that session.py keeps, what the runs cost from the ledger, and CPU and memory from what core/sampling.py
measured. All times here are milliseconds, and whole ones, so that the parts add up to what the session worked.
"""
import bisect
import heapq
import json
import math
import os
import statistics
import time
from datetime import datetime

import agent
import costs
import history
import sampling
import session
import store
import transcript
from common import title
from session import TEST, BUILD, EDIT, READ, CI, OTHER, STARTS, ms, when
from spent import model_name, on

TESTS, EDITING, READING, OTHERS, AGENTS, WAITS, THINKS = "tests", "editing", "reading", "other", "agents", "waiting", "thinking"
KINDS = {TEST: TESTS, BUILD: TESTS, EDIT: EDITING, READ: READING, CI: WAITS, OTHER: OTHERS}
MINUTE = 60_000
LANES, SAMPLES, COMMANDS, SIMILAR = 12, 300, 200, 12  # the most that are given
DRAWN = 400  # a part shorter than the whole by this is too short to draw
LATELY = 30 * MINUTE  # that the live panel shows
OFTEN, LONG, MUCH = 3, 10 * MINUTE, .8  # from which on failures, a wait and a share of this Mac's memory are worth a look


# The time, as whole milliseconds

def intervals(runs, at_work, times, now):
    """[(from, to)] of each run. `times` is when something was written down, in order. One without a result of its own, whose script
    was gone, ended with the last of them."""
    found = []
    for n, run in enumerate(runs):
        start, later = ms(when(run.claim)), ms(when(runs[n + 1].claim)) if n + 1 < len(runs) else None
        if run.result and not run.result.get("orphan"):
            end = ms(when(run.result))
        elif later is None and at_work:
            end = now
        else:
            last = bisect.bisect_left(times, later) if later else len(times)
            end = times[last - 1] if last else start
        found.append((start, max(start, min(end, later or end))))
    return found


def run_of(spans, at):
    """The run that this moment is in, or the one before it."""
    return spans[max(0, bisect.bisect_right(spans, (at, math.inf)) - 1)]


def merged(spans):
    """The same without those that overlap."""
    found = []
    for start, end in sorted(spans):
        if found and start <= found[-1][1]:
            found[-1][1] = max(found[-1][1], end)
        elif end > start:
            found.append([start, end])
    return found


def common(spans, others):
    """What is in both."""
    return [(max(a, c), min(b, d)) for a, b in spans for c, d in others if max(a, c) < min(b, d)]


def length(spans):
    return sum(end - start for start, end in spans)


def spells(file, ends, runs):
    """[(from, to)] in which a subagent was at work: until it ended, and again once it was told something or said something after that.
    `ends` is when it was heard to have ended."""
    if not file.times:
        return []
    within = [t for t in sorted(map(ms, file.wakes)) if any(start - 1000 <= t <= end for start, end in runs)]
    ends = sorted([*ends, *(ms(s.at) for s in file.steps if s.name == session.HANDBACK and not s.failed), *(end for _, end in runs)])
    found, start = [], ms(min(file.times))
    for end in ends:
        if start is not None and end >= start:
            found.append((start, end))
            start = next((t for t in within if t > end), None)
    return common(merged(found), runs)


def closed(file, step, spans):
    """When a step ended. One without a result ended with the run that it is in, but one that a pause held back goes on after that."""
    if step.ended:
        return ms(step.ended)
    return spans[-1][1] if step.id == file.paused_at and not step.not_run else run_of(spans, ms(step.at))[1]


def steps_of(file, spans):
    """[(from, to, kind)] of its own steps."""
    return [(ms(s.at), closed(file, s, spans), KINDS[s.sort]) for s in file.steps if s.sort != STARTS] if spans else []


def in_background(file, over, spans):
    """{the step that began it: when it ended} of the commands in the background."""
    return {step: ms(over[task]) if task in over else run_of(spans, ms(step.at))[1] for task, step in file.background.items()} if spans else {}


def divided(spans, steps, agents, waits):
    """[[from, to, kind]] of all this time: at each moment the kind of the oldest step that is open, or else the first that applies of an
    agent at work, something to wait for, and thinking."""
    steps, agents, waits = sorted(steps, key=lambda s: s[0]), merged(agents), merged(waits)
    marks = sorted({t for s in (*spans, *steps, *agents, *waits) for t in s[:2]})
    found, still, n, at = [], [], 0, 0

    def covers(some, moment):
        place = bisect.bisect_right(some, [moment, math.inf]) - 1
        return place >= 0 and moment < some[place][1]
    for start, end in spans:
        at = bisect.bisect_left(marks, start, at)
        begins = len(found)
        while at < len(marks) and marks[at] < end:
            now, later = marks[at], min(end, marks[at + 1])
            at += 1
            while n < len(steps) and steps[n][0] <= now:
                heapq.heappush(still, (steps[n][0], n))
                n += 1
            while still and steps[still[0][1]][1] <= now:
                heapq.heappop(still)
            kind = steps[still[0][1]][2] if still else AGENTS if covers(agents, now) else WAITS if covers(waits, now) else THINKS
            if len(found) > begins and found[-1][2] == kind:
                found[-1][1] = later
            else:
                found.append([now, later, kind])
    return found


def summed(parts):
    """[{kind, ms}], the largest first."""
    found = {}
    for start, end, kind in parts:
        found[kind] = found.get(kind, 0) + end - start
    return [{"kind": kind, "ms": n} for kind, n in sorted(found.items(), key=lambda one: -one[1])]


def drawn(parts, least):
    """The same without those shorter than `least`: they go to the one before. Many of them in a row become one, of the kind that most of it was."""
    found, pile = [], []

    def add(start, end, kind):
        if found and found[-1][1] == start and found[-1][2] == kind:
            found[-1][1] = end
        else:
            found.append([start, end, kind])

    def put_down():
        if pile:
            if found and found[-1][1] == pile[0][0] and pile[-1][1] - pile[0][0] < least:
                found[-1][1] = pile[-1][1]
            else:
                add(pile[0][0], pile[-1][1], summed(pile)[0]["kind"])
            pile.clear()
    for part in parts:
        if pile and pile[-1][1] != part[0]:
            put_down()
        if part[1] - part[0] >= least:
            put_down()
            add(*part)
        else:
            pile.append(part)
            if part[1] - pile[0][0] >= least:
                put_down()
    put_down()
    return found


def quietest(times, runs):
    """The longest time in a run without a new line in any of its files."""
    found = 0
    for start, end in runs:
        inside = [start, *times[bisect.bisect_left(times, start):bisect.bisect_right(times, end)], end]
        found = max(found, *(b - a for a, b in zip(inside, inside[1:], strict=False)))
    return found


# What was measured

def measured(id):
    """The lines of its samples, or nothing."""
    found = []
    try:
        with (sampling.SAMPLES / f"{id}.jsonl").open() as f:
            for line in f:
                try:
                    said = json.loads(line)
                    found.append(said | {"t": ms(said["t"]), "cpu": float(said["cpu"]), "mb": float(said["mb"])})
                except (ValueError, KeyError, TypeError):  # cut short
                    pass
    except OSError:
        pass
    return sorted(found, key=lambda s: s["t"])


def fewer(samples, breaks):
    """[[t, cpu, mb]], at most SAMPLES: each the highest of its stretch, which never goes over a break."""
    each, found = math.ceil(len(samples) / max(1, SAMPLES - 1 - len(breaks))) or 1, []
    marks = [0, *(bisect.bisect_left(samples, end, key=lambda s: s["t"]) for _, end in breaks), len(samples)]
    for start, end in zip(marks, marks[1:], strict=False):
        for n in range(start, end, each):
            stretch = samples[n:min(end, n + each)]
            found.append([stretch[0]["t"], max(s["cpu"] for s in stretch), max(s["mb"] for s in stretch)])
    return found[-SAMPLES:]


def most(samples, runs):
    """The peaks, also of runs whose samples are gone."""
    peaks = [p for r in runs if (p := (r.result or {}).get("peak"))]
    return {key: better(found) if (found := [s[key] for s in (*samples, *peaks) if s.get(key) is not None]) else None
            for key, better in (("mb", max), ("load", max), ("free_mb", min))}


def now_of(samples, runs, at_work):
    """The last sample, if it is of the run that is at work."""
    last = samples[-1] if samples and at_work else None
    if not last or last["t"] < ms(when(runs[-1].claim)):
        return None
    name, count, cpu, mb = last["top"]
    return {"cpu": last["cpu"], "mb": last["mb"], "top": {"name": session.one_line(str(name)), "count": count, "cpu": cpu, "mb": mb}}


# What it cost

def spent_by(runs):
    """[what is saved of each run, or what its files say now, or None]."""
    saved, prices, found = store.spent(), store.load_config().get("prices"), []
    for run in runs:
        line = saved.get(costs.key(run))
        if not line:
            try:
                recorded = agent.behind(run.claim).recorded(run.claim["session"])
                line = costs.part(*recorded, datetime.fromisoformat(run.claim["at"]), run.went_on and datetime.fromisoformat(run.went_on), prices) if recorded else None
            except agent.UNKNOWN:
                line = None
        found.append(line)
    return found


def total(numbers):
    """Their sum, or None if one isn't known, or there is none."""
    numbers = list(numbers)
    return None if not numbers or None in numbers else sum(numbers)


def tokens(lines):
    """(all of them, the share that was read from the cache), or None twice."""
    models = [line["models"] for line in lines if line.get("models") is not None]
    if not lines or len(models) < len(lines):
        return None, None
    each = [of for by in models for of in by.values()]
    every = sum(of[name] for of in each for name in costs.TOKENS)
    return every, sum(of["read"] for of in each) / every if every else None


def of_agents(lines):
    """{its ID, or its role in an older line: its cost and tokens}, added up over the runs."""
    found = {}
    for line in lines:
        for a in line.get("agents") or []:
            old = found.get(key := a.get("id") or a["role"])
            found[key] = {"who": a["role"], "on": on(a), "cost": a["cost"] + (old["cost"] if old else 0), "tokens": total([a.get("tokens"), old["tokens"] if old else 0])}
    return found


def who(runs, lines, steps, worked, agents):
    """A row for the worker and each agent. `agents` is what the files say of each, or None without them."""
    known = [line for line in lines if line]
    rows, by = [{"who": "", "on": model_name(runs[-1].claim.get("model") or ""), "steps": steps, "time": worked, "tokens": total(line.get("lead_tokens") for line in known),
                 "cost": total(line.get("lead") for line in known)}], of_agents(known)
    if agents is None:
        return rows + [{"steps": None, "time": None, **a, "who": session.one_line(a["who"]), "on": session.one_line(a["on"])} for a in by.values()]
    roles = [a["role"] for a in agents]
    for a in agents:
        cost = by.get(a["id"]) or (by.get(a["role"]) if roles.count(a["role"]) == 1 else None) or {"tokens": None, "cost": None}
        rows.append({"who": a["line"], "on": a["on"], "steps": a["steps"], "time": a["time"], "tokens": cost["tokens"], "cost": cost["cost"]})
    return rows


def similar(runs, all_runs, spans):
    """Time and cost beside the usual of the sessions that did the same kind of task, or None with too few of them. Of each counts what it took
    until it was first done, without what the owner sent it after that. `spans` are those of `runs`, as this one may still be at work."""
    def kind(claim):
        return claim["repo"], claim.get("task_type", ""), claim.get("model")
    wanted, saved, sessions = kind(runs[0].claim), store.spent(), {}
    for r in all_runs:
        if kind(r.claim) == wanted and not r.claim.get("round"):
            own = sessions.setdefault(r.claim["session"], [])
            if not own or (own[-1].result or {}).get("status") != "done":
                own.append(r)

    def took(own):
        return sum(max(0, ms(when(r.result)) - ms(when(r.claim))) for r in own if r.result and not r.result.get("orphan"))

    def cost(own):
        return total((saved.get(costs.key(r)) or {}).get("cost") for r in own)
    mine = sessions.pop(runs[0].claim["session"], [])
    others = sorted((own for own in sessions.values() if (own[-1].result or {}).get("status") == "done"), key=lambda own: when(own[-1].result))[-SIMILAR:]
    if len(others) < 3:
        return None
    dollars = [c for c in map(cost, others) if c is not None]
    return {"time": length(span for run, span in zip(runs, spans, strict=True) if run in mine), "cost": cost(mine), "usual_time": round(statistics.median(map(took, others))), "usual_cost": statistics.median(dollars) if len(dollars) > 2 else None,
            "type": wanted[1], "repo": wanted[0], "on": model_name(wanted[2] or ""), "runs": [title(own[0].claim) for own in reversed(others)]}


# What it did

def commands(files, backgrounds, broke, samples, runs):
    """A row for each command of any of its files, the longest first. One that autopilot refused never ran."""
    found, at = {}, [s["t"] for s in samples]
    for file, background in zip(files, backgrounds, strict=True):
        ids = {step: task for task, step in file.background.items()}
        for s in file.steps:
            if not s.named or s.not_run or s.refused:
                continue
            begins = ms(s.at)
            ends = background.get(s) or closed(file, s, runs)
            row = found.setdefault(s.named, {"name": s.named, "ran": 0, "failed": 0, "ms": 0, "cpu": None, "mb": None})
            row["ran"] += 1
            row["failed"] += s.failed or ids.get(s) in broke
            row["ms"] += length(common([(begins, ends)], runs))
            for sample in samples[bisect.bisect_left(at, begins):bisect.bisect_right(at, ends)]:
                row["cpu"], row["mb"] = max(row["cpu"] or 0, sample["cpu"]), max(row["mb"] or 0, sample["mb"])
    return sorted(found.values(), key=lambda row: -row["ms"])[:COMMANDS]


def several(n, what):
    return f"{n} {what}{'s' * (n != 1)}"


def look(ran, parts, refused, cut, peak_mb, quiet):
    """What is worth a look, as {text, note}. It never says why."""
    found = [{"text": f"{c['name']} failed {c['failed']} times", "note": f"Of the {several(c['ran'], 'time')} that it ran."} for c in sorted(ran, key=lambda c: -c["failed"]) if c["failed"] >= OFTEN]
    if (waited := max((end - start for start, end, kind in parts if kind == AGENTS), default=0)) >= LONG:
        found.append({"text": f"{waited // MINUTE} minutes of waiting", "note": "For its agents, in one stretch, with nothing else going on."})
    if refused:
        found.append({"text": f"{several(refused, 'step')} {'were' if refused > 1 else 'was'} refused", "note": "By autopilot\u2019s rule."})
    if cut:
        found.append({"text": f"{several(len(cut), 'agent')} {'were' if len(cut) > 1 else 'was'} cut off", "note": ", ".join(cut)})
    if peak_mb and (has := memory()) and peak_mb > MUCH * has:
        found.append({"text": f"Memory went to {peak_mb / 1024:.1f} GB", "note": f"This Mac has {has / 1024:.0f} GB. What its programs share counts more than once."})
    if quiet and quiet >= LONG:
        found.append({"text": f"Nothing new for {quiet // MINUTE} minutes", "note": "In any of its files. A long command is quiet too."})
    return found


def memory():
    """What this Mac has, in MB."""
    try:
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2 ** 20
    except (OSError, ValueError):
        return None


class Read:
    """What the files of a session say of its runs."""

    def __init__(self, kept, runs, at_work, now):
        found, over = kept.working(0), kept.over()  # only these two read, and what follows counts on them
        self.main, self.found = kept.main, found
        self.files = [self.main, *(file for _, _, file in found)]
        self.times = sorted(ms(t) for file in self.files for t in file.times)
        self.runs = intervals(runs, at_work, self.times, now)
        self.broke = {task for file in self.files for task in file.broke}
        ends = {}
        for file in self.files:
            for what, at in file.ends:
                ends.setdefault(what, []).append(ms(at))
        # An agent's file says which others it started. The rest is the worker's.
        self.spells = [spells(file, [*ends.get(session.name_of(meta), []), *ends.get(about.get("toolUseId"), [])], self.runs) for meta, about, file in found]
        began = [next((n for n, (_, _, file) in enumerate(found) if about.get("toolUseId") in file.by_id), None) for _, about, _ in found]
        self.backgrounds = [in_background(file, over, self.runs) for file in self.files]

        def parts(n, file, spans):
            waits = [(ms(step.ended or step.at), end) for step, end in self.backgrounds[0 if n is None else n + 1].items()]
            sync = [(ms(s.at), closed(file, s, self.runs)) for s in file.steps if s.sort == STARTS]
            return divided(spans, steps_of(file, self.runs), [*sync, *(spell for by, its in zip(began, self.spells, strict=True) if by == n for spell in its)], waits)
        self.parts = parts(None, self.main, self.runs)
        self.agents = [{"id": about["id"], "line": about["role"], "role": said["description"], "on": about["on"], "steps": about["steps"], "how": about["how"], "time": length(spans), "parts": parts(n, file, spans)}
                       for n, ((meta, said, file), spans) in enumerate(zip(found, self.spells, strict=True))
                       for about in [session.about_agent(meta, said, file, session.stopped_at(meta, said, over), when(runs[-1].claim), at_work)]]


def breaks_of(spans):
    """Where the session stood still between two of its runs."""
    return [[a[1], b[0]] for a, b in zip(spans, spans[1:], strict=False) if b[0] > a[1]]


def used(id, brief=False):
    """What the session with this ID used, or None if no worker has it. With `brief`, what the live panel shows of it."""
    all_runs = history.runs()
    runs = [r for r in all_runs if r.claim["session"] == id]
    if not runs:
        return None
    at_work, now = any(c["session"] == id for c in history.running(store.load_config())), ms(time.time())
    path, samples, said = transcript.of(runs[0].claim["session"]), measured(runs[0].claim["session"]), None
    state = "there" if path else "starting" if at_work else "gone"
    if path:
        kept = session.opened(path, runs[-1].claim)
        with kept.lock:
            kept.main.read(kept.reader)
            if kept.main.known:
                said = Read(kept, runs, at_work, now)
                files = commands(said.files, said.backgrounds, said.broke, samples, said.runs) if not brief else []
                refused = sum(s.refused for file in said.files for s in file.steps)
            else:
                state = "starting" if at_work and not kept.main.any else "unread"
    if brief:
        lately = [s for s in samples if s["t"] >= now - LATELY]
        return {"state": state, "time": summed(said.parts) if said else [], "now": now_of(samples, runs, at_work),
                "samples": fewer(lately, breaks_of(said.runs) if said else [])}

    spans = said.runs if said else intervals(runs, at_work, [s["t"] for s in samples], now)
    breaks, worked, lines, peak = breaks_of(spans), length(spans), spent_by(runs), most(samples, runs)
    known = [line for line in lines if line]
    every, cache = tokens(known)
    quiet = quietest(said.times, spans) if said else None
    least = worked / DRAWN
    lanes = [{"who": "", "on": "", "parts": drawn(said.parts, least)}, *({"who": a["line"], "on": a["on"], "parts": drawn(a["parts"], least)} for a in said.agents[:LANES])] if said else []
    ran = files if said else []
    return {"state": state, "live": at_work, "worked": worked, "cost": sum(line["cost"] for line in known) if known else None, "tokens": every, "cached": cache, "peak_mb": peak["mb"], "quiet": quiet,
            "time": summed(said.parts) if said else [], "lanes": lanes, "breaks": breaks, "samples": fewer(samples, breaks) if said else [], "now": now_of(samples, runs, at_work),
            "who": who(runs, lines, len(said.main.steps) if said else None, worked, said.agents if said else None), "commands": ran,
            "look": look(ran, said.parts if said else [], refused if said else 0, [a["line"] for a in said.agents if a["how"] == "cut"] if said else [], peak["mb"], quiet),
            "similar": similar(runs, all_runs, spans), "mac": {"load": peak["load"], "cores": os.cpu_count(), "free_mb": peak["free_mb"]}}
