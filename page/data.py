"""What the page is told: the nights, the queue, the marks and the settings, each worked out when it is asked for."""
import threading
import time
from pathlib import Path

import adopted
import agent
import always
import asking
import bell
import decisions
import github
import history
import ideas
import onward
import sessions
import settings
import store
import taskfile
import together
from common import called, title
from nights import nights
from queued import queue, saved_queue
from usage import usage


def marks(only=None):
    """{session: {number: what the owner thinks of that decision}}, or `only` of this one. What was asked about it is its
    `thread`. A change that is in a new task is marked "task",
    and says which one that is and whether it is done. One that a follow-up was sent is "changed" or "not" after it."""
    config, results, ended = store.load_config(), history.last_results(), decisions.outcomes()

    def shown(session, n, kept):
        d = {k: v for k, v in kept[n].items() if k != "round"} | {"mark": decisions.mark_of(session, n, kept, ended)}
        if d["mark"] != "task":
            return d
        done = d["task"] in results and results[d["task"]]["status"] == "done"
        return d | {"task": {"id": d["task"], "name": called(config, d["task"]), "done": done}}
    # The threads are read first: a choice and its mark are kept at once, so this way an answer is never there without its mark.
    threads = {f.stem: asking.threads(f.stem) for f in decisions.FOLDER.glob("*.json") if only in (None, f.stem)}
    kept = {session: decisions.read(session) for session in threads}
    found = {session: {n: shown(session, n, all) for n in all} for session, all in kept.items()}
    for session, all in found.items():
        for n, thread in threads[session].items():
            all.setdefault(n, {"mark": "open"})["thread"] = thread
    return found


def check(id):
    """Asks GitHub about this task: its PR, those it builds on and those it waits for. What it says is kept, and the queue
    goes by that. Returns whether all of it could be read."""
    config, results = store.load_config(), history.last_results()
    if id in history.adopted():
        read = adopted.check(config, id)
        answers["/queue"].forget()
        return {"read": read}
    root, queued = Path(config["root"]), {t["id"]: t for t in taskfile.load_tasks(config) if not t["problem"]}
    # A task that is in a group, or was done in one, is opened on its group's screen.
    together.go_on(config, id)
    done = results.get(id, {})
    id = queued.get(id, {}).get("in_group") or done.get("status") == "done" and done.get("of") or id
    task = queued.get(id)
    # A group's tasks may have left work of their own, such as a partly done one, which the group waits for.
    of = [id, *(m["id"] for m in task.get("members", [])), *task.get("after", [])] if task else [id]
    found = [results[i] for i in of if i in results]
    # And the tasks that hold changes to it, which the next one waits for.
    held = {d.get("task") for r in found[:1] if onward.has_document(r) for d in decisions.read(r["session"]).values()}
    found += [results[i] for i in held if i in results and results[i] not in found]
    # Main tells whether the files a task needs are there, whether work without a PR of its own is, and whether a spec can be built.
    mains = {root / r["repo"] for r in found if not r.get("pr") or r.get("base") or onward.has_document(r)} | ({root / task["repo"]} if task else set())
    read = True
    with github.reading():
        github.ask_ahead(mains, [(root / r["repo"], r) for r in found])
        refs = {}
        for repo in mains:
            try:
                refs[repo] = github.main_ref(repo)
            except (RuntimeError, OSError):
                read = False
        for r in found:
            if r["status"] == "done" and not r.get("pr") and root / r["repo"] in refs:
                github.review_state(root / r["repo"], refs[root / r["repo"]], r)  # finds its PR, if it has one after all
            below = r
            while below:
                read = bool(not below.get("pr") or github.pr_view(root / r["repo"], below["pr"])) and read
                below = below.get("base")
    onward.let_go_of_unmade(config)
    answers["/queue"].forget()
    return {"read": read}


def choices(config):
    return {"model": taskfile.models(config), "effort": taskfile.EFFORTS}


def all_settings():
    config = store.load_config()
    options = choices(config)
    return [{**s, "key": settings.key(s), "value": config[s["at"][0]][s["at"][1]], "options": options.get(s["at"][1])} for s in settings.SETTINGS]


def open_sessions():
    """What `watch` last kept of the open sessions, in the order they are shown. Which of them are autopilot's is worked out now, so that a
    task that just started isn't taken for the owner's."""
    kept, started, order = sessions.kept(), sessions.autopilots(), ("Waits for you", "Working")
    own = {a["session"]: task for task, a in history.adopted().items()}

    def shown(s):
        its, called_it = started.get(s["id"]), s["name"]
        if its and (not called_it or called_it.startswith(agent.OWN)):
            called_it = f"{'A question about ' if its.get('asked') else ''}{title(its)}"
        return {k: s[k] for k in ("id", "state", "since", "repo")} | {"name": called_it, "folder": Path(s["cwd"]).name, "task": its and its["task"],
                                                                  "adopted": own.get(s["id"]), "in_task": adopted.in_tasks_folder(s["cwd"])}
    found = sorted(kept.get("sessions", []), key=lambda s: (order.index(s["state"]) if s["state"] in order else len(order), -(s["since"] or 0)))
    return {"at": int(kept["at"] * 1000) if "at" in kept else None, "sessions": [shown(s) for s in found], "others": kept.get("others", 0),
            "unread": kept.get("unread", 0), "failed": kept.get("failed"), "watching": store.watching(), "adopts": bool(kept.get("adopts")),
            "closed": [] if kept.get("unread") else [s for s in kept.get("missing") or {} if s in own]}


class Cached:
    """Keeps a slow answer for a while. One request works it out, the others wait for it."""

    def __init__(self, make, seconds, changes=lambda: None):
        """What `changes` gives is another one once the answer is out of date before its time."""
        self.make, self.seconds, self.changes, self.made_for = make, seconds, changes, None
        self.at, self.began, self.forgotten, self.lock = 0, 0, 0, threading.Lock()

    def get(self):
        asked = time.monotonic()
        with self.lock:
            # One that was begun after this was asked for is new enough. So those that wait don't each work it out again.
            now = self.changes()
            if self.began <= self.forgotten or self.began <= asked and (time.time() - self.at > self.seconds or now != self.made_for):
                began = time.monotonic()
                self.answer, self.at = self.make(), time.time()
                self.began, self.made_for = began, now
            return self.answer

    def forget(self):
        """Doesn't wait for one that is being worked out now: that one counts as forgotten too."""
        self.forgotten = time.monotonic()


def last_event():
    return store.LEDGER.stat().st_mtime_ns if store.LEDGER.exists() else 0


answers = {"/nights": Cached(nights, 0), "/queue": Cached(queue, 15, last_event), "/queue-saved": Cached(saved_queue, 0), "/usage": Cached(usage, 180),
           "/program": Cached(always.program, 0), "/sessions": Cached(open_sessions, 0), "/decisions": Cached(marks, 0), "/settings": Cached(all_settings, 0),
           "/bell": Cached(bell.answer, 60, last_event),
           "/ideas": Cached(lambda: ideas.answer(store.load_config()), 0)}
