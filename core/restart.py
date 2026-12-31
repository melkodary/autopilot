"""Notices that autopilot's own files changed, so that what keeps running can start again with them."""
import subprocess
import sys
import time

import store


def files():
    """Every file that `watch` and the page are made of. A new one counts by itself."""
    page = (f for f in (store.ROOT / "page").iterdir() if f.suffix in (".py", ".html", ".css", ".js", ".svg"))
    return sorted(f for f in [store.ROOT / "autopilot.py", *(store.ROOT / "core").glob("*.py"), *page] if not f.name.startswith("."))  # an editor's own files


def stamp():
    """Changes whenever one of them does."""
    return "-".join(str(f.stat().st_mtime_ns) for f in files())


def loads():
    """Whether they can all be imported. A half-finished edit must not take anything down."""
    code = f"import sys; sys.path[:0] = {[str(store.ROOT / folder) for folder in ('', 'core', 'page')]}; import {', '.join(f.stem for f in files() if f.suffix == '.py')}"
    try:
        return subprocess.run([sys.executable, "-c", code], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


AGAIN = 60  # seconds until files that could not be started are tried again: the Mac may just have been busy


class Changes:
    def __init__(self):
        self.started = self.before = stamp()
        self.tried = None, False, 0  # the last ones tried, whether they can be started, and when

    def ready(self):
        """Whether they changed since this program started, have settled, and can be started."""
        try:
            now = stamp()
            settled, self.before = now == self.before, now
            if not settled or now == self.started:
                return False
            before, fine, at = self.tried
            if now != before or not fine and time.monotonic() - at > AGAIN:  # `watch` asks all the time while a task runs
                self.tried = now, loads(), time.monotonic()
            return self.tried[1]
        except OSError:  # one was removed just now
            return False
