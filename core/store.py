"""What autopilot keeps in `local/`: the config, the ledger, the page's switch and the owner's order."""
import fcntl
import json
import os
import threading
import time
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
    write_whole(CONTROLS, json.dumps(controls() | changes))


def load_order():
    return read_json(ORDER) or []


def save_order(names):
    write_whole(ORDER, json.dumps(names))
