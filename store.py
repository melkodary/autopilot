"""What autopilot keeps in `local/`: the config, the ledger, the page's switch and the owner's order."""
import fcntl
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import shell

ROOT = Path(__file__).resolve().parent
LOCAL = Path(os.environ.get("AUTOPILOT_HOME", ROOT / "local"))  # the owner's own files
LEDGER, QUEUE = LOCAL / "ledger.jsonl", LOCAL / "queue"
FINISHED, REMOVED = QUEUE / "finished", QUEUE / "removed"
ORDER = QUEUE / "order.json"  # the owner's own order. Not in the task files: a changed file is a fresh start.
CONTROLS = LOCAL / "controls.json"  # whether the owner switched it off on the page
PAUSES = Path(os.path.abspath(LOCAL / "pause"))  # a file here, named after a session, asks that worker to pause. It says why.
BY_HAND = "-by-hand"  # how the name of a run that the owner started for one task ends
BY_OWNER = "you paused it"  # why a task is paused that waits until the owner runs it
FREE = ("limited", "stopped", "paused")  # results that say nothing about the task, so they are no attempt


def load_config():
    path = LOCAL / "config.json"
    if not path.exists():
        sys.exit("No local/config.json yet: copy config.example.json to it and name your repos.")
    config = json.loads(path.read_text())
    config["root"] = os.path.expanduser(config["root"])
    return config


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


def load_order():
    try:
        return json.loads(ORDER.read_text())
    except (OSError, ValueError):
        return []


def running(config):
    """The claim of a worker still at it. One with no result is taken as crashed once it is old, unless its
    script still runs: the time a worker gets stands still while the Mac sleeps."""
    stale = datetime.now(timezone.utc) - timedelta(hours=config["limits"]["stale_claim_hours"])
    return next((c for c in left_behind() if datetime.fromisoformat(c["at"]) > stale or at_work(c)), None)


def at_work(claim):
    """Whether the script that made this claim still runs. The number alone may be another program's by now."""
    return "pid" in claim and "autopilot" in shell.run("ps", "-ww", "-o", "command=", "-p", str(claim["pid"]))[1]


def left_behind():
    """Claims with no result. Unless somebody holds the lock, the script that would write it is gone.
    Only a task's latest claim counts: a result for an older one would hide what came after it."""
    latest = {c["task"]: (c, r) for c, r in runs()}
    return [c for c, r in latest.values() if not r]


def go_on():
    """Has it start tasks again after it stopped itself."""
    append({"type": "go_on"})
