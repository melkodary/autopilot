"""What each run cost: that it is saved, from what, and that nothing else notices."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time

from base import PATHS
from test_always import Watching

OPUS, HAIKU = "claude-opus-5-6", "claude-haiku-5-5"


def at(minute, second=0):
    return f"2026-12-31T10:{minute:02}:{second:02}+00:00"


class Saving(Watching):
    """Real runs, with the stand-in for Claude."""

    def spends(self, *runs):
        """What each of the next runs uses. See the stand-in."""
        (self.home / "spends").write_text(json.dumps(runs))

    def saved(self):
        return self.ledger("spent")

    def test_however_a_run_ends_one_line_follows_its_result(self):
        self.limit(unreviewed_per_repo=9)
        self.spends(*[{"lead": 3, "agents": {"Review it": 1}, "told": 8, "says": 8}] * 3)
        for name, mode, status in (("a", "done", "done"), ("b", "error:No", "failed"), ("c", "error:You've hit your session limit", "limited")):
            self.add(name)
            ran = self.call("run", name, FAKE=mode)
            self.assertEqual((ran["status"], ran["session_cost"]), (status, 8))
            claim, result, line = (e for e in map(json.loads, (self.home / "ledger.jsonl").read_text().splitlines()) if e.get("task") == name)
            self.assertEqual((claim["type"], result["type"]), ("claim", "result"))
            self.assertEqual({k: v for k, v in line.items() if k != "at"}, {
                "type": "spent", "task": name, "repo": "one", "session": claim["session"], "since": claim["at"], "cost": 8, "how": "told",
                "models": {OPUS: {"cost": 8, "in": 0, "write": 0, "write_1h": 0, "read": 0, "out": 9}}, "lead": 6, "lead_tokens": 150000,
                "agents": [{"id": "Review it", "role": "Review it", "kind": "general-purpose", "model": "opus", "effort": "high", "cost": 2, "tokens": 50000}]})

    def test_a_pause_and_what_came_after_it_have_a_line_each(self):
        self.env |= {"AUTOPILOT_CHECK": "0.3"}
        self.spends({"lead": 1, "told": 2}, {"lead": 1, "agents": {"Late": 2}, "told": 5})
        self.add("t")
        self.fake("steps")
        ran = self.start("run", "t")
        self.wait_for("working")
        session = self.ledger("claim")[0]["session"]
        (self.home / "pause").mkdir(exist_ok=True)
        (self.home / f"pause/{session}.asked").touch()
        ran.communicate(timeout=50)
        self.assertEqual([e["type"] for e in map(json.loads, (self.home / "ledger.jsonl").read_text().splitlines())][1:], ["claim", "result", "spent"])
        time.sleep(1.1)  # the ledger's times are whole seconds
        (self.home / "finish").touch()
        self.call("run", "t")
        self.assertEqual([r["status"] for r in self.ledger()], ["paused", "done"])
        self.assertEqual([(s["cost"], s["lead"], [a["cost"] for a in s["agents"]]) for s in self.saved()], [(2, 2, []), (3, 1, [2])])

    def test_a_run_that_was_stopped_from_outside_has_its_line_too(self):
        self.spends({"lead": 1.5})
        self.add("t")
        ran = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        ran.send_signal(signal.SIGTERM)
        ran.communicate(timeout=50)
        self.assertEqual(([r["status"] for r in self.ledger()], [(s["cost"], s["how"]) for s in self.saved()]), (["stopped"], [(1.5, "counted")]))

    def test_a_run_whose_script_was_killed_gets_its_line_with_its_result(self):
        self.spends({"lead": 1.5})
        self.add("t")
        ran = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        ran.kill()
        ran.communicate()
        self.watch()
        self.until(lambda: self.saved(), "the line")
        self.assertEqual((self.ledger()[0]["orphan"], self.saved()[0]["cost"]), (True, 1.5))
        kinds = [e["type"] for e in map(json.loads, (self.home / "ledger.jsonl").read_text().splitlines())]
        self.assertEqual(kinds[kinds.index("result") + 1], "spent")  # and not only once the next run ends

    def test_a_try_that_never_started_costs_nothing(self):
        self.add("t")
        # A whole path: a stand-in that can't start would have the system look for the real one, and run that.
        self.assertEqual(self.work(AUTOPILOT_CLAUDE="/nowhere/claude")["session_cost"], 0)
        code = f"import sys; sys.path[:0] = {PATHS}; import kinds, worker; kinds.New.get_ready = lambda self: 'no worktree'; worker.work('n')"
        subprocess.run([sys.executable, "-c", code], env=self.env, check=True)
        self.assertEqual((self.ledger()[1]["error"], self.ledger()[1]["session_cost"]), ("no worktree", 0))
        self.call("go-on")  # two in a row failed
        self.call("retry", "t")
        self.spends({"lead": 5, "told": 5})
        self.work()
        self.assertEqual([(s["cost"], s["how"]) for s in self.saved()], [(0, "told"), (0, "told"), (5, "told")])

    def test_a_session_that_cannot_be_read_ends_no_run_and_its_result_has_the_cost(self):
        self.limit(unreviewed_per_repo=9)
        for name, odd in (("a", None), ("b", ""), ("c", '{"timestamp": 7}\n'), ("d", "[]\n"), ("e", '"timestamp"\n')):
            self.add(name)
            self.spends({"lead": 1, "told": 4, "says": 4})
            ran = self.start("run", name, FAKE="wait")
            self.wait_for(f"working-{name}")
            session = self.ledger("claim")[-1]["session"]
            file = self.dir / f"transcripts/p/{session}.jsonl"
            file.unlink() if odd is None else file.write_text(odd)
            (self.home / f"finish-{name}").touch()
            ran.communicate(timeout=50)
            self.assertEqual(self.ledger()[-1]["status"], "done", name)
            self.assertEqual({k: v for k, v in self.saved()[-1].items() if k in ("task", "cost", "how", "models", "lead", "agents")}, {"task": name, "cost": 4, "how": "told"})
        self.assertIn("can't read all of the session of c", (self.home / "watch.log").read_text())

    def test_when_watch_starts_the_earlier_runs_are_saved_once(self):
        self.limit(unreviewed_per_repo=9)
        self.spends({"lead": 1, "told": 1}, {"lead": 2, "told": 2})
        for name in "ab":
            self.add(name)
            self.call("run", name)
        whole = [line for line in (self.home / "ledger.jsonl").read_text().splitlines() if '"spent"' not in line]
        (self.home / "ledger.jsonl").write_text("\n".join(whole) + "\n")
        for _ in range(2):
            self.watch()
            self.until(lambda: len(self.saved()) == 2, "the lines")
            time.sleep(0.5)
            self.assertEqual([s["cost"] for s in self.saved()], [1, 2])
            self.watchers[-1].kill()
            self.watchers[-1].wait()


class Reading(Watching):
    """What is made of a ledger and the files of its sessions, without a run."""

    def setUp(self):
        super().setUp()
        self.lines, self.files = [], {}

    def python(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import brake, costs, data, history, store, tasks; {code}"
        return subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).strip()

    def claim(self, minute, session="s", task="t"):
        self.lines.append({"type": "claim", "run": "2026-12-31", "branch": "b", "pid": 1, "task": task, "repo": "one", "version": "v", "session": session, "at": at(minute)})

    def result(self, minute, session="s", task="t", status="done", **more):
        self.lines.append({"type": "result", "task": task, "repo": "one", "version": "v", "session": session, "status": status, "branch": "b", "at": at(minute), **more})

    def asks(self, minute, dollars, model=OPUS, file="s", id=None, **used):
        """A request. Opus 5.6 costs $20 per million tokens written."""
        self.put(file, {"type": "assistant", "timestamp": at(minute), "message": {
            "id": id or os.urandom(4).hex(), "model": model, "usage": {"output_tokens": round(dollars * 50000), **used}}})

    def tells(self, file="s", unknown=False, **models):
        """What Claude Code writes when it ends: its total so far, for each model."""
        used = {{"opus": OPUS, "haiku": HAIKU}[m]: {"costUSD": cost} for m, cost in models.items()}
        self.put(file, {"type": "cost-state", "totalCostUSD": sum(models.values()), "modelUsage": used, "hasUnknownModelCost": unknown})

    def agent(self, name, **about):
        self.put(f"s/subagents/agent-{name}")
        (self.dir / f"transcripts/p/s/subagents/agent-{name}.meta.json").write_text(json.dumps({"description": name, "agentType": "general-purpose", "model": "opus"} | about))
        return f"s/subagents/agent-{name}"

    def put(self, file, *lines):
        path = self.dir / f"transcripts/p/{file}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.writelines(json.dumps(line) + "\n" for line in lines)

    def save(self):
        """The lines that it adds."""
        (self.home / "ledger.jsonl").write_text("".join(json.dumps(line) + "\n" for line in self.lines))
        self.python("costs.save()")
        return self.ledger("spent")

    def test_a_session_that_was_killed_is_counted_and_left_out_of_the_next_total(self):
        for minute, dollars, status in ((0, 2, "paused"), (10, 7, "stopped"), (20, 3, "done")):
            self.claim(minute)
            self.asks(minute + 1, dollars)
            if status != "stopped":
                self.tells(opus=2 if status == "paused" else 5)
            self.result(minute + 2, status=status)
        self.assertEqual([(s["cost"], s["how"]) for s in self.save()], [(2, "told"), (7, "counted"), (3, "told")])

    def test_the_totals_in_the_results_do_when_the_session_is_gone(self):
        self.claim(0)
        self.result(1, status="paused", cost=2)  # as it was called at first
        self.claim(2)
        self.result(3, status="failed", session_cost=0)  # never started
        self.claim(4)
        self.result(5, session_cost=5)
        self.claim(0, "x", "x")
        self.result(1, "x", "x", "stopped")
        self.claim(2, "x", "x")
        self.result(3, "x", "x", session_cost=5)  # nobody knows how much of it is from before
        self.assertEqual([(s["task"], s["cost"], "agents" in s) for s in self.save()], [("t", 2, False), ("t", 0, True), ("t", 3, False)])

    def test_a_claim_without_a_result_counts_once_its_task_began_again(self):
        self.claim(0, "old")
        self.asks(1, 1, file="old")
        self.claim(10)
        self.asks(11, 2)
        self.assertEqual([(s["session"], s["cost"]) for s in self.save()], [("old", 1)])  # the other may still run
        self.result(12)
        self.assertEqual([(s["session"], s["cost"]) for s in self.save()], [("old", 1), ("s", 2)])

    def test_a_subagent_is_in_each_part_in_which_it_spent_something(self):
        self.claim(0)
        self.asks(1, 1)
        late, both = self.agent("late"), self.agent("both", agentType="Explore", effort="low")
        self.put(late, {"type": "user", "timestamp": at(2)})  # told what to do, just before the pause
        self.asks(1, 1, file=both)
        self.tells(opus=2)
        self.result(3, status="paused")
        self.claim(10)
        self.asks(11, 1.8, file=late)
        self.asks(11, 1, file=both)
        self.asks(11, 1, id="once")
        self.asks(11, 1, id="once")  # another part of the same answer
        self.asks(11, 1, file=self.agent("copy"), id="once")  # which a copy has too
        self.put("s", {"type": "user", "timestamp": at(12)})
        self.tells(opus=5.8)
        self.result(13)
        first, second = self.save()
        self.assertEqual([(a["role"], a["cost"]) for a in first["agents"]], [("both", 1)])
        self.assertEqual([(a["role"], a["cost"]) for a in second["agents"]], [("both", 1), ("late", 1.8)])
        self.assertEqual((second["cost"], second["lead"]), (3.8, 1))

    def test_a_damaged_file_of_a_subagent_does_not_lose_what_was_told(self):
        self.claim(0)
        self.asks(1, 3)
        self.asks(1, 1, file=self.agent("a"))
        self.tells(opus=4)
        self.result(2, status="stopped")
        (self.dir / "transcripts/p/s/subagents/agent-a.meta.json").write_text('{"descr')
        (line,) = self.save()
        self.assertEqual((line["cost"], line["how"], line["models"][OPUS]["cost"], "lead" in line, "agents" in line), (4, "told", 4, False, False))

    def test_a_wrong_price_does_not_show_when_the_cost_was_told(self):
        self.claim(0)
        self.asks(1, 3)
        self.asks(1, 1, file=self.agent("a"))
        self.asks(1, 1, file=self.agent("b"), model=HAIKU)
        self.tells(opus=2, haiku=0.5)
        self.result(2)
        (line,) = self.save()
        self.assertEqual((line["cost"], line["lead"], [a["cost"] for a in line["agents"]]), (2.5, 1.5, [0.5, 0.5]))

    def test_a_cost_that_is_not_all_says_so(self):
        self.claim(0)
        self.asks(1, 3)
        self.tells(opus=2, unknown=True)
        self.result(2)
        self.assertEqual([(s["cost"], s["how"]) for s in self.save()], [(2, "least")])
        self.assertEqual(json.loads(self.python("print(json.dumps(data.nights()[0]['tasks'][0]['cost']))")), "At least $2.00 at API prices")

    def test_without_a_request_it_cost_nothing_and_without_a_session_nothing_is_known(self):
        self.claim(0)
        self.put("s", {"type": "user", "timestamp": at(1)})
        self.result(2, status="failed")
        self.claim(3, "gone", "u")
        self.result(4, "gone", "u", "failed")
        self.claim(5, "odd", "v")
        self.put("odd", {"type": "assistant", "timestamp": at(6), "message": {"tokens": 7}})
        self.result(7, "odd", "v", "failed")
        self.assertEqual([(s["task"], s["cost"]) for s in self.save()], [("t", 0)])

    def test_run_details_stay_when_the_session_is_deleted(self):
        self.claim(0)
        self.asks(1, 3)
        self.asks(1, 1, file=self.agent("Check it", agentType="Explore", effort="low"))
        self.result(2)
        show = "t = data.nights()[0]['tasks'][0]; print(json.dumps([t['cost'], t['agents']]))"
        self.save()
        shutil.rmtree(self.dir / "transcripts/p")
        self.assertEqual(json.loads(self.python(show)), ["About $4.00 at API prices", [{"role": "Check it", "on": "Explore, Opus, low effort"}]])

    def test_nothing_else_notices_the_lines_and_the_last_of_two_counts(self):
        self.add("next")
        for n, status in enumerate(("paused", "failed", "done")):
            self.claim(n * 10)
            self.asks(n * 10 + 1, 1)
            self.result(n * 10 + 2, status=status, seconds=5, error="x", report=None)
        self.claim(40, "u", "u")
        rest = ("print(json.dumps([repr(x) for x in (history.runs(), history.last_results(), history.paused(), history.in_a_row(), history.lately(), "
                "history.left_behind(), tasks.pick('x'), [data.queue()[k] for k in ('needs', 'tonight', 'waiting', 'paused')], [[t['status'] for t in n['tasks']] for n in data.nights()])]))")
        (self.home / "ledger.jsonl").write_text("".join(json.dumps(line) + "\n" for line in self.lines))
        before = self.python(rest)
        self.assertEqual(len(self.save()), 3)
        self.assertEqual(self.python(rest), before)
        self.python(f"store.append(store.spent()['s', {at(0)!r}] | {{'cost': 9}})")
        self.assertEqual(self.python(f"print(store.spent()['s', {at(0)!r}]['cost'])"), "9")

    def test_haiku_costs_less_for_a_short_prompt_and_reading_the_cache_differs_by_model(self):
        def cost(model, **used):
            line = {"message": {"id": "r", "model": f"claude-{model}", "usage": used}}
            return float(self.python(f"import claude; print(round(brake.cost(claude.request({line}, None, 's')), 4))"))
        million = {"cache_read_input_tokens": 1_000_000}
        self.assertEqual([cost(m, **million) for m in ("sonnet-5-6", "sonnet-5-5", "sonnet-5", "fable-5-1", "fable-5", "fable-5-2")], [.1, .1, .2, .25, 1, .2])
        self.assertEqual(cost("haiku-5-5", input_tokens=50_000, cache_read_input_tokens=50_000, output_tokens=100_000), 0.0555)
        self.assertEqual(cost("haiku-5-5", input_tokens=50_001, cache_read_input_tokens=50_000, output_tokens=100_000), 0.2775)
        self.assertEqual(cost("haiku-4-5", input_tokens=50_000), 0.05)
