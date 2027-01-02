"""What autopilot keeps in `local/`: the config, the ledger, the page's switch and the owner's order."""
import fcntl
import functools
import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import settings

ROOT = Path(__file__).resolve().parent.parent
LOCAL = Path(os.environ.get("AUTOPILOT_HOME", ROOT / "local"))  # the owner's own files
LEDGER, QUEUE = LOCAL / "ledger.jsonl", LOCAL / "queue"
FINISHED, REMOVED = QUEUE / "finished", QUEUE / "removed"
ORDER = QUEUE / "order.json"  # the owner's own order. Not in the task files: a changed file is a fresh start.
CONTROLS = LOCAL / "controls.json"  # whether the owner switched it off on the page
PAUSES = Path(os.path.abspath(LOCAL / "pause"))  # a file here, named after a session, asks that worker to pause. It says why.
NOTES = Path(os.path.abspath(LOCAL / "notes"))  # a file here, named after a session, is a note from the owner that its worker hasn't read yet
STOPPED = Path(os.path.abspath(LOCAL / "stopped"))  # a file here, named after a session, ends it. It says why.
CHANGE = LOCAL / "change.lock"  # the lock of whoever changes the queue's files
RUNS, START = LOCAL / "running", LOCAL / "start.lock"  # a file for each run, locked while it is alive, and the lock of whoever starts one
WATCH, WATCHING = LOCAL / "watch.json", LOCAL / "watch.lock"  # what `watch` says, and its lock
PORT = 8787
PAGE = f"http://localhost:{PORT}"
BY_HAND = "-by-hand"  # how the name of a run that the owner started for one task ends
BY_OWNER = "you paused it"  # why a task is paused that waits until the owner runs it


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


def keep_private():
    """Other users of this Mac may not read what is in `local/`, such as the names of private repos."""
    try:
        if LOCAL.stat().st_mode & 0o077:
            LOCAL.chmod(0o700)
    except OSError:  # there is none yet, or it isn't the owner's
        pass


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


def events(kind=None, adopted=False):
    """What the ledger holds, or only the lines of one type. Those of the owner's own sessions that they adopted as a task are left out
    unless they are asked for: whoever reads claims and results means those of workers."""
    if not LEDGER.exists():
        return []
    log = []
    for line in LEDGER.read_text().splitlines():
        try:
            log.append(json.loads(line))
        except ValueError:  # empty, or cut short by a power cut
            pass
    return [e for e in log if kind in (None, e["type"]) and (adopted or e.get("origin") != "adopted")]


def spent():
    """{(session, when this run of it was claimed): what it cost}, as costs.py saved it. Of two for one run the last one counts."""
    return {(e["session"], e["since"]): e for e in events("spent")}


def append(event):
    event["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cut_short = LEDGER.exists() and LEDGER.stat().st_size and not LEDGER.read_bytes().endswith(b"\n")
    with LEDGER.open("a") as f:
        f.write("\n" * bool(cut_short) + json.dumps(event) + "\n")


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


changing = threading.local()  # whether this thread has CHANGE already


def alone(command):
    """A command that reads the queue's files and then writes them: one at a time, or two at once would lose a change."""
    @functools.wraps(command)
    def waits(*args, **options):
        if getattr(changing, "now", False):  # one of these calls another
            return command(*args, **options)
        LOCAL.mkdir(exist_ok=True)
        if not (lock := take_lock(60, CHANGE)):
            raise Refused("another change to the queue takes too long. Try it again")
        with lock:
            changing.now = True
            try:
                return command(*args, **options)
            finally:
                changing.now = False
    return waits


def own_lock():
    """A new lock for one run. Its name goes into the claim."""
    RUNS.mkdir(exist_ok=True)
    lock = (RUNS / uuid.uuid4().hex).open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return lock


def sweep(needed):
    """Removes the locks' files that say nothing any more: not the `needed` ones, by name, nor those that somebody has.
    Only for who has START, or one may be about to be used."""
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


def stop_now(session):
    """The file that says the owner pressed "Stop now" on it."""
    return PAUSES / f"{session}.now"


def note(session):
    """The file of the owner's note that waits for this session. agents/guard.py renames it as the worker reads it: then it ends with when that was."""
    return NOTES / session


def set_controls(**changes):
    write_whole(CONTROLS, json.dumps(controls() | changes))


def load_order():
    return read_json(ORDER) or []


def save_order(names):
    write_whole(ORDER, json.dumps(names))
