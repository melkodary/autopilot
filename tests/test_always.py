"""`watch`: when it starts a task, and what it survives."""
import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from base import Base, PATHS, PATIENCE, ROOT
from test_page import Page


class Watching(Base):
    """The program that starts tasks by itself. Its own kinds of checks are in the classes below."""

    def setUp(self):
        super().setUp()
        self.watchers = []
        self.addCleanup(self.stop_everything)
        self.transcript("old/before.jsonl", minutes=120)
        self.use(5)
        (self.home / "ledger.jsonl").write_text(json.dumps({"type": "on", "at": "2026-01-01T00:00:00+00:00"}) + "\n")

    def stop_everything(self):
        for p in self.watchers:
            p.kill()
            p.communicate()
        (self.home / "finish").touch()
        self.end_all()

    def use(self, weekly, fable=10, five=16, hours=48):
        draft = self.home / "usage.next"  # in one step, or it could be read half written
        draft.write_text(Page.text(weekly, datetime.now(timezone.utc) + timedelta(hours=hours), fable, five))
        draft.replace(self.home / "usage")

    def fake(self, mode):
        (self.home / "fake").write_text(mode)

    def transcript(self, name, minutes=0, touched=None):
        """One with a last request so many minutes ago, in a file that was changed then, or later."""
        path = self.dir / "transcripts" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        path.write_text(json.dumps({"type": "user", "timestamp": at.isoformat()}) + '\n{"type":"title"}\n')
        changed = time.time() - (minutes if touched is None else touched) * 60
        os.utime(path, (changed, changed))

    def watch(self, **env):
        code = (f"import sys; sys.path[:0] = {PATHS}; import autopilot, always, worker; "
                "worker.GRACE = 2; always.FRESH = always.AGAIN = 0.3; autopilot.main()")
        p = subprocess.Popen([sys.executable, "-c", code, "watch"], env=self.env | {"AUTOPILOT_TICK": "0.1"} | env,
                             start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.watchers.append(p)
        return p

    def until(self, true, what):
        end = time.time() + PATIENCE
        while not true():
            self.assertLess(time.time(), end, f"never happened: {what}. It said {self.said()}, and the ledger holds "
                            f"{[(e['type'], e.get('task'), e.get('status')) for e in map(json.loads, (self.home / 'ledger.jsonl').read_text().splitlines())]}")
            time.sleep(0.05)

    def said(self):
        try:
            return json.loads((self.home / "watch.json").read_text()).get("text", "")
        except FileNotFoundError:
            return ""

    def program(self):
        """What the page is told about it."""
        code = f"import sys, json; sys.path[:0] = {PATHS}; import always; print(json.dumps(always.program()))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def says(self, text):
        self.until(lambda: text in self.said(), f"says {text!r}")

    def ended(self, *statuses):
        self.until(lambda: len(self.ledger()) >= len(statuses), f"{len(statuses)} results")
        self.assertEqual([r["status"] for r in self.ledger()], list(statuses))

    def stays(self, claims):
        """Nothing more starts, over several looks."""
        time.sleep(1)
        self.assertEqual(len(self.ledger("claim")), claims)


class Starting(Watching):
    def setUp(self):
        super().setUp()
        self.add("t")

    def test_tasks_start_one_after_the_other(self):
        self.limit(unreviewed_per_repo=9)
        self.watch()
        self.ended("done")
        self.add("u")
        self.add("v")
        self.ended("done", "done", "done")
        self.says("Nothing to do")
        claims = self.ledger("claim")
        self.assertEqual({c["run"] for c in claims}, {f"{datetime.now():%Y-%m-%d}"})
        told = [json.loads(line)[-2] for line in (self.home / "osascript").read_text().splitlines()]
        self.assertEqual(told, ["t is done", "u is done", "v is done"])
        self.assertIn("-s", json.loads((self.home / "caffeinate").read_text().splitlines()[0]))

    def test_nothing_starts_while_the_owner_works(self):
        self.transcript("mine/a.jsonl", minutes=10)
        self.watch()
        self.says("you're working")
        self.stays(0)
        self.transcript("mine/a.jsonl", minutes=45, touched=1)  # changed since, but not by a request
        self.ended("done")

    def test_it_says_when_the_next_task_starts(self):
        def starts():
            return json.loads((self.home / "watch.json").read_text()).get("starts")
        for name, minutes in (("a", 20), ("b", 10), ("c", 25)):  # the newest one counts, wherever it is found
            self.transcript(f"mine/{name}.jsonl", minutes=minutes)
        self.watch()
        self.says("you're working")
        self.assertAlmostEqual(starts(), time.time() + 20 * 60, delta=30)
        self.assertAlmostEqual(self.program()["starts"], starts() * 1000, delta=1)
        self.transcript("mine/a.jsonl")
        self.until(lambda: starts() > time.time() + 29 * 60, "back to the full time")
        self.limit(owner_away_minutes=60)
        self.until(lambda: starts() > time.time() + 59 * 60, "the time in the settings")
        (self.dir / "transcripts").rename(self.dir / "moved")
        self.says("can't tell whether you're working")
        self.assertIsNone(starts())
        (self.dir / "moved").rename(self.dir / "transcripts")
        self.says("you're working")
        self.use(95)
        self.feature(wait_until_away=False)
        self.says("Waiting for the weekly limit")
        self.assertIsNone(starts())

    def test_the_page_can_read_what_an_older_watch_wrote(self):
        self.watch()
        self.ended("done")
        self.says("Nothing to do")
        self.watchers[0].send_signal(signal.SIGSTOP)  # it still holds its lock
        (self.home / "watch.json").write_text(json.dumps({"kind": "waiting", "text": "Waiting: you're working", "results": 1}))
        found = self.program()
        self.assertEqual((found["kind"], found["starts"]), ("waiting", None))

    def test_the_owner_can_let_tasks_start_while_they_work(self):
        self.transcript("mine/a.jsonl")
        self.use(5, five=60, hours=3)
        hour = json.dumps({"usage": {}, "at": "2026-01-01T00:00:00+00:00", "hour": [[time.time() - 1800, 40]]})
        (self.home / "usage.json").write_text(hour)
        self.feature(wait_until_away=False)
        self.watch()
        self.says("at the last hour's rate")  # or it would start and pause in turns
        self.stays(0)
        self.feature(pause_when_back=False)
        self.ended("done")

    def test_a_shorter_time_away_is_enough(self):
        self.transcript("mine/a.jsonl", minutes=10)
        self.limit(owner_away_minutes=5)
        self.watch()
        self.ended("done")

    def test_a_workers_requests_are_not_the_owners(self):
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "claim", "task": "x", "repo": "one", "version": "1", "session": "s-1", "branch": "b", "run": "n",
                                "at": "2026-01-01T00:00:00+00:00"}) + "\n")
        for name in ("one/s-1.jsonl", "one/s-1/subagents/agent-2.jsonl", "-x-one--claude-worktrees-autopilot-t-1234/other.jsonl"):
            self.transcript(name)
        self.watch()
        self.ended("stopped", "done")

    def test_nothing_starts_when_activity_cannot_be_told(self):
        (self.dir / "transcripts").rename(self.dir / "moved")
        self.watch()
        self.says("can't tell whether you're working")
        self.stays(0)
        (self.dir / "transcripts").mkdir()
        self.stays(0)
        self.transcript("old/before.jsonl", minutes=120)
        self.ended("done")

    def test_usage_over_a_mark_or_unknown_holds_everything(self):
        self.use(95)
        self.watch()
        self.says("Waiting for the weekly limit, which resets on")
        self.assertEqual(json.loads((self.home / "usage.json").read_text())["usage"]["weekly"], 95)
        (self.home / "usage").write_text("Usage: plenty left")
        self.says("can't read your usage")
        self.stays(0)
        self.use(5)
        self.ended("done")

    def test_only_fable_tasks_wait_for_the_fable_limit(self):
        self.call("edit", "t", "--model", "fable")
        self.use(5, fable=85)
        self.watch()
        self.says("weekly Fable limit")
        self.add("u")
        self.ended("done")
        self.assertEqual(self.ledger("claim")[0]["task"], "u")
        self.says("weekly Fable limit")
        self.stays(1)


class Holding(Watching):
    def setUp(self):
        super().setUp()
        self.limit(unreviewed_per_repo=9, attempts=1)
        self.add("t")

    def press(self, code):
        subprocess.run([sys.executable, "-c", f"import sys; sys.path[:0] = {PATHS}; import actions, data; {code}"],
                       env=self.env, check=True)

    def auto(self):
        code = f"import sys; sys.path[:0] = {PATHS}; import always; print(always.program()['auto'])"
        return subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).strip() == "True"

    def test_switched_off_by_the_owner_also_after_a_restart_and_for_work(self):
        self.press("actions.ACTIONS['/auto']({'on': False})")
        self.watch()
        self.says("Switched off by you")
        self.watchers[-1].kill()
        self.watch()
        self.stays(0)
        self.watchers[-1].kill()  # so that `work` is not told that a run is at work
        self.assertIn("switched autopilot off", self.work()["reason"])
        self.assertEqual(self.call("run", "t")["status"], "done")
        self.add("u")
        self.watch()
        self.stays(1)
        self.press("actions.ACTIONS['/auto']({'on': True})")
        self.ended("done", "done")

    def test_a_mistake_in_the_script_is_a_failure_and_not_a_stop(self):
        code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot, worker; "
                "worker.launch = lambda *a: b'\\xff'.decode(); autopilot.main()")
        subprocess.run([sys.executable, "-c", code, "work", "--run", "n"], env=self.env, capture_output=True)
        self.assertEqual([r["status"] for r in self.ledger()], ["failed"])

    def test_an_old_crash_does_not_hide_a_later_result(self):
        self.work()
        ledger = self.home / "ledger.jsonl"
        lines = ledger.read_text().splitlines()
        old = json.loads(next(l for l in lines if '"claim"' in l)) | {"session": "s-0", "at": "2026-01-01T00:00:00+00:00"}
        ledger.write_text("\n".join([lines[0], json.dumps(old), *lines[1:]]) + "\n")
        self.watch()
        self.says("Nothing to do")
        self.stays(2)
        self.assertEqual([r["status"] for r in self.ledger()], ["done"])

    def test_two_failures_stop_it_until_the_owner_says_so(self):
        self.fake("error:broken")
        self.add("u")
        self.add("v")
        self.watch()
        self.ended("failed", "failed")
        self.says("two tasks in a row failed")
        self.assertFalse(self.auto())
        self.assertIn("Autopilot stopped itself", (self.home / "osascript").read_text())
        self.watchers[-1].kill()
        self.watch()
        self.stays(2)
        self.assertIn("two tasks in a row", self.work()["reason"])
        self.fake("done")
        self.press("actions.ACTIONS['/auto']({'on': True})")
        self.ended("failed", "failed", "done")
        self.assertTrue(self.auto())

    def test_a_usage_limit_is_waited_out_and_three_stop_it(self):
        ledger = self.home / "ledger.jsonl"

        def an_hour_passes():
            old = (datetime.now(timezone.utc) - timedelta(minutes=61)).isoformat()
            ledger.write_text("".join(json.dumps(json.loads(line) | {"at": old}) + "\n" for line in ledger.read_text().splitlines()))
        self.fake("error:You've hit your session limit")
        for n in range(1, 4):
            self.watch()
            self.ended(*["limited"] * n)
            if n < 3:
                self.says("a task hit a usage limit")
                self.stays(n)
            self.watchers[-1].kill()
            self.watchers[-1].wait()
            an_hour_passes()
        self.watch()
        self.says("three tasks in a row hit a usage limit")
        self.stays(3)

    def test_after_a_usage_limit_it_waits_for_the_reset_that_usage_shows(self):
        code = (f"import sys; sys.path[:0] = {PATHS}; import always, store; from datetime import *; "
                "store.append({'type': 'result', 'status': 'limited', 'session': 's'}); w = always.Watch(); config = store.load_config(); "
                "soon, late = (datetime.now(timezone.utc) + timedelta(hours=h) for h in (3, 50)); "
                "w.read_usage = lambda wait: {'five_hour': (99, soon), 'weekly': (95, late), 'fable': (1, None)}; "
                "assert w.after_a_limit(config) == late.timestamp()")
        subprocess.run([sys.executable, "-c", code], env=self.env, check=True)

    def test_the_page_says_what_is_wrong_with_a_half_edited_config(self):
        (self.home / "config.json").write_text('{"root": ')
        self.watch()
        self.says("something is wrong")
        found = self.program()
        self.assertEqual((found["kind"], found["running"]), ("waiting", None))
        self.assertIn("Waiting: something is wrong", found["text"])

    def test_the_page_says_what_it_does(self):
        def program():
            out = subprocess.run([sys.executable, "-c", f"import sys, json; sys.path[:0] = {PATHS}; "
                                  "import actions, data; print(json.dumps([data.always.program(), data.nights()]))"],
                                 env=self.env, capture_output=True, text=True, check=True).stdout
            return json.loads(out)
        found, _ = program()
        self.assertEqual((found["on"], found["text"]), (False, "Not switched on"))
        self.transcript("mine/a.jsonl")
        self.watch()
        self.says("you're working")
        found, _ = program()
        self.assertEqual((found["on"], found["kind"]), (True, "waiting"))
        self.assertIn("you're working", found["text"])
        self.press("actions.ACTIONS['/auto']({'on': False})")
        self.assertTrue(found["auto"])
        found, _ = program()
        self.assertEqual((found["on"], found["auto"], found["text"]), (True, False, "Switched off by you"))
        self.assertEqual(self.call("run", "t")["status"], "done")
        self.assertNotIn("closing note", json.dumps(program()[1]))


class Surviving(Watching):
    def setUp(self):
        super().setUp()
        self.add("t")
        self.fake("wait")

    def kill_work(self):
        """The script that runs the task, not its worker."""
        found = subprocess.run(["ps", "-axww", "-o", "pid=,ppid=,command="], capture_output=True, text=True).stdout
        rows = {int(r[0]): int(r[1]) for r in (line.split(None, 2) for line in found.splitlines())}
        os.kill(rows[int((self.home / "pid").read_text())], signal.SIGKILL)

    def test_a_task_goes_on_when_the_program_ends(self):
        for signal_, by_hand in ((signal.SIGKILL, False), (signal.SIGTERM, False), (signal.SIGKILL, True)):
            with self.subTest(signal_=signal_, by_hand=by_hand):
                for name in ("working", "finish"):
                    (self.home / name).unlink(missing_ok=True)
                before = len(self.ledger("claim"))
                if by_hand:
                    self.add("h")
                    ran = self.start("run", "h")
                    self.addCleanup(ran.communicate)
                elif before:
                    self.add("again")
                first = self.watch()
                self.wait_for("working")
                os.killpg(first.pid, signal_)  # launchd ends the whole group
                first.wait()
                self.watch()
                self.stays(before + 1)
                self.assertTrue(self.alive())
                (self.home / "finish").touch()
                self.until(lambda: len(self.ledger()) == before + 1, "its result")
                self.assertEqual(self.ledger()[-1]["status"], "done")
                self.watchers[-1].kill()
                self.watchers[-1].wait()

    def test_a_worker_left_behind_is_stopped_first(self):
        first = self.watch()
        self.wait_for("working")
        first.kill()
        self.kill_work()
        worker = int((self.home / "pid").read_text())
        self.assertTrue(self.alive())
        session = self.ledger("claim")[0]["session"]
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "--session-id", session])  # in our group
        self.addCleanup(other.communicate)
        self.addCleanup(other.kill)
        (self.home / "working").unlink()
        self.watch()
        self.wait_for("working")
        with self.assertRaises(ProcessLookupError):
            os.kill(worker, 0)
        self.assertIsNone(other.poll())  # it only mentions the session
        self.assertEqual([(r["status"], r["orphan"]) for r in self.ledger()], [("stopped", True)])
        self.assertIn(self.ledger()[0]["branch"], (self.home / "brief").read_text())  # its work is built on
        self.kill_work()
        self.until(lambda: len(self.ledger()) == 2, "the second one")
        self.stays(2)
        self.assertIn("failed to end twice", self.states()["t"])
        self.call("retry", "t")
        (self.home / "finish").touch()
        self.ended("stopped", "stopped", "done")

    def test_one_that_dies_as_it_tidies_up_does_not_make_it_wait(self):
        """Its script is gone right after `watch` tidied up. Nothing is started for it then, which would find nothing to do."""
        code = f"""import os, signal, sys, time; sys.path[:0] = {PATHS}; import autopilot, always, worker
worker.GRACE, always.FRESH, always.AGAIN, tidy, kill = 2, 0.3, 0.3, worker.tidy_up, {str(self.home / 'kill')!r}
def and_then(config):
    tidy(config)
    if os.path.exists(kill):
        os.kill(int(open(kill).read()), signal.SIGKILL)
        os.remove(kill)
        time.sleep(0.5)
worker.tidy_up = and_then
autopilot.main()"""
        self.watchers.append(subprocess.Popen([sys.executable, "-c", code, "watch"], env=self.env | {"AUTOPILOT_TICK": "0.1"}, start_new_session=True,
                                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
        for n in (1, 2):
            self.wait_for("working")
            (self.home / "working").unlink()
            (self.home / "kill.new").write_text(str(self.ledger("claim")[-1]["pid"]))
            (self.home / "kill.new").rename(self.home / "kill")
            self.until(lambda: len(self.ledger()) == n, "it is written down")
        self.says("Nothing is ready")
        self.assertNotIn("nothing ready", (self.home / "work.log").read_text())
        self.call("retry", "t")
        (self.home / "finish").touch()
        self.ended("stopped", "stopped", "done")

    def test_it_ends_itself_only_when_its_files_can_be_read(self):
        copy = self.copy()
        shutil.copytree(ROOT / "agents", copy / "agents")
        (self.home / "queue/t.toml").unlink()

        def watch():
            self.watchers.append(subprocess.Popen([sys.executable, copy / "autopilot.py", "watch"], env=self.env | {"AUTOPILOT_TICK": "0.1"}, stdout=subprocess.PIPE, text=True))
            return self.watchers[-1]
        p = watch()
        self.says("Nothing to do")
        good = (copy / "core/always.py").read_text()
        (copy / "core/always.py").write_text(good + "\ndef half(")
        time.sleep(1)
        self.assertIsNone(p.poll())
        (copy / "core/always.py").write_text(good)
        self.assertEqual(p.wait(PATIENCE), 0)
        p = watch()
        self.add("t")
        self.wait_for("working")
        (copy / "core/always.py").write_text(good + "\n")
        time.sleep(1)
        self.assertIsNone(p.poll())  # not while a task runs
        (self.home / "finish").touch()
        self.assertEqual(p.wait(PATIENCE), 0)

    def test_work_waits_for_a_worker_that_is_being_stopped(self):
        self.fake("stubborn")
        first = self.watch()
        self.wait_for("working")
        first.kill()
        self.kill_work()
        self.fake("done")
        self.limit(unreviewed_per_repo=9)
        self.press_pause()  # so that only `work` below starts something
        self.watch()
        time.sleep(1)  # into the two seconds it is given to end
        (self.home / "controls.json").unlink()
        self.assertNotEqual(self.work().get("reason"), "another run is at work")
        self.assertGone(int((self.home / "shell").read_text()))

    def press_pause(self):
        (self.home / "controls.json").write_text('{"held": true}')

    def test_off_leaves_the_running_task_alone(self):
        self.watch()
        self.wait_for("working")
        self.call("off")
        os.killpg(self.watchers[-1].pid, signal.SIGTERM)  # which is what launchd does
        self.watchers[-1].wait()
        (self.home / "finish").touch()
        self.ended("done")


class OnAndOff(Base):
    def switch(self, how, home=None, **env):
        """Runs it from a copy with a .git folder, because it refuses to run from a worktree."""
        copy = self.dir / "copy"
        if not copy.exists():
            self.copy()
            (copy / ".git").mkdir()
        p = subprocess.run([sys.executable, copy / "autopilot.py", how], env=self.env | env, capture_output=True, text=True)
        return json.loads(p.stdout) if p.returncode == 0 else p.stderr.strip()

    def agents(self):
        folder = self.dir / "agents"
        return {p.name: plistlib.loads(p.read_bytes()) for p in folder.glob("*")} if folder.exists() else {}

    def test_on_and_off(self):
        self.assertIn("localhost", self.switch("on")["page"])
        jobs = self.agents()
        self.assertEqual(sorted(j["ProgramArguments"][-1] for j in jobs.values()), ["page", "watch"])
        for job in jobs.values():
            self.assertTrue(job["RunAtLoad"] and job["KeepAlive"])
            self.assertEqual(job["EnvironmentVariables"]["PATH"], self.env["PATH"])
        self.assertEqual(sum('"bootstrap"' in line for line in (self.home / "launchctl").read_text().splitlines()), 2)
        self.switch("on")
        self.assertEqual(len(self.ledger("on")), 1)  # a second time clears nothing
        (self.home / "controls.json").write_text('{"held": true}')
        self.assertFalse(self.switch("off")["on"])
        self.assertEqual(self.agents(), {})
        self.assertFalse(json.loads((self.home / "controls.json").read_text())["held"])
        self.assertEqual(len(self.ledger("off")), 1)
        self.call("go-on")  # which switches nothing on
        self.assertEqual(self.ui_program(), [False, True])

    def ui_program(self):
        code = (f"import sys, json; sys.path[:0] = {PATHS}; import always, history; "
                "print(json.dumps([always.program()['on'], history.lately() is None]))")
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def test_on_leaves_nothing_behind_when_it_cannot_work(self):
        self.assertIn("refused", self.switch("on", refuse="1"))
        self.assertEqual(self.agents(), {})
        copy = self.dir / "copy"
        (copy / ".git").rmdir()
        (copy / ".git").write_text("gitdir: elsewhere")
        self.assertIn("worktree", self.switch("on"))
        self.assertEqual(self.agents(), {})
