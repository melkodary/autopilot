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

    def test_the_limit_follows_the_setting(self):
        self.limit(stop_at_dollars_per_10_minutes=30)
        said = self.asked()
        self.assertEqual((said["limit"], said["close"]), (30, 18))

    def test_dollars_are_rounded_down(self):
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

    def test_the_first_point_counts_the_ten_minutes_before_it(self):
        self.watching()
        self.spend("p/s.jsonl", 6, minutes=65)
        self.spend("p/s.jsonl", 1, minutes=20)
        self.assertEqual(self.sessions()["s"]["points"][0][1], 6)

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

    def test_the_line_keeps_the_climb_and_the_cross_after_it_went_on(self):
        self.watching()
        now = time.time()
        self.spend("p/s.jsonl", 21, minutes=26)
        self.spend("p/s.jsonl", 7, minutes=24)  # by a subagent that was still ending
        self.spend("p/s.jsonl", 2, minutes=19)
        self.happened("brake", 25, session="s", title="S", what="stopped", moment=now - 1500, dollars=21, agents=0, helped=0)
        self.happened("let_go", 20, session="s", title="S", forgotten=False, moment=now - 1200)
        self.happened("brake", 1, session="s", title="S", what="uses a lot", dollars=21, agents=0, helped=0)  # no stop, and no start
        s = self.sessions()["s"]
        self.assertEqual([d for _, d in s["stops"]], [21])
        self.assertEqual((self.highest(s, 1700, 1490), self.highest(s, 1490, 1210), self.highest(s, 1190)), (21, None, 2))

    def test_one_that_is_left_stays_as_it_was_and_has_no_line(self):
        self.watching()
        self.python("s = brake.stop('s', 'S', 'x', dollars=21.0, agents=2, helped=3.0); f = brake.store.STOPPED / 's'; f.write_text(json.dumps(json.loads(f.read_text()) | {'at': s - 7200}))")
        self.python("brake.stop('old', 'Old', 'it used $25')")
        self.spend("p/t.jsonl", 1)
        found = self.sessions()
        self.assertEqual((found["s"]["used"], found["s"]["lately"], found["s"]["points"], found["s"]["stops"]), (21, True, [], []))
        self.assertEqual((found["old"]["used"], found["old"]["name"], found["old"]["lately"], bool(found["old"]["stopped"])), (None, "Old", True, True))
        self.assertEqual(found["t"]["used"], 1)

    def test_a_task_that_was_stopped_shows_where(self):
        self.claim(30)
        self.spend("p/s.jsonl", 12, minutes=12.9)
        self.spend("p/s.jsonl", 9, minutes=3.2)
        self.ended_as("runaway", 2.9)  # the first is over ten minutes old by the time its result is there
        s = self.sessions()["s"]
        self.assertEqual((s["used"], s["lately"], [d for _, d in s["stops"]], s["points"][-1][1]), (21, True, [21], None))
        self.assertEqual(s["stops"][0][0], s["stopped"])

    def test_a_stopped_task_that_the_owner_goes_on_with_has_a_line_again(self):
        self.watching()
        self.claim(40)
        self.spend("p/s.jsonl", 21, minutes=30.2)
        self.ended_as("runaway", 30)
        self.spend("p/s.jsonl", 6, minutes=5)
        s = self.sessions()["s"]
        self.assertEqual((s["used"], s["task"], s["stopped"], [d for _, d in s["stops"]]), (6, None, None, [21]))
        self.assertEqual((self.highest(s, 1700, 330), self.highest(s, 280, 60)), (None, 6))

    def test_a_stop_while_a_task_was_paused_is_no_start_once_it_goes_on(self):
        now = time.time()
        self.claim(20)
        self.spend("p/s.jsonl", 9, minutes=8)
        self.ended_as("paused", 7, seconds=700)
        self.happened("brake", 5, session="s", title="S", what="stopped", moment=now - 300, dollars=21, agents=0, helped=0)
        self.happened("let_go", 4, session="s", title="S", forgotten=False, moment=now - 240)
        self.claim(2)
        self.spend("p/s.jsonl", 5, minutes=1)
        s = self.sessions()["s"]
        self.assertEqual((s["used"], self.its_own()), (14, 14))
        self.assertEqual((self.highest(s, 290, 245, now), self.highest(s, 50)), (None, 14))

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

    def test_a_ledger_that_cannot_be_written_holds_nothing_up(self):
        self.connect()
        for name in "ab":
            self.spend(f"p/{name}.jsonl", 21)
        said = self.python("import store\ndef fails(event): raise OSError('full')\nstore.append = fails; told = []; o = brake.Others(lambda title, text: told.append(title)); o.look(); print(len(told), brake.let_go('a'))")
        self.assertEqual((said, self.stopped()), ("2 ['A session']", ["b"]))

    def test_one_that_is_forgotten_is_written_down_as_that(self):
        self.python("brake.stop('old', 'Old', 'x'); f = brake.store.STOPPED / 'old'; f.write_text(json.dumps(json.loads(f.read_text()) | {'at': 1})); brake.Others(print).look()")
        self.assertEqual([(e["session"], e["forgotten"]) for e in self.ledger("let_go")], [("old", True)])

    def test_while_autopilot_does_not_run_only_tasks_and_stopped_ones_are_listed(self):
        self.claim(30)
        for name in ("s", "mine", "held"):
            self.spend(f"p/{name}.jsonl", 2)
        self.python("brake.stop('held', 'Held', 'x', dollars=20.5, agents=0, helped=0)")
        said = self.asked()
        self.assertEqual(([s["session"] for s in said["sessions"]], said["watching"], said["hook"]), (["held", "s"], False, False))
        self.watching()
        self.python("import store; store.set_controls(held=True)")
        self.connect()
        said = self.asked()
        self.assertEqual(({s["session"] for s in said["sessions"]}, said["watching"], said["hook"]), ({"held", "s", "mine"}, True, True))

    def test_a_workers_session_that_the_owner_went_on_with_is_theirs(self):
        self.watching()
        self.claim(30)
        self.ended_as("done", 5)
        self.spend("p/s.jsonl", 4, minutes=6)
        self.assertEqual(self.sessions()["s"]["task"], "one-t")
        self.spend("p/s.jsonl", 2, minutes=1)
        self.assertEqual((self.sessions()["s"]["task"], self.sessions()["s"]["used"]), (None, 2))

    def test_one_that_answers_a_question_is_not_listed_and_a_fork_counts_once(self):
        self.watching()
        self.spend("p/first.jsonl", 5, id="a")
        time.sleep(1.1)
        self.spend("p/fork.jsonl", 5, id="a")
        self.spend("p/fork.jsonl", 1)
        self.spend("p/copy.jsonl", 1)
        self.happened("copy", 1, task="one-t", session="s", copy="copy")
        self.assertEqual({id: s["used"] for id, s in self.sessions().items()}, {"first": 5, "fork": 1})

    def test_a_name_is_kept_and_only_what_is_new_is_read(self):
        self.spend("p/s.jsonl", 1, more='{"cwd": "/a/blog"}\n{broken "cwd"\n')
        file = self.dir / "transcripts/p/s.jsonl"
        said = self.python(f"t = agent.of(); called = lambda s: brake.called(*t.title(s)); a = called('s'); n = t.titles['s'][1]; f = open({str(file)!r}, 'a'); f.write('{{\"type\": \"custom-title\", \"customTitle\": '); f.flush(); "
                           "b = called('s'); m = t.titles['s'][1]; f.write('\"New\"}\\n'); f.flush(); print([a, n == m, b, called('s'), called('none')])")
        self.assertEqual(said, "['A session in blog', True, 'A session in blog', 'New', 'A session']")

    def test_several_can_ask_at_once(self):
        self.watching()
        for n in range(5):
            self.spend(f"p/{n}.jsonl", n + 1)
        said = self.python("import climbs; from concurrent.futures import ThreadPoolExecutor as T\nwith T(8) as t: a = list(t.map(climbs.answer, [True] * 16))\nprint([len(x['sessions']) for x in a] == [5] * 16)")
        self.assertEqual(said, "True")

    def test_the_answer_says_nothing_of_what_was_said(self):
        self.watching()
        self.spend("p/s.jsonl", 1, more=json.dumps({"type": "user", "cwd": "/a/blog", "message": {"content": "a secret"}}) + "\n")
        self.assertNotIn("secret", json.dumps(self.asked()))
