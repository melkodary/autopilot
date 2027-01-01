"""What autopilot keeps in `local/`: the config, the ledger, the page's switch and the owner's order."""
import fcntl
import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import settings
import shell

ROOT = Path(__file__).resolve().parent.parent
LOCAL = Path(os.environ.get("AUTOPILOT_HOME", ROOT / "local"))  # the owner's own files
LEDGER, QUEUE = LOCAL / "ledger.jsonl", LOCAL / "queue"
FINISHED, REMOVED = QUEUE / "finished", QUEUE / "removed"
ORDER = QUEUE / "order.json"  # the owner's own order. Not in the task files: a changed file is a fresh start.
CONTROLS = LOCAL / "controls.json"  # whether the owner switched it off on the page
PAUSES = Path(os.path.abspath(LOCAL / "pause"))  # a file here, named after a session, asks that worker to pause. It says why.
RUNS, START = LOCAL / "running", LOCAL / "start.lock"  # a file for each run, locked while it is alive, and the lock of whoever starts one
WATCH, WATCHING = LOCAL / "watch.json", LOCAL / "watch.lock"  # what `watch` says, and its lock
PORT = 8787
PAGE = f"http://localhost:{PORT}"
BY_HAND = "-by-hand"  # how the name of a run that the owner started for one task ends
BY_OWNER = "you paused it"  # why a task is paused that waits until the owner runs it
BAD = ("failed", "runaway", "limited")  # a few of these in a row, and autopilot stops itself
FREE = ("limited", "stopped", "paused")  # results that say nothing about the task, so they are no attempt


class Refused(Exception):
    """A command that can't be done, and why, in words for the owner."""


def read_json(path):
    """What the file holds, or None if it isn't there or is cut short."""
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def write_whole(path, text):
    """In one step, so nothing reads half of it. Others may be writing the same file."""
    draft = path.with_name(f".{path.name}.{os.getpid()}-{threading.get_ident()}.new")
    draft.write_text(text)
    draft.replace(path)


def refuse_in_worktree():
    if (ROOT / ".git").is_file():
        raise Refused("this is a worktree, which may be removed. Do this from the main checkout")


def load_config():
    path = LOCAL / "config.json"
    if not path.exists():
        raise Refused("No local/config.json yet: copy config.example.json to it and name your repos.")
    config = json.loads(path.read_text())
    config["root"] = os.path.expanduser(config["root"])
    return settings.fill(config)


def change_settings(changes, options):
    """Writes them into config.json. Returns why they were refused, or None."""
    path = (LOCAL / "config.json").resolve()  # it may be a link
    config = json.loads(path.read_text())
    if problem := settings.change(config, changes, options):
        return problem
    write_whole(path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")
    return None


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


def last_results():
    """{task: its latest result}. A follow-up without a report says nothing about the task, so it is passed over. One with
    a report leaves the task as done as it was, and its decisions come after the earlier ones, which keep their numbers."""
    found, wanted = {}, {}
    for e in events():
        if e["type"] == "changes":
            wanted[e["session"], e["round"]] = {c["decision"]: c["want"] for c in e["changes"]}
        elif e["type"] == "result":
            if e.get("round"):
                before = found.get(e["task"])
                if not before or not e.get("report"):
                    continue
                e = whole(before, e, wanted.get((e["session"], e["round"]), {}))
            found[e["task"]] = e
            if e.get("group") and not e.get("round"):  # one line holds them all, so a crash can't leave half of them
                for name, section in ((e.get("report") or {}).get("tasks") or {}).items():
                    if name in e["group"] and not section.get("back"):
                        found[name] = of_group(e, name, section)
    return found


def of_group(e, name, section):
    """The result that a task has from a run of its group: its own status and section, with the run's session, branch
    and PR. Nothing of a blocked one is in those."""
    blocked, report = section["status"] == "blocked", e["report"]
    own = {k: section.get(k) or [] for k in ("changes", "decisions", "left", "commits")}
    found = {k: e.get(k) for k in ("type", "repo", "session", "model", "effort", "models", "at", "branch", "pr", "head", "base")} | {
        "task": name, "of": e["task"], "version": e["group"][name], "status": section["status"], "error": None,
        "report": own | {"status": section["status"], "built": section.get("built") or "", "question": section.get("question") or {},
                         "checks": report.get("checks") or [], "split": report.get("split"), "noticed": []}}
    found["task_type"] = e.get("types", {}).get(name, "")
    if e.get("only_report") and not blocked:
        found["only_report"] = True
    if blocked:
        found |= {"branch": section.get("branch") or "", "pr": None, "head": None, "base": None}
    return found


def whole(before, e, wanted):
    """The result of a follow-up, with all decisions of its session. A changed one says how it is now and how it was, and one
    that wasn't changed what was `tried`. `came` counts them."""
    said, decided = {a["decision"]: a for a in e["report"].get("asked") or []}, []
    for n, d in enumerate((before.get("report") or {}).get("decisions") or [], 1):
        d = {k: v for k, v in d.items() if k != "new"}
        if n in wanted:
            a = said.get(n, {})
            if a.get("done"):
                d = {k: v for k, v in d.items() if k != "tried"} | {
                    "what": a.get("now") or wanted[n], "why": "You asked for this.", "was": d["what"], "other_way": f"Put it back as it was: {d['what']}"}
            else:
                d["tried"] = {"want": wanted[n], "why": a.get("why") or "It didn\u2019t say what became of this."}
        decided.append(d)
    new = [d | {"new": True} for d in e["report"].get("decisions") or []]
    changed = sum(bool(said.get(n, {}).get("done")) for n in wanted)
    kept = {k: before[k] for k in ("misfit", "only_report") if k in before}  # said of the task, when it finished
    grouped = {k: before[k] for k in ("group", "types") if k in before}
    sections = {"tasks": before["report"]["tasks"]} if "tasks" in (before.get("report") or {}) else {}
    return e | kept | grouped | {"status": before["status"], "report": e["report"] | sections | {"decisions": decided + new},
                "came": {"changed": changed, "not": len(wanted) - changed, "new": len(new)}}


def follow_ups():
    """{task: the changes that were last sent to its session}. With `over`, how that ended: "made", "failed", "back" if the owner
    took them back, or None. `began` is when its first run did, and `last` its latest result. If they were taken back before they
    began, what is known of an earlier try that failed still holds."""
    found = {}
    for e in events():
        f = found.get(e.get("task"))
        if e["type"] == "changes":
            found[e["task"]] = e | {"over": None, "began": None, "last": None, "before": f if f and f["over"] == "failed" else None}
        elif f and f["over"] != "back" and (e.get("round"), e.get("session")) == (f["round"], f["session"]):
            if e["type"] == "changes_back":
                f["over"] = "back"
                if not f["began"] and f["before"]:
                    found[e["task"]] = f["before"]
            elif e["type"] == "claim":
                f["began"] = f["began"] or e["at"]
            elif e["type"] == "result":
                twice = e.get("orphan") and (f["last"] or {}).get("orphan")
                f |= {"last": e, "over": "made" if e.get("report") else "failed" if twice or e["status"] in ("failed", "runaway") else None}
    return found


def sent():
    """The follow-ups that wait, run or are paused."""
    return {task: f for task, f in follow_ups().items() if not f["over"]}


def retries(task):
    """How often the owner gave it a fresh start."""
    return sum(e["task"] == task for e in events("retry"))


def paused():
    """{task: its result} for each task whose latest run was paused, whatever became of its file, in the order they paused:
    several may in the same second. So is a paused one that hit a usage limit as it went on: only such a limit has
    `seconds`. The pause of a follow-up is gone once its changes were taken back."""
    latest, now = {c["task"]: r for c, r in runs()}, sent()
    held = {task: r for task, r in latest.items() if r and (r["status"] == "paused" or r["status"] == "limited" and "seconds" in r)
            and (not r.get("round") or task in now and now[task]["round"] == r["round"])}
    return {r["task"]: r for r in events("result") if held.get(r["task"]) == r}


def first_paused(tasks):
    """These paused tasks as they go on: the one that paused first at the front."""
    order = list(paused())
    return sorted(tasks, key=lambda t: order.index(t["id"]) if t["id"] in order else len(order))


# The locks. The system frees each one the moment its program ends, however it ends.
#   RUNS/<name>  a run has it from before its claim, which notes the name, until after its result: it is alive.
#   START        has whoever chooses a task, until its claim is written, and whoever tidies up or pushes to a PR.
#                So the same task never starts twice, and nothing starts while something is pushed to its PR.
#   LEDGER       every run has it shared: something runs. `watch` tries to get it for itself alone. So did each run
#                before several could run at once, and that `watch` ends every worker without a result once it gets it.

def take_lock(patience=1.0, path=LEDGER, shared=False):
    """This lock, or None if it isn't free in time. `watch` holds the ledger's for an instant while it looks, so one
    try is not enough."""
    lock, end = path.open("a"), time.monotonic() + patience
    while True:
        try:
            fcntl.flock(lock, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
            return lock
        except BlockingIOError:
            if time.monotonic() >= end:
                lock.close()
                return None
            time.sleep(0.05)


def own_lock():
    """A new lock for one run. Its name goes into the claim."""
    RUNS.mkdir(exist_ok=True)
    lock = (RUNS / uuid.uuid4().hex).open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return lock


def sweep():
    """Removes the locks' files that say nothing any more. Only for who has START, or one may be about to be used."""
    needed = {c.get("lock") for c in left_behind()}
    for file in RUNS.glob("*"):
        if file.name not in needed and not held(file):
            file.unlink(missing_ok=True)


def held(path):
    """Whether a program has this lock. Shared, or two that look at once would take each other for that program."""
    try:
        with path.open() as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True


def watching():
    """Whether `watch` is running now."""
    try:
        return held(WATCHING)
    except FileNotFoundError:
        return False


def old_watch():
    """Whether a `watch` from before several tasks could run at once is still at work. A newer one says so at once."""
    return watching() and not (read_json(WATCH) or {}).get("several")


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
    write_whole(CONTROLS, json.dumps(controls() | changes))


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


def in_a_row():
    """What ended since `on` or the owner's last `go-on`, as lists: a result, and after a failure or a limit also those of
    runs that had begun before it. They ran beside it, so they say nothing new. Nothing is beside one that ended well.
    Which was first goes by the ledger's order: its times are whole seconds. A stopped or paused run says nothing either way."""
    found, begun, counted, on = [], {}, 0, False
    for n, e in enumerate(events()):
        if e["type"] in ("on", "off"):
            on = e["type"] == "on"
        if e["type"] == "on" or e["type"] == "go_on" and on:
            found = []
        elif e["type"] == "claim":
            begun[e["session"]] = n
        elif e["type"] == "result" and e["status"] not in ("stopped", "paused"):
            if found and found[-1][0]["status"] in BAD and begun.get(e["session"], n) < counted:
                found[-1].append(e)
            else:
                found.append([e])
                counted = n
    return found


def stopped_itself():
    """Why nothing starts until the owner says `go-on`, or None."""
    ends = [together[0]["status"] for together in in_a_row()] if lately() is not None else []
    if len(ends) > 1 and {*ends[-2:]} <= {"failed", "runaway"}:
        return "two tasks in a row failed" if "runaway" not in ends[-2:] else "two tasks in a row failed or used too much too fast"
    if ends[-3:] == ["limited"] * 3:
        return "three tasks in a row hit a usage limit"
    return None


def load_order():
    return read_json(ORDER) or []


def save_order(names):
    write_whole(ORDER, json.dumps(names))


def running(config):
    """The claims of all workers still at it, the longest-running first."""
    return [c for c in unfinished(config) if alive(c) is not False]


def unfinished(config):
    """The same, and those whose script is gone but whose worker nobody has stopped yet: it may still commit and push."""
    stale = datetime.now(timezone.utc) - timedelta(hours=config["limits"]["stale_claim_hours"])

    # An old one is taken as over, unless its script still runs: the time a worker gets stands still while the Mac sleeps.
    return [c for c in left_behind() if datetime.fromisoformat(c["at"]) > stale or (at_work(c) if (known := alive(c)) is None else known)]


def running_one(config, task):
    """The claim of this task if it runs now, or None."""
    return next((c for c in running(config) if c["task"] == task), None)


def is_busy(config, task):
    """Whether a worker is, or may still be, at this task."""
    return any(c["task"] == task for c in unfinished(config))


def branches(task):
    """The branches its sessions worked on, the latest first."""
    named = {r["session"]: r["branch"] for r in events("result")}
    return list(dict.fromkeys(named.get(c["session"], c["branch"]) for c in reversed(events("claim")) if c["task"] == task))


def alive(claim):
    """Whether the script that made this claim still runs. None for one from before each run had its own lock."""
    if "lock" not in claim:
        return None
    try:
        return held(RUNS / claim["lock"])
    except FileNotFoundError:  # somebody removed it, which says nothing about the script
        return at_work(claim)


def at_work(claim):
    """The same by its process. The number alone may be another program's by now."""
    return "pid" in claim and "autopilot" in shell.run("ps", "-ww", "-o", "command=", "-p", str(claim["pid"]))[1]


def left_behind():
    """Claims with no result. Only a task's latest claim counts: a result for an older one would hide what came after it."""
    all = runs()
    latest = {c["task"]: n for n, (c, _) in enumerate(all)}
    return [c for n, (c, r) in enumerate(all) if not r and latest[c["task"]] == n]


def crashed():
    """Those whose script is gone, so that nobody writes their result. Of one without a lock of its own this holds only for
    who has the ledger's, if only shared: its script would have that for itself alone."""
    gone = [c for c in left_behind() if not alive(c)]
    return [c for c in left_behind() if c in gone] if gone else []  # again: one may have ended in between


def go_on():
    """Has it start tasks again after it stopped itself."""
    append({"type": "go_on"})
