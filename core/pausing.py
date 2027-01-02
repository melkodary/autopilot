"""Pauses a running worker while the owner needs their Claude plan.

`autopilot.py work` looks here while its worker runs, so this holds for every worker, also one of
"Run now", and whether or not `watch` is there. When it is time, it writes a file
that agents/guard.py sees at the worker's next step. The same session goes on later, as the next
task that `work` picks. One that the owner paused waits until they run it.
"""
import os
import sys
import time
from datetime import datetime

import store
import brake
import owner
import usage

CHECK = float(os.environ.get("AUTOPILOT_CHECK", 300))  # seconds between readings of the usage
SOON = min(CHECK, 60)  # and after one that failed
OLD = 1800  # seconds, after which the last reading says too little to go on without a new one
CLOSE = 10  # percent under a mark from which on a worker doesn't go on without a new reading
MARKS = (("five_hour", "5-hour limit", "pause_at_5_hour_percent", "stop_at_5_hour_percent"),
         ("weekly", "weekly limit", "pause_at_weekly_percent", "stop_at_weekly_percent"))


def over(limits, used):
    """Why to pause at this usage, {limit: percent}, or None. Never under the mark for starting, or a task would start
    and pause in turns."""
    return next((f"the {name} is {used[key]:g}% used" for key, name, pause, start in MARKS if used[key] >= max(limits[pause], limits[start])), None)


class Pause:
    def __init__(self, config, session, by_hand, since=0):
        self.follows = usage.followed(config)  # as it was when the task started, like the limits
        self.limits, self.file, self.asked = config["limits"], store.PAUSES / session, store.asked(session)
        self.now = store.stop_now(session)  # "Stop now", which worker.py looks for itself
        # One run by hand is meant to run while the owner works.
        self.gives_way = config["features"]["pause_when_back"] and not by_hand
        self.brake = brake.Worker(config, session, since)
        self.checked, self.wait, self.unread = time.monotonic(), CHECK, 0
        self.full = self.fast = None  # why usage says to pause: a mark, or the rate while the owner works
        self.why = None  # the last reason, also once it is gone: the worker may have paused by then
        self.clear()

    def over(self):
        self.file.unlink(missing_ok=True)

    def clear(self):
        """Not from look(): the owner may just be pressing the button."""
        self.over()
        self.asked.unlink(missing_ok=True)
        self.now.unlink(missing_ok=True)

    def look(self):
        """Asks the worker to pause, or takes that back. A mistake here must not cost the worker its work."""
        try:
            why = self.reason()
            if not why:
                self.over()
            elif why != self.why or not self.file.exists():
                self.why = why
                self.file.parent.mkdir(exist_ok=True)
                self.file.write_text(why)
        except Exception as err:  # a file that is being written, a full disk: the next look is soon
            print(f"can't tell whether to pause: {err!r}", file=sys.stderr)

    def reason(self):
        if time.monotonic() - self.checked >= self.wait:
            self.check()
            self.checked = time.monotonic()
        return store.BY_OWNER if self.asked.exists() else self.full or self.fast

    def check(self, read=None):
        """Reads the usage, or takes what `usage.reading` gave just now."""
        if not self.follows:
            return
        began, found = read or usage.reading()
        self.fast = None
        self.wait = CHECK if found else SOON
        self.unread = 0 if found else self.unread + 1
        if not found:
            if self.unread > 2 and self.blind():  # one or two that fail may be chance
                self.full = "your usage can't be read"
            return
        self.full = over(self.limits, {key: used for key, (used, _) in found.items()})
        if usage.runs_out(found, usage.save(found, began)) and self.gives_way and self.owner_active():
            self.fast = "you're working, and at the last hour's rate the 5-hour limit would run out before it resets"

    def blind(self):
        """Whether the last reading is too old, or too near a mark, to go on without a new one."""
        saved = usage.last_saved()
        if not saved or time.time() - datetime.fromisoformat(saved["at"]).timestamp() > OLD:
            return True
        return any(saved["usage"][key] >= max(self.limits[pause], self.limits[start]) - CLOSE for key, _, pause, start in MARKS)

    def owner_active(self):
        try:
            return owner.active(self.limits["owner_away_minutes"])
        except OSError:  # it can't be told, so they may be
            return True
