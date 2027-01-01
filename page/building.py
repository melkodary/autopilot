"""Builds the page with Vite where autopilot runs: when it starts, and whenever the page's files changed.

Each build is in built/<key>/, and built/current names the one that is served. The key is a hash of the files that it was made from.
An older version imports this during an update, so it needs nothing beyond core/.

  PYTHONPATH=core python3 page/building.py      build it now, if these files have no build yet
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import shell
import store

HERE = Path(__file__).resolve().parent
BUILT = HERE / "built"
CURRENT, LOCK, BUILDER = BUILT / "current", BUILT / "lock", BUILT / "builder.json"
INSTALLED = HERE / "node_modules" / ".installed"  # the lock file that these packages are from. `npm ci` removes it with them
MADE_FROM = ("package-lock.json", "index.html", "vite.config.ts", "public", "src")
LOOK, AGAIN, PATIENCE = 1, 60, 300  # seconds: between two looks, until files that failed are tried again, and for each step
NEEDS = "The page needs Node 22.22 or later. Install it, then run \u201cpython3 autopilot.py on\u201d again."


class Failed(Exception):
    """Why there is no build of these files."""


class Changed(Failed):
    """They were changed while it was made."""


class Ended(Exception):
    """The program stops, so its build does too."""


def files():
    """Without an editor's own."""
    for name in MADE_FROM:
        path = HERE / name
        for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
            if file.is_file() and not any(part.startswith(".") for part in file.relative_to(HERE).parts):
                yield file


def stamp():
    return [(str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in files()]


def key():
    made = hashlib.sha256()
    for file in files():
        text = file.read_bytes()
        made.update(f"{file.relative_to(HERE)}\0{len(text)}\0".encode() + text)
    return made.hexdigest()[:16]


def current():
    """The key of the build that is served, or nothing."""
    try:
        name = CURRENT.read_text().strip()
    except OSError:
        return ""
    return name if (BUILT / name / "index.html").is_file() and is_build(name) else ""


def is_build(name):
    return bool(re.fullmatch("[0-9a-f]{16}", name))


def served(name):
    """The file `name` of the current build."""
    now = current()
    return BUILT / now / name if now else None


def asset(name):
    """A file in the assets of a build that is kept. A page may still be loading the one before."""
    for folder in [BUILT / current(), *BUILT.glob("*")]:
        if is_build(folder.name) and Path(name).name == name and (file := folder / "assets" / name).is_file():
            return file
    return None


def tidy(text):
    """What a step said from its first error on, or else the end of it. Without colours, and without where in Vite it happened."""
    lines = [line.rstrip() for line in re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines() if line.strip() and not re.match(r"\s+at ", line)]
    first = next((i for i, line in enumerate(lines) if re.search("error", line, re.IGNORECASE)), None)
    return "\n".join(lines[-12:] if first is None else lines[first:first + 12])[:1500]


def remove(folder):
    """Its index.html goes first: without that it is no build, also if this is ended halfway."""
    with contextlib.suppress(OSError):
        (folder / "index.html").unlink()
    shutil.rmtree(folder, ignore_errors=True)


class Builder:
    def __init__(self):
        self.building, self.failed = False, ""
        self.tried = None, 0  # the key of the files that were tried last, and when
        self.renewed = None  # the key of the files that the packages were installed again for
        self.child, self.ending, self.guard, self.thread = None, threading.Event(), threading.Lock(), None

    def start(self):
        self.thread = threading.Thread(target=self.keep_up, daemon=True)
        self.thread.start()

    def stop(self):
        """Ends a build and waits for it: a second `npm ci` would delete the packages under it."""
        with self.guard:
            self.ending.set()
            if self.child:
                end(self.child.pid)
        if self.thread:
            self.thread.join()

    def keep_up(self):
        seen, hashed, wanted = None, None, None
        while not self.ending.is_set():
            try:
                now = stamp()
                if seen in (None, now):  # settled. As the page starts, nothing was changed just now
                    if hashed != now:
                        hashed, wanted = now, key()
                    self.look(wanted)
                seen = now
            except OSError:  # one was removed just now
                seen = []
            self.ending.wait(LOOK)

    def look(self, wanted):
        if wanted == current():
            self.failed = ""
        elif self.tried[0] != wanted or time.monotonic() - self.tried[1] > AGAIN:
            if self.tried[0] == wanted != self.renewed:  # they failed twice, so maybe it is the packages. Once is enough to know
                self.renewed = wanted
                INSTALLED.unlink(missing_ok=True)
            try:
                self.try_to(wanted)
            finally:
                self.tried = wanted, time.monotonic()

    def try_to(self, wanted):
        try:
            self.build(wanted)
            self.failed = ""
        except (Ended, Changed):
            pass
        except Exception as err:
            self.failed = str(err) if isinstance(err, Failed) else f"{type(err).__name__}: {err}"
            print(f"The page couldn\u2019t be built. {self.failed}", flush=True)
        finally:
            self.building = False

    def build(self, wanted):
        """Makes the build of these files the current one. Another program may be making it just now."""
        self.building = True
        BUILT.mkdir(exist_ok=True)
        with self.alone() as lock:
            if not (BUILT / wanted / "index.html").is_file():
                self.make(wanted, lock)
            before = current()
            if before != wanted:
                store.write_whole(CURRENT, wanted)
            if before and before != wanted:
                for old in BUILT.iterdir():
                    if old.is_dir() and old.name not in (wanted, before):
                        remove(old)

    @contextlib.contextmanager
    def alone(self):
        while not (lock := store.take_lock(.5, LOCK)):
            if self.ending.is_set():
                raise Ended
            left_behind()
        with lock:
            BUILDER.unlink(missing_ok=True)  # whoever wrote it has ended, and its number may be another program's by now
            yield lock

    def make(self, wanted, lock):
        if not shell.has_node():
            raise Failed(NEEDS)
        packages = hashlib.sha256((HERE / "package-lock.json").read_bytes()).hexdigest()
        if store_says(INSTALLED) != packages:
            # Also those for building, whatever NODE_ENV says.
            self.step(lock, "npm", "ci", "--include=dev", "--no-audit", "--no-fund")
            INSTALLED.write_text(packages)
        for left in BUILT.glob("new-*"):  # of a build that was killed
            shutil.rmtree(left, ignore_errors=True)
        draft = BUILT / f"new-{os.getpid()}"
        try:
            self.step(lock, str(HERE / "node_modules/.bin/vite"), "build", "--outDir", str(draft), "--emptyOutDir")
            if not (draft / "index.html").is_file():
                raise Failed("Vite made no page.")
            if key() != wanted:
                raise Changed("The files changed while the page was built.")
            shutil.rmtree(BUILT / wanted, ignore_errors=True)
            draft.rename(BUILT / wanted)
        finally:
            shutil.rmtree(draft, ignore_errors=True)

    def step(self, lock, *cmd):
        """The lock goes to the command too. So it stays taken for as long as that runs, even if this program is killed."""
        with self.guard:
            if self.ending.is_set():
                raise Ended
            os.set_inheritable(lock.fileno(), True)
            self.child = subprocess.Popen(cmd, cwd=HERE, env=os.environ | {"NO_COLOR": "1"}, text=True, errors="replace", start_new_session=True,
                                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, pass_fds=[lock.fileno()])
        try:
            store.write_whole(BUILDER, json.dumps({"page": os.getpid(), "group": self.child.pid}))
            said = self.child.communicate(timeout=PATIENCE)[0]
        except subprocess.TimeoutExpired:
            raise Failed(f"\u201c{Path(cmd[0]).name} {cmd[1]}\u201d took more than {PATIENCE // 60} minutes.") from None
        finally:
            end(self.child.pid)  # also what it may have left running
            self.child.communicate()
            BUILDER.unlink(missing_ok=True)
            with self.guard:
                code, self.child = self.child.returncode, None
        if self.ending.is_set():
            raise Ended
        if code:
            raise Failed(tidy(said) or f"\u201c{Path(cmd[0]).name} {cmd[1]}\u201d ended with {code}.")


def store_says(path):
    try:
        return path.read_text()
    except OSError:
        return None


def end(group):
    with contextlib.suppress(OSError):  # it has ended
        os.killpg(group, signal.SIGKILL)


def left_behind():
    """Ends the build of a page that was killed. Nobody waits for it, and it has the lock until it ends."""
    made = store.read_json(BUILDER) or {}
    try:
        if made and made["page"] != os.getpid():
            os.kill(made["page"], 0)
            return  # that page is there
    except PermissionError:
        return
    except OSError:
        pass
    if made and store.held(LOCK):
        end(made["group"])


def once():
    """Builds it now, if these files have no build yet. For the tests, and for a command."""
    for _ in range(3):  # someone may be editing
        wanted = key()
        try:
            return Builder().build(wanted)
        except Changed:
            pass
    raise Failed("The files go on changing.")


if __name__ == "__main__":
    try:
        once()
    except Failed as err:
        sys.exit(str(err))
