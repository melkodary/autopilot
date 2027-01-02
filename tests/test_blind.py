"""The brake when it can't see: a worker whose use can't be read is stopped. And the owner's own prices."""
import json
import time

from base import Base
from test_brake import Braking
from test_pausing import Pauses

WHY = "can't read how much it uses"


class CantSee(Pauses):
    python = Braking.python

    def setUp(self):
        super().setUp()
        self.env["AUTOPILOT_BLIND"] = "1"

    def spends(self, *runs):
        """What each run writes to its session, as the stand-in has it. Opus 5.6 costs $20 per million tokens written."""
        (self.home / "spends").write_text(json.dumps(runs))

    def test_a_worker_that_writes_nothing_readable_is_stopped_and_fails(self):
        for spends in ((), ({},), ({"lead": 0},)):  # no file at all, one without a request, and a request without tokens
            with self.subTest(spends):
                self.spends(*spends)
                (self.home / "finish").unlink(missing_ok=True)
                before = len(self.ledger("claim")) if (self.home / "ledger.jsonl").exists() else 0
                ran = self.run_again()
                ran.communicate(timeout=50)
                result = self.ledger()[before]
                self.assertEqual(result["status"], "failed")
                self.assertIn(WHY, result["error"])
                self.assertFalse(self.alive())
                self.call("go-on")
                self.call("retry", "t")

    def test_one_readable_request_is_enough_for_the_rest_of_the_run(self):
        self.add("u")
        for name, spends in (("t", {"lead": .00002}), ("u", {"agents": {"Look": .00002}})):  # one token
            with self.subTest(spends):
                self.spends(spends)
                ran = self.start("run", name)
                self.addCleanup(ran.communicate)
                self.wait_for(f"working-{name}")
                time.sleep(2.5)
                self.assertTrue(self.alive())
                (self.home / f"finish-{name}").touch()
                ran.communicate(timeout=50)
                self.assertEqual(self.ledger()[-1]["status"], "done")

    def paused(self):
        """Paused at a step, with a readable request from before that."""
        self.spends({"lead": .1})
        self.pause()
        self.watchers[-1].kill()
        self.watchers[-1].wait()

    def again(self):
        """(when it went on, the process)"""
        ran, before = self.run_again(), len(self.ledger("claim"))
        self.until(lambda: len(self.ledger("claim")) > before, "it goes on")
        return time.time(), ran

    def test_one_that_goes_on_with_a_step_has_three_times_as_long(self):
        self.paused()
        at, ran = self.again()
        time.sleep(max(0, at + 2 - time.time()))
        self.assertTrue(self.alive())
        self.assertEqual(len(self.ledger()), 1)
        ran.communicate(timeout=50)
        self.assertGreater(time.time() - at, 2.8)
        self.assertEqual(self.ledger()[-1]["status"], "failed")
        self.assertIn(WHY, self.ledger()[-1]["error"])

    def test_one_that_was_cut_off_gets_a_word_and_no_longer(self):
        self.paused()
        self.fake("error:You've hit your session limit")
        self.run_again().communicate(timeout=50)
        self.fake("steps")
        at, ran = self.again()
        self.until(lambda: len(self.ledger()) == 3, "the stop")
        self.assertLess(time.time() - at, 2.8)
        ran.communicate(timeout=50)
        self.assertEqual(self.ledger()[-1]["status"], "failed")

    def test_a_request_without_an_id_of_its_own_is_not_readable_and_spoils_no_other(self):
        at = "2027-01-01T00:00:00+00:00"
        file = self.dir / "transcripts/p/s.jsonl"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("".join(json.dumps({"type": "assistant", "timestamp": at, "message": {"id": id, "model": "claude-opus-5-6", "usage": {"output_tokens": 50000}}}) + "\n"
                                for id in ("a", None, "", ["x"], "b")))
        self.assertEqual(self.python("m = brake.Meter(float('inf')); m.look(); print(m.used('s')[0], len(m.requests))"), "2.0 2")

    def test_an_error_while_it_looks_counts_as_not_seeing(self):
        said = self.python("""import store
w = brake.Worker(store.load_config(), 's')
def fails(sessions): raise OSError('no')
w.meter.look = fails
first = w.look()
w.looked, w.works_since = -1e9, w.works_since - 1
second = w.look()
w.readable, w.looked = True, -1e9
print(first, isinstance(second, brake.Blind), w.look())""")
        self.assertEqual(said, "None True None")


class Prices(Base):
    spend, python = Braking.spend, Braking.python

    def cost(self, prices, model="corp/big-one", output=1_000_000):
        self.config["prices"] = prices
        self.save_config()
        return float(self.python(f"import store; print(brake.cost(agent.Request('r', 's', '', None, {model!r}, 0, 0, 0, 0, {output}), store.load_config().get('prices')))"))

    def test_the_owners_own_come_first_and_a_slip_is_passed_over(self):
        self.assertEqual(self.cost({"corp/big-one": [1, 1, 1, 1, 1]}), 1)
        for slip in ([1, 1], "cheap", [1, 1, 1, 1, 0], [1, 1, 1, 1, -1], [1, 1, 1, 1, True], None, float("inf"), [1, 1, 1, 1, float("nan")]):
            self.assertEqual(self.cost({"corp/big-one": slip}), 50, slip)
        for slip in ([1], "cheap", None, {"": [1, 1, 1, 1, 1]}):
            self.assertEqual(self.cost(slip), 50, slip)
        self.assertEqual(self.cost({"big": [1, 1, 1, 1, 2], "corp/big-one": [1, 1, 1, 1, 1]}), 2)  # the first one that fits
        self.assertEqual(self.cost({"opus": [1, 1, 1, 1, 1]}, "claude-haiku-5-5"), .5)
        self.assertEqual(self.cost({"haiku-5": [1, 1, 1, 1, 3]}, "claude-haiku-5-5"), 3)  # a short prompt doesn't change the owner's own

    def test_they_hold_for_the_brake_and_what_was_read_already(self):
        self.spend("p/s.jsonl", 3, model="corp/big-one")  # 75,000 tokens
        said = self.python("""import store
m = brake.Meter(); m.look(); a = m.used('s')[0]
config = json.loads((store.LOCAL / 'config.json').read_text()) | {'prices': {'corp/big-one': [4, 4, 4, 4, 4]}}
(store.LOCAL / 'config.json').write_text(json.dumps(config))
m.look(); w = brake.Worker(store.load_config(), 's'); w.look()
print(a, m.used('s')[0], w.meter.used('s')[0])""")
        self.assertEqual(said, "3.75 0.3 0.3")
