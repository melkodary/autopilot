"""Pauses a running worker while the owner needs their Claude plan.

`autopilot.py work` looks here while its worker runs, so this holds for every worker, also one of
"Run now" or of the nightly run, and whether or not `watch` is there. When it is time, it writes a file
that agents/guard.py sees at the worker's next step. The same session goes on later, as the next
task that `work` picks. One that the owner paused waits until they run it.
"""
import os
import sys
import time
from datetime import datetime

import always
import autopilot as ap
import brake
import usage

CHECK = float(os.environ.get("AUTOPILOT_CHECK", 300))  # seconds between readings of the usage
MARKS = (("five_hour", "5-hour limit", "pause_at_5_hour_percent", "stop_at_5_hour_percent"),
         ("weekly", "weekly limit", "pause_at_weekly_percent", "stop_at_weekly_percent"))


class Pause:
    def __init__(self, config, session, by_hand):
        self.limits, self.file, self.asked = config["limits"], ap.PAUSES / session, ap.asked(session)
        # One run by hand is meant to run while the owner works.
        self.gives_way = config["features"]["pause_when_back"] and not by_hand
        self.brake = brake.Worker(config, session)
        self.checked, self.unread = time.monotonic(), 0
        self.full = self.fast = None  # why usage says to pause: a mark, or the rate while the owner works
        self.why = None  # the last reason, also once it is gone: the worker may have paused by then
        self.clear()

    def over(self):
        self.file.unlink(missing_ok=True)

    def clear(self):
        """Not from look(): the owner may just be pressing the button."""
        self.over()
        self.asked.unlink(missing_ok=True)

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
        if time.monotonic() - self.checked >= CHECK:
            self.check()
            self.checked = time.monotonic()
        return ap.BY_OWNER if self.asked.exists() else self.full or self.fast

    def check(self):
        self.fast, found = None, usage.live(datetime.now().astimezone())
        self.unread = 0 if found else self.unread + 1
        if not found:
            if self.unread > 1:
                self.full = "your usage can't be read"
            return
        # Never under the mark for starting, or it would start and pause in turns.
        over = [f"the {name} is {found[key][0]:g}% used" for key, name, pause, start in MARKS
                if found[key][0] >= max(self.limits[pause], self.limits[start])]
        self.full = over[0] if over else None
        if usage.runs_out(found, usage.save(found)) and self.gives_way and self.owner_active():
            self.fast = "you're working, and at the last hour's rate the 5-hour limit would run out before it resets"

    def owner_active(self):
        try:
            return always.owner_active(self.limits["owner_away_minutes"])
        except OSError:  # it can't be told, so they may be
            return True
