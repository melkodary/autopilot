"""What each queued task waits for, worked out from the ledger, the repos and GitHub."""
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import follow_up
import github
import groups
import shell
import history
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
    GROUPED = "grouped"  # runs with its group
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
    return survey(config).tasks


def survey(config):
    """The same, with what else this look found."""
    with github.reading():
        seen = Look(config)
        for t in seen.tasks:
            t["state"] = seen.state(t)
        return seen


class Look:
    """One look at everything. Each rule below gives a state, or None to go on with the next."""

    def __init__(self, config):
        self.root, self.limits = Path(config["root"]), config["limits"]
        self.tasks, self.now = taskfile.load_tasks(config), {c["task"] for c in history.running(config)}
        self.claims, self.results, self.last = store.events("claim"), store.events("result"), history.last_results()
        self.retried = history.retried()
        self.retries = Counter(r["task"] for r in store.events("retry"))
        ended = {r.claim["session"]: r.result for r in history.runs()}  # how each session's latest run ended, or None
        self.excused = {s for s, r in ended.items() if r and r["status"] in history.FREE}
        self.paused, self.sent = history.paused(), history.sent()
        self.reviews = {}  # {session: merged, open or closed}
        self.refs, self.open_results = {}, {}  # by repo: its main or why that can't be read, and {task: its open PR}
        usable = [t for t in self.tasks if not t["problem"]]
        queued = self.queued = {t["id"] for t in self.tasks}
        names = {t["repo"] for t in usable} | {self.last[i]["repo"] for t in usable for i in t["after"] if i in self.last}
        github.ask_ahead([self.root / name for name in names],
                         [(self.root / r["repo"], r) for r in self.last.values() if r["repo"] in names and r["status"] != "paused"])
        for name in names:
            try:
                self.refs[name] = github.main_ref(self.root / name)
                # Not what a group left that was broken up, or is done and has a result for each task. Nothing of a
                # blocked task of a group waits for review either.
                self.open_results[name] = {i: r.get("pr") or r.get("branch") or i for i, r in self.last.items()
                                           if r["repo"] == name and r["status"] != "paused" and not ("group" in r and i not in queued)
                                           and not (r.get("of") and r["status"] == "blocked") and self.reviewed(r) == "open"}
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

    def missing(self, repo, ref, absent):
        """Why it can't start without these. One that main had once was deleted, such as a spec by the build that finished it."""
        gone = [s for s in absent if shell.git(repo, "log", "-1", "--format=%h", ref, "--", s)[1]]
        if gone:
            return waits(f"can't start: {', '.join(gone)} was deleted from main. Change its sources, or remove it")
        return waits(f"waits for {', '.join(absent)} to reach main")

    def state(self, t):
        if t.get("in_group"):
            why = t["group_problem"]
            return State(Kind.GROUPED, f"its group can't run: {why}" if why else f"in the group {t['group_title']}")
        if t["problem"]:
            return State(Kind.PROBLEM, t["problem"])
        self.add_history(t)
        if t["id"] in self.now:
            return State(Kind.RUNNING, "running")
        ref = self.refs[t["repo"]]
        if isinstance(ref, Exception):
            return waits(str(ref))
        if t.get("round"):
            return self.follow_up(t)
        tries = self.add_attempts(t, ref)
        if t.get("paused"):
            return self.goes_on(t)
        self.add_again(t)
        if t.get("again"):  # it has begun, so it needs nothing that a fresh start waits for
            return self.ended(t, tries) or self.open_elsewhere(t) or self.in_line(t)
        absent = self.absent(self.root / t["repo"], ref, [s for s in t["sources"] if not taskfile.LINK.fullmatch(s)])
        missing = self.missing(self.root / t["repo"], ref, absent)
        if "members" in t:
            t["held_by"] = self.held_by(t)
        if absent and not t["stacks"]:  # else the PR it starts from may have them
            return missing
        if found := self.ended(t, tries):
            return found
        for m in t.get("members") or [t]:
            last = self.last.get(m["id"])
            if last and last.get("of") and last["status"] == "partial" and self.reviewed(last) == "open":  # part of it is in that PR
                return waits("waits for the PR of its group to be merged or closed")
        below, found = self.earlier_tasks(t)
        if found := found or below and self.add_base(t, below):
            return found
        if absent and (not below or self.absent(self.root / t["repo"], t["base"]["head"], absent)):
            return missing
        return self.in_line(t)

    def in_line(self, t):
        t["able"] = True
        return self.too_many_reviews(t) or State(Kind.READY, "ready")

    def held_by(self, group):
        """What its tasks wait for outside it: [(the task, what it waits for)]."""
        return [(m["id"], a) for m in group["members"] for a in m["after"]
                if a in group["after"] and not self.is_merged(a) and not (a in group["stacks"] and self.last.get(a, {}).get("pr"))]

    def add_history(self, t):
        """Its version, and what it was doing if it is paused."""
        # An edited task, or a retry, is a new version, which gets a fresh start. A change in its sources
        # is not: a list of ideas changes with every new idea.
        t["version"] = taskfile.version(t.get("whole", t["text"]), self.retries[t["id"]])
        held, sent, last = self.paused.get(t["id"]), self.sent.get(t["id"]), self.last.get(t["id"])
        if sent and last:  # it goes on where its last report left it
            t |= {"round": sent | {"branch": last["branch"], "pr": last.get("pr"), "head": last.get("head")}, "attempt": 1, "earlier": [], "base": last.get("base"),
                  "model": last.get("model") or t["model"], "effort": last.get("effort") or t["effort"]} | ({"paused": held} if held else {})
        elif held and held["version"] == t["version"]:  # else its file was changed by hand, which gives the session up
            t |= {"paused": held, "model": held["model"], "effort": held["effort"], "base": held.get("base")}

    def to_go_on(self, t):
        """The owner's last "Try again", if that was to go on in its session and the task is still as it was then."""
        asked = self.retried.get(t["id"])
        return asked if asked and asked.get("session") and asked.get("version") == t["version"] else None

    def add_again(self, t):
        """It goes on in the session of its last run, as the owner asked, until that gives a result. A run that was only stopped or paused
        on the way changes nothing. One that found its session or its worktree gone does: then it starts over."""
        asked, last = self.to_go_on(t), self.last.get(t["id"])
        since = [r for r in self.results if r["task"] == t["id"] and r["version"] == t["version"]]
        if asked and last and last["session"] == asked["session"] and not any(r.get("lost") or r["status"] not in history.FREE for r in since) and not self.over(last):
            t |= {"again": {"session": asked["session"], "words": asked.get("words") or "", "branch": last["branch"]},
                  "model": last.get("model") or t["model"], "effort": last.get("effort") or t["effort"], "base": last.get("base")}

    def open_elsewhere(self, t):
        """Its worktree is gone and its branch is open in another one, which only the owner can change."""
        found = follow_up.hindrance(self.root / t["repo"], self.last[t["id"]])
        return waits(found[1]) if found and found[0] == "switch" else None

    def over(self, result):
        """Why nothing more can be added to what this run left: its PR, or its branch. Or None."""
        now, repo, branch = self.reviewed(result), self.root / result["repo"], result.get("branch")
        if now == "open":
            return None
        if result.get("pr") or branch and self.refs[result["repo"]] == "origin/main" and github.unnamed_pr(repo, branch):
            return f"Its PR is {now}"
        return None if now == "merged" else "Its branch is gone"  # a branch without commits of its own counts as merged

    def no_going_on(self, t):
        """Why a task that waits for the owner can't go on in the session of its last run, or None."""
        last = self.last.get(t["id"])
        if "group" in t or last and (last.get("of") or "group" in last):
            return "A group starts over"
        if not last or not follow_up.remembered(last["session"]):
            return "Claude Code doesn't have its session any more"
        return self.over(last) or (follow_up.hindrance(self.root / t["repo"], last) or (None, None))[1]

    @staticmethod
    def goes_on(t):
        t["able"] = True
        held = t["paused"]
        return State(Kind.HELD, "paused by you") if held.get("by_owner") else State(Kind.PAUSED, f"paused, because {'it hit a usage limit' if held['status'] == 'limited' else held['error']}")

    def follow_up(self, t):
        """Changes were sent to its session. They add no PR to review, so they don't wait for the owner's reviews."""
        last, now_is = self.last[t["id"]], self.reviewed(self.last[t["id"]])
        found = (now_is, f"its PR is {now_is}" if last.get("pr") else "its work is merged" if now_is == "merged" else "its branch is gone") if now_is != "open" else \
            follow_up.hindrance(self.root / t["repo"], last)
        if found:
            t["hindered"] = found[0]
            return waits(found[1])
        if t.get("paused"):
            return self.goes_on(t)
        t["able"] = True
        return State(Kind.READY, "ready")

    def add_attempts(self, t, ref):
        """The branches that hold earlier work, and which attempt is next. Returns how many this version had."""
        mine = [c for c in self.claims if c["task"] == t["id"]]
        left = dict.fromkeys(history.branches(t["id"]))
        repo = self.root / t["repo"]
        if "members" not in t:
            left |= dict.fromkeys(self.from_groups(t, repo, ref))
        else:  # and what its tasks left before they were grouped
            t["own"] = {}
            for m in t["members"]:
                for branch in [*history.branches(m["id"]), *self.from_groups(dict(m), repo, ref)]:
                    left[branch] = None
                    t["own"].setdefault(branch, {})[m["id"]] = None
        t["earlier"] = [b for b in left if shell.git(repo, "rev-list", "--count", f"{ref}..{b}")[1] not in ("", "0")]
        if "members" in t:  # which of its tasks are on those branches already
            there = {b: groups.marked(repo, ref, b) for b in t["earlier"]}
            t["committed"] = {b: [m["id"] for m in t["members"] if m["id"] in names] for b, names in there.items()}
        tries = len({c["session"] for c in mine if c["version"] == t["version"]} - self.excused)
        t["attempt"] = tries + 1
        return tries

    def from_groups(self, t, repo, ref):
        """The branches that runs of its groups left its work on, the latest first. Those of a group are in `shared`."""
        found = []
        for r in reversed(self.results):
            if t["id"] not in r.get("group", {}):
                continue
            kept = ((r.get("report") or {}).get("tasks") or {}).get(t["id"], {}).get("branch")
            if kept:
                found.append(kept)
            elif t["id"] in groups.marked(repo, ref, r["branch"]):
                found.append(r["branch"])
                t.setdefault("shared", []).append(r["branch"])
        return found

    def is_merged(self, id):
        result = self.last.get(id)
        return bool(result and result["status"] == "done" and not isinstance(self.refs.get(result["repo"]), Exception | None)
                    and self.reviewed(result) == "merged")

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
        if [bool(r.get("orphan") or r.get("killed")) for r in self.results if r["task"] == t["id"] and r["version"] == t["version"]][-2:] == [True] * 2:
            return State(Kind.ORPHANED, "failed to end twice, waiting for you")
        if tries >= (1 if self.to_go_on(t) else self.limits["attempts"]):  # one that went on and failed waits for the owner
            return State(Kind.FAILED, f"failed {tries} times, waiting for you")
        return None

    def earlier_tasks(self, t):
        """(the results with an open PR that it can start from, the one it waits for or None)"""
        below = []
        for before in t["after"]:
            result = self.last.get(before)
            if result and "group" in result and before not in self.queued:  # only a file changed by hand can name it
                return below, waits(f"waits for {before}, which is a group: name the task that is needed")
            if not result or result["status"] != "done":
                return below, waits(f"waits for {before} to be done")
            if isinstance(self.refs[result["repo"]], Exception):
                return below, waits(f"waits for {before}, which can't be checked: {self.refs[result['repo']]}")
            now_is = self.reviewed(result)
            if now_is == "open" and before in t["stacks"] and result["repo"] == t["repo"] and result.get("pr"):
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
        joins = {there[self.bottom(t["repo"], t["base"]["task"])[0]]} if t.get("base") and t["base"]["task"] in there else set()
        for i, pr in there.items():
            low = there[self.bottom(t["repo"], i)[0]]
            if low != pr or pr not in lowest_of:  # a review of a stacked PR doesn't know the stack
                lowest_of[pr] = low
        mine = {t["id"], *(m["id"] for m in t.get("members") or [])}
        waiting = {lowest_of[pr] for i, pr in there.items() if i not in mine} - {lowest_of.get(pr, pr) for pr in own} - joins
        if len(waiting) >= self.limits["unreviewed_per_repo"]:
            return waits(f"{len(waiting)} results in {t['repo']} wait for your review")
        return None
