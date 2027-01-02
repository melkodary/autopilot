"""Running a task next to others: "Run now" while something runs."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from base import PATHS, PATIENCE
from test_always import Watching
from test_follow_up import PR as FOLLOWED, Following
from test_stacking import Stacking

# What `watch` did before several tasks could run at once: once it gets the ledger's lock for itself, it takes every
# claim without a result as left behind.
OLD_WATCH = r'''
import fcntl, json, sys, time
home = sys.argv[1]
lock = open(home + "/watch.lock", "a")
fcntl.flock(lock, fcntl.LOCK_EX)
open(home + "/watch.json", "w").write(json.dumps({"kind": "running", "text": "", "results": 0, "starts": None}))
while True:
    with open(home + "/ledger.jsonl", "a") as ledger:
        try:
            fcntl.flock(ledger, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            log = [json.loads(line) for line in open(home + "/ledger.jsonl")]
            for c in [e for e in log if e["type"] == "claim"]:
                if c["session"] not in [e["session"] for e in log if e["type"] == "result"]:
                    ledger.write(json.dumps({"type": "result", "status": "stopped", "orphan": True, "task": c["task"], "session": c["session"]}) + "\n")
            open(home + "/looked", "a").write("x")
    time.sleep(0.05)
'''
# A run from before: it has the ledger's lock for itself, and its claim names no lock of its own.
OLD_RUN = r'''
import fcntl, json, os, sys, time
home = sys.argv[1]
ledger = open(home + "/ledger.jsonl", "a")
fcntl.flock(ledger, fcntl.LOCK_EX)
ledger.write(json.dumps({"type": "claim", "run": "n", "branch": "b", "pid": os.getpid(), "task": "t", "repo": "one", "version": "v", "session": "old",
                         "at": sys.argv[2]}) + "\n")
ledger.flush()
open(home + "/old", "w").close()
time.sleep(60)
'''


class Several:
    """What the groups below share."""

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, decisions, history, merging, stacking, store; merging.time.sleep = lambda s: None; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def go(self, *names, fake="steps", **env):
        """"Run now" on each, one after the other. They work until they are told to finish."""
        for name in names:
            (self.home / f"fake-{name}").write_text(fake)
            (self.home / f"working-{name}").unlink(missing_ok=True)
            ran = self.start("run", name, **env)
            self.addCleanup(ran.communicate)
            self.addCleanup(ran.terminate)
            self.wait_for(f"working-{name}")
        return ran

    def finish(self, *names):
        for name in names:
            (self.home / f"finish-{name}").touch()

    def ends(self, *names):
        """Lets these finish, and waits until they have."""
        self.finish(*names)
        self.until_all(lambda: {r["task"] for r in self.ledger()} >= set(names))

    def until_all(self, true):
        end = time.time() + PATIENCE
        while not true():
            self.assertLess(time.time(), end, [(r["task"], r["status"], r.get("error")) for r in self.ledger()])
            time.sleep(0.05)

    def runs(self):
        return self.call("list")["running"]

    def script(self, name):
        """The process that looks after this task's worker."""
        return next(c["pid"] for c in reversed(self.ledger("claim")) if c["task"] == name)

    def worker(self, name):
        return int((self.home / f"pid-{name}").read_text())

    def there(self, pid):
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False

    def results(self):
        return [(r["task"], r["status"]) for r in self.ledger()]


class Alongside(Several, Watching):
    def setUp(self):
        super().setUp()
        self.env |= {"AUTOPILOT_TICK": "0.1", "AUTOPILOT_CHECK": "0.3"}
        self.limit(unreviewed_per_repo=9)
        for name, repo in (("t", "one"), ("u", "one"), ("v", "two"), ("w", "one")):
            self.add(name, repo=repo)


class Running(Alongside):
    def test_three_run_and_pausing_one_leaves_the_others_alone(self):
        self.env["FAKE"] = "steps"
        for name in "tuv":
            self.assertIsNone(self.ui(f"actions.run_now({name!r})"))
            self.wait_for(f"working-{name}")
            time.sleep(1.1)  # the ledger's times are whole seconds
        queue = self.ui("data.queue()")
        self.assertEqual([(r["id"], r["repo"], r["asked"]) for r in queue["runs"]], [("t", "one", False), ("u", "one", False), ("v", "two", False)])
        self.assertEqual(sorted({r["from"] for r in queue["runs"]}), [r["from"] for r in queue["runs"]])
        self.assertEqual(queue["running"], queue["runs"][0])  # all that a tab from before knows
        self.assertEqual(([t["id"] for t in queue["tonight"]], queue["tonight"][0]["able"], list(queue["edit"])), (["w"], True, ["w"]))
        self.assertEqual(self.ui("data.nights()[0]['headline']"), "Three running")
        self.assertIsNone(self.ui("actions.pause('u', True)"))
        self.until(lambda: self.ledger(), "the pause")
        self.assertEqual(self.results(), [("u", "paused")])
        self.assertEqual((self.runs(), self.there(self.worker("t")), self.there(self.worker("v"))), (["t", "v"], True, True))
        queue = self.ui("data.queue()")
        self.assertEqual(([r["id"] for r in queue["runs"]], [(p["id"], p["able"]) for p in queue["paused"]]), (["t", "v"], [("u", True)]))
        self.assertIsNone(self.ui("actions.run_now('u')"))  # it goes on next to them
        self.assertEqual(self.runs(), ["t", "v", "u"])
        self.ends("t", "v")
        self.finish("u")
        self.until(lambda: len(self.ledger()) == 4, "all results")
        self.assertEqual({r["status"] for r in self.ledger()[1:]}, {"done"})
        self.assertEqual(len({c["session"] for c in self.ledger("claim")}), 3)
        self.assertEqual(list((self.home / "running").iterdir()), [])

    def test_only_one_runs_by_itself(self):
        self.go("t", "v")
        (self.home / "fake-u").write_text("steps")
        self.watch()
        self.stays(2)
        self.assertEqual(self.work()["reason"], "another run is at work")
        self.ends("t")
        self.stays(2)
        self.assertIsNone(self.ui("actions.pause('v', True)"))
        self.wait_for("working-u")
        self.assertEqual((self.runs(), self.results()), (["u"], [("t", "done"), ("v", "paused")]))
        self.stays(3)

    def test_the_same_task_never_runs_twice(self):
        (self.home / "fake-t").write_text("steps")
        four = [self.start("run", "t") for _ in range(4)]
        self.wait_for("working")
        self.until(lambda: sum(p.poll() is not None for p in four) == 3, "three refusals")
        said = [p.communicate()[1] for p in four if p.poll() is not None]
        self.assertTrue(all("t can't run now: running" in s for s in said), said)
        self.finish("t")
        for p in four:
            p.communicate(timeout=50)
        self.assertEqual((len(self.ledger("claim")), self.results()), (1, [("t", "done")]))

    def test_a_stale_tab_is_told_that_it_runs_already(self):
        self.go("t")
        self.assertEqual(self.ui("actions.run_now('t')"), "\u201cT\u201d runs already.")
        (self.home / "fake-u").write_text("steps")
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions; print(json.dumps(actions.run_now('u')))"
        both = [subprocess.Popen([sys.executable, "-c", code], env=self.env, stdout=subprocess.PIPE, text=True) for _ in range(2)]  # two tabs at once
        said = [json.loads(p.communicate(timeout=60)[0]) for p in both]
        self.assertEqual(sorted(s is None for s in said), [False, True], said)
        self.ends("t", "u")

    def test_one_whose_script_is_gone_is_tidied_up_while_the_others_go_on(self):
        self.go("t", "u", "v")
        gone = {name: self.worker(name) for name in "tuv"}
        os.kill(self.script("u"), signal.SIGKILL)
        self.assertEqual(self.runs(), ["t", "v"])
        time.sleep(0.5)
        self.assertTrue(self.there(gone["u"]))  # nobody looks yet, so its file stays as it is
        self.assertIn("that task is running", self.call("remove", "u"))
        self.assertIn("that task is running", self.call("edit", "u", "--task", "x"))
        (self.home / "controls.json").write_text('{"held": true}')
        self.go("w")
        self.assertEqual([(r["task"], r["status"], r["orphan"]) for r in self.ledger()], [("u", "stopped", True)])
        self.assertGone(gone["u"])
        self.watch()
        os.kill(self.script("v"), signal.SIGKILL)
        self.until(lambda: len(self.ledger()) == 2, "the second one")
        self.assertEqual([(r["task"], r["status"], r["orphan"]) for r in self.ledger()][1:], [("v", "stopped", True)])
        self.assertGone(gone["v"])
        self.stays(4)
        self.assertEqual((self.runs(), self.there(gone["t"])), (["t", "w"], True))
        self.ends("t", "w")
        self.assertEqual(sorted(self.results()), [("t", "done"), ("u", "stopped"), ("v", "stopped"), ("w", "done")])

    def test_without_its_locks_file_a_run_is_judged_by_its_process(self):
        self.go("t", "u")
        for file in (self.home / "running").iterdir():
            file.unlink()
        self.assertEqual(self.runs(), ["t", "u"])
        self.watch()
        self.go("v")
        self.stays(3)
        self.assertEqual(self.ledger(), [])
        self.ends("t", "u", "v")

    def test_both_pause_at_a_mark_and_go_on_one_after_the_other(self):
        self.go("t", "v")
        for name in "uw":
            self.call("remove", name)
        self.watch()
        self.use(5, five=86)
        self.until(lambda: len(self.ledger()) == 2, "both pause")
        self.assertEqual({r["status"] for r in self.ledger()}, {"paused"})
        first, second = (r["task"] for r in self.ledger())
        self.assertEqual([(p["id"], p["by_owner"]) for p in self.ui("data.queue()['paused']")], [(first, False), (second, False)])
        self.assertEqual(self.call("next", "--run", "x")["next"]["attempt"], 1)
        self.stays(2)
        for name in (first, second):
            (self.home / f"working-{name}").unlink()
        self.use(5)
        self.wait_for(f"working-{first}")
        self.stays(3)
        self.assertEqual(self.runs(), [first])
        self.finish(first)
        self.wait_for(f"working-{second}")
        self.finish(second)
        self.until(lambda: len(self.ledger()) == 4, "both end")
        self.assertEqual(self.results()[2:], [(first, "done"), (second, "done")])

    def test_the_rate_pauses_only_the_one_that_autopilot_started(self):
        (self.home / "fake-t").write_text("steps")
        self.call("order", "t")
        self.watch()
        self.wait_for("working-t")
        self.go("v")
        self.use(5, five=60, hours=3)  # 20% in half an hour, and three hours to go

        def an_hour_of_use():
            draft = self.home / "usage.json.next"
            draft.write_text(json.dumps({"usage": {}, "at": "2026-01-01T00:00:00+00:00", "hour": [[time.time() - 1800, 40]]}))
            draft.replace(self.home / "usage.json")
            time.sleep(1)
            return 40 in [used for _, used in json.loads((self.home / "usage.json").read_text())["hour"]]
        self.until(an_hour_of_use, "the hour of use stays")
        self.transcript("mine/a.jsonl")
        self.until(lambda: self.ledger(), "the pause")
        self.assertEqual(self.results(), [("t", "paused")])
        self.assertIn("rate", self.ledger()[0]["error"])
        self.stays(2)
        self.assertEqual(self.runs(), ["v"])

    def test_every_running_one_is_named_and_kept(self):
        self.go("t", "u", "v")
        self.assertEqual(self.call("next", "--run", "n")["reason"], "workers are still running: t, u and v")
        for name in "tuv":
            self.assertIn("is running", self.call("remove", name))
            self.assertIn("is running", self.call("edit", name, "--task", "x"))
            self.assertIn("can't run now: running", self.call("run", name))
        self.assertEqual(self.call("off")["now"], "t, u and v are still running, and end or pause by themselves.")
        self.assertIsNone(self.ui("actions.pause('v', True)"))
        self.until(lambda: self.ledger(), "the pause")
        self.assertEqual(self.results(), [("v", "paused")])

    def test_the_page_sees_at_once_what_started_or_ended(self):
        self.go("t", "u")
        code = (f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; "
                "look = lambda: print(json.dumps([data.answers['/program'].get()['running'], [r['id'] for r in data.answers['/queue'].get()['runs']]]), flush=True); "
                "[look() for _ in sys.stdin]")
        page = subprocess.Popen([sys.executable, "-c", code], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(page.communicate)

        def look():
            page.stdin.write("\n")
            page.stdin.flush()
            return json.loads(page.stdout.readline())
        self.assertEqual(look(), [["t", "u"]] * 2)
        self.go("v")
        self.assertEqual(look(), [["t", "u", "v"]] * 2)
        self.ends("t")
        self.assertEqual(look(), [["u", "v"]] * 2)

    def test_another_one_that_is_still_starting(self):
        code = (f"import sys; sys.path[:0] = {PATHS}; import autopilot, fcntl, store, worker; worker.IN_TURN = 0.5; "
                "lock = store.START.open('a'); fcntl.flock(lock, fcntl.LOCK_EX); autopilot.main()")
        p = subprocess.run([sys.executable, "-c", code, "run", "t"], env=self.env, capture_output=True, text=True)
        self.assertIn("another task is still starting. Try again in a moment", p.stderr)
        self.assertEqual(self.ledger("claim"), [])

    def test_two_start_in_one_repo_whose_main_has_moved(self):
        self.remote("one")
        for n in range(2):
            clone = self.dir / f"clone{n}"
            for args in (["clone", "-q", str(self.dir / "one.git"), str(clone)], ["-C", str(clone), "commit", "-q", "--allow-empty", "-m", "more"], ["-C", str(clone), "push", "-q"]):
                subprocess.run(["git", *args], env=self.env, check=True)
            pair = "tu" if not n else "vw"
            if n:
                self.call("remove", "v")
                self.add("v")
            both = [self.start("run", name) for name in pair]
            self.assertEqual([p.communicate(timeout=50)[1] for p in both], ["", ""])
        self.assertEqual(sorted(self.results()), [(name, "done") for name in "tuvw"])


class AnUpdate(Alongside):
    def old(self, script, *args):
        p = subprocess.Popen([sys.executable, "-c", script, str(self.home), *args])
        self.watchers.append(p)
        return p

    def test_under_a_watch_from_before_one_runs_and_a_second_is_refused(self):
        self.old(OLD_WATCH)
        self.wait_for("looked")
        self.go("t")
        looked = (self.home / "looked").read_text()
        said = self.ui("actions.run_now('u')")
        self.assertEqual(said, "Autopilot was just updated, and its old version is still at work. Run this one when \u201cT\u201d has ended.")
        self.assertEqual((self.ledger(), (self.home / "looked").read_text()), ([], looked))  # it never got the lock
        self.ends("t")
        self.assertEqual(self.results(), [("t", "done")])

    def test_next_to_a_run_from_before_nothing_starts_and_it_goes_on(self):
        old = self.old(OLD_RUN, datetime.now(timezone.utc).isoformat(timespec="seconds"))
        self.wait_for("old")
        self.assertIn("its old version is still at work. Run this one when \u201cT\u201d has ended", self.ui("actions.run_now('u')"))
        self.assertEqual(self.work()["reason"], "another run is at work")
        self.watch()
        self.stays(1)
        self.assertEqual((self.ledger(), old.poll(), self.runs()), ([], None, ["t"]))
        old.kill()
        old.wait()
        self.until(lambda: self.ledger(), "its result")
        self.assertTrue(self.ledger()[0]["orphan"])

    def test_a_newer_watch_says_so_as_soon_as_it_is_there(self):
        self.go("t")
        (self.home / "watch.json").write_text(json.dumps({"kind": "running", "text": "", "results": 0}))
        self.watch()
        self.until(lambda: json.loads((self.home / "watch.json").read_text()).get("several"), "the mark")
        self.go("u")
        self.assertEqual(self.runs(), ["t", "u"])


class InARow(unittest.TestCase):
    """Each row of the table in the spec. A ledger is written as letters: a task that starts, and how it ends. Nothing runs, so this
    asks the functions themselves: a Python for each question took most of the time."""

    def setUp(self):
        sys.path[:0] = PATHS
        import always
        import history
        import store
        import usage
        self.always, self.history, self.store, self.usage = always, history, store, usage
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        for module, name, file in ((store, "LOCAL", ""), (store, "LEDGER", "ledger.jsonl"), (always, "STATUS", "watch.json")):
            patch = mock.patch.object(module, name, self.home / file)
            patch.start()
            self.addCleanup(patch.stop)

    def log(self, *steps):
        at, log = "2026-01-01T00:00:00+00:00", [{"type": "on"}]
        for task, what in (step.split(" ", 1) for step in steps):
            log.append({"type": what, "task": task, "session": task} if what in ("claim", "go_on") else {"type": "result", "status": what, "task": task, "session": task})
        self.store.LEDGER.write_text("".join(json.dumps(e | {"at": at}) + "\n" for e in log))  # all in the same second
        return self.history.stopped_itself()

    def waits(self):
        """Whether it waits for a reset."""
        watch = self.always.Watch()
        watch.read_usage = lambda wait: {}
        return watch.after_a_limit({"features": {"follow_plan": True}}) > 0

    def test_three_at_a_limit_together_are_one(self):
        together = ("a claim", "b claim", "c claim", "a limited", "b limited", "c limited")
        self.assertIsNone(self.log(*together))
        self.assertTrue(self.waits())
        self.assertIsNone(self.log(*together, "d claim", "d limited"))
        self.assertIn("three tasks in a row hit a usage limit", self.log(*together, "d claim", "d limited", "e claim", "e limited"))

    def test_one_that_ends_well_first_hides_no_failure_after_it(self):
        beside = ("a claim", "b claim", "a done", "b failed")
        self.assertIsNone(self.log(*beside))
        self.assertIn("two tasks in a row failed", self.log(*beside, "c claim", "c failed"))
        self.assertIsNone(self.log("a claim", "b claim", "c claim", "a done", "b failed", "c failed"))  # these two are beside each other
        self.log("a claim", "b claim", "a done", "b limited")
        self.assertTrue(self.waits())

    def test_two_that_fail_together_are_one(self):
        self.assertIsNone(self.log("a claim", "b claim", "a failed", "b failed"))
        self.assertIsNone(self.log("a claim", "b claim", "a failed", "b runaway"))

    def test_one_after_the_other_are_two(self):
        self.assertIn("two tasks in a row failed", self.log("a claim", "a failed", "b claim", "b failed"))
        self.assertIn("two tasks in a row failed", self.log("a claim", "b claim", "a failed", "c claim", "b failed", "c failed"))

    def test_one_that_ran_beside_two_failures_changes_nothing(self):
        two = ("a claim", "a failed", "x claim", "b claim", "b failed")
        for how in ("done", "failed", "limited"):
            self.assertIn("two tasks in a row failed", self.log(*two, f"x {how}"))
        self.assertIsNone(self.log(*two, "x done", "y claim", "y done"))  # started by the owner after that
        self.assertIsNone(self.log(*two, "- go_on", "x failed"))
        self.assertIn("two tasks", self.log(*two, "- go_on", "x failed", "y claim", "y failed"))

    def test_a_success_beside_a_failure_does_not_clear_it(self):
        self.assertIn("two tasks in a row failed", self.log("a claim", "b claim", "a failed", "b done", "c claim", "c failed"))
        self.assertIsNone(self.log("a claim", "a failed", "b claim", "b done", "c claim", "c failed"))

    def test_a_paused_session_counts_from_when_it_went_on(self):
        self.assertIn("two tasks", self.log("a claim", "b claim", "a paused", "b failed", "a claim", "a failed"))

    def test_what_ended_beside_a_limit_does_not_end_the_wait(self):
        self.log("a claim", "b claim", "a limited", "b done")
        self.assertTrue(self.waits())
        self.log("a claim", "b claim", "a failed", "b limited")
        self.assertTrue(self.waits())
        self.log("a claim", "a limited", "b claim", "b done")
        self.assertFalse(self.waits())

    def test_an_older_reading_that_comes_later_is_passed_over(self):
        now = datetime.now().astimezone()

        def save(five, began):
            return [used for _, used in self.usage.save({"five_hour": (five, None), "weekly": (5, None)}, began)]
        self.assertEqual(save(50, now), [50])
        self.assertEqual(save(60, datetime.now().astimezone()), [50, 60])
        self.assertEqual(save(59, now - timedelta(seconds=5)), [50, 60])
        self.assertEqual(json.loads((self.home / "usage.json").read_text())["usage"]["five_hour"], 60)
        self.assertEqual(save(4, datetime.now().astimezone()), [4])  # a reset


class InARowWhileItRuns(Alongside):
    def test_three_at_a_limit_together_while_it_runs(self):
        for name in "tuv":
            self.go(name, fake="held:error:You've hit your session limit")
        self.watch()
        (self.home / "finish").touch()
        self.until(lambda: len(self.ledger()) == 3, "all three")
        self.assertEqual({r["status"] for r in self.ledger()}, {"limited"})
        self.says("a task hit a usage limit. Starts again on")
        self.stays(3)
        self.assertIsNone(self.ui("history.stopped_itself()"))

    def test_it_stays_off_when_one_beside_two_failures_ends_well(self):
        self.go("v")
        for name in "tu":
            (self.home / f"fake-{name}").write_text("error:broken")
            self.assertEqual(self.call("run", name)["status"], "failed")
        self.watch()
        self.ends("v")
        self.says("two tasks in a row failed")
        self.stays(3)


class OnOnePr(Several, Stacking):
    """Tasks a to d, each on the PR of the one before, and others that link one of those."""

    use = Watching.use

    def setUp(self):
        super().setUp()
        self.use(5)  # without a reading, a run pauses after a while: then nobody is at its PR, and it is pushed to
        self.limit(unreviewed_per_repo=9)
        self.built = {id: self.build(id) for id in "abc"}

    def test_a_pr_that_any_running_task_works_on_is_left_alone(self):
        for name, source in (("x", "docs/a.md"), ("one-fix", self.pr["b"] + "/files"), ("y", self.pr["c"])):  # the second and the third
            self.add(name, source=source)
            self.add(f"again-{name}", source=source)
            self.go(name)
        self.commit_to(self.open["a"][0], "late.txt", "x\n")
        before = {id: self.remote_git("rev-parse", self.built[id]["branch"]) for id in "bc"}
        for id, by, number in (("b", "one-fix", 2), ("c", "y", 3)):
            self.assertEqual(self.ui(f"actions.run_now('again-{by}')"), f"\u201c{'Fix' if by == 'one-fix' else 'Y'}\u201d is working on the same PR, #{number}. Run this one when that no longer runs.")
            self.assertIn(f"The task {by} is working on this PR now", self.ui(f"merging.about(store.load_config(), {id!r})['text']"))
            self.assertIn("Not merged", self.ui(f"actions.merge({ {'task': id, 'head': before[id], 'failed': False}!r})"))
        self.catch_up()
        self.assertEqual({id: self.remote_git("rev-parse", self.built[id]["branch"]) for id in "bc"}, before)
        self.go("again-x")  # it links no PR
        self.ends("one-fix", "y")
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{self.built['c']['branch']}:late.txt"), "x")

    def test_a_pr_that_was_opened_in_this_run(self):
        url = "https://github.com/o/r/pull/9"
        self.add("x")
        self.add("new")
        self.add("review", source=url)
        self.open["new"] = ["feat/new", "OPEN"]
        self.pr["new"] = url
        self.sync()
        self.go("x")
        self.go("new", BRANCH="feat/new")
        said = "\u201cNew\u201d is working on the same PR, #9"
        self.assertIn(said, self.call("run", "review"))
        self.assertIsNone(self.ui("actions.pause('new', True)"))
        self.until_all(lambda: ("new", "paused") in self.results())
        self.go("review")
        self.assertIn(said.replace("New", "Review"), self.call("run", "new"))  # the other way round: paused, with its PR open

    def test_a_pr_that_an_earlier_try_opened(self):
        url = "https://github.com/o/r/pull/9"
        self.add("new")
        self.add("review", source=url)
        self.go("new", BRANCH="feat/new")
        self.open["new"], self.pr["new"] = ["feat/new", "OPEN"], url
        self.sync()
        os.kill(self.script("new"), signal.SIGKILL)
        self.go("new")  # again, on a branch of its own
        self.until_all(lambda: ("new", "stopped") in self.results() and self.runs() == ["new"])
        self.assertIn("\u201cNew\u201d is working on the same PR, #9", self.call("run", "review"))
        self.assertEqual(self.ui("[sorted(prs) for _, prs in stacking.at_work(store.load_config())]"), [[url]])  # for "Merge" and catch_up

    def test_a_group_works_on_what_its_tasks_left(self):
        url = "https://github.com/o/r/pull/9"
        for name, source in (("new", "docs/a.md"), ("other", "docs/a.md"), ("x", "docs/a.md"), ("review", url)):
            self.add(name, source=source)
        self.go("new", BRANCH="feat/new")
        self.open["new"], self.pr["new"] = ["feat/new", "OPEN"], url
        self.sync()
        os.kill(self.script("new"), signal.SIGKILL)
        self.until_all(lambda: self.runs() == [])
        self.assertIn("new is running", self.call("group", "new", "other"))  # its worker may be, as nobody has stopped it yet
        self.go("x")
        name = self.call("group", "new", "other")["grouped"]
        self.go(name)
        self.assertEqual(self.runs(), ["x", name])
        said = "\u201cNew, and 1 more\u201d is working on the same PR, #9"
        self.assertIn(said, self.call("run", "review"))
        self.assertEqual([r["name"] for r in self.ui("data.queue()['runs']")], ["X", "New, and 1 more"])
        for refused in (("edit", "other", "--task", "New."), ("ungroup", "other"), ("ungroup", name), ("remove", "other")):
            self.assertIn("running", self.call(*refused), refused)
        os.kill(self.script(name), signal.SIGKILL)
        self.until_all(lambda: self.runs() == ["x"])
        self.assertIn("running", self.call("ungroup", name))

    def test_a_pr_whose_worker_lost_its_script_is_left_alone(self):
        self.add("fix", source=self.pr["b"])
        self.add("x")
        self.go("fix")
        worker, before = self.worker("fix"), self.remote_git("rev-parse", self.built["b"]["branch"])
        os.kill(self.script("fix"), signal.SIGKILL)
        self.until_all(lambda: self.runs() == [])
        self.commit_to(self.open["a"][0], "late.txt", "x\n")
        self.assertIn("The task fix is working on this PR now", self.ui("merging.about(store.load_config(), 'b')['text']"))
        self.assertTrue(self.there(worker))
        self.go("x")  # it brings the PRs up to date, and only then ends that worker
        self.assertEqual(self.remote_git("rev-parse", self.built["b"]["branch"]), before)
        self.assertGone(worker)
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{self.built['b']['branch']}:late.txt"), "x")

    def test_several_fetch_a_branch_that_has_moved(self):
        branch = self.open["a"][0]
        code = f"""import sys, threading; sys.path[:0] = {PATHS}; import github; from pathlib import Path
ready, found = threading.Barrier(4), []
def fetch():
    ready.wait()
    found.append(github.fetch_branch(Path({str(self.root / 'one')!r}), {branch!r}))
callers = [threading.Thread(target=fetch) for _ in range(4)]
[t.start() for t in callers] + [t.join() for t in callers]
print(*found)"""
        for n in range(4):
            self.commit_to(branch, "late.txt", f"{n}\n")
            found = subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).split()
            self.assertEqual(found, [self.remote_git("rev-parse", branch)] * 4)

    def test_a_task_that_starts_while_its_pr_is_brought_up_to_date(self):
        self.add("fix", source=self.pr["b"])
        (self.home / "fake-fix").write_text("steps")
        self.commit_to(self.open["a"][0], "late.txt", "x\n")
        before = self.remote_git("rev-parse", self.built["b"]["branch"])
        # It starts right before the push, when everything was looked at already.
        code = f"""import sys, subprocess, time; sys.path[:0] = {PATHS}; import history, shell, stacking, store
git, ran = shell.git, []
def slow(repo, *args):
    if args[0] == "commit-tree" and not ran:
        ran.append(subprocess.Popen([sys.executable, str(store.ROOT / "autopilot.py"), "run", "fix"], stdout=subprocess.DEVNULL))
        while not history.running(store.load_config()):
            time.sleep(0.05)
    return git(repo, *args)
shell.git = slow
stacking.catch_up(store.load_config())
print(len(ran), flush=True)
ran[0].wait()"""
        p = subprocess.Popen([sys.executable, "-c", code], env=self.env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.communicate)
        self.addCleanup(self.finish, "fix")
        self.assertEqual(p.stdout.readline().strip(), "1")
        self.assertEqual((self.runs(), self.remote_git("rev-parse", self.built["b"]["branch"])), (["fix"], before))
        self.assertNotIn("failed", [e["how"] for e in self.ledger("stack")])
        self.ends("fix")
        p.wait(timeout=50)
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{self.built['b']['branch']}:late.txt"), "x")


class ChangesAlongside(Several, Following):
    """Changes to the decisions of `t`, made while another task runs."""

    def test_they_are_made_next_to_another_task(self):
        self.add("u")
        self.go("u")
        (self.home / "fake-t").write_text("steps")
        self.assertIsNone(self.send(now=True))
        runs = self.ui("data.queue()['runs']")
        self.assertEqual([(r["id"], r["name"], r["of"], r["changes"]) for r in runs], [("u", "U", "U", 0), ("t", "T: 2 changes", "T", 2)])
        self.assertIn("being made now", self.back())
        self.assertIn("working on this PR now", self.merge_text()["text"])
        self.assertIsNone(self.ui("actions.pause('t', True)"))
        self.until(lambda: len(self.ledger()) == 2, "the pause")
        self.assertEqual((self.runs(), self.results()[-1]), (["u"], ("t", "paused")))
        self.assertIsNone(self.back())

    def test_they_cannot_be_taken_back_while_a_worker_without_its_script_makes_them(self):
        (self.home / "fake-t").write_text("steps")
        self.assertIsNone(self.send(now=True))
        self.wait_for("working-t")
        os.kill(self.script("t"), signal.SIGKILL)
        self.until(lambda: self.runs() == [], "its script is gone")
        self.assertTrue(self.there(self.worker("t")))
        self.assertIn("being made now", self.back())
        self.assertIn("working on this PR now", self.merge_text()["text"])
        self.add("u")
        self.go("u")  # this ends that worker
        self.assertGone(self.worker("t"))
        self.assertIsNone(self.back())

    def test_they_are_refused_next_to_a_review_of_the_same_pr(self):
        self.add("u", repo="two")
        self.add("review", source=FOLLOWED)
        self.go("u", "review")
        said = self.send(now=True)
        self.assertEqual(said, "\u201cReview\u201d is working on the same PR, #1. Run this one when that no longer runs.")
        self.assertTrue(self.finished())  # nothing is left waiting that the owner didn't queue
        self.assertEqual(self.ui("list(history.sent())"), [])
        self.ends("review")
        (self.home / "fake-t").write_text("steps")
        self.assertIsNone(self.send(now=True))
        self.add("review-2", source=FOLLOWED)
        self.assertIn("\u201cT\u201d is working on the same PR, #1", self.ui("actions.run_now('review-2')"))
