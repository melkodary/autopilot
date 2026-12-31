"""Notices that autopilot's own files changed, so that what keeps running can start again with them."""
import subprocess
import sys

import store


def files():
    """Every file that `watch` and the page are made of. A new one counts by itself."""
    page = (f for f in (store.ROOT / "page").iterdir() if f.suffix in (".py", ".html", ".css", ".js"))
    return sorted([*store.ROOT.glob("*.py"), *page])


def stamp():
    """Changes whenever one of them does."""
    return "-".join(str(f.stat().st_mtime_ns) for f in files())


def loads():
    """Whether they can be started: `autopilot.py` imports them all. A half-finished edit must not take anything down."""
    try:
        return subprocess.run([sys.executable, str(store.ROOT / "autopilot.py"), "--help"], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class Changes:
    def __init__(self):
        self.started = self.before = stamp()
        self.tried = None, False  # the last ones tried, and whether they can be started

    def ready(self):
        """Whether they changed since this program started, have settled, and can be started."""
        try:
            now = stamp()
            settled, self.before = now == self.before, now
            if not settled or now == self.started:
                return False
            if now != self.tried[0]:  # once each: `watch` asks all the time while a task runs
                self.tried = now, loads()
            return self.tried[1]
        except OSError:  # one was removed just now
            return False
