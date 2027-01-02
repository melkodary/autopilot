"""Autopilot as a program that is always running: `autopilot.py on`, `off` and `watch`.

`on` asks macOS (launchd) to keep two things running: `watch`, which starts tasks, and the page.
`watch` starts each task as a process of its own, `autopilot.py work`, and only looks on. So it can
end and come back at any time without touching the task that runs.
"""
import fcntl
import json
import os
import plistlib
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import shell
import adopted
import agent
import auto_merge
import costs
import history
import store
import tasks
import worker
import brake
import groups
import look
import owner
import restart
import say
import sessions
import stacking
import together
import usage

NAMES = {"watch": "local.autopilot.watch", "page": "local.autopilot.page"}
AGENTS = Path(os.environ.get("AUTOPILOT_AGENTS", Path.home() / "Library" / "LaunchAgents"))
TICK = float(os.environ.get("AUTOPILOT_TICK", 5))  # seconds between looks at the queue's files
STATUS = store.WATCH
FRESH, AGAIN, GITHUB = 60, 300, 300  # seconds: usage to start on, usage over a mark, merges on GitHub
HOUR = 3600


# The program

class Watch:
    def __init__(self):
        self.child, self.started, self.found, self.seen = None, None, None, None
        self.usage, self.usage_at, self.active_at, self.active, self.tried, self.gives_way = None, 0, 0, None, 0, False
        self.limited, self.looked, self.broken, self.caught_up = {}, 0, 0, 0
        self.starts = None  # when the next task starts if the owner stays away, in seconds
        self.said = store.read_json(STATUS) or {}

    def say(self, kind, text):
        """For the page. Written only when it changes, and the notifications follow from it."""
        results = store.events("result")
        if "results" in self.said:
            for r in results[self.said["results"]:]:
                if r["status"] != "paused":  # it only waits
                    notify(*ended(r))
        if kind == "stopped" and self.said.get("kind") != "stopped":
            notify("Autopilot stopped itself", text)
        self.write({"kind": kind, "text": text, "results": len(results), "starts": self.starts})

    def write(self, said):
        """With a mark that this `watch` knows of several running tasks: none runs next to another under one without it."""
        now = said | {"several": True}
        if now != self.said or not STATUS.exists():
            self.said = now
            store.write_whole(STATUS, json.dumps(now))

    def busy(self):
        if self.child:
            if self.child.poll() is None:
                return True
            # It ended without starting anything: don't try again at once.
            self.tried = 0 if len(store.events("claim")) > self.started else time.time()
            self.child = None
        lock = store.take_lock(0)
        if lock:
            lock.close()
        return not lock

    def look(self, config):
        """What is ready, in order. Asks GitHub only when a file changed, or after five minutes."""
        files = sorted((str(p), p.stat().st_mtime_ns) for p in [*store.QUEUE.glob("*.toml"), store.ORDER, store.LEDGER, store.LOCAL / "config.json"] if p.exists())
        if files != self.seen or time.time() - self.looked > GITHUB:
            ready = [t for t in look.look(config) if tasks.can_start(t)]
            self.found = tasks.plan(ready, store.events("claim"), None)
            self.seen, self.looked = files, time.time()
        return self.found

    def read_usage(self, wait):
        """{limit: (percent, reset)}, or None. An answer is used again for `wait` seconds."""
        if time.time() - self.usage_at > (wait if self.usage else min(wait, FRESH)):  # a failed one is soon tried again
            began, self.usage = usage.reading()
            self.usage_at = time.time()
            if self.usage:
                self.hour = usage.save(self.usage, began)
        return self.usage

    def after_a_limit(self, config):
        """Until when nothing starts because the last worker hit a usage limit, or one that ran beside it, or 0."""
        last = next((r for r in reversed(([[]] + history.in_a_row())[-1]) if r["status"] == "limited"), None)
        if not last:
            return 0
        this = last["session"], last["at"]  # a session that goes on may hit another one
        if this not in self.limited:
            over = self.over(config, usage.followed(config) and self.read_usage(0) or {})
            resets = [reset.timestamp() for _, reset in over if reset]
            self.limited[this] = max(resets, default=0) or datetime.fromisoformat(last["at"]).timestamp() + HOUR
        return self.limited[this]

    @staticmethod
    def over(config, found):
        """The limits that stop every task and are at or over their mark: (name, reset)."""
        return [(name, found[key][1]) for key, name, setting, _ in usage.LIMITS
                if key != "fable" and key in found and found[key][0] >= config["limits"][setting]]

    def decide(self):
        """One look. Returns what to say, or the arguments to start a task with."""
        self.starts = None
        config, controls = store.load_config(), store.controls()
        busy = self.busy()  # first: a run that dies after the tidying would look as if its task can start again
        worker.tidy_up(config)  # also while others run: a worker whose script is gone has nobody to watch over it
        if not controls["held"] and time.time() - self.caught_up > GITHUB:  # also while a task runs, which takes hours
            together.go_on(config)
            stacking.catch_up(config)
            auto_merge.look(config, notify)
            self.caught_up = time.time()
        if busy:
            return "running", ""
        if controls["held"]:
            return "held", "Switched off by you"
        if why := history.stopped_itself():
            return "stopped", f"Stopped itself: {why}"
        ready = self.look(config)
        if not ready:
            return "idle", "Nothing is ready to start" if any(store.QUEUE.glob("*.toml")) else "Nothing to do"
        if time.time() - self.tried < 60:
            return "waiting", "Waiting: the last task didn't start. It tries again in a minute"
        if (until := self.after_a_limit(config)) > time.time():
            return "waiting", f"Waiting: a task hit a usage limit. Starts again on {usage.on(datetime.fromtimestamp(until).astimezone())}"
        away = config["limits"]["owner_away_minutes"]
        try:
            if time.time() - self.active_at > min(15, 3 * TICK):
                self.active, self.active_at = owner.active(away), time.time()
        except OSError as err:
            self.active, self.active_at = True, 0  # they may be
            if config["features"]["wait_until_away"]:
                return "waiting", f"Waiting: can't tell whether you're working ({err.strerror or err})"
        if self.active and config["features"]["wait_until_away"]:
            self.starts = self.active + away * 60
            return "waiting", f"Waiting: you're working. Starts when you've been away for {away} minutes"
        if not usage.followed(config):
            self.usage, self.usage_at, self.gives_way = None, 0, False  # once it is followed again, the usage is read at once
            return "start", []
        # A limit over its mark stays so until it resets, so there is no hurry before that.
        resets = [reset for _, reset in self.over(config, self.usage or {})]
        wait = AGAIN if self.gives_way or resets and all(r and r.timestamp() > time.time() for r in resets) else FRESH
        found = self.read_usage(wait)
        if not found:
            return "waiting", "Waiting: can't read your usage. Check that Claude Code is signed in"
        if over := self.over(config, found):
            name, reset = max(over, key=lambda o: o[1].timestamp() if o[1] else 0)
            return "waiting", f"Waiting for the {say.lower(name)}, which " + (f"resets on {usage.on(reset)}" if reset else "is over its mark")
        # It would pause for this soon after it started.
        self.gives_way = bool(self.active and config["features"]["pause_when_back"] and usage.runs_out(found, self.hour))
        if self.gives_way:
            return "waiting", "Waiting: you're working, and at the last hour's rate the 5-hour limit would run out before it resets"
        fable = found.get("fable")
        skip = fable and fable[0] >= config["limits"]["stop_at_fable_weekly_percent"]
        if skip and all(groups.uses_fable(t) for t in ready):
            return "waiting", "Waiting for the weekly Fable limit" + (f", which resets on {usage.on(fable[1])}" if fable[1] else "")
        return "start", ["--skip", "fable"] if skip else []

    def start(self, extra):
        """In a session of its own, so that it goes on when this program ends."""
        self.started = len(store.events("claim"))
        with (store.LOCAL / "work.log").open("w") as log:
            self.child = subprocess.Popen([sys.executable, str(store.ROOT / "autopilot.py"), "work", "--run", f"{datetime.now():%Y-%m-%d}", *extra],
                                          start_new_session=True, stdin=subprocess.DEVNULL, stdout=log, stderr=log)

    def step(self):
        if time.time() < self.broken:
            return
        try:
            kind, what = self.decide()
            if kind == "start":
                self.start(what)
                kind, what = "running", ""
        except (Exception, SystemExit) as err:  # a config being edited, a disk that is full: say so and go on
            kind, what = "waiting", f"Waiting: something is wrong ({err})"
            self.broken = time.time() + 60
        try:
            self.say(kind, what)
        except OSError as err:  # such as a full disk: the page then says what was last known
            print(err, flush=True)


def watch():
    lock = store.WATCHING.open("a")
    fcntl.flock(lock, fcntl.LOCK_EX)  # a second one waits here for the first to end
    program, changes = Watch(), restart.Changes()
    program.write(program.said)
    costs.save()  # those from before an update too, which starts this again
    threading.Thread(target=brake.keep_looking, args=(notify,), daemon=True).start()
    threading.Thread(target=sessions.keep_looking, daemon=True).start()
    threading.Thread(target=adopted.keep_looking, daemon=True).start()
    while not changes.ready() or program.busy():
        program.step()
        time.sleep(TICK)
    print("The files changed, so this ends. macOS starts it again.", flush=True)
    return {"ok": True}


def now_running():
    """The ids of the running tasks, so the page sees that one of them started or ended. None while config.json can't be
    read: then `watch` says what is wrong, and the page has to show that."""
    try:
        return [c["task"] for c in history.running(store.load_config())]
    except (Exception, SystemExit):  # as it is being edited
        return None


def program():
    """What the page says about it."""
    starts = None
    on, controls, said = (AGENTS / f"{NAMES['watch']}.plist").exists(), store.controls(), store.read_json(STATUS) or {}
    alive, why = store.watching(), history.stopped_itself()
    if not alive:
        kind, text = ("off", "Not running, though it is switched on. macOS should start it again within a minute") if on else ("off", "Not switched on")
    elif said.get("kind") == "running":
        kind, text = "running", ""
    elif controls["held"]:
        kind, text = "held", "Switched off by you"
    elif why:
        kind, text = "stopped", f"Stopped itself: {why}"
    elif said.get("kind") in (None, "held", "stopped"):  # the owner just changed that
        kind, text = "waiting", "Looking for the next task"
    else:
        kind, text, starts = said["kind"], said["text"], said.get("starts")  # an older `watch` doesn't say when
    # `on` is whether macOS runs it, `auto` whether it starts tasks: the switch on the page.
    return {"on": on or alive, "kind": kind, "text": text, "starts": starts and int(starts * 1000), "stopped_sessions": brake.stopped(),
            "running": now_running(),
            "auto": (on or alive) and not controls["held"] and not why}


# Notifications

def ended(result):
    task, report = result["task"], result.get("report") or {}
    if "group" in result and not result.get("round"):
        title, sections = say.group_title(result["group"], result["repo"]), report.get("tasks")
        if not sections:
            return f"{title} {say.told(result['status'])}", result.get("error") or ""
        ask = next((s["question"]["ask"] for s in sections.values() if not s.get("back") and s["question"]["ask"]), "")
        return f"{title}: {groups.tally(sections)}", ask
    if result.get("round"):
        came = history.last_results().get(task, {}).get("came")
        return f"The follow-up of {task} {say.told('done' if report else result['status'])}", (say.came(came) if report and came else result.get("error") or "")
    return f"{task} {say.told(result['status'])}", (report.get("question") or {}).get("ask") or report.get("built") or result.get("error") or ""


def notify(title, text):
    try:
        subprocess.run(["osascript", "-e", "on run argv", "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                        "-e", "end run", title, text[:200]], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass


# On and off

def launchctl(*args):
    try:
        return shell.run("launchctl", *args)
    except OSError:  # not a Mac
        return 127, ""


def job(name):
    return f"gui/{os.getuid()}/{NAMES[name]}"


def unload(name):
    launchctl("bootout", job(name))
    end = time.monotonic() + 15
    while not launchctl("print", job(name))[0] and time.monotonic() < end:
        time.sleep(0.2)


def on():
    store.load_config()  # says what to do if there is none
    store.refuse_in_worktree()
    if missing := [c for c in (agent.of().PROGRAM, "gh", "git") if not shutil.which(c)]:
        raise store.Refused(f"{missing[0]} isn't on your PATH, and tasks need it")
    kept = {k: os.environ[k] for k in ("PATH", "AUTOPILOT_HOME", "AUTOPILOT_CLAUDE") if k in os.environ}
    AGENTS.mkdir(parents=True, exist_ok=True)
    if history.lately() is None:
        store.append({"type": "on"})
    for name, label in NAMES.items():
        unload(name)
        plist = AGENTS / f"{label}.plist"
        plist.write_bytes(plistlib.dumps({
            "Label": label, "ProgramArguments": [sys.executable, str(store.ROOT / "autopilot.py"), name], "EnvironmentVariables": kept,
            "WorkingDirectory": str(store.ROOT), "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 10,
            "StandardOutPath": str(store.LOCAL / f"{name}.log"), "StandardErrorPath": str(store.LOCAL / f"{name}.log")}))
        code, _ = launchctl("bootstrap", f"gui/{os.getuid()}", str(plist))
        if code:
            off()
            raise store.Refused(f"macOS refused to start it (launchctl bootstrap: {code}), so it is switched off again")
    return {"on": True, "page": store.PAGE,
            "now": "If the page was already running in a terminal, stop that one."} | (
        {} if shell.has_node() else {"needs": "The page needs Node 22.22 or later, with npm. Tasks run without it. Install it, then run `on` again."})


def off():
    for name, label in NAMES.items():
        unload(name)
        (AGENTS / f"{label}.plist").unlink(missing_ok=True)
    if history.lately() is not None:
        store.append({"type": "off"})
    STATUS.unlink(missing_ok=True)  # or the next `on` would tell of every result in between
    held = store.controls()["held"]
    store.set_controls(held=False)  # or the next `on` would start nothing
    now, waits = [c["task"] for c in history.running(store.load_config())], [t for t in history.paused() if (store.QUEUE / f"{t}.toml").exists()]
    said = "Nothing is running." if not now else f"{now[0]} is still running, and ends or pauses by itself." if len(now) == 1 else \
        f"{say.listed(now)} are still running, and end or pause by themselves."
    return {"on": False, "now": said + (f" Still paused: {', '.join(waits)}." if waits else "")} | (
        {"switch": "It was switched off on the page. That is cleared too, so the next `on` starts tasks again."} if held else {})


# The page's switch

def switch(auto):
    """Whether it starts tasks by itself. Those that run go on either way."""
    store.set_controls(held=not auto)
    if auto and history.stopped_itself():
        history.go_on()
