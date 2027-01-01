"""The brake in the last 30 days: the most that each session used in any 10 minutes, and which ones the brake stopped.

Once Statistics is asked for, a thread of its own reads Claude Code's files, with one `Meter` of 30 days that it keeps. So the first
reading takes some seconds, and each later one reads only what is new. The highest 10 minutes of each session are kept in
`local/peaks.json`, as Claude Code deletes a session after about 30 days. Only times, token counts, names and folders are read, never what
was said.
"""
import json
import math
import threading
import time
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime

import brake
import history
import store
from common import title

DAYS = 30
KEPT = store.LOCAL / "peaks.json"  # {session: {"at": when, "used": dollars, "agents": subagents, "kept": since when it counts, "name": str}}
PAUSE = 15  # seconds between two readings
WRITTEN = 120  # seconds that a request's lines may still be coming after it was made, and count for more


class Month(brake.Meter):
    """Also notes what each session is called, as it reads it anyway."""

    def __init__(self):
        super().__init__(DAYS * 86400 + brake.WINDOW)  # the first 10 minutes of the 30 days need those before them
        self.names = {}  # {session: (title, folder)}

    def seen(self, line, path):
        if path.stem == brake.session_of(path):  # a subagent's file has no name of the session
            self.names[path.stem] = brake.named(line, *self.names.get(path.stem, (None, None)))


meter = Month()
one_at_a_time = threading.Lock()  # of those who start a reading
reading, done, failed = None, 0, False  # the thread, when its last reading ended, and whether that failed
current = None  # what the last reading found


def load():
    """What is kept, without what is over 30 days old. Nothing of a file that is lost or damaged."""
    since, found = time.time() - DAYS * 86400, store.read_json(KEPT)
    return {s: e for s, e in (found if isinstance(found, dict) else {}).items()
            if isinstance(e, dict) and {"at", "used", "agents", "kept", "name"} <= e.keys() and e["at"] >= since}


def highest(requests, starts, since, after):
    """(dollars, when, subagents) of the 10 minutes in which `requests`, as (when, cost, path), used the most. Each counts from the
    latest start before its end. Only those that end with a request from `since` on and after `after`. None if there is none."""
    requests, starts = sorted(requests, key=lambda r: r[0]), sorted(starts)
    best, first, total = None, 0, 0
    for last, (when, cost, _) in enumerate(requests):
        total += cost
        n = bisect_left(starts, when)
        begin = max(when - brake.WINDOW, starts[n - 1] if n else 0)
        while requests[first][0] < begin:
            total -= requests[first][1]
            first += 1
        if when >= since and when > after and (best is None or total > best[0]):
            best = total, when, first, last
    if not best:
        return None
    total, when, first, last = best
    within = requests[first:last + 1]
    return brake.exact(max(0, total)), when, len({path for _, _, path in within if path.stem != brake.session_of(path)})


def look():
    """Reads what is new, and keeps the highest 10 minutes of each session. A kept one only goes up, and only by requests that were
    made since it was kept, or just before and maybe not written to the end: else a fork would be charged for what it copied once the first session is gone."""
    global current
    began = time.time()
    meter.look(brake.transcripts())
    since, starts, questions = began - DAYS * 86400, brake.starts(), {e["copy"] for e in store.events("copy")}
    requests = defaultdict(list)
    for when, cost, session, path in meter.requests.values():
        requests[session].append((when, cost, path))
    on_disk = load()
    found = {s: e for s, e in (current or on_disk).items() if e["at"] >= since and s not in questions}
    for session, mine in requests.items():
        if session in questions:
            continue
        old = found.get(session)
        said, folder = meter.names.get(session, (None, None))
        # A long file may be read from past the line with its title, so a kept name counts for more than the folder's.
        name = said or (old["name"] if old and old["name"] != "A session" else brake.called(None, folder))
        best = highest(mine, starts[session], since, old["kept"] - WRITTEN if old else 0)
        if best and (not old or best[0] > old["used"]):
            found[session] = {"used": best[0], "at": best[1], "agents": best[2], "kept": began, "name": name}
        elif old:
            found[session] = old | {"name": name}
    current = found
    if found != on_disk:
        store.write_whole(KEPT, json.dumps(found))


def read():
    """One reading, for its thread. A mistake must not end the page, and the next one is soon."""
    global done, failed
    try:
        look()
        failed = False
    except (Exception, SystemExit) as err:  # a config being edited, a full disk
        failed = True
        print(f"can't read the last 30 days: {err!r}", flush=True)
    done = time.time()


def start():
    """Has a thread read, unless one does or did just now. Nothing waits for it."""
    global reading
    with one_at_a_time:
        if reading and reading.is_alive() or time.time() - done < PAUSE:
            return
        reading = threading.Thread(target=read, daemon=True)
        reading.start()


def stops(since):
    """{session: the latest time since then that the brake stopped it}, from the ledger, the sessions that are held now and the
    results of tasks. `task` is the result's task, and None for one of the owner's own."""
    found = {}

    def add(session, at, **more):
        if at >= since and at >= found.get(session, {}).get("at", 0):
            found[session] = {"at": at, "used": None, "agents": None, "name": None, "task": None} | {k: v for k, v in more.items() if v is not None}

    for e in store.events("brake"):
        if e["what"] == "stopped":
            add(e["session"], e["moment"], used=e.get("dollars"), agents=e.get("agents"), name=e.get("title"))
    held = {s["session"]: s for s in brake.stopped()}
    for session, s in held.items():  # also one whose line couldn't be written
        add(session, s["at"], used=s.get("dollars"), agents=s.get("agents"), name=s.get("title"))
    runs = history.runs()
    for n, run in enumerate(runs):
        if run.result and run.result["status"] == "runaway":
            add(run.claim["session"], datetime.fromisoformat(run.result["at"]).timestamp(), task=run.claim["task"], after=(runs[n + 1:], run.result["at"], run.claim.get("round")))
    for session, stop in found.items():
        stop["then"] = became(session, stop, held)
    return found


def became(session, stop, held):
    """What came of this stop, in the page's words."""
    if task := stop["task"]:
        later, at, follows = stop.pop("after")
        if any(r.claim["task"] == task for r in later) or any(e["task"] == task and e["at"] >= at for e in store.events("retry")):
            return "Tried again"
        # Of a follow-up that was stopped the task is done and put away, and its changes wait to be sent again.
        waits = history.follow_ups().get(task, {}).get("over") == "failed" if follows else (store.QUEUE / f"{task}.toml").exists()
        return "Waits for you" if waits else "Left as it was"
    if session in held:
        return "Waits for you"
    gone = next((e for e in store.events("let_go") if e["session"] == session and e["moment"] > stop["at"]), None)
    return "" if not gone else "Left as it was" if gone.get("forgotten") else "You let it go on"


def answer():
    """What the page is told, at once: until the first reading is done, what was kept."""
    start()
    now = time.time()
    since, questions = now - DAYS * 86400, {e["copy"] for e in store.events("copy")}
    kept = {s: e for s, e in (load() if current is None else current).items() if e["at"] >= since}
    runs, stopped = {r.claim["session"]: r for r in history.runs()}, stops(since)
    found = []
    for session in {*kept, *stopped} - questions:
        peak, stop, run = kept.get(session), stopped.get(session), runs.get(session)
        at, used, agents = (peak["at"], peak["used"], peak["agents"]) if peak else (stop["at"], None, None)
        if stop and stop["used"] is not None and (used is None or stop["used"] > used):  # such as one whose file is gone
            at, used, agents = stop["at"], stop["used"], stop["agents"]
        # Also a worker's session that the owner went on with: as on the live screen, what it used after its run is theirs.
        own = not stop["task"] if stop else bool(run and run.result) and at > datetime.fromisoformat(run.result["at"]).timestamp() + 1
        task = None if own or not run else run.claim["task"]
        name = title(run.claim) if task else (stop and stop["name"]) or (peak["name"] if peak else "A session")
        found.append({"session": session, "name": name, "task": task, "at": int(at * 1000), "used": used, "agents": agents,
                      "stopped": bool(stop), "then": stop["then"] if stop else ""})
    found.sort(key=lambda s: (not s["stopped"], -s["at"] if s["stopped"] else -(s["used"] or 0), s["session"]))
    used = sorted(s["used"] for s in found if s["used"] is not None)
    # Nine in ten of them used this or less.
    under = used[math.ceil(len(used) * .9) - 1] if len(used) >= 10 else None
    return {"reading": not done, "failed": failed, "days": DAYS, "at": int(now * 1000), "limit": brake.limit(store.load_config()), "under": under, "sessions": found}
