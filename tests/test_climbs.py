"""How close each session is to the brake, as the page shows it."""
import fcntl
import json
import time
from datetime import datetime, timedelta, timezone

from test_brake import Braking


class Climbing(Braking):
    """What the page is told of it agrees with the brake, and nothing of it holds the brake up."""

    def watching(self):
        lock = (self.home / "watch.lock").open("a")
        fcntl.flock(lock, fcntl.LOCK_EX)  # as `watch` does
        self.addCleanup(lock.close)

    def asked(self, before=""):
        return json.loads(self.python(f"import climbs; {before}print(json.dumps(climbs.answer(True)))"))

    def sessions(self, **options):
        return {s["session"]: s for s in self.asked(**options)["sessions"]}

    def happened(self, type, minutes, **more):
        """A line in the ledger from so many minutes ago."""
        at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": type, **more, "at": at.isoformat(timespec="seconds")}) + "\n")

    def claim(self, minutes, session="s", **more):
        self.happened("claim", minutes, **{"task": "one-t", "repo": "one", "session": session, "run": "n", "branch": "b", "model": "opus", "effort": "low", **more})

    def ended_as(self, status, minutes, session="s", **more):
        self.happened("result", minutes, **{"task": "one-t", "repo": "one", "session": session, "status": status, "error": None, "branch": "b", "pr": None, "report": None, **more})

    def its_own(self, since=0):
        """What the brake of the worker itself says of it."""
        return json.loads(self.python(f"import store, time; w = brake.Worker(store.load_config(), 's', {since}); w.looked = -1e9; w.look(); print(w.meter.used('s', w.since)[0])"))

    def highest(self, session, ago=3600, to=0, now=None):
        """The highest point of its line between so many seconds ago, and the last of them. `now` is when the test began, where a slow one would miss."""
        now = (now or time.time()) * 1000
        found = [v for at, v in session["points"] if now - ago * 1000 <= at <= now - to * 1000 and v is not None]
        return max(found, default=None)

    def test_a_task_shows_what_its_own_brake_counts(self):
        self.claim(30)
        self.spend("p/s.jsonl", 3, minutes=2)
        self.spend("p/s/subagents/agent-1.jsonl", 9, minutes=3)
        self.spend("p/s/subagents/agent-2.jsonl", 4, minutes=4)
        said = self.asked()
        s, = said["sessions"]
        self.assertEqual((said["limit"], said["close"]), (20, 12))
        self.assertEqual((s["name"], s["task"], s["used"], s["agents"], s["helped"], s["stopped"], s["lately"]), ("T", "one-t", 16, 2, 13, None, True))
        self.assertEqual((self.its_own(), s["points"][-1][1]), (16, 16))
        self.spend("p/t.jsonl", 1, more=json.dumps({"type": "user", "cwd": "/a/blog", "message": {"content": "a secret"}}) + "\n")
        self.watching()
        self.assertNotIn("secret", json.dumps(self.asked()))  # the answer says nothing of what was said
        self.limit(stop_at_dollars_per_10_minutes=30)  # what is said of the limit follows the setting
        said = self.asked()
        self.assertEqual((said["limit"], said["close"]), (30, 18))
        # Dollars are rounded down.
        self.assertEqual(self.python("print([brake.spending(d, 0)[:13] for d in (19.9, 20.0, 19.9999999999, 31.99)])"), "['it used $19 o', 'it used $20 o', 'it used $20 o', 'it used $31 o']")

    def test_what_is_over_ten_minutes_old_is_only_in_the_line(self):
        self.watching()
        self.spend("p/s.jsonl", 16, minutes=11)
        self.spend("p/late.jsonl", 9, minutes=50)
        self.spend("p/late.jsonl", 18, minutes=5)
        self.spend("p/gone.jsonl", 5, minutes=63)
        found = self.sessions()
        self.assertEqual((found["s"]["used"], found["s"]["lately"], self.highest(found["s"])), (0, False, 16))
        self.assertEqual((found["late"]["used"], self.highest(found["late"])), (18, 18))
        self.assertNotIn("gone", found)
        first = found["late"]["points"][0][0]
        self.assertLess(abs(time.time() * 1000 - 50 * 60000 - first), 20000)  # there is no line from before it began

    def test_a_paused_task_that_went_on_counts_from_its_beginning(self):
        self.claim(20)
        self.spend("p/s.jsonl", 9, minutes=6)
        self.ended_as("paused", 5, seconds=900)
        self.assertEqual(self.sessions()["s"]["used"], 0)
        self.claim(2)
        self.spend("p/s.jsonl", 5, minutes=1)
        self.assertEqual((self.sessions()["s"]["used"], self.its_own()), (14, 14))

    def test_changes_sent_to_it_begin_anew_and_the_line_keeps_what_was_before(self):
        self.claim(40)
        self.spend("p/s.jsonl", 18, minutes=2)
        self.ended_as("done", 1.5)
        self.happened("changes", 1.2, task="one-t", session="s", round=1, changes=[{"decision": 1, "what": "a", "want": "b"}])
        self.claim(1, round=1)
        s = self.sessions()["s"]
        self.assertEqual((s["used"], self.highest(s), s["points"][-1][1]), (0, 18, 0))
        self.spend("p/s.jsonl", 3, minutes=.5)
        self.ended_as("paused", .4, round=1, seconds=60)
        self.claim(.2, round=1)
        s = self.sessions()["s"]
        self.assertEqual((s["used"], s["task"]), (3, "one-t"))

    def test_a_session_of_the_owner_that_is_stopped_and_goes_on(self):
        self.connect()
        self.watching()
        self.spend("p/quiet.jsonl", 3)
        self.spend("p/s.jsonl", 1, more=json.dumps({"type": "custom-title", "customTitle": "Big idea"}) + "\n", minutes=1)
        self.spend("p/s/subagents/agent-1.jsonl", 20, minutes=.5)
        self.python("brake.Others(lambda *said: None).look()")
        line, = self.ledger("brake")
        self.assertEqual((line["what"], line["session"], line["title"], line["dollars"], line["agents"], line["helped"]), ("stopped", "s", "Big idea", 21, 1, 20))
        first = self.asked()["sessions"][0]
        self.assertEqual((first["session"], first["name"], first["used"], first["helped"], first["task"]), ("s", "Big idea", 21, 20, None))
        self.assertEqual([first["stops"][0][1], first["points"][-1][1]], [21, None])
        self.assertEqual(first["stops"][0][0], first["stopped"])
        self.python("brake.let_go('s')")
        self.assertEqual([e["forgotten"] for e in self.ledger("let_go")], [False])
        self.spend("p/s.jsonl", 2)
        s = self.sessions()["s"]
        own = self.python("o = brake.Others(print); o.meter.look(); print(o.meter.used('s', o.since()['s'])[0])")
        self.assertEqual((s["used"], s["stopped"], self.highest(s), [d for _, d in s["stops"]], float(own)), (2, None, 21, [21], 2))

    def test_a_task_that_was_stopped_shows_where(self):
        self.claim(30)
        self.spend("p/s.jsonl", 12, minutes=12.9)
        self.spend("p/s.jsonl", 9, minutes=3.2)
        self.ended_as("runaway", 2.9)  # the first is over ten minutes old by the time its result is there
        s = self.sessions()["s"]
        self.assertEqual((s["used"], s["lately"], [d for _, d in s["stops"]], s["points"][-1][1]), (21, True, [21], None))
        self.assertEqual(s["stops"][0][0], s["stopped"])

    def test_a_full_disk_does_not_end_the_brake(self):
        """The log that says so is on the same disk."""
        for name in "ab":
            self.spend(f"p/{name}.jsonl", 21)
        said = self.python("""import store
told, looks = [], []
class Full:
    def write(self, text): raise OSError('full')
    flush = write
def fails(event): raise OSError('full')
def sleep(seconds):
    looks.append(len(told))
    brake.Others.look = lambda self: fails(None)
    if len(looks) == 2: raise KeyboardInterrupt
store.append, brake.time.sleep, out = fails, sleep, sys.stdout
sys.stdout = sys.stderr = Full()
try: brake.keep_looking(lambda title, text: told.append(title))
except KeyboardInterrupt: pass
sys.stdout, sys.stderr = out, sys.__stderr__
print(looks)""")
        self.assertEqual(said, "[2, 2]")
        # Only the ledger: the stop and letting it go on still work.
        self.connect()
        said = self.python("import store\ndef fails(event): raise OSError('full')\nstore.append = fails; told = []; o = brake.Others(lambda title, text: told.append(title)); o.look(); print(len(told), brake.let_go('a'))")
        self.assertEqual((said, self.stopped()), ("2 ['A session']", ["b"]))
