"""Autopilot as a program that is always running: `autopilot.py on`, `off` and `watch`.

`on` asks macOS (launchd) to keep two things running: `watch`, which starts tasks, and the page.
`watch` starts each task as a process of its own, `autopilot.py work`, and only looks on. So it can
end and come back at any time without touching the task that runs.
"""
import fcntl
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import autopilot as ap
import brake
import stacking
import usage

NAMES = {"watch": "local.autopilot.watch", "page": "local.autopilot.page"}
AGENTS = Path(os.environ.get("AUTOPILOT_AGENTS", Path.home() / "Library" / "LaunchAgents"))
TRANSCRIPTS = brake.TRANSCRIPTS
TICK = float(os.environ.get("AUTOPILOT_TICK", 5))  # seconds between looks at the queue's files
STATUS, LOCK = ap.LOCAL / "watch.json", ap.LOCAL / "watch.lock"
AWAY = 30  # minutes without a request before the owner counts as away
FRESH, AGAIN, GITHUB = 60, 300, 300  # seconds: usage to start on, usage over a mark, merges on GitHub
HOUR = 3600
REQUEST = re.compile(rb'"type":\s*"(?:user|assistant)"')
TIME = re.compile(rb'"timestamp":\s*"([^"]+)"')


# Is the owner working?

def last_request(path):
    """When this transcript's last request was. Reads only its times, never what was said."""
    changed = path.stat().st_mtime
    with path.open("rb") as f:
        f.seek(max(0, path.stat().st_size - 1_000_000))
        for line in reversed(f.read().splitlines()):
            if REQUEST.search(line) and (found := TIME.findall(line)):
                try:
                    return min(changed, datetime.fromisoformat(found[-1].decode()).timestamp())
                except ValueError:
                    break
    return changed  # it changed and doesn't say why, so it counts as work


def owner_active(minutes):
    """Whether the owner used Claude Code in the last minutes. Raises OSError if that can't be told."""
    since, seen = time.time() - minutes * 60, False
    workers = {c["session"] for c in ap.events("claim")}

    def fail(err):
        raise err
    for folder, folders, files in os.walk(TRANSCRIPTS, onerror=fail):
        for file in files:
            if not file.endswith(".jsonl"):
                continue
            seen = True
            path = Path(folder, file)
            inside = path.relative_to(TRANSCRIPTS)
            # A worker, its subagents, or a session started in a worker's worktree.
            if workers & {inside.stem, *inside.parts} or "-worktrees-autopilot-" in inside.parts[0]:
                continue
            try:
                if path.stat().st_mtime > since and last_request(path) > since:
                    return True
            except FileNotFoundError:
                pass  # cleaned up meanwhile
    if not seen:
        raise FileNotFoundError("there are no transcripts")
    return False


# The program

class Watch:
    def __init__(self):
        self.child, self.started, self.found, self.seen = None, None, None, None
        self.usage, self.usage_at, self.active_at, self.active, self.tried = None, 0, 0, None, 0
        self.limited, self.looked, self.broken, self.caught_up = {}, 0, 0, 0
        self.said = read(STATUS) or {}
        self.files = {f: f.stat().st_mtime_ns for f in self.code()}
        self.changed, self.paused = None, False

    @staticmethod
    def code():
        return [ap.ROOT / "autopilot.py", ap.ROOT / "always.py", ap.ROOT / "brake.py", ap.ROOT / "pausing.py", ap.ROOT / "stacking.py", ap.ROOT / "page" / "usage.py"]

    def updated(self):
        """Whether autopilot's own files changed, have settled, and can be read."""
        try:
            now = {f: f.stat().st_mtime_ns for f in self.code()}
            settled, self.changed = now == self.changed, now
            if now == self.files or not settled:
                return False
            for f in now:
                compile(f.read_text(), str(f), "exec")
            return True
        except (OSError, SyntaxError, ValueError):
            return False

    def say(self, kind, text):
        """For the page. Written only when it changes, and the notifications follow from it."""
        results = ap.events("result")
        if "results" in self.said:
            for r in results[self.said["results"]:]:
                if r["status"] != "paused":  # it only waits
                    notify(*ended(r))
        if kind == "stopped" and self.said.get("kind") != "stopped":
            notify("Autopilot stopped itself", text)
        now = {"kind": kind, "text": text, "results": len(results)}
        if now != self.said:
            self.said = now
            write(STATUS, now)

    def busy(self):
        if self.child:
            if self.child.poll() is None:
                return True
            # It ended without starting anything: don't try again at once.
            self.tried = 0 if len(ap.events("claim")) > self.started else time.time()
            self.child = None
        lock = ap.take_lock(0)
        if lock:
            lock.close()
        return not lock

    def look(self, config):
        """What is ready, in order. Asks GitHub only when a file changed, or after five minutes."""
        files = sorted((str(p), p.stat().st_mtime_ns) for p in [*ap.QUEUE.glob("*.toml"), ap.ORDER, ap.LEDGER, ap.LOCAL / "config.json"] if p.exists())
        if files != self.seen or time.time() - self.looked > GITHUB:
            ready = [t for t in ap.look(config) if ap.can_start(t)]
            self.found = ap.plan(ready, ap.events("claim"), None, float("inf"))
            self.seen, self.looked = files, time.time()
        return self.found

    def read_usage(self, wait):
        """{limit: (percent, reset)}, or None. An answer is used again for `wait` seconds."""
        if time.time() - self.usage_at > wait:
            self.usage, self.usage_at = usage.live(datetime.now().astimezone()), time.time()
            if self.usage:
                usage.save(self.usage)
        return self.usage

    def after_a_limit(self, config):
        """Until when nothing starts because the last worker hit a usage limit, or 0."""
        since = ap.lately()
        results = [r for r in (ap.events("result") if since is None else since) if r["status"] not in ("stopped", "paused")]
        if not results or results[-1]["status"] != "limited":
            return 0
        last = results[-1]
        if last["session"] not in self.limited:
            over = self.over(config, self.read_usage(0) or {})
            resets = [reset.timestamp() for _, reset in over if reset]
            self.limited[last["session"]] = max(resets, default=0) or datetime.fromisoformat(last["at"]).timestamp() + HOUR
        return self.limited[last["session"]]

    @staticmethod
    def over(config, found):
        """The limits that stop every task and are at or over their mark: (name, reset)."""
        return [(name, found[key][1]) for key, name, setting, _, _ in usage.LIMITS
                if key != "fable" and key in found and found[key][0] >= config["limits"][setting]]

    def decide(self):
        """One look. Returns what to say, or the arguments to start a task with."""
        config, controls = ap.load_config(), ap.controls()
        self.paused = False
        busy = self.busy()
        if not controls["held"] and time.time() - self.caught_up > GITHUB:  # also while a task runs, which takes hours
            stacking.catch_up(config)
            self.caught_up = time.time()
        if busy:
            return "running", ""
        ap.tidy_up(config)
        if controls["held"]:
            return "held", "Paused by you"
        if why := ap.stopped_itself():
            return "stopped", f"Stopped itself: {why}"
        ready = self.look(config)
        if not ready:
            return "idle", "Nothing is ready to start" if any(ap.QUEUE.glob("*.toml")) else "Nothing to do"
        self.paused = bool(ready[0].get("paused"))
        if time.time() - self.tried < 60:
            return "waiting", "Waiting: the last task didn't start. It tries again in a minute"
        if (until := self.after_a_limit(config)) > time.time():
            return "waiting", f"Waiting: a task hit a usage limit. Starts again on {usage.on(datetime.fromtimestamp(until).astimezone())}"
        away = config["limits"].get("owner_away_minutes", AWAY)
        if controls["keep_going_until"] <= time.time():
            try:
                if time.time() - self.active_at > min(15, 3 * TICK):
                    self.active, self.active_at = owner_active(away), time.time()
            except OSError as err:
                self.active_at = 0
                return "waiting", f"Waiting: can't tell whether you're working ({err.strerror or err})"
            if self.active:
                return "waiting", f"Waiting: you're working. Starts when you've been away for {away} minutes"
        # A limit over its mark stays so until it resets, so there is no hurry before that.
        resets = [reset for _, reset in self.over(config, self.usage or {})]
        wait = AGAIN if resets and all(r and r.timestamp() > time.time() for r in resets) else FRESH
        found = self.read_usage(wait)
        if not found:
            return "waiting", "Waiting: can't read your usage. Check that Claude Code is signed in"
        if over := self.over(config, found):
            name, reset = max(over, key=lambda o: o[1].timestamp() if o[1] else 0)
            return "waiting", f"Waiting for the {name[0].lower() + name[1:]}, which " + (f"resets on {usage.on(reset)}" if reset else "is over its mark")
        fable = found.get("fable")
        skip = fable and fable[0] >= config["limits"]["stop_at_fable_weekly_percent"]
        if skip and all("fable" in t["model"] for t in ready):
            return "waiting", "Waiting for the weekly Fable limit" + (f", which resets on {usage.on(fable[1])}" if fable[1] else "")
        return "start", ["--skip", "fable"] if skip else []

    def start(self, extra):
        """In a session of its own, so that it goes on when this program ends."""
        self.started = len(ap.events("claim"))
        with (ap.LOCAL / "work.log").open("w") as log:
            self.child = subprocess.Popen([sys.executable, str(ap.ROOT / "autopilot.py"), "work", "--always", "--run", f"{datetime.now():%Y-%m-%d}", *extra],
                                          start_new_session=True, stdin=subprocess.DEVNULL, stdout=log, stderr=log)

    def step(self):
        if time.time() < self.broken:
            return
        try:
            kind, what = self.decide()
            if kind == "start":
                self.start(what)
                kind, what = "running", ""
            elif self.paused and kind == "waiting":
                what = re.sub("Starts( again)?", "Goes on", what.replace("Waiting", "Paused", 1))
        except (Exception, SystemExit) as err:  # a config being edited, a disk that is full: say so and go on
            kind, what = "waiting", f"Waiting: something is wrong ({err})"
            self.broken = time.time() + 60
        try:
            self.say(kind, what)
        except OSError as err:  # such as a full disk: the page then says what was last known
            print(err, flush=True)


def watch(args):
    lock = LOCK.open("a")
    fcntl.flock(lock, fcntl.LOCK_EX)  # a second one waits here for the first to end
    program = Watch()
    threading.Thread(target=brake.keep_looking, args=(notify,), daemon=True).start()
    while not program.updated() or program.busy():
        program.step()
        time.sleep(TICK)
    print("The files changed, so this ends. macOS starts it again.", flush=True)
    return {"ok": True}


def watching():
    """Whether `watch` is running now."""
    try:
        with LOCK.open() as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except FileNotFoundError:
        return False
    except BlockingIOError:
        return True


def program():
    """What the page says about it."""
    on, controls, said = (AGENTS / f"{NAMES['watch']}.plist").exists(), ap.controls(), read(STATUS) or {}
    alive, why = watching(), ap.stopped_itself()
    if not alive:
        kind, text = ("off", "Not running, though it is switched on. macOS should start it again within a minute") if on else ("off", "Not switched on")
    elif said.get("kind") == "running":
        kind, text = "running", ""
    elif controls["held"]:
        kind, text = "held", "Paused by you"
    elif why:
        kind, text = "stopped", f"Stopped itself: {why}"
    elif said.get("kind") in (None, "held", "stopped"):  # the owner just changed that
        kind, text = "waiting", "Looking for the next task"
    else:
        kind, text = said["kind"], said["text"]
    until = controls["keep_going_until"]
    return {"on": on or alive, "kind": kind, "text": text, "held": controls["held"], "stopped_sessions": brake.stopped(),
            "keep_going_until": int(until * 1000) if until > time.time() else None}


def read(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def write(path, what):
    draft = path.with_suffix(".new")
    draft.write_text(json.dumps(what))
    draft.replace(path)


# Notifications

def ended(result):
    task, report = result["task"], result.get("report") or {}
    said = {"done": "is done", "partial": "is partly done", "blocked": "has a question", "failed": "failed",
            "limited": "hit a usage limit", "stopped": "was stopped", "runaway": "was stopped"}[result["status"]]
    return f"{task} {said}", (report.get("question") or {}).get("ask") or report.get("built") or result.get("error") or ""


def notify(title, text):
    try:
        subprocess.run(["osascript", "-e", "on run argv", "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                        "-e", "end run", title, text[:200]], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass


# On and off

def launchctl(*args):
    try:
        return ap.run("launchctl", *args)
    except OSError:  # not a Mac
        return 127, ""


def job(name):
    return f"gui/{os.getuid()}/{NAMES[name]}"


def unload(name):
    launchctl("bootout", job(name))
    end = time.monotonic() + 15
    while not launchctl("print", job(name))[0] and time.monotonic() < end:
        time.sleep(0.2)


def on(args):
    config = ap.load_config()
    if (ap.ROOT / ".git").is_file():
        sys.exit("this is a worktree, which may be removed. Switch it on from the main checkout")
    if missing := [c for c in ("claude", "gh", "git") if not shutil.which(c)]:
        sys.exit(f"{missing[0]} isn't on your PATH, and tasks need it")
    kept = {k: os.environ[k] for k in ("PATH", "AUTOPILOT_HOME", "AUTOPILOT_CLAUDE") if k in os.environ}
    AGENTS.mkdir(parents=True, exist_ok=True)
    if ap.lately() is None:
        ap.append({"type": "on"})
    for name, label in NAMES.items():
        unload(name)
        plist = AGENTS / f"{label}.plist"
        plist.write_bytes(plistlib.dumps({
            "Label": label, "ProgramArguments": [sys.executable, str(ap.ROOT / "autopilot.py"), name], "EnvironmentVariables": kept,
            "WorkingDirectory": str(ap.ROOT), "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 10,
            "StandardOutPath": str(ap.LOCAL / f"{name}.log"), "StandardErrorPath": str(ap.LOCAL / f"{name}.log")}))
        code, _ = launchctl("bootstrap", f"gui/{os.getuid()}", str(plist))
        if code:
            off(args)
            sys.exit(f"macOS refused to start it (launchctl bootstrap: {code}), so it is switched off again")
    return {"on": True, "page": "http://localhost:8787",
            "now": f"Switch off the nightly task in the Claude app, which runs at {config['runs_at']}. If the page was already running in a terminal, stop that one."}


def off(args):
    for name, label in NAMES.items():
        unload(name)
        (AGENTS / f"{label}.plist").unlink(missing_ok=True)
    if ap.lately() is not None:
        ap.append({"type": "off"})
    STATUS.unlink(missing_ok=True)  # or the next `on` would tell of every result in between
    paused = ap.controls()["held"]
    ap.set_controls(held=False, keep_going_until=0)  # or the nightly run would be held for good
    now, waits = ap.running(ap.load_config()), [t for t in ap.paused() if (ap.QUEUE / f"{t}.toml").exists()]
    said = f"{now['task']} is still running, and ends or pauses by itself." if now else "Nothing is running."
    return {"on": False, "now": said + (f" Paused, until it is on again: {', '.join(waits)}." if waits else "")} | (
        {"pause": "\"Pause autopilot\" was cleared too, so a nightly run would start tasks again."} if paused else {})


# The page's buttons

def set_held(held):
    ap.set_controls(held=held, **({"keep_going_until": 0} if held else {}))


def keep_going(yes):
    """Until the 5-hour limit resets, or for 5 hours if that isn't known."""
    until = 0
    if yes:
        now = datetime.now().astimezone()
        reset = (usage.live(now) or {}).get("five_hour", (0, None))[1]
        until = (reset if reset and reset > now else now + timedelta(hours=5)).timestamp()
    ap.set_controls(keep_going_until=until)
