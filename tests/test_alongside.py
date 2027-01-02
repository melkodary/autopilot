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
        return json.loads(self.run_code(code))

    def go(self, *names, fake="steps", **env):
        """"Run now" on each, one after the other. They work until they are told to finish."""
        for name in names:
            (self.home / f"fake-{name}").write_text(fake)
            (self.home / f"working-{name}").unlink(missing_ok=True)
            ran = self.start("run", name, **env)
            self.addCleanup(ran.communicate, timeout=PATIENCE)  # or a stop that got lost would wait for the brake, for ten minutes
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
    def test_two_run_and_pausing_one_leaves_the_other_alone(self):
        self.env["FAKE"] = "steps"
        for name in "tv":
            self.assertIsNone(self.ui(f"actions.run_now({name!r})"))
            self.wait_for(f"working-{name}")
            time.sleep(1.1 if name == "t" else 0)  # the ledger's times are whole seconds
        queue = self.ui("data.queue()")
        self.assertEqual([(r["id"], r["repo"], r["asked"]) for r in queue["runs"]], [("t", "one", False), ("v", "two", False)])
        self.assertEqual(sorted({r["from"] for r in queue["runs"]}), [r["from"] for r in queue["runs"]])
        self.assertEqual(queue["running"], queue["runs"][0])  # all that a tab from before knows
        self.assertEqual(([t["id"] for t in queue["tonight"]], queue["tonight"][0]["able"], list(queue["edit"])), (["u", "w"], True, ["u", "w"]))
        self.assertEqual(self.ui("data.nights()[0]['headline']"), "Two running")
        self.assertIsNone(self.ui("actions.pause('v', True)"))
        self.until(lambda: self.ledger(), "the pause")
        self.assertEqual(self.results(), [("v", "paused")])
        self.assertEqual((self.runs(), self.there(self.worker("t"))), (["t"], True))
        queue = self.ui("data.queue()")
        self.assertEqual(([r["id"] for r in queue["runs"]], [(p["id"], p["able"]) for p in queue["paused"]]), (["t"], [("v", True)]))
        self.assertIsNone(self.ui("actions.run_now('v')"))  # it goes on next to the other
        self.assertEqual(self.runs(), ["t", "v"])
        self.ends("t")
        self.finish("v")
        self.until(lambda: len(self.ledger()) == 3, "all results")
        self.assertEqual({r["status"] for r in self.ledger()[1:]}, {"done"})
        self.assertEqual(len({c["session"] for c in self.ledger("claim")}), 2)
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

    def test_another_one_that_is_still_starting(self):
        code = (f"import sys; sys.path[:0] = {PATHS}; import autopilot, fcntl, store, worker; worker.IN_TURN = 0.5; "
                "lock = store.START.open('a'); fcntl.flock(lock, fcntl.LOCK_EX); autopilot.main()")
        p = subprocess.run([sys.executable, "-c", code, "run", "t"], env=self.env, capture_output=True, text=True)
        self.assertIn("another task is still starting. Try again in a moment", p.stderr)
        self.assertEqual(self.ledger("claim"), [])

    def test_two_start_in_one_repo_whose_main_has_moved(self):
        self.remote("one")
        clone = self.dir / "clone"
        for args in (["clone", "-q", str(self.dir / "one.git"), str(clone)], ["-C", str(clone), "commit", "-q", "--allow-empty", "-m", "more"], ["-C", str(clone), "push", "-q"]):
            subprocess.run(["git", *args], env=self.env, check=True)
        both = [self.start("run", name) for name in "tu"]
        self.assertEqual([p.communicate(timeout=50)[1] for p in both], ["", ""])
        self.assertEqual(sorted(self.results()), [("t", "done"), ("u", "done")])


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

    def test_limits_together_count_once_and_what_ends_beside_one_does_not_end_the_wait(self):
        together = ("a claim", "b claim", "c claim", "a limited", "b limited", "c limited")
        self.assertIsNone(self.log(*together))
        self.assertTrue(self.waits())
        self.assertIsNone(self.log(*together, "d claim", "d limited"))
        self.assertIn("three tasks in a row hit a usage limit", self.log(*together, "d claim", "d limited", "e claim", "e limited"))
        self.log("a claim", "b claim", "a limited", "b done")
        self.assertTrue(self.waits())
        self.log("a claim", "b claim", "a failed", "b limited")
        self.assertTrue(self.waits())
        self.log("a claim", "a limited", "b claim", "b done")
        self.assertFalse(self.waits())

    def test_which_failures_are_two_in_a_row(self):
        # Failed together: one.
        self.assertIsNone(self.log("a claim", "b claim", "a failed", "b failed"))
        self.assertIsNone(self.log("a claim", "b claim", "a failed", "b runaway"))
        # One after the other: two.
        self.assertIn("two tasks in a row failed", self.log("a claim", "a failed", "b claim", "b failed"))
        self.assertIn("two tasks in a row failed", self.log("a claim", "b claim", "a failed", "c claim", "b failed", "c failed"))
        # One that ends well first hides no failure after it.
        beside = ("a claim", "b claim", "a done", "b failed")
        self.assertIsNone(self.log(*beside))
        self.assertIn("two tasks in a row failed", self.log(*beside, "c claim", "c failed"))
        self.assertIsNone(self.log("a claim", "b claim", "c claim", "a done", "b failed", "c failed"))  # these two are beside each other
        self.log("a claim", "b claim", "a done", "b limited")
        self.assertTrue(self.waits())
        # One that ran beside two failures changes nothing.
        two = ("a claim", "a failed", "x claim", "b claim", "b failed")
        for how in ("done", "failed", "limited"):
            self.assertIn("two tasks in a row failed", self.log(*two, f"x {how}"))
        self.assertIsNone(self.log(*two, "x done", "y claim", "y done"))  # started by the owner after that
        self.assertIsNone(self.log(*two, "- go_on", "x failed"))
        self.assertIn("two tasks", self.log(*two, "- go_on", "x failed", "y claim", "y failed"))
        # A success beside a failure does not clear it.
        self.assertIn("two tasks in a row failed", self.log("a claim", "b claim", "a failed", "b done", "c claim", "c failed"))
        self.assertIsNone(self.log("a claim", "a failed", "b claim", "b done", "c claim", "c failed"))
        # A paused session counts from when it went on.
        self.assertIn("two tasks", self.log("a claim", "b claim", "a paused", "b failed", "a claim", "a failed"))

    def test_an_older_reading_that_comes_later_is_passed_over(self):
        now = datetime.now().astimezone()

        def save(five, began):
            return [used for _, used in self.usage.save({"five_hour": (five, None), "weekly": (5, None)}, began)]
        self.assertEqual(save(50, now), [50])
        self.assertEqual(save(60, datetime.now().astimezone()), [50, 60])
        self.assertEqual(save(59, now - timedelta(seconds=5)), [50, 60])
        self.assertEqual(json.loads((self.home / "usage.json").read_text())["usage"]["five_hour"], 60)
        self.assertEqual(save(4, datetime.now().astimezone()), [4])  # a reset


class OnOnePr(Several, Stacking):
    """Tasks a to d, each on the PR of the one before, and others that link one of those."""

    use = Watching.use

    def setUp(self):
        super().setUp()
        self.use(5)  # without a reading, a run pauses after a while: then nobody is at its PR, and it is pushed to
        self.limit(unreviewed_per_repo=9)
        self.built = {id: self.build(id) for id in "ab"}

    def test_a_pr_that_any_running_task_works_on_is_left_alone(self):
        for name, source in (("x", "docs/a.md"), ("one-fix", self.pr["b"] + "/files")):  # the second one
            self.add(name, source=source)
            self.add(f"again-{name}", source=source)
            self.go(name)
        self.commit_to(self.open["a"][0], "late.txt", "x\n")
        before = self.remote_git("rev-parse", self.built["b"]["branch"])
        self.assertEqual(self.ui("actions.run_now('again-one-fix')"), "\u201cFix\u201d is working on the same PR, #2. Run this one when that no longer runs.")
        self.assertIn("The task one-fix is working on this PR now", self.ui("merging.about(store.load_config(), 'b')['text']"))
        self.assertIn("Not merged", self.ui(f"actions.merge({ {'task': 'b', 'head': before, 'failed': False}!r})"))
        self.catch_up()
        self.assertEqual(self.remote_git("rev-parse", self.built["b"]["branch"]), before)
        self.go("again-x")  # it links no PR
        self.ends("one-fix")
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{self.built['b']['branch']}:late.txt"), "x")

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
