"""How close each session is to the brake, and how it got there in the last hour.

It is worked out from what the agent keeps of its sessions, with a `Meter` like the brake's own, when the page asks. So nothing is written for it, and it
works while autopilot doesn't run. Only times, token counts, names and folders are read, never what was said.
"""
import math
import threading
import time
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import datetime
from itertools import accumulate

import agent
import brake
import history
import store
from common import title

HOUR, STEP = 3600, 15  # seconds: what the graph shows, and between two of its points
CLOSE = .6  # of the limit
ENDING = 30  # seconds that it can take to end a worker, until its result is written

meter = brake.Meter(HOUR + brake.WINDOW)  # the graph's first point needs the ten minutes before it
one_at_a_time = threading.Lock()  # several tabs may ask at once


def answer(lines):
    """What the page is told. With `lines` also the points of the graph."""
    with one_at_a_time:
        return Look(lines).said()


def stamp(at):
    return int(at * 1000)


class Look:
    def __init__(self, lines):
        self.lines, self.limit, self.watching = lines, brake.limit(store.load_config()), store.watching()
        meter.look()
        self.now = time.time()
        self.starts, self.held = brake.starts(), {s["session"]: s for s in brake.stopped()}
        self.runs = {r.claim["session"]: r for r in history.runs()}  # the latest of each
        self.questions = {e["copy"] for e in store.events("copy")}
        self.requests = defaultdict(list)
        for used in meter.requests.values():
            self.requests[used.session].append((used.at, used.cost))
        self.stops = defaultdict(dict)  # {session: {when it was stopped: its dollars then, or None}}
        self.let_go = defaultdict(list)
        for e in store.events("let_go"):
            self.let_go[e["session"]].append(e["moment"])
        for e in store.events("brake"):
            if e["what"] == "stopped":
                self.stops[e["session"]][e["moment"]] = e["dollars"]
        for s in self.held.values():  # also one whose line couldn't be written
            self.stops[s["session"]].setdefault(s["at"], s.get("dollars"))
        for r in history.runs():
            if r.result and r.result["status"] == "runaway":
                self.stops[r.claim["session"]][self.ended(r)] = None

    @staticmethod
    def ended(run):
        """From when its use counts anew, as the brake has it."""
        return datetime.fromisoformat(run.result["at"]).timestamp() + 1

    def said(self):
        found = [self.session(s) for s in {*self.requests, *self.held} - self.questions if self.shows(s)]
        found.sort(key=lambda s: (-(s["stopped"] or 0), -(s["used"] or 0), -s.pop("last")))
        return {"at": stamp(self.now), "limit": self.limit, "close": brake.exact(self.limit * CLOSE), "watching": self.watching, "hook": agent.of().connected(), "sessions": found}

    def shows(self, session):
        if session in self.held:
            return True
        # While autopilot doesn't run, nothing would stop the owner's own, so how close they are would be untrue.
        return (self.watching or not self.is_yours(session)) and (self.last(session) >= self.now - HOUR or any(at >= self.now - HOUR for at in self.stops[session]))

    def last(self, session):
        return max((when for when, _ in self.requests[session]), default=0)

    def is_yours(self, session):
        """Also a worker's that the owner went on with after its run: the brake treats that as theirs."""
        run = self.runs.get(session)
        return not run or session in self.held or bool(run.result) and self.last(session) > self.ended(run)

    def session(self, session):
        run, yours, held = self.runs.get(session), self.is_yours(session), self.held.get(session)
        stopped = held["at"] if held else self.ended(run) if not yours and run.result and run.result["status"] == "runaway" else None
        if held:
            used, agents, helped = (held.get(k) for k in ("dollars", "agents", "helped"))
        elif stopped:
            used, agents, helped = self.before(session, stopped)
        else:
            used, agents, helped = self.between(session, max([self.now - brake.WINDOW, *self.starts[session]]))
        found = {"session": session, "name": held["title"] if held else title(run.claim) if run else brake.called(*agent.of().title(session)), "task": None if yours else run.claim["task"],
                 "used": used, "agents": agents, "helped": helped, "stopped": stopped and stamp(stopped), "last": self.last(session),
                 # One of the owner's stays until they let it go on. A task's own screen says what became of it.
                 "lately": bool(held or (stopped >= self.now - brake.WINDOW if stopped else used))}
        return found | self.line(session, None if stopped else used) if self.lines else found

    @staticmethod
    def between(session, since, until=math.inf):
        dollars, agents = meter.used(session, since, until)
        return brake.exact(dollars), agents, brake.exact(meter.helped(session, since, until))

    def before(self, session, at):
        """What a worker had used when it was stopped. Its result says when it had ended, and by then some of it can be over ten minutes old."""
        since = max((s for s in self.starts[session] if s < at), default=0)
        return max(self.between(session, max(since, t - brake.WINDOW), t) for t in range(int(at) - ENDING, int(at) + 2))

    def line(self, session, used):
        """The points of its line, and where it was stopped."""
        requests, starts, stops = sorted(self.requests[session]), sorted(self.starts[session]), self.stops[session]
        times, sums = [when for when, _ in requests], [0, *accumulate(cost for _, cost in requests)]
        # From each stop until it was let go on or was sent changes. Nobody has to let a worker's session go on: it does once it is used.
        ends = sorted({*starts, *self.let_go[session]})
        gaps = [(at, min([s for s in ends if s > at + .001] + [t - .001 for t in times if t > at and dollars is None and session not in self.held], default=math.inf)) for at, dollars in stops.items()]

        def value(at):
            """What it used in the ten minutes before this moment, or None if it wasn't there or was stopped."""
            if not times or at < times[0] or any(a < at < b for a, b in gaps):
                return None
            since = max([at - brake.WINDOW, *starts[max(0, bisect_left(starts, at) - 1):bisect_left(starts, at)]])
            return brake.exact(max(0, sums[bisect_right(times, at)] - sums[bisect_left(times, since)]))
        first = self.now - HOUR
        crosses = {at: self.before(session, at)[0] if dollars is None else dollars for at, dollars in stops.items() if first <= at <= self.now}
        points = {at: value(at) for at in range(math.ceil(first / STEP) * STEP, math.floor(self.now) + 1, STEP)} | {self.now: value(self.now) if used is None else used}
        points |= crosses | {at + .002: None for at in crosses}
        kept = sorted(points.items())
        while kept and kept[0][1] is None:
            kept.pop(0)
        return {"points": [[stamp(at), dollars] for at, dollars in kept], "stops": [[stamp(at), dollars] for at, dollars in sorted(crosses.items())]}
