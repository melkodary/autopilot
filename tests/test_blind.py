"""The brake when it can't see: a worker whose use can't be read is stopped. And the owner's own prices."""
import json
import time

from base import Base, PATHS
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
        self.spends({"lead": 0})  # a request without tokens
        self.run_again().communicate(timeout=50)
        result = self.ledger()[0]
        self.assertEqual(result["status"], "failed")
        self.assertIn(WHY, result["error"])
        self.assertFalse(self.alive())

    def test_one_readable_request_is_enough_for_the_rest_of_the_run(self):
        self.spends({"agents": {"Look": .00002}})  # one token, of a subagent
        ran = self.run_again()
        self.wait_for("working")
        time.sleep(1.8)  # well over the time it may work unseen
        self.assertTrue(self.alive())
        self.finish()
        ran.communicate(timeout=50)
        self.assertEqual(self.ledger()[-1]["status"], "done")

    def paused(self):
        """Paused at a step, with a readable request from before that."""
        self.spends({"lead": .1})
        self.pause()
        self.watchers[-1].kill()
        self.watchers[-1].wait()

    def patience(self):
        """Goes on with it until it is stopped. Returns how long it was given to work unseen, and how long it did, both timed in
        the worker's own script, so that a busy machine changes neither check."""
        code = (f"import sys; sys.path[:0] = {PATHS}; import time, brake, worker\n"
                "real = brake.Worker.look\n"
                "def look(self):\n"
                "    said = real(self)\n"
                "    if isinstance(said, brake.Blind): open(sys.argv[1], 'w').write(f'{self.patience} {time.monotonic() - self.works_since}')\n"
                "    return said\n"
                "brake.Worker.look = look; worker.run_now('t')")
        self.run_code(code, str(self.home / "patience"))
        self.assertEqual(self.ledger()[-1]["status"], "failed")
        self.assertIn(WHY, self.ledger()[-1]["error"])
        return map(float, (self.home / "patience").read_text().split())

    def test_one_that_goes_on_with_a_step_has_three_times_as_long(self):
        self.paused()
        patience, waited = self.patience()
        self.assertEqual(patience, 3)
        self.assertGreaterEqual(waited, 3)

    def test_one_that_was_cut_off_gets_a_word_and_no_longer(self):
        self.paused()
        self.fake("error:You've hit your session limit")
        self.run_again().communicate(timeout=50)
        self.fake("steps")
        patience, waited = self.patience()
        self.assertEqual(patience, 1)
        self.assertGreaterEqual(waited, 1)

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

    def test_the_owners_own_come_first_and_a_slip_is_passed_over(self):
        self.save_config()
        said = self.python("""nan, inf = float('nan'), float('inf')
def cost(prices, model='corp/big-one'):
    return brake.cost(agent.Request('r', 's', '', None, model, 0, 0, 0, 0, 1000000), prices)
slips = [[1, 1], 'cheap', [1, 1, 1, 1, 0], [1, 1, 1, 1, -1], [1, 1, 1, 1, True], None, inf, [1, 1, 1, 1, nan]]
print(cost({'corp/big-one': [1, 1, 1, 1, 1]}))
print({cost({'corp/big-one': slip}) for slip in slips} | {cost(slip) for slip in ([1], 'cheap', None, {'': [1, 1, 1, 1, 1]})})
print(cost({'big': [1, 1, 1, 1, 2], 'corp/big-one': [1, 1, 1, 1, 1]}), cost({'opus': [1, 1, 1, 1, 1]}, 'claude-haiku-5-5'), cost({'haiku-5': [1, 1, 1, 1, 3]}, 'claude-haiku-5-5'))""")
        # The first one that fits counts, and a short prompt doesn't change the owner's own.
        self.assertEqual(said.splitlines(), ["1.0", "{50.0}", "2.0 0.5 3.0"])

    def test_they_hold_for_the_brake_and_what_was_read_already(self):
        self.spend("p/s.jsonl", 3, model="corp/big-one")  # 75,000 tokens
        said = self.python("""import store
m = brake.Meter(); m.look(); a = m.used('s')[0]
config = json.loads((store.LOCAL / 'config.json').read_text()) | {'prices': {'corp/big-one': [4, 4, 4, 4, 4]}}
(store.LOCAL / 'config.json').write_text(json.dumps(config))
m.look(); w = brake.Worker(store.load_config(), 's'); w.look()
print(a, m.used('s')[0], w.meter.used('s')[0])""")
        self.assertEqual(said, "3.75 0.3 0.3")
