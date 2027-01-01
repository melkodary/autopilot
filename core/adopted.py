"""The owner's own sessions that they adopted as a task, on the page's list of open sessions.

Adopting one writes a claim into the ledger, with `origin` `adopted`, and changes nothing in the session. That line is all that is kept of it:
its state comes from sessions.py, its branch from git, its cost from Claude Code's files and its PRs from there and from GitHub, each time
anew. store.events() leaves these lines out, so nothing takes such a session for a worker's. history.adopted() has those that aren't over.

`watch` looks every few minutes whether one is over, and then writes its result, which keeps what would go once Claude Code deletes the session.
"""
import json
import math
import os
import re
import threading
import time
from pathlib import Path
from typing import NamedTuple

import github
import history
import meter
import owner
import sessions
import shell
import store
import tasks
import transcript

CHECK = float(os.environ.get("AUTOPILOT_ADOPTED", 300))  # seconds between looks whether one is over
DAY = 24 * 3600  # seconds that one is closed before it can be over: a restart of the Mac closes one that goes on later
UPDATED = "Autopilot was just updated. Try again when the running task has ended"


# What its files say

class Told(NamedTuple):
    there: bool | None  # whether Claude Code still has the session. None if that can't be told
    cost: float | None = None
    agents: int | None = None
    prs: tuple = ()  # the links of those that Claude Code noted as made by it
    branch: str | None = None  # the last one in its file, "" if it was on none
    used: float = 0  # when its file last changed


class Sessions(meter.Meter):
    """Adds up whole sessions, and notes the PRs and the branch that their files name on the way, so that each file is read once."""

    def __init__(self):
        super().__init__(math.inf)
        self.links, self.named = {}, {}  # {session: {its PRs' links in small letters: as they are}} and {session: the last line with its branch}

    def seen(self, line, path):
        session = meter.session_of(path)
        if b'"pr-link"' in line:
            try:
                entry = json.loads(line)
                link = entry.get("prUrl") if entry.get("type") == "pr-link" else None
                if isinstance(link, str) and github.PR_URL.fullmatch(link):
                    self.links.setdefault(session, {}).setdefault(link.lower(), link)
            except (ValueError, AttributeError):
                pass
        if path.stem == session and re.search(rb'"gitBranch":\s*"', line):  # a subagent may be on another one
            self.named[session] = line

    def branch(self, session):
        try:
            found = json.loads(self.named[session]).get("gitBranch")
        except (KeyError, ValueError, AttributeError):
            return None
        return ("" if found == "HEAD" else found) if isinstance(found, str) else None  # HEAD: it was on no branch


class Files:
    """One `Sessions` for all that are adopted. It starts anew when another one is adopted or is over: a request that several have counts for
    the one whose file is the oldest, and not for the one that was adopted first."""

    def __init__(self):
        self.lock, self.of, self.sums = threading.Lock(), None, None

    def read(self):
        """{session: Told} of all that are adopted now."""
        with self.lock:
            mine = {a["session"] for a in history.adopted().values()}
            if mine != self.of:
                self.of, self.sums = mine, Sessions()
            there = {s: transcript.of(s) for s in mine}
            self.sums.look([p for s, file in there.items() if file for p in (file, *owner.TRANSCRIPTS.glob(f"*/{s}/**/*.jsonl"))])
            return {s: self.told(s, file) for s, file in there.items()}

    def told(self, session, file):
        if not file:
            return Told(False if owner.TRANSCRIPTS.is_dir() else None)
        dollars, agents = self.sums.used(session)
        return Told(True, round(dollars, 4), agents, tuple(self.sums.links.get(session, {}).values()), self.sums.branch(session), file.stat().st_mtime)


files = Files()


# Its branch and its PRs

def branch_of(session, told, kept):
    """The branch that is open in the session's folder while it is open, and else the last one in its file: by then somebody else may have
    switched that folder. "" if it is on none, and None if nothing tells."""
    here = None if sessions.is_old(kept) else next((s for s in kept.get("sessions", []) if s["id"] == session), None)
    if here and Path(here["cwd"]).is_dir():
        code, branch = shell.git(Path(here["cwd"]), "branch", "--show-current")
        return branch if code == 0 else ""
    return told.branch


class Workers:
    """What tasks that autopilot ran have: an adopted session in the same checkout doesn't have those PRs."""

    def __init__(self):
        events = [e for e in store.events() if e["type"] in ("claim", "result")]
        self.prs = {e["pr"].lower() for e in events if e.get("pr")}
        self.branches = {(e["repo"], e["branch"]) for e in events if e.get("branch")}


def branch_pr(repo, branch, workers):
    """(whether it is known, the link of the PR of this branch or None). GitHub isn't asked about main, no branch, or one of a task."""
    if not branch or branch == "main" or (repo.name, branch) in workers.branches:
        return True, None
    answered, link = github.pr_of_branch(repo, branch)
    return answered, None if link and link.lower() in workers.prs else link


def prs_of(repo, told, branch, workers):
    """(whether all of it is known, its PRs as {pr, number, state, branch, made}). The open ones first, then the latest. `state` is None if nobody
    knows it, and `made` whether Claude Code noted that the session made it."""
    known, other = branch_pr(repo, branch, workers)
    links = {link.lower(): (link, True) for link in told.prs}
    if other:
        links.setdefault(other.lower(), (other, False))
    found = []
    for link, made in links.values():
        view = github.pr_view(repo, link)
        known = known and view is not None
        found.append({"pr": link, "number": int(link.rsplit("/", 1)[1]), "state": view and view["state"], "branch": view and view["branch"], "made": made})
    return known, sorted(found, key=lambda p: (p["state"] not in ("open", None), -p["number"]))


def is_configured(config, repo):
    return repo in [r["name"] for r in config["repos"]]


class Look:
    """What is known of each adopted session now. Inside github.reading(shown=True) GitHub isn't asked."""

    def __init__(self, config):
        self.config, self.kept, self.files, self.workers = config, sessions.kept(), files.read(), Workers()

    def told(self, claim):
        return self.files.get(claim["session"]) or Told(None)  # it was adopted just now

    def of(self, claim):
        """(its branch, whether all of its PRs are known, its PRs)"""
        told = self.told(claim)
        branch = branch_of(claim["session"], told, self.kept)
        return branch, *prs_of(Path(self.config["root"]) / claim["repo"], told, branch, self.workers)


def check(config, task):
    """Asks GitHub about the PRs of this one. What it says is kept for the page. Returns whether all of it could be read."""
    claim = history.adopted().get(task)
    if not claim or not is_configured(config, claim["repo"]):
        return True
    with github.reading():
        return Look(config).of(claim)[1]


def as_result(config, task, link):
    """The PR of this session with this link, as merging.py takes it in place of a task's result. Raises Refused if it isn't one of them."""
    claim = history.adopted().get(task)
    if not claim:
        raise store.Refused("that session isn't a task any more. Reload the page")
    if not is_configured(config, claim["repo"]):
        raise store.Refused(f"the repo {claim['repo']} isn\u2019t in config.json any more")
    with github.reading(shown=True, part=True):
        pr = next((p for p in Look(config).of(claim)[2] if p["pr"] == link), None)
    if not pr:
        raise store.Refused("that PR isn't one of this session's any more")
    return {"task": task, "repo": claim["repo"], "session": claim["session"], "origin": "adopted", "status": "done", "pr": pr["pr"], "branch": pr["branch"] or ""}


# Adopting one, and putting it away

def in_tasks_folder(cwd):
    """Whether this is in a worktree that autopilot made. Its branch and PR are that task's."""
    parts = Path(cwd).resolve().parts
    return any(parts[n:n + 2] == (".claude", "worktrees") and name.startswith("autopilot-") for n, name in enumerate(parts[2:]))


def name_for(claims, session):
    """The name that it gets as a task: the one it had before, or else one made like any task's."""
    if had := next((c["task"] for c in reversed(claims) if c["session"] == session["id"]), None):
        return had
    repo, base = tasks.slug(session["repo"]), tasks.slug(session["name"]) or f"session-{session['id'][:4]}"
    base = base if base.startswith(f"{repo}-") else tasks.slug(f"{repo}-{base}")
    known, name, n = tasks.known_tasks(), base, 2
    while name in known:
        name, n = f"{base}-{n}", n + 1
    return name


@store.alone
def adopt(session):
    """Makes a task of this open session. Returns its name."""
    if had := next((task for task, a in history.adopted().items() if a["session"] == session), None):
        return had  # another press was first
    kept = sessions.kept()
    if "at" in kept and not kept.get("adopts"):  # an older `watch` would take the line for a worker's
        raise store.Refused(UPDATED)
    if sessions.is_old(kept):
        raise store.Refused("the list of sessions isn't up to date now, so it can't be told whether that one is open")
    found = next((s for s in kept["sessions"] if s["id"] and s["id"] == session), None)
    if not found:
        raise store.Refused("that session isn't open any more, or not in one of your repos")
    if session in sessions.autopilots():
        raise store.Refused("autopilot started that session, so it has a task already")
    if in_tasks_folder(found["cwd"]):
        raise store.Refused("it is in the folder of an autopilot task, so it can't be adopted")
    name = name_for([e for e in store.events("claim", adopted=True) if e.get("origin") == "adopted"], found)
    store.append({"type": "claim", "origin": "adopted", "task": name, "repo": found["repo"], "session": session})
    return name


@store.alone
def end(claim, why, still=lambda: True, **more):
    """Writes the result of this one, unless it is over by now, or not `still` so."""
    if history.adopted().get(claim["task"], {}).get("at") == claim["at"] and still():
        store.append({"type": "result", "origin": "adopted", **{k: claim[k] for k in ("task", "repo", "session")}, "status": "over", "why": why, **more})


def put_away(task):
    """Takes it out of the queue. The session and its PRs stay as they are."""
    if claim := history.adopted().get(task):
        config = store.load_config()
        with github.reading(shown=True, part=True):
            look = Look(config)
            end(claim, "put away", **sums(look.told(claim), look.of(claim)[2]))


def sums(told, prs):
    """What its result keeps. Nothing if its file is gone."""
    return {"prs": [p["pr"] for p in prs], "cost": told.cost, "agents": told.agents} if told.there else {}


# Whether it is over

def keep_looking():
    """For a thread of `watch`, so that GitHub never holds up its tasks."""
    while True:
        try:
            look()
        except (Exception, SystemExit) as err:  # a config being edited, a full disk: the next look is soon
            print(f"can't tell whether an adopted session is over: {err!r}", flush=True)
        time.sleep(CHECK)


def look():
    """Ends those that are over. What isn't sure decides nothing."""
    kept, claims = sessions.kept(), history.adopted()
    gone = [c for c in claims.values() if c["session"] in (kept.get("missing") or {})]
    if not gone or not sessions.is_sure(kept):
        return
    config = store.load_config()
    with github.reading():
        now = Look(config)
        for claim in gone:
            since = now.kept["missing"].get(claim["session"]) if sessions.is_sure(now.kept) else None
            if since is not None and is_configured(config, claim["repo"]) and (over := ending(now, claim, since)):
                why, more = over
                end(claim, why, lambda session=claim["session"]: session in (sessions.kept().get("missing") or {}), **more)


def ending(now, claim, since):
    """(why this closed one is over, what its result keeps), or None. A PR that was only found by its branch may be another session's, so that one
    never ends it, but keeps it while it is open."""
    told = now.told(claim)
    if told.there is False:
        return "gone", {}
    # Opened and closed again while `watch` was off, only its file tells.
    if not told.prs or time.time() - max(since, told.used) < DAY:
        return None
    _, known, prs = now.of(claim)
    if not known or any(p["state"] == "open" for p in prs):
        return None
    return "merged" if any(p["made"] and p["state"] == "merged" for p in prs) else "closed", sums(told, prs)
