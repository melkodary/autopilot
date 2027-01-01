"""What the page is told: the nights, the queue, the marks and the settings, each worked out when it is asked for."""
import threading
import time

import always
import decisions
import history
import settings
import store
import taskfile
from common import called
from nights import nights
from queued import queue, saved_queue
from usage import usage


def marks():
    """{session: {number: what the owner thinks of that decision}}. A change that is in a new task is marked "task",
    and says which one that is and whether it is done. One that a follow-up was sent is "changed" or "not" after it."""
    config, results, ended = store.load_config(), history.last_results(), decisions.outcomes()

    def shown(session, n, kept):
        d = {k: v for k, v in kept[n].items() if k != "round"} | {"mark": decisions.mark_of(session, n, kept, ended)}
        if d["mark"] != "task":
            return d
        done = d["task"] in results and results[d["task"]]["status"] == "done"
        return d | {"task": {"id": d["task"], "name": called(config, d["task"]), "done": done}}
    kept = {f.stem: decisions.read(f.stem) for f in decisions.FOLDER.glob("*.json")}
    return {session: {n: shown(session, n, all) for n in all} for session, all in kept.items()}


def choices(config):
    return {"model": taskfile.models(config), "effort": taskfile.EFFORTS}


def all_settings():
    config = store.load_config()
    options = choices(config)
    return [{**s, "key": settings.key(s), "value": config[s["at"][0]][s["at"][1]], "options": options.get(s["at"][1])} for s in settings.SETTINGS]


class Cached:
    """Keeps a slow answer for a while. One request works it out, the others wait for it."""

    def __init__(self, make, seconds):
        self.make, self.seconds, self.at, self.lock = make, seconds, 0, threading.Lock()

    def get(self):
        with self.lock:
            if time.time() - self.at > self.seconds:
                self.answer, self.at = self.make(), time.time()
            return self.answer

    def forget(self):
        with self.lock:  # after an answer being made now, which may be out of date already
            self.at = 0


answers = {"/nights": Cached(nights, 0), "/queue": Cached(queue, 15), "/queue-saved": Cached(saved_queue, 0), "/usage": Cached(usage, 180),
           "/program": Cached(always.program, 0), "/decisions": Cached(marks, 0), "/settings": Cached(all_settings, 0)}
