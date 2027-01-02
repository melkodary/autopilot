"""Pausing a task, and going on with it."""
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta

from base import PATHS, PATIENCE
from test_always import Surviving, Watching


class Pauses(Watching):
    """A worker pauses while the owner needs the plan, and the same session goes on later. The checks are
    in the classes below."""

    def setUp(self):
        super().setUp()
        self.env |= {"AUTOPILOT_TICK": "0.1", "AUTOPILOT_CHECK": "0.3"}
        self.limit(unreviewed_per_repo=9)
        self.add("t")
        self.fake("steps")

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps({code}))"
        return json.loads(self.run_code(code))

    def press_pause(self, on=True):
        self.assertIsNone(self.ui(f"actions.ACTIONS['/pause']({{'task': 't', 'on': {on}}})"))

    def pause(self):
        """Starts the task and pauses it with its button."""
        self.watch()
        self.wait_for("working")
        self.press_pause()
        self.ended("paused")

    def run_again(self):
        """What "Run now" does."""
        ran = self.start("run", "t")
        self.addCleanup(ran.communicate, timeout=PATIENCE)
        self.addCleanup(ran.terminate)  # a test that failed never tells its worker to finish
        return ran

    def calls(self):
        return [json.loads(line) for line in (self.home / "calls").read_text().splitlines()]

    def finish(self):
        (self.home / "finish").touch()


class Pausing(Pauses):
    def test_the_owner_pauses_it_and_the_same_session_goes_on(self):
        url = "https://github.com/o/r/pull/7"
        self.prs({url: ["feat/x", "OPEN"]})
        self.env |= {"PR": url, "BRANCH": "feat/x"}
        self.pause()
        self.assertFalse(self.alive())
        self.assertEqual((self.home / "agent").read_text(), "finished")  # the subagents' work is kept
        self.stays(1)
        self.assertEqual((self.ledger()[0]["error"], self.ledger()[0]["by_owner"]), ("you paused it", True))
        self.run_again()
        self.until(lambda: len(self.ledger("claim")) == 2, "it goes on")
        self.assertEqual(self.call("list")["running"], ["t"])  # though this session has a result
        self.finish()
        self.ended("paused", "done")
        ledger = (self.home / "ledger.jsonl").read_text()
        code = f"import sys; sys.path[:0] = {PATHS}; import history; print([r.result['status'] for r in history.runs()], history.left_behind())"
        self.assertEqual(self.run_code(code).strip(), "['paused', 'done'] []", ledger)
        first, again = self.ledger("claim")
        self.assertEqual((first["session"], first["branch"]), (again["session"], again["branch"]))
        self.assertNotIn(again["pid"], (None, first["pid"]))  # of the script that runs it now
        self.assertEqual({r["session"] for r in self.ledger()}, {first["session"]})
        before, after = self.calls()
        self.assertEqual(after["said"], "")
        args = after["args"]
        self.assertEqual(args[args.index("--resume") + 1], first["session"])
        self.assertNotIn("--worktree", args)
        for setting in ("--settings", "--model", "--effort", "--permission-mode", "--permission-prompts", "--json-schema", "--name"):
            self.assertEqual(args[args.index(setting) + 1], before["args"][before["args"].index(setting) + 1], setting)
        self.assertEqual([r["pr"] for r in self.ledger()], [None, url])
        self.assertEqual(self.ledger()[1]["models"], ["m", "n"])
        self.assertEqual(self.states(), {})
        self.wait_for("osascript")
        told = [json.loads(line)[-2] for line in (self.home / "osascript").read_text().splitlines()]
        self.assertEqual(told, ["t is done"])

    def test_a_usage_limit_as_it_goes_on_keeps_the_session(self):
        self.pause()
        self.fake("error:You've hit your session limit")
        for _ in range(2):  # the second time, it goes on from the limit
            self.run_again().communicate(timeout=50)
        self.assertEqual([r["status"] for r in self.ledger()], ["paused", "limited", "limited"])
        self.assertEqual(self.states(), {"t": "paused, because it hit a usage limit"})
        self.assertEqual(self.call("next", "--run", "x")["next"]["attempt"], 1)
        self.fake("done")
        self.run_again().communicate(timeout=50)
        self.assertEqual(self.ledger()[-1]["status"], "done")
        self.assertEqual(len({c["session"] for c in self.ledger("claim")}), 1)
        last = self.calls()[-1]
        self.assertIn("--resume", last["args"])
        self.assertTrue(last["said"])  # it was cut off, so it gets a word

    def test_a_mark_pauses_it_and_costs_no_attempt(self):
        code = (f"import sys; sys.path[:0] = {PATHS}; import pausing, store; limits = store.load_config()['limits']; "
                "print([bool(pausing.over(limits, {'five_hour': five, 'weekly': weekly})) for five, weekly in ((84, 5), (86, 5), (5, 89), (5, 91))])")
        self.assertEqual(self.run_code(code).strip(), "[False, True, False, True]")  # either limit
        self.use(5)
        self.watch()
        self.wait_for("working")
        self.use(5, five=84)
        self.stays(1)
        self.assertTrue(self.alive())  # over the mark for starting, which doesn't pause
        self.use(5, five=86)
        self.until(lambda: len(self.ledger()) == 1, "the pause")
        self.assertEqual(self.ledger()[-1]["status"], "paused")
        self.assertIn("% used", self.ledger()[-1]["error"])
        self.says("Waiting for the")
        self.assertEqual(self.call("next", "--run", "x")["next"]["attempt"], 1)
        self.use(5, five=84)
        self.stays(1)  # until it is under the marks for starting
        self.use(5)
        self.until(lambda: len(self.ledger("claim")) == 2, "it goes on")
        self.finish()
        self.ended("paused", "done")

    def test_usage_that_cannot_be_read_pauses_it_when_the_last_reading_is_old_or_near_a_mark(self):
        (self.home / "usage").write_text("Usage: plenty left")
        now = datetime.now().astimezone()
        for five, age, why in ((5, 0, None), (74, 0, None), (75, 0, "can't"), (5, 31, "can't")):
            with self.subTest(five=five, age=age):
                at = (now - timedelta(minutes=age)).isoformat()
                (self.home / "usage.json").write_text(json.dumps({"usage": {"five_hour": five, "weekly": 5}, "at": at}))
                code = (f"import sys; sys.path[:0] = {PATHS}; import pausing; "
                        "p = pausing.Pause(pausing.store.load_config(), 's', False); p.check(); print(p.full); p.check(); print(p.full); p.check(); print(p.full)")
                said = self.run_code(code)
                self.assertEqual(said.splitlines(), ["None", "None", "your usage can't be read" if why else "None"])
        stub = self.dir / "garbled"  # output that is not text is a failed reading too
        stub.write_text("#!/bin/sh\nprintf '\\377'\n")
        stub.chmod(0o755)
        code = f"import sys; sys.path[:0] = {PATHS}; from datetime import datetime; import usage; print(usage.live(datetime.now().astimezone()))"
        self.assertEqual(self.run_code(code, env=self.env | {"AUTOPILOT_CLAUDE": str(stub), "PYTHONUTF8": "1"}).strip(), "None")
        self.assertIn("UnicodeDecodeError", (self.home / "usage.log").read_text())

    def test_the_last_hours_rate_pauses_it_only_when_the_owner_is_back(self):
        def an_hour_of_use():  # whether it stayed: the program may just be writing back what it read before
            draft, file = self.home / "usage.json.next", self.home / "usage.json"
            draft.write_text(json.dumps({"usage": {}, "at": "2026-01-01T00:00:00+00:00", "hour": [[time.time() - 1800, 40]]}))
            draft.replace(file)
            time.sleep(1)
            return 40 in [used for _, used in json.loads(file.read_text())["hour"]]
        self.watch()
        self.wait_for("working")
        self.use(5, five=60, hours=3)  # 20% in half an hour, and three hours to go
        self.until(an_hour_of_use, "the hour of use stays")
        self.stays(1)
        self.assertTrue(self.alive())
        self.transcript("mine/a.jsonl")
        self.ended("paused")
        self.assertIn("rate", self.ledger()[0]["error"])
        self.says("Waiting: you're working. Starts when you've been away")
        self.run_again()  # at the same rate, but the owner asked for it
        self.until(lambda: len(self.ledger("claim")) == 2, "it goes on")
        self.stays(2)
        self.finish()
        self.ended("paused", "done")

    def test_a_rate_needs_time_and_a_limit_that_was_not_reset(self):
        sys.path[:0] = PATHS
        import usage
        now = datetime.now().astimezone()

        def out(*hour, hours=2):
            at = now.timestamp()
            return usage.runs_out({"five_hour": (hour[-1][1], now + timedelta(hours=hours))}, [[at - ago * 60, used] for ago, used in hour])
        self.assertTrue(out((60, 20), (0, 50)))
        self.assertFalse(out((60, 40), (0, 50)))
        self.assertFalse(out((5, 20), (0, 50)))
        self.assertFalse(out((60, 20), (0, 50), hours=1))
        kept, usage.store.LOCAL = usage.store.LOCAL, self.home
        self.addCleanup(setattr, usage.store, "LOCAL", kept)
        for used, readings in ((70, 1), (75, 2), (4, 1), (6, 2)):  # a new window starts afresh
            self.assertEqual(len(usage.save({"five_hour": (used, None), "weekly": (5, None)})), readings)
        # Nor does it pause when that is switched off, or for one that was run by hand.
        code = (f"import sys; sys.path[:0] = {PATHS}; import pausing, usage, datetime; "
                "usage.runs_out = lambda *a: True; pausing.Pause.owner_active = lambda self: True; said = []\n"
                "for by_hand in (False, True):\n"
                "    p = pausing.Pause(pausing.store.load_config(), 's', by_hand)\n"
                "    p.check((datetime.datetime.now().astimezone(), {'five_hour': (5, None), 'weekly': (5, None)})); said.append(bool(p.fast))\n"
                "print(said)")
        self.assertEqual(self.run_code(code).strip(), "[True, False]")
        self.feature(pause_when_back=False)
        self.assertEqual(self.run_code(code).strip(), "[False, False]")

    def test_a_pause_is_taken_back_when_its_reason_is_gone(self):
        self.fake("wait")  # in a long step
        self.watch()
        self.wait_for("working")
        self.press_pause()
        self.until(lambda: [p for p in (self.home / "pause").glob("*") if p.suffix != ".asked"], "the pause is asked for")
        self.assertEqual(self.ui("[data.queue()['running'][k] for k in ('pausing', 'asked')]"), [True, True])
        self.press_pause(False)
        self.until(lambda: not list((self.home / "pause").glob("*")), "it is taken back")
        self.finish()
        self.ended("done")


class StopNow(Pauses):
    """"Stop now", and the notes to a running task."""

    def begin(self, fake):
        """Starts the task, and returns its session."""
        self.fake(fake)
        self.ran = self.run_again()
        self.wait_for("working")
        return self.ledger("claim")[-1]["session"]

    def press(self, path, **sent):
        return self.ui(f"actions.ACTIONS[{path!r}]({ {'task': 't'} | sent!r})")

    def left(self, folder="pause"):
        return sorted(p.name for p in (self.home / folder).glob("*"))

    def test_it_is_ended_at_once_with_what_it_started(self):
        session = self.begin("stubborn")
        began = time.monotonic()
        self.assertIsNone(self.press("/stop"))
        self.assertEqual(self.ui("[data.queue()['running'][k] for k in ('stopping', 'asked')]"), [True, True])
        self.ran.communicate(timeout=50)
        self.assertLess(time.monotonic() - began, 30)
        self.assertFalse(self.alive())
        shell = (self.home / "shell").read_text()
        self.until(lambda: subprocess.run(["ps", "-p", shell], capture_output=True).returncode, "the end of its command")
        last = self.ledger()[-1]
        self.assertEqual((last["session"], last["status"], last["by_owner"], last["cut"], last["error"]), (session, "paused", True, True, "you paused it"))
        self.assertEqual(self.left(), [])

    def test_it_goes_on_in_its_session(self):
        session = self.begin("wait")
        self.ran.send_signal(signal.SIGSTOP)  # so that both are pressed before it is gone
        self.assertIsNone(self.press("/stop"))
        self.assertIsNone(self.press("/pause", on=False))
        self.ran.send_signal(signal.SIGCONT)
        self.ran.communicate(timeout=50)
        last = self.ledger()[-1]
        self.assertEqual((last["status"], last["by_owner"], last["cut"]), ("paused", True, True))
        self.assertEqual(self.ui("data.queue()['paused'][0]['note']"), "Paused by you")
        self.fake("done")
        self.run_again().communicate(timeout=50)
        last = self.calls()[-1]
        self.assertEqual(last["args"][last["args"].index("--resume") + 1], session)
        self.assertIn("You were stopped in the middle of a step", last["said"])
        self.assertEqual(self.ledger()[-1]["status"], "done")

    def test_a_report_that_was_just_written_counts(self):
        self.begin("late")
        self.assertIsNone(self.press("/stop"))
        self.ran.communicate(timeout=50)
        last = self.ledger()[-1]
        self.assertEqual((last["status"], last["report"]["built"]), ("done", "x"))
        self.assertEqual(self.left(), [])

    def test_a_stop_that_was_asked_for_survives_the_end_of_autopilot(self):
        self.begin("wait")
        Surviving.kill_work(self)
        self.ran.communicate(timeout=50)
        session = self.ledger("claim")[-1]["session"]
        (self.home / "pause").mkdir(exist_ok=True)
        (self.home / f"pause/{session}.now").touch()
        self.ui("__import__('worker').tidy_up(__import__('store').load_config()) and None")
        self.assertEqual((self.ledger()[-1]["status"], self.ledger()[-1]["by_owner"], self.left()), ("paused", True, []))

    def test_a_press_while_the_result_is_written_counts(self):
        """And a note from then goes with the run."""
        code = (f"import sys; sys.path[:0] = {PATHS}; import worker, actions, store\n"
                "real = worker.github.find_pr\n"
                "def late(*args):\n"
                "    for path in ('/tell', '/stop'): assert actions.ACTIONS[path]({'task': 't', 'words': 'x'}) is None\n"
                "    return real(*args)\n"
                "worker.github.find_pr = late; worker.run_now('t')")
        self.fake("error:You've hit your session limit")
        self.run_code(code)
        last = self.ledger()[-1]
        self.assertEqual((last["status"], last.get("by_owner"), self.left()), ("paused", True, []))
        self.assertIn("seconds", last)

    def test_a_note_is_read_at_its_next_step(self):
        session = self.begin("wait")  # in a long step
        self.assertIn("nothing to tell", self.press("/tell", words=" \n"))
        self.assertIn("2,001", self.press("/tell", words="x" * 2001))
        self.assertIsNone(self.press("/tell", words="x"))
        self.assertIsNone(self.press("/untell"))
        self.assertEqual(self.left("notes"), [])
        self.assertIsNone(self.press("/tell", words="  Check the \u201ctitles\u201d too\n"))
        self.assertIsNone(self.press("/tell", words="Only the titles", pause=False))  # in its place
        note, = self.ui(f"__import__('session').notes({session!r})")
        self.assertEqual((note["words"], note["read"]), ("Only the titles", None))
        hook = self.ui(f"json.loads(__import__('agent').of().guard({session!r}))")["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        said = subprocess.run(hook, shell=True, input='{"tool_name": "Read", "tool_input": {}}', capture_output=True, text=True, check=True).stdout
        self.assertIn("Only the titles", json.loads(said)["hookSpecificOutput"]["additionalContext"])
        note, = self.ui(f"__import__('session').notes({session!r})")
        self.assertGreaterEqual(note["read"], note["at"])
        self.assertEqual(self.press("/untell"), "It has read that already.")
        self.finish()
        self.ran.communicate(timeout=50)
        self.assertEqual(self.left("notes"), [f"{session}.{note['read']}"])

    def test_a_note_waits_over_a_pause(self):
        session = self.begin("steps")
        self.assertIsNone(self.press("/tell", words="x" * 2000, pause=True))
        self.ran.communicate(timeout=50)
        self.assertEqual((self.ledger()[-1]["status"], self.ledger()[-1]["by_owner"]), ("paused", True))
        self.assertEqual(self.left("notes"), [session])
        self.fake("error:You've hit your session limit")  # a usage limit as it goes on keeps the note
        self.run_again().communicate(timeout=50)
        self.assertEqual((self.ledger()[-1]["status"], self.left("notes")), ("limited", [session]))
        self.fake("steps")
        self.run_again()
        self.until(lambda: self.left("notes") != [session], "it is read")
        self.assertRegex(self.left("notes")[0], rf"^{session}\.\d+$")
        self.finish()


class PausingByHand(Pauses):
    def test_it_pauses_without_the_program_that_starts_tasks(self):
        by_hand = self.run_again()
        self.wait_for("working")
        self.press_pause()
        self.assertEqual(json.loads(by_hand.communicate(timeout=50)[0])["status"], "paused")
        self.assertEqual(self.work()["reason"], "nothing ready")  # it is left to the owner
        self.finish()
        self.assertEqual(self.call("run", "t")["status"], "done")

    def test_run_now_is_refused_where_it_would_pause_at_once(self):
        self.use(5, five=86)
        self.assertIn("t can't run now: it would pause at once, because the 5-hour limit is 86% used", self.call("run", "t"))
        self.assertEqual(self.ledger("claim"), [])
        self.use(75)  # over the mark for starting only
        self.finish()
        self.assertEqual(self.call("run", "t")["status"], "done")

    def test_a_pause_that_was_asked_for_survives_a_stop(self):
        self.assertIn("isn't running any more", self.ui("actions.ACTIONS['/pause']({'task': 't', 'on': True})"))
        self.fake("wait")  # in a long step, so it never gets to pause
        ran = self.start("run", "t")
        self.wait_for("working")
        self.press_pause()
        Surviving.kill_work(self)
        ran.communicate(timeout=50)
        self.watch()
        self.until(lambda: self.ledger(), "its result")
        self.says("Nothing is ready to start")
        self.stays(1)
        self.assertEqual((self.ledger()[-1]["status"], self.ledger()[-1]["by_owner"]), ("paused", True))
        self.assertFalse(self.alive())
        self.watchers[-1].kill()
        self.watchers[-1].wait()
        self.fake("done")
        self.assertEqual(self.call("run", "t")["status"], "done")
        self.assertEqual(len({c["session"] for c in self.ledger("claim")}), 1)

    def test_a_paused_task_goes_before_new_ones_and_counts_once(self):
        self.add("u")
        self.call("order", "t", "u")
        ran = self.start("work", "--run", "n")
        self.wait_for("working")
        self.use(5, five=86)
        ran.communicate(timeout=50)
        self.use(5)
        self.call("order", "u", "t")
        self.finish()
        found = self.call("next", "--run", "n")
        self.assertEqual((found["next"]["id"], found["held"]), ("t", []))
        self.assertEqual(self.work()["task"], "t")
        self.assertEqual(self.work()["task"], "u")
        night, = self.ui("data.nights()")
        self.assertEqual((night["headline"], night["summary"]), ("Two finished", "Two tasks ran. "))
        self.assertEqual([t["status"] for t in night["tasks"]], ["Paused", "Done", "Done"])

    def test_it_can_be_removed_but_not_changed(self):
        self.pause()
        for args in (("edit", "t", "--task", "x"), ("retry", "t")):
            self.assertIn("paused", self.call(*args))
        queue = self.ui("data.queue()")
        row, = queue["paused"]
        self.assertEqual((row["id"], row["able"], row["by_owner"], queue["tonight"], queue["waiting"], queue["edit"]), ("t", True, True, [], [], {}))
        self.assertEqual(row["note"], "Paused by you")
        self.call("remove", "t")
        self.add("u")
        self.finish()
        self.ended("paused", "done")
        self.assertEqual(self.ledger("claim")[-1]["task"], "u")


class GoingOn(Pauses):
    def test_a_session_that_cannot_be_resumed_starts_again_on_its_branch(self):
        self.pause()
        branch = self.ledger()[0]["branch"]
        for file in self.home.glob("session-*"):
            file.unlink()
        self.finish()
        self.run_again()
        self.ended("paused", "stopped", "done")
        self.assertIn("No conversation found", self.ledger()[1]["error"])
        self.assertIn(f"Earlier attempts left work on these branches, newest first: `{branch}`", (self.home / "brief").read_text())
        self.assertEqual([c["session"] == self.ledger("claim")[0]["session"] for c in self.ledger("claim")], [True, True, False])

    def test_a_worktree_that_is_gone_never_sends_it_to_the_owners_checkout(self):
        self.env["BRANCH"] = "feat/mine"
        self.pause()
        self.git("one", "worktree", "remove", "--force", f".claude/worktrees/{self.ledger('claim')[0]['branch'].removeprefix('worktree-')}")
        (self.home / "branch").write_text("feat/again")  # the next one can't have the same
        self.finish()
        self.run_again()
        self.ended("paused", "stopped", "done")
        self.assertIn("`feat/mine`", (self.home / "brief").read_text())  # the one it named itself
        self.assertNotIn("--resume", [a for c in self.calls() for a in c["args"]])

    def test_the_time_paused_is_not_counted(self):
        self.limit(worker_hours=1 + 3 / 3600)
        ran = self.start("work", "--run", "n")
        self.wait_for("working")
        time.sleep(1)
        self.press_pause()
        ran.communicate(timeout=50)
        self.ended("paused")
        self.assertGreaterEqual(self.ledger()[0]["seconds"], 1)
        # As if it had worked for an hour and then paused for two. So no check depends on how fast this machine is.
        log = [json.loads(line) for line in (self.home / "ledger.jsonl").read_text().splitlines()]
        for e in log:
            e["at"] = (datetime.fromisoformat(e["at"]) - timedelta(hours=3 if e["type"] == "claim" else 2)).isoformat()
        log[-1]["seconds"] = 3600
        (self.home / "ledger.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log))
        ran = self.run_again()
        self.addCleanup(self.finish)  # or a worker that isn't stopped would go on for an hour
        ran.communicate(timeout=50)  # the time before the pause is counted, or this would take that hour
        self.ended("paused", "failed")
        self.assertIn("stopped after", self.ledger()[1]["error"])
        claim, result = self.ledger("claim")[1], self.ledger()[1]
        self.assertEqual(claim["seconds"], 3600)
        took = datetime.fromisoformat(result["at"]) - datetime.fromisoformat(claim["at"])
        self.assertGreaterEqual(took.total_seconds(), 2)  # it got the 3 seconds that were left. The ledger has whole seconds
        self.assertEqual(self.call("next", "--run", "x")["next"]["attempt"], 2)

    def test_a_resumed_worker_left_behind_is_stopped_and_nothing_else(self):
        self.pause()
        session = self.ledger()[0]["session"]
        looking = subprocess.Popen(["python3", "-c", "import time; time.sleep(60)", "--resume", session], start_new_session=True)
        self.addCleanup(looking.wait)
        self.addCleanup(looking.kill)
        (self.home / "working").unlink()
        self.run_again()
        self.wait_for("working")
        self.watchers[-1].kill()
        Surviving.kill_work(self)
        worker = int((self.home / "pid").read_text())
        self.assertTrue(self.alive())
        self.watch()
        self.until(lambda: len(self.ledger("claim")) == 3, "it starts again")
        with self.assertRaises(ProcessLookupError):
            os.kill(worker, 0)
        self.assertIsNone(looking.poll())  # the owner, looking into that session
        self.finish()
        self.ended("paused", "stopped", "done")
        self.assertTrue(self.ledger()[1]["orphan"])

    def test_it_neither_counts_as_a_failure_nor_clears_one(self):
        def stopped(*statuses):
            log = [{"type": "on", "at": "2026-01-01T00:00:00+00:00"}, *({"type": "result", "status": s, "session": s, "task": "t"} for s in statuses)]
            (self.home / "ledger.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log))
            return self.ui("data.history.stopped_itself()")
        self.assertIsNone(stopped("paused", "paused", "paused"))
        self.assertIsNone(stopped("failed", "paused"))
        self.assertIn("failed", stopped("failed", "paused", "failed"))
        self.assertIn("limit", stopped("limited", "limited", "paused", "limited"))
