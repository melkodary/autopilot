"""Stopping what uses too much too fast."""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from base import PATHS, ROOT
from test_always import Watching


class Braking(Watching):
    """A session that uses the plan too fast is stopped, and waits for the owner."""

    def setUp(self):
        super().setUp()
        self.env["AUTOPILOT_TICK"] = "0.1"

    def spend(self, name, dollars, minutes=0, id=None, model="claude-fable-5-2", more=""):
        """Adds a request to a transcript. Fable 5.2 costs $40 per million tokens written."""
        path = self.dir / "transcripts" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        line = json.dumps({"type": "assistant", "timestamp": at.isoformat(), "message": {
            "id": id or os.urandom(4).hex(), "model": model, "usage": {"input_tokens": 0, "output_tokens": round(dollars * 25000)}}})
        with path.open("a") as f:
            f.write(more + line + "\n")

    def python(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import always, brake, actions, data; {code}"
        return subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).strip()

    def used(self, session):
        return json.loads(self.python("m = brake.Meter(); m.look(brake.owner.TRANSCRIPTS.glob('**/*.jsonl')); "
                                      f"print(json.dumps(m.used({session!r})))"))

    def connect(self):
        self.python("brake.connect(True)")

    def stopped(self):
        return sorted(p.name for p in (self.home / "stopped").glob("[!.]*"))

    def hook(self, session, **who):
        """What the hook in the owner's settings says, run as Claude Code does."""
        command = json.loads((self.dir / "settings.json").read_text())["hooks"]["PreToolUse"][-1]["hooks"][0]["command"]
        p = subprocess.run(command, shell=True, input=json.dumps({"session_id": session, "tool_name": "Read", **who}),
                           env=self.env, capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return json.loads(p.stdout) if p.stdout else None

    def told(self):
        file = self.home / "osascript"
        return [json.loads(line)[-2] for line in file.read_text().splitlines()] if file.exists() else []

    def test_what_a_session_used_counts_its_subagents_once_each(self):
        self.spend("p/s.jsonl", 3, id="a")
        self.spend("p/s.jsonl", 3, id="a")  # another part of the same answer
        self.spend("p/s/subagents/agent-1.jsonl", 4)
        self.spend("p/s/subagents/workflows/w/agent-2.jsonl", 5)
        self.spend("p/s.jsonl", 90, minutes=11)
        self.spend("p/other.jsonl", 7, more='not json\n{"usage": "assistant"}\n')
        self.assertEqual(self.used("s"), [12, 2])
        self.assertEqual(self.used("other"), [7, 0])

    def test_a_long_transcript_is_read_from_its_end_and_then_only_what_is_new(self):
        self.spend("p/s.jsonl", 50, minutes=30)
        with (self.dir / "transcripts/p/s.jsonl").open("a") as f:
            f.write((json.dumps({"type": "user", "timestamp": "2026-01-01T00:00:00Z", "x": "y" * 1000}) + "\n") * 3000)
        self.spend("p/s.jsonl", 2)
        self.spend("p/s.jsonl", 1, more="{}\n" * 700_000)  # nothing in the last part says when it was
        said = self.python("p = brake.owner.TRANSCRIPTS / 'p/s.jsonl'; m = brake.Meter(); m.look([p]); a = m.used('s'); n = m.reader.read_to[p]; "
                           "f = p.open('a'); f.write('{\"type\": '); f.flush(); m.look([p]); print(a, m.used('s'), n == m.reader.read_to[p])")
        self.assertEqual(said, "(3.0, 0) (3.0, 0) True")

    def test_models_differ_and_an_unknown_one_counts_as_the_dearest(self):
        said = self.python("print([round(brake.cost({'model': m, 'usage': {'output_tokens': 1000000, 'cache_creation_input_tokens': 1000000, "
                           "'cache_creation': {'ephemeral_1h_input_tokens': 1000000}}})) for m in ('claude-opus-5-6', 'claude-fable-5-2', 'claude-new-9')])")
        self.assertEqual(said, "[28, 56, 70]")

    def test_the_owners_session_is_stopped_until_they_let_it_go_on(self):
        self.connect()
        self.spend("p/fine.jsonl", 19)
        self.spend("p/s.jsonl", 5, more=json.dumps({"type": "custom-title", "customTitle": "Big idea"}) + "\n")
        self.watch()
        time.sleep(1)
        self.assertEqual(self.stopped(), [])
        self.assertIsNone(self.hook("s"))
        self.spend("p/s/subagents/agent-1.jsonl", 16)
        self.until(lambda: self.stopped() == ["s"], "the stop")
        for who in ({}, {"agent_id": "1"}):
            said = self.hook("s", **who)
            self.assertEqual((said["continue"], said["hookSpecificOutput"]["permissionDecision"]), (False, "deny"))
            self.assertIn("$21", said["stopReason"])
        self.assertIsNone(self.hook("fine"))
        self.until(lambda: self.told() == ["Stopped: Big idea"], "one notification")
        shown = json.loads(self.python("print(json.dumps(always.program()['stopped_sessions']))"))
        self.assertEqual([(s["title"], s["used"][-15:]) for s in shown], [("Big idea", "with 1 subagent")])
        self.python("actions.ACTIONS['/let-go']({'session': '../config.json'})")
        self.assertEqual(self.stopped(), ["s"])
        self.python("actions.ACTIONS['/let-go']({'session': 's'})")
        self.assertIsNone(self.hook("s"))
        self.assertFalse((self.home / "stopped").exists())
        time.sleep(1)
        self.assertEqual(self.stopped(), [])  # what it used before doesn't count again
        self.spend("p/s.jsonl", 21)
        self.until(lambda: self.stopped() == ["s"], "a second stop")
        self.assertEqual(self.call("let-go"), {"let_go": ["Big idea"]})

    def test_without_the_hook_it_only_warns_and_once(self):
        self.spend("p/s.jsonl", 21)
        self.watch()
        self.until(self.told, "a notification")
        time.sleep(1)
        self.assertEqual(self.told(), ["Using a lot: A session"])
        self.assertEqual(self.stopped(), [])

    def test_a_worker_is_ended_and_its_task_waits_for_the_owner(self):
        self.connect()
        self.limit(unreviewed_per_repo=9)
        self.add("t")
        self.fake("stubborn")
        self.watch()
        self.wait_for("shell")
        session = self.ledger("claim")[0]["session"]
        self.spend(f"p/{session}.jsonl", 1)
        self.spend(f"p/{session}/subagents/agent-1.jsonl", 20)
        self.ended("runaway")
        self.assertGone(int((self.home / "pid").read_text()))
        self.assertGone(int((self.home / "shell").read_text()))
        self.assertIn("$21", self.ledger()[0]["error"])
        self.stays(1)
        self.assertEqual(self.stopped(), [])  # it is over, so there is nothing left to stop
        self.assertIn("waiting for you to try again", self.states()["t"])
        needs = json.loads(self.python("print(json.dumps(data.queue()['needs']))"))
        self.assertEqual([(n["kind"], n["stuck"]) for n in needs], [("Too fast", True)])
        self.until(lambda: self.told() == ["t was stopped"], "one notification")
        self.fake("done")
        self.call("retry", "t")
        self.ended("runaway", "done")

    def test_the_hook_leaves_the_owners_settings_as_they_were(self):
        file, real = self.dir / "settings.json", self.dir / "dotfiles.json"
        mine = {"env": {"A": "é"}, "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "true"}]}], "Stop": []}}
        real.write_text(json.dumps(mine))
        real.chmod(0o600)
        file.symlink_to(real)
        self.connect()
        self.connect()
        now = json.loads(real.read_text())
        self.assertEqual(len(now["hooks"]["PreToolUse"]), 2)
        self.assertEqual((now["env"], now["hooks"]["PreToolUse"][0], real.stat().st_mode & 0o777), (mine["env"], mine["hooks"]["PreToolUse"][0], 0o600))
        self.assertTrue(file.is_symlink())
        now["hooks"]["PreToolUse"][1]["hooks"].append({"type": "command", "command": "mine too"})  # in the same group
        real.write_text(json.dumps(now))
        self.python("brake.connect(False)")
        left = json.loads(real.read_text())
        self.assertEqual(left["hooks"]["PreToolUse"].pop()["hooks"], [{"type": "command", "command": "mine too"}])
        self.assertEqual(left, mine)
        real.write_text("{broken")
        self.assertIn("JSONDecodeError", self.python("\ntry: brake.connect(True)\nexcept ValueError as err: print(repr(err))"))
        self.assertEqual(real.read_text(), "{broken")

    def test_a_hook_that_looks_elsewhere_or_is_off_does_not_count(self):
        self.connect()
        file, on = self.dir / "settings.json", "print(brake.connected())"
        good = file.read_text()
        self.assertEqual(self.python(on), "True")
        for bad in (good.replace(str(self.home), "/old"), json.dumps(json.loads(good) | {"disableAllHooks": True})):
            file.write_text(bad)
            self.assertEqual(self.python(on), "False")

    def test_a_stopped_session_that_goes_on_is_told_and_an_old_one_is_forgotten(self):
        self.connect()
        said = self.python("brake.stop('s', 'S', 'x'); brake.stop('old', 'Old', 'x'); f = brake.STOPPED / 'old'; "
                           "f.write_text(json.dumps(json.loads(f.read_text()) | {'at': 1})); print('ok')")
        self.assertEqual(said, "ok")
        time.sleep(0.1)
        self.spend("p/s.jsonl", 21)
        said = self.python("told = []; o = brake.Others(lambda title, text: told.append(title)); o.look(); o.look(); print(told)")
        self.assertEqual((said, self.stopped()), ("['Still going: A session']", ["s"]))

    def test_a_fork_is_not_charged_for_what_it_copied(self):
        self.spend("p/z-first.jsonl", 21, id="a")
        time.sleep(1.1)
        self.spend("p/a-fork.jsonl", 21, id="a")
        self.assertEqual((self.used("z-first")[0], self.used("a-fork")[0]), (21, 0))

    def test_a_limit_that_is_no_amount_is_not_used(self):
        said = self.python("print([brake.limit({'limits': {'stop_at_dollars_per_10_minutes': v}}) for v in (None, '30', 0, -1, True, 35, 2.5)])")
        self.assertEqual(said, "[20, 20, 20, 20, 20, 35, 2.5]")

    def test_a_list_of_sessions_that_hangs_does_not_hold_it_up(self):
        self.connect()
        (self.home / "agents-hang").touch()
        self.watch()
        self.until(lambda: (self.home / "agents-hang").read_text(), "the command hangs")
        self.spend("p/s.jsonl", 21)
        self.until(lambda: self.stopped() == ["s"], "the stop")
        os.kill(int((self.home / "agents-hang").read_text()), 0)  # it still hangs

    def test_the_hook_blocks_nothing_when_something_is_missing(self):
        self.connect()
        (self.home / "stopped").mkdir()
        (self.home / "stopped/s").write_text("{cut")
        self.assertIsNone(self.hook("s"))
        file, whole = self.dir / "settings.json", (self.dir / "settings.json").read_text()
        locked = self.dir / "locked.py"
        locked.touch(mode=0)
        file.write_text(whole.replace(str(ROOT / "agents/stopped.py"), str(locked)))
        command = json.loads(file.read_text())["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(subprocess.run(command, shell=True, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode, 0)
        file.write_text(whole.replace("agents/stopped.py", "agents/stopped.py.gone"))
        self.assertIsNone(self.hook("s"))
