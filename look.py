"""What each queued task waits for, worked out from the ledger, the repos and GitHub."""
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import github
import shell
import store
import taskfile

DEEPEST = 3  # PRs that may be stacked, one on the other


class Kind(StrEnum):
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"  # goes on by itself
    HELD = "held"  # paused by the owner, who has to run it
    DONE = "done"
    WAITS = "waits"  # for something that may come by itself, or for the owner's reviews
    PROBLEM = "problem"  # its file can't be used
    PARTIAL = "partial"
    BLOCKED = "blocked"
    FAILED = "failed"
    ORPHANED = "orphaned"  # autopilot itself was stopped twice while it ran
    RUNAWAY = "runaway"


STUCK = {Kind.PARTIAL, Kind.BLOCKED, Kind.FAILED, Kind.ORPHANED, Kind.RUNAWAY}  # these wait for the owner


@dataclass(frozen=True)
class State:
    kind: Kind
    text: str  # the reason, for the owner. Nothing may depend on how it is worded

    def __str__(self):
        return self.text


def waits(text):
    return State(Kind.WAITS, text)


def look(config):
    """Every task, with its `state`. One that is ready, or waits only for the owner's reviews, is `able` to run
    when they ask for it. So is a paused one, which has its last result as `paused`. It goes on by itself, unless
    the owner paused it."""
    seen = Look(config)
    for t in seen.tasks:
        t["state"] = seen.state(t)
    return seen.tasks


class Look:
    """One look at everything. Each rule below gives a state, or None to go on with the next."""

    def __init__(self, config):
        self.root, self.limits = Path(config["root"]), config["limits"]
        self.tasks, self.now = taskfile.load_tasks(config), store.running(config)
        self.claims, self.results, self.last = store.events("claim"), store.events("result"), store.last_results()
        self.retries = Counter(r["task"] for r in store.events("retry"))
        ended = {c["session"]: r for c, r in store.runs()}  # how each session's latest run ended, or None
        self.excused = {s for s, r in ended.items() if r and r["status"] in store.FREE}
        self.paused = store.paused()
        self.branches = {r["session"]: r["branch"] for r in self.results}
        self.reviews = {}  # {session: merged, open or closed}
        self.refs, self.open_results = {}, {}  # by repo: its main or why that can't be read, and {task: its open PR}
        usable = [t for t in self.tasks if not t["problem"]]
        for name in {t["repo"] for t in usable} | {self.last[i]["repo"] for t in usable for i in t["after"] if i in self.last}:
            try:
                self.refs[name] = github.main_ref(self.root / name)
                self.open_results[name] = {i: r.get("pr") or i for i, r in self.last.items()
                                           if r["repo"] == name and r["status"] != "paused" and self.reviewed(r) == "open"}
            except (RuntimeError, OSError) as err:
                self.refs[name] = err

    def reviewed(self, result):
        """Asked once, so that one failing call can't make it two things in one look."""
        if result["session"] not in self.reviews:
            self.reviews[result["session"]] = github.review_state(self.root / result["repo"], self.refs[result["repo"]], result)
        return self.reviews[result["session"]]

    def bottom(self, repo, id):
        """The lowest open PR of the stack this task's PR is in, and how many are open from there up to it."""
        deep, base = 1, self.last[id].get("base")
        while base and base["task"] in self.open_results[repo] and self.last[base["task"]]["session"] == base["session"]:
            id, deep, base = base["task"], deep + 1, self.last[base["task"]].get("base")
        return id, deep

    def absent(self, repo, ref, sources):
        return [s for s in sources if shell.git(repo, "rev-parse", "--verify", "--quiet", f"{ref}:{s}")[0]]

    def state(self, t):
        if t["problem"]:
            return State(Kind.PROBLEM, t["problem"])
        if self.now and self.now["task"] == t["id"]:
            return State(Kind.RUNNING, "running")
        self.add_history(t)
        ref = self.refs[t["repo"]]
        if isinstance(ref, Exception):
            return waits(str(ref))
        tries = self.add_attempts(t, ref)
        if held := t.get("paused"):
            t["able"] = True
            return State(Kind.HELD, "paused by you") if held.get("by_owner") else State(Kind.PAUSED, f"paused, because {held['error']}")
        absent = self.absent(self.root / t["repo"], ref, [s for s in t["sources"] if not taskfile.LINK.fullmatch(s)])
        missing = waits(f"waits for {', '.join(absent)} to reach main")
        if absent and not (t["stack"] and t["after"]):  # else the PR it starts from may have them
            return missing
        if found := self.ended(t, tries):
            return found
        below, found = self.earlier_tasks(t)
        if found := found or below and self.add_base(t, below):
            return found
        if absent and (not below or self.absent(self.root / t["repo"], t["base"]["head"], absent)):
            return missing
        t["able"] = True
        return self.too_many_reviews(t) or State(Kind.READY, "ready")

    def add_history(self, t):
        """Its version, and what it was doing if it is paused."""
        # An edited task, or a retry, is a new version, which gets a fresh start. A change in its sources
        # is not: a list of ideas changes with every new idea.
        t["version"] = taskfile.version(t["text"], self.retries[t["id"]])
        held = self.paused.get(t["id"])
        if held and held["version"] == t["version"]:  # else its file was changed by hand, which gives the session up
            t |= {"paused": held, "model": held["model"], "effort": held["effort"], "base": held.get("base")}

    def add_attempts(self, t, ref):
        """The branches that hold earlier work, and which attempt is next. Returns how many this version had."""
        mine = [c for c in self.claims if c["task"] == t["id"]]
        left = dict.fromkeys(self.branches.get(c["session"], c["branch"]) for c in reversed(mine))
        t["earlier"] = [b for b in left if shell.git(self.root / t["repo"], "rev-list", "--count", f"{ref}..{b}")[1] not in ("", "0")]
        tries = len({c["session"] for c in mine if c["version"] == t["version"]} - self.excused)
        t["attempt"] = tries + 1
        return tries

    def ended(self, t, tries):
        """It is done, or waits for the owner."""
        result = self.last.get(t["id"])
        if result and result["status"] == "done":
            return State(Kind.DONE, "done")
        if result and result["version"] == t["version"]:
            if result["status"] in ("partial", "blocked"):
                return State(Kind(result["status"]), f"{result['status']}, waiting for you to edit it or try again")
            if result["status"] == "runaway":
                return State(Kind.RUNAWAY, "runaway, waiting for you to try again")
        if [r.get("orphan") for r in self.results if r["task"] == t["id"] and r["version"] == t["version"]][-2:] == [True] * 2:
            return State(Kind.ORPHANED, "failed to end twice, waiting for you")
        if tries >= self.limits["attempts"]:
            return State(Kind.FAILED, f"failed {tries} times, waiting for you")
        return None

    def earlier_tasks(self, t):
        """(the results with an open PR that it can start from, the one it waits for or None)"""
        below = []
        for before in t["after"]:
            result = self.last.get(before)
            if not result or result["status"] != "done":
                return below, waits(f"waits for {before} to be done")
            if isinstance(self.refs[result["repo"]], Exception):
                return below, waits(f"waits for {before}, which can't be checked: {self.refs[result['repo']]}")
            now_is = self.reviewed(result)
            if now_is == "open" and t["stack"] and result["repo"] == t["repo"] and result.get("pr"):
                below.append(result)
            elif now_is != "merged":
                return below, waits(f"waits for {before} to be merged")
        return below, None

    def add_base(self, t, below):
        """The PR it starts from."""
        base = github.top_of(self.root / t["repo"], below)
        if not base:
            return waits(f"waits for {below[0]['task']} to be merged, because it can't start from its PR")
        lowest, deep = self.bottom(t["repo"], base["task"])
        if deep >= DEEPEST:
            return waits(f"waits for {lowest} to be merged, because {deep} PRs are stacked on each other")
        t["base"] = base
        return None

    def too_many_reviews(self, t):
        # A build and its review are one PR to read, and working on an open PR adds none. A task
        # that only mentions an open PR gets the same pass: at most one PR too many.
        own = {m[0] for s in t["sources"] if (m := github.PR_URL.match(s))}
        # A stack is one thing to review, so joining it adds none.
        there, lowest_of = self.open_results[t["repo"]], {}
        joins = {there[self.bottom(t["repo"], t["base"]["task"])[0]]} if t.get("base") else set()
        for i, pr in there.items():
            low = there[self.bottom(t["repo"], i)[0]]
            if low != pr or pr not in lowest_of:  # a review of a stacked PR doesn't know the stack
                lowest_of[pr] = low
        waiting = {lowest_of[pr] for i, pr in there.items() if i != t["id"]} - {lowest_of.get(pr, pr) for pr in own} - joins
        if len(waiting) >= self.limits["unreviewed_per_repo"]:
            return waits(f"{len(waiting)} results in {t['repo']} wait for your review")
        return None
