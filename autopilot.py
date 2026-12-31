#!/usr/bin/env python3
"""The queue: one TOML file per task in local/queue/, one worker at a time, results in the ledger.

  autopilot.py add --repo R --id NAME --task TEXT [--source PATH_OR_LINK ...]   queue a task
  autopilot.py retry NAME                                   give a stuck task a fresh start
  autopilot.py edit NAME [--task TEXT] [--source X ...]     change a task, which gives it a fresh start
  autopilot.py order NAME [NAME ...]                        run these first, in this order
  autopilot.py run NAME                                     run a task now, whatever the limits per repo
  autopilot.py remove NAME                                  take a task out of the queue
  autopilot.py list                                         every queued task and its state
  autopilot.py next --run ID                                what would run next
  autopilot.py work --run ID                                run that task to its end
  autopilot.py end  --run ID --why TEXT --usage 5H WEEK FABLE   close the night, for the page
  autopilot.py page [--port N]                              open the page at http://localhost:8787
  autopilot.py on | off                                     let macOS keep it running, or stop that
  autopilot.py go-on                                        start tasks again after it stopped itself
  autopilot.py let-go [SESSION]                             let your own stopped sessions go on, or one of them
  autopilot.py hook on | off                                let it stop your own sessions too, or not
  autopilot.py watch                                        what `on` keeps running: starts tasks by itself

--run names the night or the day (a date), so the per-repo limit counts within it. The ledger is
append-only. This script writes nothing to a repo itself, apart from `git fetch`.
"""
import argparse
import errno
import fcntl
import hashlib
import json
import math
import os
import re
import signal
import subprocess
import sys
import time
import tomllib
import unicodedata
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import settings

ROOT = Path(__file__).resolve().parent
LOCAL = Path(os.environ.get("AUTOPILOT_HOME", ROOT / "local"))  # the owner's own files
LEDGER, QUEUE = LOCAL / "ledger.jsonl", LOCAL / "queue"
FINISHED, REMOVED = QUEUE / "finished", QUEUE / "removed"
ORDER = QUEUE / "order.json"  # the owner's own order. Not in the task files: a changed file is a fresh start.
CONTROLS = LOCAL / "controls.json"  # whether the owner switched it off on the page
PAUSES = Path(os.path.abspath(LOCAL / "pause"))  # a file here, named after a session, asks that worker to pause. It says why.
BY_HAND = "-by-hand"  # how the name of a run that the owner started for one task ends
MODELS = ("fable", "opus", "sonnet", "haiku")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
STUCK = ("partial", "blocked", "failed", "runaway")  # how the state of a task that waits for the owner starts
BY_OWNER = "you paused it"  # why a task is paused that waits until the owner runs it
CUT_OFF = "You were stopped in the middle of a step, and can go on now. Look at what is there, then finish your task and report."
FREE = ("limited", "stopped", "paused")  # results that say nothing about the task, so they are no attempt
GRACE = 10  # seconds a worker gets to clean up before it is killed
LOOK = min(2, float(os.environ.get("AUTOPILOT_TICK", 2)))  # seconds between looks at whether a worker should pause
DEEPEST = 3  # PRs that may be stacked, one on the other
PATIENCE = 120  # seconds a command such as `git fetch` gets
USAGE_LIMIT = re.compile(r"\b(usage|session|weekly|5-hour|rate)[ _]limit|hit your [\w\s-]*limit", re.I)
LINK = re.compile(r"https?://\S+")
PR_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")


def text(what):
    return {"type": "string", "description": what}


def fields(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def listed(what, items):
    return {"type": "array", "description": what, "items": items}


# What a worker hands back. The page and the nightly report are both made from this. Claude Code refuses
# a report that doesn't fit, so its sections are always there. Lengths are only asked for: a worker that
# kept breaking a hard limit would end with no report at all.
REPORT = fields(
    status={"enum": ["done", "partial", "blocked"]},
    branch=text("the branch the work is on"),
    pr=text("the full URL of the PR the work is on, new or existing, or empty"),
    built=text("what the PR gives the owner, in one or two sentences: what someone can now do, or what a document says"),
    changes=listed("what is different now, most important first, at most six", text("one change, in one short sentence")),
    checks=listed("every check that ran or should have, one each", fields(
        what=text("the check, in a few words, such as: Unit tests"),
        result={"enum": ["passed", "failed", "not run"]},
        note=text("what the result alone doesn't say, in one or two sentences: what failed, or why it was not run. Else empty"))),
    decisions=listed("every choice the task, its sources or the guide did not settle, riskiest first", fields(
        what=text("what you decided, in one short sentence"),
        why=text("the reason, in one sentence"),
        size={"enum": ["small", "medium", "large"], "description": "how much work it is to change if the owner disagrees"},
        if_you_disagree=text("what that change touches, in one sentence"))),
    left=listed("what the owner has to do, and any part of the task you skipped, one step each", text("one step, in one sentence")),
    noticed=listed("problems you found and did not fix, outside this task", text("one problem, in one sentence")),
    question=fields(ask=text("only when blocked, else empty: the question, in one sentence"),
                    why=text("what is unclear and why a wrong guess would waste the task"),
                    recommend=text("your recommendation and its reason")))


def load_config():
    path = LOCAL / "config.json"
    if not path.exists():
        sys.exit("No local/config.json yet: copy config.example.json to it and name your repos.")
    config = json.loads(path.read_text())
    config["root"] = os.path.expanduser(config["root"])
    return settings.fill(config)


def run(*cmd, cwd=None):
    """(its exit code, what it printed). One that hangs, as after a sleep, is ended with what it started."""
    p = subprocess.Popen(cmd, cwd=cwd, text=True, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        out = p.communicate(timeout=PATIENCE)[0].strip()
        return p.returncode, out
    except subprocess.TimeoutExpired:
        return 124, ""
    finally:
        if p.returncode is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate()


def git(repo, *args):
    return run("git", *args, cwd=repo)


def gh(repo, *args):
    try:
        return run("gh", *args, cwd=repo)
    except OSError:  # not installed, or not on this PATH
        return 127, ""


def events(kind=None):
    if not LEDGER.exists():
        return []
    log = []
    for line in LEDGER.read_text().splitlines():
        try:
            log.append(json.loads(line))
        except ValueError:  # empty, or cut short by a power cut
            pass
    return [e for e in log if kind in (None, e["type"])]


def append(event):
    event["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cut_short = LEDGER.exists() and LEDGER.stat().st_size and not LEDGER.read_bytes().endswith(b"\n")
    with LEDGER.open("a") as f:
        f.write("\n" * bool(cut_short) + json.dumps(event) + "\n")


def runs():
    """Every claim with its result, or None: [(claim, result)]. A session that was paused has a claim
    for each time it went on, so a result belongs to the latest claim before it."""
    found, latest = [], {}
    for e in events():
        if e["type"] == "claim":
            latest[e["session"]] = len(found)
            found.append((e, None))
        elif e["type"] == "result" and e["session"] in latest:
            found[latest[e["session"]]] = found[latest[e["session"]]][0], e
    return found


def paused():
    """{task: its result} for each task whose latest run was paused, whatever became of its file."""
    latest = {c["task"]: r for c, r in runs()}
    return {task: r for task, r in latest.items() if r and r["status"] == "paused"}


def take_lock(patience=1.0):
    """The ledger's lock, held for as long as a worker runs, or None. `watch` holds it for an instant
    while it looks, so one try is not enough."""
    lock, end = LEDGER.open("a"), time.monotonic() + patience
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return lock
        except BlockingIOError:
            if time.monotonic() >= end:
                lock.close()
                return None
            time.sleep(0.05)


def controls():
    try:
        found = json.loads(CONTROLS.read_text())
    except FileNotFoundError:
        found = {}
    return {"held": bool(found.get("held"))}


def asked(session):
    """The file that says the owner pressed "Pause" on the task that this session does."""
    return PAUSES / f"{session}.asked"


def set_controls(**changes):
    draft = CONTROLS.with_suffix(".new")
    draft.write_text(json.dumps(controls() | changes))
    draft.replace(CONTROLS)


def lately():
    """The results since `on` or the owner's last `go-on`. None while it isn't switched on."""
    found = None
    for e in events():
        if e["type"] == "on" or e["type"] == "go_on" and found is not None:
            found = []
        elif e["type"] == "off":
            found = None
        elif e["type"] == "result" and found is not None:
            found.append(e)
    return found


def stopped_itself():
    """Why nothing starts until the owner says `go-on`, or None. A stopped or paused run says nothing either way."""
    ends = [r["status"] for r in lately() or [] if r["status"] not in ("stopped", "paused")]
    if len(ends) > 1 and {*ends[-2:]} <= {"failed", "runaway"}:
        return "two tasks in a row failed" if "runaway" not in ends[-2:] else "two tasks in a row failed or used too much too fast"
    if ends[-3:] == ["limited"] * 3:
        return "three tasks in a row hit a usage limit"
    return None


def main_ref(repo):
    """The latest main: GitHub's, or the local one in a repo with no remote."""
    if git(repo, "remote", "get-url", "origin")[0]:
        return "main"
    if git(repo, "fetch", "--quiet", "origin", "main")[0]:
        raise RuntimeError("git fetch failed")
    return "origin/main"


def find_pr(repo, branch):
    code, url = gh(repo, "pr", "list", "--head", branch, "--state", "all", "--limit", "1", "--json", "url", "-q", ".[0].url")
    return url if code == 0 and url else None


def is_on(repo, ref, commit):
    """Whether ref has everything the commit has, also after a squash merge."""
    if git(repo, "merge-base", "--is-ancestor", commit, ref)[0] == 0:
        return True
    code, tree = git(repo, "merge-tree", "--write-tree", ref, commit)
    return code == 0 and tree == git(repo, "rev-parse", f"{ref}^{{tree}}")[1]


def pr_view(repo, pr):
    """{state, branch, into, commit, at, fork}: the branch it is on and the one it goes into, its merge commit and
    when it was merged. None if it can't be read."""
    code, out = gh(repo, "pr", "view", pr, "--json", "state,headRefName,baseRefName,mergeCommit,mergedAt,isCrossRepository")
    try:
        found = json.loads(out) if code == 0 else {}
        return {"state": found["state"].lower(), "branch": found["headRefName"], "into": found["baseRefName"],
                "commit": (found["mergeCommit"] or {}).get("oid"), "at": found["mergedAt"] or "", "fork": found["isCrossRepository"]}
    except (ValueError, KeyError):
        return None


def ground(repo, base):
    """Where the work of this PR is now: (the PR, what GitHub says of it). That is another one further down if
    it was merged into that. The state is "stranded" if it went into a branch that had been merged already
    or was given up, so it never gets to main. None if GitHub can't tell."""
    found = pr_view(repo, base["pr"])
    below = base.get("base")
    while found and found["state"] == "merged" and below:
        if found["into"] != below["branch"]:  # further down, or main
            below = below.get("base")
            continue
        under = pr_view(repo, below["pr"])
        if under and (under["state"] == "closed" or under["state"] == "merged" and under["at"] < found["at"]):
            return base, found | {"state": "stranded"}
        base, found, below = below, under, below.get("base")
    return found and (base, found)


def review_state(repo, ref, event):
    """merged | open | closed, for a result that left a PR or a branch."""
    branch = event.get("branch")
    pr = event.get("pr") or (find_pr(repo, branch) if branch and ref == "origin/main" else None)
    if pr and event.get("base"):
        state = (ground(repo, event) or (None, {"state": "open"}))[1]["state"]
        if state != "stranded":
            return state
        pr = None  # GitHub calls it merged, but only its branch can tell when it is on main
    if pr:
        code, state = gh(repo, "pr", "view", pr, "--json", "state", "-q", ".state")
        return state.lower() if code == 0 and state else "open"
    exists = branch and git(repo, "rev-parse", "--verify", "--quiet", branch)[0] == 0
    commit = branch if exists else event.get("head")
    if commit and is_on(repo, ref, commit):
        return "merged"
    return "open" if exists else "closed"


def fetch_branch(repo, branch):
    """The commit GitHub has for this branch, or None."""
    ref = f"refs/remotes/origin/{branch}"
    if git(repo, "fetch", "--quiet", "origin", f"+refs/heads/{branch}:{ref}")[0]:
        return None
    return git(repo, "rev-parse", "--verify", "--quiet", ref)[1] or None


def top_of(repo, results):
    """What a task that comes after all these open PRs can start from: the one that holds the others. Or
    None. As {task, session, branch, pr, head, base}."""
    found = []
    for r in results:
        now, view = ground(repo, r) or (r, None)
        if not view or view["state"] != "open" or view["fork"]:
            return None
        found.append(({**{k: now[k] for k in ("task", "session", "pr")}, "branch": view["branch"],
                       "head": fetch_branch(repo, view["branch"]), "base": now.get("base")}))
    for one in found:
        if all(o["head"] and one["head"] and git(repo, "merge-base", "--is-ancestor", o["head"], one["head"])[0] == 0 for o in found):
            return one
    return None


def model_problem(repo, model, effort):
    if model not in MODELS and not re.fullmatch(r"claude-[a-z0-9.-]+", model):
        return f"unknown model {model}"
    if effort not in EFFORTS:
        return f"unknown effort {effort}"
    if any(name in model for name in repo.get("not_as_orchestrator", [])):
        return f"{repo['name']}'s guide does not let {model} implement"
    return None


def field_problem(data):
    """What is wrong with a task file's fields, which the owner may have edited by hand."""
    if unknown := set(data) - {"repo", "task", "sources", "queued", "after", "stack", "orchestrator"}:
        return f"unknown field: {', '.join(sorted(unknown))}"
    for key in ("repo", "task"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            return f"{key} must be text"
    for key in ("sources", "after"):
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            return f'{key} must be a list, such as ["a", "b"]'
    if not isinstance(data.get("stack", False), bool):
        return "stack must be true or false"
    chosen = data.get("orchestrator", {})
    if not isinstance(chosen, dict) or not all(isinstance(v, str) for v in chosen.values()):
        return "orchestrator must hold a model and an effort, as text"
    return None


def version(text, retries):
    return hashlib.sha1(f"{text}{retries}".encode()).hexdigest()[:12]


def load_order():
    try:
        return json.loads(ORDER.read_text())
    except (OSError, ValueError):
        return []


def load_tasks(config):
    """Every task file, oldest first. One that can't be used carries a `problem`."""
    repos, tasks = {r["name"]: r for r in config["repos"]}, []
    for path in QUEUE.glob("*.toml"):
        task = {"id": path.stem, "repo": None, "queued": ""}
        tasks.append(task)
        try:
            text = path.read_text()
            data = tomllib.loads(text)
            if problem := field_problem(data):
                task["problem"] = f"can't use the task file: {problem}"
                continue
            chosen = config["orchestrator"] | data.get("orchestrator", {})
            task |= {"repo": data["repo"], "instruction": data["task"], "sources": data.get("sources", []),
                     "queued": str(data.get("queued", "")), "after": data.get("after", []),
                     "stack": data.get("stack", False), "model": chosen["model"], "effort": chosen["effort"], "text": text}
        except (OSError, ValueError) as err:
            task["problem"] = f"can't read the task file: {err!r}"
            continue
        repo = repos.get(task["repo"])
        task["problem"] = model_problem(repo, task["model"], task["effort"]) if repo else "repo not in config.json"
    return sorted(tasks, key=lambda t: (t["queued"], t["id"]))


def look(config):
    """Sets each task's `state`: "ready", or the reason it waits. One that is ready, or waits only
    for the owner's reviews, is `able` to run when they ask for it. So is a paused one, which has its
    last result as `paused`. It goes on by itself, unless the owner paused it."""
    root, limits = Path(config["root"]), config["limits"]
    claims, results, tasks = events("claim"), events("result"), load_tasks(config)
    retries = Counter(r["task"] for r in events("retry"))
    last = {r["task"]: r for r in results}
    ended = {c["session"]: r for c, r in runs()}  # how each session's latest run ended, or None
    excused = {s for s, r in ended.items() if r and r["status"] in FREE}
    waiting_to_go_on = paused()
    branches = {r["session"]: r["branch"] for r in results}
    refs, now = {}, running(config)

    def bottom(repo, id):
        """The lowest open PR of the stack this task's PR is in, and how many are open from there up to it."""
        deep, base = 1, last[id].get("base")
        while base and base["task"] in open_results[repo] and last[base["task"]]["session"] == base["session"]:
            id, deep, base = base["task"], deep + 1, last[base["task"]].get("base")
        return id, deep

    states = {}

    def reviewed(result):  # asked once, so that one failing call can't make it two things in one look
        if result["session"] not in states:
            states[result["session"]] = review_state(root / result["repo"], refs[result["repo"]], result)
        return states[result["session"]]

    usable = [t for t in tasks if not t["problem"]]
    needed = {t["repo"] for t in usable} | {last[i]["repo"] for t in usable for i in t["after"] if i in last}
    open_results = {}
    for name in needed:
        try:
            refs[name] = main_ref(root / name)
            open_results[name] = {i: r.get("pr") or i for i, r in last.items() if r["repo"] == name and r["status"] != "paused" and reviewed(r) == "open"}
        except (RuntimeError, OSError) as err:
            refs[name] = err

    def state(t):
        if t["problem"]:
            return t["problem"]
        if now and now["task"] == t["id"]:
            return "running"
        ref, repo = refs[t["repo"]], root / t["repo"]
        # An edited task, or a retry, is a new version, which gets a fresh start. A change in its sources
        # is not: a list of ideas changes with every new idea.
        t["version"] = version(t["text"], retries[t["id"]])
        held = waiting_to_go_on.get(t["id"])
        if held and held["version"] == t["version"]:  # else its file was changed by hand, which gives the session up
            t |= {"paused": held, "model": held["model"], "effort": held["effort"], "base": held.get("base")}
        if isinstance(ref, Exception):
            return str(ref)
        mine = [c for c in claims if c["task"] == t["id"]]
        left = dict.fromkeys(branches.get(c["session"], c["branch"]) for c in reversed(mine))
        t["earlier"] = [b for b in left if git(repo, "rev-list", "--count", f"{ref}..{b}")[1] not in ("", "0")]
        tries = {c["session"] for c in mine if c["version"] == t["version"]} - excused
        t["attempt"] = len(tries) + 1
        if t.get("paused"):
            t["able"] = True
            return "paused by you" if held.get("by_owner") else f"paused, because {held['error']}"
        absent = [s for s in t["sources"] if not LINK.fullmatch(s) and git(repo, "rev-parse", "--verify", "--quiet", f"{ref}:{s}")[0]]
        missing = f"waits for {', '.join(absent)} to reach main"
        if absent and not (t["stack"] and t["after"]):  # else the PR it starts from may have them
            return missing
        result = last.get(t["id"])
        if result and result["status"] == "done":
            return "done"
        if result and result["status"] in ("partial", "blocked") and result["version"] == t["version"]:
            return f"{result['status']}, waiting for you to edit it or try again"
        if result and result["status"] == "runaway" and result["version"] == t["version"]:
            return "runaway, waiting for you to try again"
        if [r.get("orphan") for r in results if r["task"] == t["id"] and r["version"] == t["version"]][-2:] == [True] * 2:
            return "failed to end twice, waiting for you"
        if len(tries) >= limits["attempts"]:
            return f"failed {len(tries)} times, waiting for you"
        below = []
        for before in t["after"]:
            result = last.get(before)
            if not result or result["status"] != "done":
                return f"waits for {before} to be done"
            if isinstance(refs[result["repo"]], Exception):
                return f"waits for {before}, which can't be checked: {refs[result['repo']]}"
            now_is = reviewed(result)
            if now_is == "open" and t["stack"] and result["repo"] == t["repo"] and result.get("pr"):
                below.append(result)
            elif now_is != "merged":
                return f"waits for {before} to be merged"
        mine_too = set()  # the stack it joins
        if below:
            base = top_of(repo, below)
            if not base:
                return f"waits for {below[0]['task']} to be merged, because it can't start from its PR"
            lowest, deep = bottom(t["repo"], base["task"])
            if deep >= DEEPEST:
                return f"waits for {lowest} to be merged, because {deep} PRs are stacked on each other"
            t["base"], mine_too = base, {open_results[t["repo"]][lowest]}
        if [s for s in absent if not below or git(repo, "rev-parse", "--verify", "--quiet", f"{t['base']['head']}:{s}")[0]]:
            return missing
        t["able"] = True
        # A build and its review are one PR to read, and working on an open PR adds none. A task
        # that only mentions an open PR gets the same pass: at most one PR too many.
        own = {m[0] for s in t["sources"] if (m := PR_URL.match(s))}
        # A stack is one thing to review, so joining it adds none.
        there, lowest_of = open_results[t["repo"]], {}
        for i, pr in there.items():
            low = there[bottom(t["repo"], i)[0]]
            if low != pr or pr not in lowest_of:  # a review of a stacked PR doesn't know the stack
                lowest_of[pr] = low
        waiting = {lowest_of[pr] for i, pr in there.items() if i != t["id"]} - {lowest_of.get(pr, pr) for pr in own} - mine_too
        if len(waiting) >= limits["unreviewed_per_repo"]:
            return f"{len(waiting)} results in {t['repo']} wait for your review"
        return "ready"

    for t in tasks:
        t["state"] = state(t)
    return tasks


def running(config):
    """The claim of a worker still at it. One with no result is taken as crashed once it is old, unless its
    script still runs: the time a worker gets stands still while the Mac sleeps."""
    stale = datetime.now(timezone.utc) - timedelta(hours=config["limits"]["stale_claim_hours"])
    return next((c for c in left_behind() if datetime.fromisoformat(c["at"]) > stale or at_work(c)), None)


def at_work(claim):
    """Whether the script that made this claim still runs. The number alone may be another program's by now."""
    return "pid" in claim and "autopilot" in run("ps", "-ww", "-o", "command=", "-p", str(claim["pid"]))[1]


def cmd_list(args):
    config = load_config()
    now = running(config)
    return {"running": now and now["task"],
            "tasks": [{k: t.get(k) for k in ("id", "repo", "instruction", "sources", "model", "effort", "state")}
                      for t in look(config)]}


def left_behind():
    """Claims with no result. Unless somebody holds the lock, the script that would write it is gone.
    Only a task's latest claim counts: a result for an older one would hide what came after it."""
    latest = {c["task"]: (c, r) for c, r in runs()}
    return [c for c, r in latest.values() if not r]


def tidy_up(config):
    """Stops workers whose script is gone, and writes down that they stopped. Returns their claims."""
    if not left_behind() or not (lock := take_lock(0)):
        return []
    with lock:
        gone = left_behind()  # again: one may have ended before the lock was free
        for claim in gone:
            stop_session(claim["session"])
            # The owner wanted it paused, so it must not start again by itself.
            pause = asked(claim["session"]).exists() and "model" in claim
            for file in (PAUSES / claim["session"], asked(claim["session"])):
                file.unlink(missing_ok=True)
            cwd = Path(config["root"]) / claim["repo"]
            branch = own_branch(cwd, claim["branch"], None)
            append({"type": "result", **{k: claim[k] for k in ("task", "repo", "version", "session", "base") if k in claim},
                    **({"status": "paused", "error": BY_OWNER, "by_owner": True, "cut": True, "seconds": claim["seconds"]} if pause
                       else {"status": "stopped", "orphan": True, "error": "autopilot itself was stopped while it ran"}), "branch": branch, "pr": None,
                    "head": git(cwd, "rev-parse", "--verify", "--quiet", branch)[1] or None if cwd.is_dir() else None,
                    "model": claim["model"] if pause else None, "effort": claim["effort"] if pause else None, "models": [], "report": None})
    return gone


def stop_session(session):
    """Ends the worker with this session id, if it still runs, and what it started."""
    # Its name follows the id, which tells it from the owner looking into the same session.
    worker = re.compile(rf"--(session-id|resume) {re.escape(session)} --name autopilot: ")

    def workers():
        rows = (line.split(None, 2) for line in run("ps", "-axww", "-o", "pid=,pgid=,command=")[1].splitlines())
        # A worker leads its own group. Anything else that only mentions the id is left alone.
        return [int(r[1]) for r in rows if len(r) == 3 and r[0] == r[1] and worker.search(r[2])]

    started = [group for worker in workers() for group in groups_under(worker)]
    for sig in (signal.SIGTERM, signal.SIGKILL):
        kill_groups(workers(), sig)
        end = time.monotonic() + GRACE
        while workers() and time.monotonic() < end:
            time.sleep(0.1)
    kill_groups(started, signal.SIGKILL)


def groups_under(pid):
    """The process groups of what this process started. A worker's shells each have one of their own."""
    rows = [[int(n) for n in line.split()] for line in run("ps", "-ax", "-o", "pid=,ppid=,pgid=")[1].splitlines()]
    found, groups = {pid}, set()
    while more := [(child, group) for child, parent, group in rows if parent in found and child not in found]:
        found |= {child for child, _ in more}
        groups |= {group for _, group in more}
    return groups


def kill_groups(groups, sig):
    for group in groups:
        try:
            os.killpg(group, sig)
        except (ProcessLookupError, PermissionError):  # gone, which macOS also says as "not permitted"
            pass


def keep_awake():
    """Keeps the Mac awake until this script ends, if it is on power."""
    try:
        subprocess.Popen(["caffeinate", "-s", "-w", str(os.getpid())], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:  # not a Mac
        pass


def own_branch(cwd, branch, reported):
    """The branch the work is on. The worker may have named its own: without a report, its worktree still tells."""
    tree = cwd / ".claude" / "worktrees" / branch.removeprefix("worktree-")
    for name in (reported, tree.is_dir() and git(tree, "branch", "--show-current")[1]):
        if name and git(cwd, "rev-parse", "--verify", "--quiet", name)[0] == 0:
            return name
    return branch


def can_start(task):
    """Whether it is ready, or paused and goes on by itself. The run decides when."""
    return task["state"] == "ready" or task["state"].startswith("paused, ")


def started(claims, run_id):
    """How many tasks of each repo a run has started. One that was paused and went on counts once."""
    return Counter({c["session"]: c["repo"] for c in claims if c["run"] == run_id}.values())


def plan(ready, claims, run_id, per_repo):
    """The ready tasks in the order a run takes them: first what was paused, whatever the limit per
    repo, since it has begun. Then the ones the owner put in order. For the rest, it finishes the repo it is on, then goes to the one left longest, oldest task first."""
    rank = {name: i for i, name in enumerate(load_order())}
    used = started(claims, run_id)
    seen = {c["repo"]: c["at"] for c in claims}
    order = sorted((t for t in ready if t.get("paused")), key=lambda t: t["paused"]["at"])
    left = [t for t in ready if not t.get("paused")]
    while free := [t for t in left if used[t["repo"]] < per_repo]:
        task = min(free, key=lambda t: (rank.get(t["id"], len(rank)), not used[t["repo"]], seen.get(t["repo"], "")))
        left.remove(task)
        order.append(task)
        used[task["repo"]] += 1
    return order


def cmd_next(args):
    config, only = load_config(), getattr(args, "only", None)
    now = running(config)

    def chosen(task, held):
        return {"next": {k: task[k] for k in ("id", "repo", "instruction", "sources", "model", "effort", "version",
                                              "attempt", "earlier")}
                | {"paused": task.get("paused"), "base": task.get("base")}, "held": held}

    if now:
        return {"next": None, "reason": f"a worker is still running: {now['task']}"}
    if only:
        task = next((t for t in look(config) if t["id"] == only), None)
        if not task:
            sys.exit(f"no task called {only} is in the queue")
        if not task.get("able"):
            sys.exit(f"{only} can't run now: {task['state']}")
        return chosen(task, [])
    claims, held, ready = events("claim"), [], []
    per_repo = math.inf if getattr(args, "always", False) else config["limits"]["tasks_per_repo"]
    for t in look(config):
        tonight, go = started(claims, args.run)[t["repo"]], can_start(t)
        if go and any(name in t["model"] for name in args.skip):
            go, t["state"] = False, f"{t['model']} is over its usage limit"
        if go and tonight >= per_repo and not t.get("paused"):
            go, t["state"] = False, f"{t['repo']} reached its limit for this run"
        if go:
            ready.append(t)
        else:
            held.append(f"{t['id']}: {t['state']}")
    if not ready:
        return {"next": None, "reason": "nothing ready", "held": held}

    return chosen(plan(ready, claims, args.run, per_repo)[0], held)


def slug(name):
    """Safe in a file name and a branch: "Café, 2nd try" is "cafe-2nd-try"."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:60].rstrip("-")


def known_tasks():
    return {p.stem for p in QUEUE.glob("*.toml")} | {e["task"] for e in events("claim")}


def check_after(names):
    if unknown := set(names) - known_tasks():
        sys.exit(f"no known task to run after: {', '.join(sorted(unknown))}")


def check_sources(config, repo, sources):
    """Refuses a source that could never be read. Returns the files that aren't on main yet."""
    paths = [s for s in sources if not LINK.fullmatch(s)]
    if outside := [p for p in paths if p.startswith(("/", ".."))]:
        sys.exit(f"give the file's path from the repo's root, not {outside[0]}")
    if not paths:
        return []
    path = Path(config["root"]) / repo
    ref, waits = main_ref(path), []
    # A file may only be in the worktree this is run from, if that is a checkout of the same repo.
    common = ("rev-parse", "--path-format=absolute", "--git-common-dir")
    same_repo = run("git", *common)[1] == git(path, *common)[1]
    here = Path(run("git", "rev-parse", "--show-toplevel")[1]) if same_repo else path
    for file in paths:
        code, on_main = git(path, "rev-parse", "--verify", "--quiet", f"{ref}:{file}")
        local = next((p for p in (here / file, path / file) if p.is_file()), None)
        if code:
            if not local and not git(path, "log", "--all", "-1", "--format=%h", "--", file)[1]:
                sys.exit(f"no such file in {repo}: {file} (give its path from the repo's root, or a full link)")
            waits.append(file)
        elif local and git(path, "hash-object", str(local))[1] != on_main:
            # Queued now, the worker would read the older text.
            sys.exit(f"{local} differs from the one on {ref}. Get it there first, then queue it.")
    return waits


def tidy(source):
    return source if LINK.fullmatch(source) else os.path.normpath(source)


def write_task(name, data):
    """Writes the task file in one step, so nothing reads half of it."""
    def toml(value):
        if hasattr(value, "isoformat"):  # a date, which TOML writes without quotes
            return value.isoformat()
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")

    lines = [f"{key} = {toml(data[key])}" for key in ("repo", "task", "sources", "queued", "after", "stack") if key in data]
    if data.get("orchestrator"):
        lines += ["", "[orchestrator]", *(f"{key} = {toml(value)}" for key, value in data["orchestrator"].items())]
    QUEUE.mkdir(exist_ok=True)
    draft = QUEUE / f"{name}.toml.new"
    draft.write_text("\n".join([*lines, ""]))
    draft.replace(QUEUE / f"{name}.toml")


def cmd_add(args):
    config = load_config()
    repo = next((r for r in config["repos"] if r["name"] == args.repo), None)
    if not repo:
        sys.exit(f"{args.repo} is not in config.json. Known: {', '.join(r['name'] for r in config['repos'])}")
    model, effort = args.model or config["orchestrator"]["model"], args.effort or config["orchestrator"]["effort"]
    if problem := model_problem(repo, model, effort):
        sys.exit(problem)
    check_after(args.after)
    if not args.task.strip():
        sys.exit("the task is empty: say what to do")
    sources = [tidy(s) for s in args.source]
    waits = check_sources(config, args.repo, sources)
    base = slug(args.id)
    if not base:
        sys.exit("the name needs letters a to z or digits")
    known, name, n = known_tasks(), base, 2
    while name in known:
        name, n = f"{base}-{n}", n + 1
    data = {"repo": args.repo, "task": args.task, "sources": sources, "queued": datetime.now().replace(microsecond=0)}
    if args.after:
        data["after"] = args.after
        if args.stack is None:  # not said, so as the owner set it. Only a task in the same repo leaves a branch to start from
            repos = {e["task"]: e["repo"] for e in events("claim")} | {t["id"]: t["repo"] for t in load_tasks(config)}
            args.stack = config["features"]["stack_by_default"] and args.repo in {repos.get(a) for a in args.after}
        if args.stack:
            data["stack"] = True
    write_task(name, data | {"orchestrator": {"model": model, "effort": effort}})
    return {"queued": name, "file": str(QUEUE / f"{name}.toml"), "model": model, "effort": effort,
            "stack": data.get("stack", False), "waits_for_main": waits}


def cmd_edit(args):
    """Changes what is given and leaves the rest. Its repo and name stay: its history hangs on them."""
    config = load_config()
    now = running(config)
    tasks = {t["id"]: t for t in load_tasks(config)}
    task = tasks.get(args.name)
    if not task:
        sys.exit(f"no task called {args.name} is in the queue")
    if now and now["task"] == args.name:
        sys.exit("that task is running")
    if (held := paused().get(args.name)) and held["version"] == version(task.get("text"), sum(r["task"] == args.name for r in events("retry"))):
        sys.exit("that task is paused. Run it now to go on, or remove it to give up what it was doing")
    repo = next((r for r in config["repos"] if r["name"] == task["repo"]), None)
    if not repo:  # also when the file can't be read
        sys.exit(task["problem"])
    data = tomllib.loads(task["text"])
    before = json.dumps(data, default=str)
    if args.task is not None and args.task.strip() != data["task"].strip():
        if not args.task.strip():
            sys.exit("the task is empty: say what to do")
        data["task"] = args.task
    # Only what is new is checked: a source that changed meanwhile must not stop an answer.
    if args.source is not None:
        old = data.get("sources", [])
        sources = [s if s in old else tidy(s) for s in args.source if s]
        check_sources(config, repo["name"], [s for s in sources if s not in old])
        if sources != old:
            data["sources"] = sources
    if args.after is not None:
        old, after = data.get("after", []), [a for a in args.after if a]
        check_after(set(after) - set(old))
        ahead = list(after)
        for name in ahead:  # grows as it goes: everything the task would wait for
            if name == args.name:
                sys.exit(f"{args.name} would wait for itself")
            ahead += [a for a in tasks.get(name, {}).get("after", []) if a not in ahead]
        if after != old:
            data["after"] = after
    if args.stack is not None:
        data["stack"] = args.stack == "yes"
    if not data.get("stack") or not data.get("after"):  # waiting is the default
        data.pop("stack", None)
    model, effort = args.model or task["model"], args.effort or task["effort"]
    if problem := model_problem(repo, model, effort):
        sys.exit(problem)
    changed = {k: v for k, v in (("model", model), ("effort", effort)) if v != task[k]}
    if changed:
        data["orchestrator"] = data.get("orchestrator", {}) | changed
    if json.dumps(data, default=str) == before:
        return {"edited": None, "reason": "nothing changed"}
    write_task(args.name, data)
    return {"edited": args.name}


def cmd_order(args):
    here = {p.stem for p in QUEUE.glob("*.toml")}
    if unknown := [n for n in args.names if n not in here]:
        sys.exit(f"no task called {unknown[0]} is in the queue")
    order = list(dict.fromkeys([*args.names, *(n for n in load_order() if n in here)]))
    ORDER.write_text(json.dumps(order))
    return {"order": order}


def cmd_retry(args):
    task = next((t for t in look(load_config()) if t["id"] == args.name), None)
    if not task:
        sys.exit(f"no task called {args.name} is in the queue")
    if not task["state"].startswith(STUCK):
        sys.exit(f"{args.name} isn't stuck: {task['state']}")
    append({"type": "retry", "task": args.name})
    return {"retried": args.name}


def cmd_remove(args):
    config = load_config()
    file, now = QUEUE / f"{args.name}.toml", running(config)
    if args.name not in {p.stem for p in QUEUE.glob("*.toml")}:
        sys.exit(f"no task called {args.name} is in the queue")
    if now and now["task"] == args.name:
        sys.exit("that task is running")
    if needing := [t["id"] for t in load_tasks(config) if args.name in t.get("after", [])]:
        sys.exit(f"first remove {', '.join(needing)}, which would wait for {args.name} forever")
    REMOVED.mkdir(exist_ok=True)
    kept = REMOVED / f"{args.name}-{datetime.now():%Y%m%d-%H%M%S}.toml"
    file.rename(kept)
    if args.name in (order := load_order()):  # a later task may get this name
        ORDER.write_text(json.dumps([n for n in order if n != args.name]))
    return {"removed": args.name, "kept_as": str(kept)}


def brief(task):
    lines = [(ROOT / "agents" / "worker.md").read_text(), "# This task", "", task["instruction"]]
    if task["sources"]:
        lines += ["", "Its sources:", *(f"- `{s}`" for s in task["sources"])]
    if task["earlier"]:
        lines += ["", "Earlier attempts left work on these branches, newest first: "
                  + ", ".join(f"`{b}`" for b in task["earlier"])]
    if base := task["base"]:
        lines += ["", f"This task is stacked on another PR that is not merged yet: {base['pr']}. Your worktree already "
                  f"starts from its branch, `{base['branch']}`, and not from `main`. So:",
                  f"- Compare with `origin/{base['branch']}` wherever you would compare with `main`.",
                  f"- Open your PR with `--base {base['branch']}`, and say in its first line which PR has to be merged first.",
                  "- Push nothing to that branch. A problem in it goes in your report.",
                  "- If that branch is gone from GitHub by then, its PR was merged: merge `origin/main` into yours, and open "
                  "your PR against `main`."]
    return "\n".join(lines)


def worker_settings(session="none"):
    """The settings as text, with the real places of the guard and of this session's pause file."""
    places = {"AUTOPILOT": str(ROOT), "PAUSE": str(PAUSES / session)}
    return re.sub("AUTOPILOT|PAUSE", lambda m: places[m[0]], (ROOT / "agents" / "worker-settings.json").read_text())


def claude():
    return [os.environ.get("AUTOPILOT_CLAUDE", "claude"), "-p", "--output-format", "json"]


def clean_env():
    """Without the settings of the Claude session this may be running in."""
    return {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}


def stop(worker):
    """End the worker and what it started: ask first, then kill."""
    started = groups_under(worker.pid)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        kill_groups([worker.pid], sig)
        try:
            worker.communicate(timeout=GRACE)
            break
        except subprocess.TimeoutExpired:
            pass
    kill_groups(started, signal.SIGKILL)


class Paused(str):
    """Why a worker was paused."""


class Runaway(str):
    """Why a worker was stopped for good: it used the plan too fast."""


class Lost(str):
    """Why a paused session can't go on."""


def launch(task, cwd, session, worktree, hours, pause):
    """Run the worker to its end, or until it pauses. Returns (its report or None, the models used, what
    went wrong or None). What went wrong is a Paused, a Runaway or a Lost, if it was that."""
    going_on = task["paused"]
    if going_on and not (cwd / ".claude" / "worktrees" / worktree).is_dir():
        return None, [], Lost("its worktree is gone")  # without it, Claude would work in the owner's checkout
    if (base := task["base"]) and not going_on:
        # Claude would start it from main. It goes on in a worktree that is there already.
        if git(cwd, "worktree", "add", "--quiet", "--no-track", "-b", f"worktree-{worktree}",
               str(cwd / ".claude" / "worktrees" / worktree), base["head"])[0]:
            return None, [], f"can't make a worktree from {base['branch']}"
    cmd = [*claude(), "--json-schema", json.dumps(REPORT),
           "--model", task["model"], "--effort", task["effort"],
           "--resume" if going_on else "--session-id", session, "--name", f"autopilot: {task['id']}",
           *([] if going_on else ["--worktree", worktree]),  # a resumed session goes back to its own
           "--permission-mode", "auto", "--permission-prompts", "none",
           "--settings", worker_settings(session), "--strict-mcp-config"]
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=clean_env(), text=True, start_new_session=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as err:  # a failure, not a stop: trying again and again would not help
        return None, [], f"the worker can't start: {err}"
    # Claude goes on with the step it paused at. One that was cut off has no such step, so it needs a word.
    said = brief(task) if not going_on else CUT_OFF if going_on.get("cut") else ""
    end = time.monotonic() + hours * 3600 - (going_on["seconds"] if going_on else 0)
    try:
        while True:
            try:
                out, err = p.communicate(said, timeout=max(0, min(LOOK, end - time.monotonic())))
                break
            except subprocess.TimeoutExpired:
                said = None  # it has that already
            if time.monotonic() >= end:
                stop(p)
                return None, [], f"stopped after {hours} hours"
            if why := pause.brake.look():
                stop(p)
                return None, [], Runaway(why)
            pause.look()
    except BaseException:
        stop(p)
        raise
    try:
        data = json.loads(out)
    except ValueError:
        why = (err or out).strip()[-500:] or f"exit code {p.returncode}"
        return None, [], Lost(why) if going_on else why
    models = sorted(data.get("modelUsage", {}))
    if data.get("stop_reason") == "tool_deferred":
        return None, models, Paused(pause.why or "a hook asked for it")
    if data.get("stop_reason") == "tool_deferred_unavailable":
        return None, models, Lost(str(data.get("result"))[-500:])
    # An API error, such as a usage limit, can still exit 0: is_error is what tells.
    if data.get("is_error"):
        return None, models, str(data.get("result") or data.get("subtype"))[-500:]
    report = data.get("structured_output")
    return report, models, None if report else "the worker gave no report"


def cmd_work(args):
    config = load_config()
    by_hand = args.run.endswith(BY_HAND)
    # Held until this script ends, so two runs can't pick the same task.
    lock = take_lock()
    if not lock and (left := left_behind()) and not any(at_work(c) for c in left):
        lock = take_lock(3 * GRACE)  # `watch` holds it to stop a worker whose script is gone
    if not lock:
        now = running(config)
        if now and now["run"].endswith(BY_HAND) and not by_hand:
            # A task the owner started must not cost them the night. Usage has changed since, so
            # this goes back to the dispatcher instead of on to a task.
            with LEDGER.open("a") as wait:
                fcntl.flock(wait, fcntl.LOCK_EX)
            return {"waited_for": now["task"]}
        return {"next": None, "reason": "another run is at work"}
    if not by_hand and controls()["held"]:
        return {"next": None, "reason": "the owner switched autopilot off on the page"}
    if not by_hand and (why := stopped_itself()):
        return {"next": None, "reason": f"it stopped itself, because {why}"}

    sys.path[:0] = [str(ROOT), str(ROOT / "page")]
    import pausing  # now, so that both are as old as this script when the files change meanwhile
    import stacking

    def interrupted(number, frame):
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(sig, signal.SIG_IGN)
        sys.exit(f"stopped from outside ({signal.Signals(number).name})")

    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, interrupted)

    if not getattr(args, "always", False):  # `watch` does this itself, all the time
        stacking.catch_up(config)
    while True:
        found = cmd_next(args)
        task = found["next"]
        if not task:
            return found
        # Looking takes seconds, and the owner may have removed or edited the task meanwhile.
        try:
            text = (QUEUE / f"{task['id']}.toml").read_text()
        except FileNotFoundError:
            continue
        if version(text, sum(r["task"] == task["id"] for r in events("retry"))) == task["version"]:
            break
    cwd, going_on = Path(config["root"]) / task["repo"], task["paused"]
    session = going_on["session"] if going_on else str(uuid.uuid4())
    worktree = f"autopilot-{task['id'][:50]}-{session[:4]}"
    branch = f"worktree-{worktree}"
    pause = pausing.Pause(config, session, by_hand)
    if by_hand:
        pause.check()
        if pause.full:
            sys.exit(f"{task['id']} can't run now: it would pause at once, because {pause.full}")
    same = {"task": task["id"], "repo": task["repo"], "version": task["version"], "session": session}
    if task["base"]:
        same["base"] = task["base"]
    broke, before, begun = None, going_on["seconds"] if going_on else 0, time.monotonic()
    append({"type": "claim", "run": args.run, "branch": branch, "pid": os.getpid(), **same, "model": task["model"], "effort": task["effort"], "seconds": before})
    keep_awake()
    try:
        report, models, error = launch(task, cwd, session, worktree, config["limits"]["worker_hours"], pause)
    except BaseException as err:  # stopped from outside, or a mistake in this script
        report, models, error, broke = None, [], str(err) or repr(err), err
    by_owner = pause.asked.exists()
    pause.clear()

    # Only a stop is free. A mistake would come back, so it has to count as a failure.
    lost, cut = isinstance(error, Lost), False
    stopped = isinstance(broke, (SystemExit, KeyboardInterrupt)) or lost
    if report:
        status = report["status"]
    elif isinstance(error, Paused):
        status = "paused"
    elif isinstance(error, Runaway):
        status = "runaway"
    elif stopped:
        status = "stopped"
        if lost:  # so it starts again, on the branch it left
            error = f"the paused session can't go on: {error}"
    else:
        status = "limited" if USAGE_LIMIT.search(error) else "failed"
    if by_owner and status in ("stopped", "limited") and not lost:
        status, cut = "paused", True  # it ended before its next step, and must not start again by itself
    branch = own_branch(cwd, going_on["branch"] if going_on else branch, report and report["branch"])
    link = PR_URL.search(report["pr"]) if report else None
    pr = link[0] if link else None if status in ("stopped", "paused") else find_pr(cwd, branch)
    result = {**same, "status": status, "error": error, "branch": branch, "pr": pr,
              "head": git(cwd, "rev-parse", "--verify", "--quiet", branch)[1] or None,
              "model": task["model"], "effort": task["effort"], "models": sorted({*models, *(going_on["models"] if going_on else [])}), "report": report}
    if status == "paused":  # how long it has worked, for `worker_hours`
        result |= {"seconds": round(before + time.monotonic() - begun), "by_owner": by_owner, "cut": cut}
        if by_owner:
            result["error"] = BY_OWNER
    append({"type": "result", **result})
    if broke:
        raise broke
    file = QUEUE / f"{task['id']}.toml"
    if status == "done" and file.exists():
        FINISHED.mkdir(exist_ok=True)
        file.rename(FINISHED / file.name)
    return {**result, "attempt": task["attempt"], "held": found["held"]}


def cmd_run(args):
    found = cmd_work(argparse.Namespace(run=f"{datetime.now():%Y-%m-%d}{BY_HAND}", skip=[], only=args.name))
    return found if "status" in found else sys.exit(found["reason"])


def cmd_end(args):
    append({"type": "end", "run": args.run, "why": args.why,
            "usage": dict(zip(("five_hour", "weekly", "fable"), args.usage)) if args.usage else None})
    return {"ok": True}


def cmd_go_on(args):
    append({"type": "go_on"})
    return {"ok": True}


def cmd_let_go(args):
    sys.path.insert(0, str(ROOT))
    import brake
    return {"let_go": brake.let_go(args.session)}


def cmd_hook(args):
    sys.path.insert(0, str(ROOT))
    import brake
    if args.how == "on" and (ROOT / ".git").is_file():
        sys.exit("this is a worktree, which may be removed. Do this from the main checkout")
    brake.connect(args.how == "on")
    return {"hook": args.how, "in": str(brake.SETTINGS)}


def cmd_always(args):
    sys.path[:0] = [str(ROOT), str(ROOT / "page")]
    import always
    return getattr(always, args.cmd)(args)


def cmd_page(args):
    sys.path.insert(0, str(ROOT / "page"))
    import ui
    try:
        ui.serve(args.port)
    except KeyboardInterrupt:
        sys.exit()
    except OSError as err:
        if err.errno != errno.EADDRINUSE:
            raise
        sys.exit(f"The page is probably already running: open http://localhost:{args.port}\n"
                 f"If something else is using that port, add --port {args.port + 1}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for name in ("next", "work"):
        s = sub.add_parser(name)
        s.add_argument("--run", required=True)
        s.add_argument("--skip", action="append", default=[], help="a model to leave out, such as fable")
        s.add_argument("--always", action="store_true", help="without the limit per repo, which is for a night")
    for name in ("on", "off", "watch", "go-on"):
        sub.add_parser(name)
    sub.add_parser("let-go").add_argument("session", nargs="?")
    sub.add_parser("hook").add_argument("how", choices=("on", "off"))
    s = sub.add_parser("end")
    s.add_argument("--run", required=True)
    s.add_argument("--why", required=True)
    s.add_argument("--usage", type=float, nargs=3)
    s = sub.add_parser("add")
    s.add_argument("--repo", required=True)
    s.add_argument("--id", required=True, help="a short name, such as my-app-dark-mode")
    s.add_argument("--task", required=True, help="what to do, and what the PR should hold")
    s.add_argument("--source", action="append", default=[], help="where the work is described: a path from the repo's root, or a link")
    s.add_argument("--after", action="append", default=[], help="a task that must be merged first")
    s.add_argument("--stack", action=argparse.BooleanOptionalAction, help="don't wait for the merge: start from that task's open PR. Left out, it is as set on the page")
    for name in ("model", "effort"):
        s.add_argument(f"--{name}")
    s = sub.add_parser("edit")
    s.add_argument("name")
    s.add_argument("--task")
    s.add_argument("--source", action="append", help="replaces all its sources. Give \"\" for none")
    s.add_argument("--after", action="append", help="replaces all it waits for. Give \"\" for nothing")
    s.add_argument("--stack", choices=("yes", "no"), help="whether it starts from the open PR of the task before it")
    for name in ("model", "effort"):
        s.add_argument(f"--{name}")
    s = sub.add_parser("order")
    s.add_argument("names", nargs="+", metavar="name")
    for name in ("retry", "remove", "run"):
        s = sub.add_parser(name)
        s.add_argument("name")
    s = sub.add_parser("page")
    s.add_argument("--port", type=int, default=8787)
    args = p.parse_args()
    done = {"list": cmd_list, "next": cmd_next, "work": cmd_work, "add": cmd_add, "edit": cmd_edit, "order": cmd_order,
            "run": cmd_run, "retry": cmd_retry, "remove": cmd_remove, "end": cmd_end, "page": cmd_page,
            "go-on": cmd_go_on, "let-go": cmd_let_go, "hook": cmd_hook, "on": cmd_always, "off": cmd_always, "watch": cmd_always}[args.cmd](args)
    json.dump(done, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
