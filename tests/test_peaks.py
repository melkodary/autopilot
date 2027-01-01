"""The brake in the last 30 days, as Statistics shows it."""
import json
import time

from base import Base
from test_brake import Braking
from test_climbs import Climbing


class Peaks(Base):
    """Only what a session used, and what was stopped. Each call of `asked` is a server that just started."""
    spend, python = Braking.spend, Braking.python
    happened, claim, ended_as = Climbing.happened, Climbing.claim, Climbing.ended_as

    def asked(self, before=""):
        return json.loads(self.python(f"import peaks, transcript; {before}peaks.read(); print(json.dumps(peaks.answer()))"))

    def sessions(self, **options):
        return {s["session"]: s for s in self.asked(**options)["sessions"]}

    def dots(self):
        return {id: s["used"] for id, s in self.sessions().items()}

    def test_only_the_last_30_days_have_a_dot(self):
        self.spend("p/new.jsonl", 3, minutes=29 * 1440)
        self.spend("p/old.jsonl", 3, minutes=31 * 1440)
        said = self.asked()
        self.assertEqual([s["session"] for s in said["sessions"]], ["new"])
        self.assertEqual((said["days"], said["limit"], said["reading"], said["failed"]), (30, 20, False, False))

    def test_a_kept_dot_goes_after_30_days(self):
        self.spend("p/s.jsonl", 3)
        self.asked()
        kept = json.loads((self.home / "peaks.json").read_text())
        kept["s"]["at"] -= 31 * 86400
        kept["gone"] = kept["s"]
        (self.home / "peaks.json").write_text(json.dumps(kept))
        self.assertEqual(self.dots(), {"s": 3})
        self.assertEqual(list(json.loads((self.home / "peaks.json").read_text())), ["s"])

    def test_the_dot_is_at_the_highest_ten_minutes(self):
        self.spend("p/s.jsonl", 4, minutes=200)
        self.spend("p/s.jsonl", 6, minutes=100)
        self.spend("p/s/subagents/agent-1.jsonl", 3, minutes=96)
        s = self.sessions()["s"]
        self.assertEqual((s["used"], s["agents"], s["name"], s["task"], s["stopped"]), (9, 1, "A session", None, False))
        self.assertLess(abs(time.time() - 96 * 60 - s["at"] / 1000), 30)

    def test_only_what_is_new_is_read(self):
        self.spend("p/s.jsonl", 2, minutes=3)
        self.spend("p/s.jsonl", 2, minutes=2)
        said = self.python("""import peaks, transcript
peaks.look()
read, new = [], transcript.Reader.new
def counted(self, path, begin):
    found = new(self, path, begin)
    read.extend(found[0])
    return found
transcript.Reader.new = counted
path = brake.owner.TRANSCRIPTS / 'p/s.jsonl'
path.write_text(path.read_text() + path.read_text().splitlines()[-1] + '\\n')
peaks.look()
print(len(read), peaks.current['s']['used'])""")
        self.assertEqual(said, "1 4.0")

    def test_a_kept_dot_stays_when_the_file_is_gone(self):
        self.spend("p/s.jsonl", 5, more=json.dumps({"type": "custom-title", "customTitle": "Big idea"}) + "\n")
        self.asked()
        (self.dir / "transcripts/p/s.jsonl").unlink()
        s = self.sessions()["s"]
        self.assertEqual((s["used"], s["name"]), (5, "Big idea"))
        self.assertEqual(self.dots(), {"s": 5})

    def test_a_lost_file_is_made_again(self):
        self.spend("p/s.jsonl", 5)
        self.asked()
        (self.home / "peaks.json").write_text("{broken")
        self.assertEqual(self.dots(), {"s": 5})
        self.assertEqual(json.loads((self.home / "peaks.json").read_text())["s"]["used"], 5)

    def test_a_fork_is_not_charged_for_what_it_copied(self):
        self.spend("p/first.jsonl", 18, minutes=60, id="a")
        time.sleep(1.1)  # the first one is the older file
        self.spend("p/fork.jsonl", 18, minutes=60, id="a")
        self.spend("p/fork.jsonl", 2, minutes=30)
        self.assertEqual(self.dots(), {"first": 18, "fork": 2})
        self.spend("p/fork.jsonl", 1, minutes=0)
        self.assertEqual(self.dots(), {"first": 18, "fork": 2})
        (self.dir / "transcripts/p/first.jsonl").unlink()
        self.assertEqual(self.dots(), {"first": 18, "fork": 2})

    def test_a_kept_dot_goes_up(self):
        self.spend("p/s.jsonl", 5, minutes=2)
        self.asked()
        time.sleep(.05)
        self.spend("p/s.jsonl", 4)
        self.assertEqual(self.dots(), {"s": 9})

    def test_a_request_that_was_not_written_to_the_end_counts_for_more_later(self):
        self.spend("p/s.jsonl", 1, id="a")
        self.asked()
        self.spend("p/s.jsonl", 9, id="a")
        self.assertEqual(self.dots(), {"s": 9})

    def test_a_kept_name_counts_for_more_than_the_folder(self):
        self.spend("p/s.jsonl", 5, more=json.dumps({"type": "custom-title", "customTitle": "Big idea"}) + "\n")
        self.asked()
        (self.dir / "transcripts/p/s.jsonl").write_text(json.dumps({"type": "user", "cwd": "/a/blog"}) + "\n")
        self.spend("p/s.jsonl", 1)
        self.assertEqual(self.sessions()["s"]["name"], "Big idea")

    def test_what_the_owner_used_after_a_run_is_theirs(self):
        self.claim(40)
        self.spend("p/s.jsonl", 2, minutes=35)
        self.ended_as("done", 30)
        self.assertEqual(self.sessions()["s"]["task"], "one-t")
        self.spend("p/s.jsonl", 8, minutes=1)
        self.assertIsNone(self.sessions()["s"]["task"])

    def test_a_follow_up_that_was_stopped_waits_for_the_owner(self):
        self.claim(40)
        self.ended_as("done", 30)
        self.happened("changes", 20, task="one-t", session="s", round=1, changes=[{"decision": 1, "what": "a", "want": "b"}])
        self.claim(19, round=1)
        self.spend("p/s.jsonl", 21, minutes=12)
        self.ended_as("runaway", 10, round=1)
        self.assertEqual(self.sessions()["s"]["then"], "Waits for you")

    def test_what_was_used_before_changes_were_sent_counts_alone(self):
        self.claim(40)
        self.spend("p/s.jsonl", 18, minutes=5)
        self.ended_as("done", 4)
        self.happened("changes", 3, task="one-t", session="s", round=1, changes=[{"decision": 1, "what": "a", "want": "b"}])
        self.claim(2, round=1)
        self.spend("p/s.jsonl", 10, minutes=1)
        s = self.sessions()["s"]
        self.assertEqual((s["used"], s["task"], s["name"]), (18, "one-t", "T"))

    def stopped_session(self):
        self.spend("p/s.jsonl", 21, minutes=30, more=json.dumps({"type": "custom-title", "customTitle": "Big idea"}) + "\n")
        self.python("s = brake.time.time; brake.time.time = lambda: s() - 1700; at = brake.stop('s', 'Big idea', 'x', dollars=21.0, agents=0, helped=0.0); "
                    "brake.note('brake', 's', 'Big idea', what='stopped', moment=at, dollars=21.0, agents=0, helped=0.0); brake.note('brake', 's', 'Big idea', what='goes on', dollars=25.0)")

    def test_one_of_the_owners_that_was_stopped_has_a_cross_and_what_came_of_it(self):
        self.stopped_session()
        s = self.sessions()["s"]
        self.assertEqual((s["stopped"], s["then"], s["used"], s["task"], s["name"]), (True, "Waits for you", 21, None, "Big idea"))
        self.python("brake.let_go('s')")
        self.assertEqual(self.sessions()["s"]["then"], "You let it go on")

    def test_one_that_was_left_for_a_week_stays_as_it_was(self):
        self.stopped_session()
        self.python("brake.let_go('s', forgotten=True)")
        self.assertEqual(self.sessions()["s"]["then"], "Left as it was")

    def test_a_stop_without_a_transcript_is_still_there(self):
        self.python("brake.note('brake', 'gone', 'Docs', what='stopped', moment=brake.time.time() - 86400, dollars=31.0, agents=24)")
        s = self.sessions()["gone"]
        self.assertEqual((s["stopped"], s["used"], s["agents"], s["name"]), (True, 31, 24, "Docs"))

    def test_a_task_that_the_brake_stopped(self):
        (self.home / "queue").mkdir(exist_ok=True)
        (self.home / "queue/one-t.toml").write_text("")
        self.claim(30)
        self.spend("p/s.jsonl", 21, minutes=12)
        self.ended_as("runaway", 10)
        s = self.sessions()["s"]
        self.assertEqual((s["stopped"], s["then"], s["task"], s["used"]), (True, "Waits for you", "one-t", 21))
        (self.home / "queue/one-t.toml").unlink()
        self.assertEqual(self.sessions()["s"]["then"], "Left as it was")
        self.happened("retry", 5, task="one-t")
        self.assertEqual(self.sessions()["s"]["then"], "Tried again")

    def test_one_over_the_limit_that_was_never_stopped_is_not_counted_as_stopped(self):
        self.spend("p/s.jsonl", 25)
        s = self.sessions()["s"]
        self.assertEqual((s["used"], s["stopped"], s["then"]), (25, False, ""))

    def test_one_that_answers_a_question_has_no_dot(self):
        self.spend("p/s.jsonl", 5)
        self.spend("p/copy.jsonl", 1)
        self.happened("copy", 1, task="one-t", session="s", copy="copy")
        self.assertEqual(self.dots(), {"s": 5})

    def test_nine_in_ten_is_said_from_ten_sessions_on(self):
        for n in range(9):
            self.spend(f"p/{n}.jsonl", n + 1)
        self.assertIsNone(self.asked()["under"])
        self.spend("p/9.jsonl", 10)
        self.assertEqual(self.asked()["under"], 9)

    def test_the_first_answer_does_not_wait_for_the_reading(self):
        self.spend("p/s.jsonl", 5)
        said = self.python("""import peaks, threading
go = threading.Event()
look = peaks.meter.look
peaks.meter.look = lambda paths: (go.wait(20), look(paths))
first = peaks.answer()
go.set()
peaks.reading.join()
then = peaks.answer()
print(first['reading'], first['sessions'], then['reading'], [s['used'] for s in then['sessions']])""")
        self.assertEqual(said, "True [] False [5.0]")

    def test_the_answer_says_nothing_of_what_was_said(self):
        self.spend("p/s.jsonl", 1, more=json.dumps({"type": "user", "cwd": "/a/blog", "message": {"content": "a secret"}}) + "\n")
        said = json.dumps(self.asked())
        self.assertNotIn("secret", said)
        self.assertIn("A session in blog", said)
        self.assertNotIn("secret", (self.home / "peaks.json").read_text())
