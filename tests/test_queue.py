"""The queue: what is added, what waits, and what runs."""
import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

from base import Base, PATHS, ROOT


class Queue(Base):
    def test_a_task_runs_with_its_model_and_moves_to_finished(self):
        self.add("t", "--model", "fable", "--effort", "max", task='Phase "2" only – ✓')
        result = self.work()
        self.assertEqual((result["task"], result["status"], result["attempt"]), ("t", "done", 1))
        args = (self.home / "args").read_text()
        self.assertIn("--model fable --effort max", args)
        guard = re.search(r"python3 '(.+?)'", args)[1]
        self.assertTrue(Path(guard).samefile(ROOT / "agents" / "guard.py"))
        self.assertIn('"disableAllHooks": false', args)  # or a repo's own settings could switch the guard off
        brief = (self.home / "brief").read_text()
        self.assertIn('Phase "2" only – ✓', brief)
        self.assertIn("Its sources:\n- `docs/a.md`", brief)
        self.assertNotIn("Earlier attempts", brief)
        self.assertTrue((self.home / "queue/finished/t.toml").exists())
        self.assertEqual(self.states(), {})

    def test_add_refuses_what_could_never_run(self):
        self.assertIn("no known task", self.add("x", "--after", "nope"))
        self.assertIn("gpt", self.add("x", "--model", "gpt"))
        self.assertIn("fable", self.add("x", "--model", "fable", repo="two").lower())
        self.assertIn("no such file", self.add("x", source="docs/zzz.md"))
        for path in (str(self.root / "one/docs/a.md"), "../two/docs/a.md"):
            self.assertIn("from the repo's root", self.add("x", source=path))
        (self.root / "one/docs/a.md").write_text("edited")
        self.assertIn("differs", self.add("x"))
        self.assertFalse((self.home / "queue").exists())

    def test_add_accepts_a_dotted_path_and_a_taken_name(self):
        self.add("t", source="./docs/a.md")
        self.assertEqual(self.states(), {"t": "ready"})
        self.assertEqual(self.add("t")["queued"], "t-2")

    def test_a_task_needs_no_file(self):
        self.add("t", source=None, task="Look into saved searches.")
        self.assertEqual(self.work()["status"], "done")
        brief = (self.home / "brief").read_text()
        self.assertTrue(brief.endswith("Look into saved searches."), brief[-80:])
        self.assertIn("empty", self.add("x", task=" "))
        self.assertIn("letters a to z or digits", self.add("!"))

    def test_a_file_waits_until_it_is_on_main(self):
        self.git("one", "switch", "-qc", "feat")
        (self.root / "one/docs/n.md").write_text("new")
        self.commit("one")
        self.assertEqual(self.add("n", source="docs/n.md")["waits_for_main"], ["docs/n.md"])
        self.git("one", "switch", "-q", "main")
        self.assertIn("to reach main", self.states()["n"])
        self.git("one", "merge", "-q", "feat")
        self.assertEqual(self.states()["n"], "ready")
        self.write("one", {"docs/n.md": None})
        self.assertIn("docs/n.md was deleted from main", self.states()["n"])

    def test_a_missing_config_says_what_to_do(self):
        (self.home / "config.json").unlink()
        self.assertIn("config.example.json", self.call("list"))

    def test_a_broken_task_file_does_not_stop_the_rest(self):
        self.add("t")
        (self.home / "queue/broken.toml").write_text("repo = ")
        self.assertIn("can't read", self.states()["broken"])
        for name, line, want in (("typo", 'task = "x"\nfiles = ["docs/a.md"]', "unknown field: files"), ("list", 'task = ["a"]', "task must be text"),
                                 ("none", "sources = []", "task must be text"), ("text", 'task = "x"\nsources = "a.md"', "sources must be a list"),
                                 ("number", 'task = "x"\nafter = 5', "after must be a list"), ("lead", 'task = "x"\norchestrator = "opus"', "orchestrator must")):
            (self.home / f"queue/{name}.toml").write_text(f'repo = "one"\n{line}\n')
            self.assertIn(want, self.states()[name])
        self.assertEqual(self.work()["task"], "t")

    def test_limits_per_repo_and_order(self):
        for id, repo in (("a1", "one"), ("b1", "two"), ("a2", "one"), ("a3", "one")):
            self.add(id, repo=repo)
            path = self.home / f"queue/{id}.toml"
            path.write_text(re.sub("queued = .*", f"queued = 2026-01-01T00:00:0{'a1 b1 a2 a3'.split().index(id)}", path.read_text()))
        self.assertEqual([self.work().get("task") for _ in range(4)], ["a1", "a2", "b1", None])
        self.assertIn("wait for your review", self.states()["a3"])

    def test_fable_can_be_skipped(self):
        self.add("t", "--model", "fable")
        self.assertIn("over its usage limit", self.work(skip=("--skip", "fable"))["held"][0])
        self.assertEqual(self.work()["task"], "t")


class ByTheOwner(Base):
    """Editing, ordering and running a task by hand."""

    def test_an_edit_changes_only_what_is_given_and_starts_afresh(self):
        self.add("t", task="Build it.\n\u2713")
        file = self.home / "queue/t.toml"
        before = file.read_text()
        self.assertIsNone(self.call("edit", "t", "--task", "Build it.\n\u2713", "--source", "docs/a.md", "--model", "opus")["edited"])
        self.assertEqual(file.read_text(), before)  # so it keeps its attempts
        self.work("blocked")
        self.assertIn("blocked", self.states()["t"])
        self.assertEqual(self.call("edit", "t", "--task", 'Say "hi".', "--effort", "low"), {"edited": "t"})
        self.assertEqual(self.states()["t"], "ready")
        queued = next(l for l in before.splitlines() if l.startswith("queued"))
        self.assertIn(queued, file.read_text())
        task, = self.call("list")["tasks"]
        self.assertEqual((task["instruction"], task["sources"], task["model"], task["effort"]), ('Say "hi".', ["docs/a.md"], "opus", "low"))
        self.call("edit", "t", "--source", "")
        self.assertEqual(self.call("list")["tasks"][0]["sources"], [])
        self.assertEqual([p.name for p in (self.home / "queue").iterdir()], ["t.toml"])

    def test_an_edit_leaves_the_default_model_to_the_config(self):
        self.add("x")
        (self.home / "queue/t.toml").write_text('repo = "one"\ntask = "x"\nqueued = 2026-01-01 00:00:00\n')
        self.call("edit", "t", "--task", "y")
        self.assertNotIn("orchestrator", (self.home / "queue/t.toml").read_text())
        self.assertEqual(self.states()["t"], "ready")

    def test_an_edit_refuses_what_could_never_run(self):
        self.add("t")
        self.add("u", "--after", "t")
        self.add("v", "--after", "u")
        for want, *args in (("wait for itself", "t", "--after", "v"), ("wait for itself", "t", "--after", "t"), ("no known task", "t", "--after", "nope"),
                            ("no such file", "t", "--source", "docs/zzz.md"), ("empty", "t", "--task", " "), ("gpt", "t", "--model", "gpt"),
                            ("no task called", "nope", "--task", "x")):
            self.assertIn(want, self.call("edit", *args))
        (self.root / "one/docs/a.md").write_text("edited")
        self.assertEqual(self.call("edit", "t", "--task", "An answer."), {"edited": "t"})  # its old source is left alone
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.assertIn("is running", self.call("edit", "t", "--task", "x"))
        p.terminate()
        p.communicate(timeout=50)

    def test_a_task_edited_while_it_is_being_picked_runs_as_edited(self):
        self.add("t")
        code = f"""import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot, store, tasks
pick, file = tasks.pick, store.QUEUE / "t.toml"
def slow(*args):
    found = pick(*args)
    file.write_text(file.read_text().replace("Build it.", "Build less."))
    return found
tasks.pick = slow
autopilot.main()"""
        subprocess.check_output([sys.executable, "-c", code, "work", "--run", "n"], env=self.env, cwd=self.root / "one", text=True)
        self.assertIn("Build less.", (self.home / "brief").read_text())
        self.assertEqual(len(self.ledger("claim")), 1)

    def test_the_owners_order_comes_first_and_is_no_fresh_start(self):
        self.limit(unreviewed_per_repo=9)
        for id, repo in (("a1", "one"), ("a2", "one"), ("a3", "one"), ("b1", "two")):
            self.add(id, repo=repo)
        self.assertIn("no task called nope", self.call("order", "nope"))
        self.call("order", "b1", "a3")
        self.assertEqual(self.call("order", "a3", "a1")["order"], ["a3", "a1", "b1"])
        self.work("empty")
        self.call("order", "a3")
        self.assertEqual(self.work("empty", run="m")["attempt"], 2)
        self.assertEqual([self.work(run="o").get("task") for _ in range(4)], ["a1", "b1", "a2", None])
        self.call("remove", "a3")
        self.assertNotIn("a3", (self.home / "queue/order.json").read_text())

    def test_run_ignores_the_limits_but_nothing_else(self):
        self.limit(unreviewed_per_repo=1)
        for id in "tuv":
            self.add(id)
        self.add("w", "--after", "v")
        self.assertEqual(self.call("run", "u", FAKE="done")["task"], "u")
        self.assertTrue(self.ledger("claim")[0]["run"].endswith("-by-hand"))
        self.assertIn("wait for your review", self.states()["t"])
        self.assertEqual(self.call("run", "t", FAKE="blocked")["status"], "blocked")
        self.assertIn("can't run now: blocked", self.call("run", "t"))
        self.assertIn("can't run now: waits for v", self.call("run", "w"))
        self.assertIn("no task called", self.call("run", "nope"))

    def test_only_one_task_runs_at_a_time(self):
        """By the queue. The owner can run more: see test_alongside.py."""
        self.add("t")
        self.add("u", repo="two")
        by_hand = self.start("run", "t", FAKE="slow")
        self.wait_for("working")
        self.assertEqual(self.work()["reason"], "another run is at work")
        by_hand.terminate()
        by_hand.communicate(timeout=50)
        self.assertEqual(len(self.ledger("claim")), 1)


class Prerequisites(Base):
    def setUp(self):
        super().setUp()
        self.add("p")
        self.add("d", "--after", "p", source="docs/b.md")

    def test_a_blocked_or_failed_one_releases_nothing(self):
        for fake in ("blocked", "empty"):
            self.work(fake)
            self.assertIn("waits for p to be done", self.states()["d"])
            if fake == "blocked":
                self.call("retry", "p")

    def test_a_merged_one_releases_it(self):
        branch = self.work()["branch"]
        self.assertIn("waits for p to be merged", self.states()["d"])
        self.git("one", "merge", "-q", branch)
        self.assertEqual(self.states()["d"], "ready")

    def test_a_squash_merge_counts_even_once_the_branch_is_gone(self):
        result = self.work()
        self.git("one", "merge", "-q", "--squash", result["branch"])
        self.git("one", "commit", "-qm", "squashed")
        self.assertEqual(self.states()["d"], "ready")
        self.git("one", "worktree", "remove", "--force", f".claude/worktrees/{result['branch'].removeprefix('worktree-')}")
        self.git("one", "branch", "-qD", result["branch"])
        (self.root / "one/docs/c.md").write_text("later work")
        self.commit("one")
        self.assertEqual(self.states()["d"], "ready")

    def test_a_failed_fetch_holds_only_what_needs_it(self):
        self.work()
        self.add("other", "--after", "p", repo="two")
        self.add("free", repo="two")
        self.git("one", "remote", "add", "origin", str(self.dir / "gone.git"))
        states = self.states()
        self.assertIn("git fetch failed", states["other"])
        self.assertEqual((states["d"], states["free"]), ("git fetch failed", "ready"))
        self.assertEqual(self.work()["task"], "free")


class Attempts(Base):
    def setUp(self):
        super().setUp()
        self.add("t")

    def test_usage_limits_are_not_attempts(self):
        for text in ("usage limit reached", "You've hit your session limit · resets 3pm", "You've hit your Fable limit"):
            result = self.work("error:" + text, run=text)
            self.assertEqual((result["status"], result["attempt"]), ("limited", 1), text)

    def test_other_limits_are_failures_and_two_hold_the_task(self):
        for n, text in enumerate(("input exceed context limit", "output token limit exceeded"), 1):
            result = self.work("error:" + text)
            self.assertEqual((result["status"], result["attempt"]), ("failed", n))
        self.assertIn("failed 2 times", self.states()["t"])
        self.assertIsNone(self.work()["next"])

    def test_a_stuck_task_starts_afresh_only_when_the_owner_says_so(self):
        self.work("blocked")
        (self.root / "one/docs/a.md").write_text("another idea")
        self.commit("one")
        self.assertIn("blocked, waiting", self.states()["t"])
        self.assertEqual(self.call("retry", "t"), {"retried": "t"})
        self.assertEqual(self.work("partial")["attempt"], 1)
        file = self.home / "queue/t.toml"
        file.write_text(file.read_text().replace("Build it.", "Build the rest."))
        for n in (1, 2):
            self.assertEqual(self.work("empty", run=str(n))["attempt"], n)
        self.assertIn("failed 2 times", self.states()["t"])
        self.call("retry", "t")
        self.assertEqual(self.work(run="3")["attempt"], 1)

    def test_only_a_stuck_task_can_be_retried(self):
        self.assertIn("isn't stuck: ready", self.call("retry", "t"))
        self.assertIn("no task called", self.call("retry", "nope"))

    def test_a_retry_is_told_the_branches_that_hold_work(self):
        self.work("partial", BRANCH="feat/x")
        self.call("retry", "t")
        self.work("empty", run="two")
        self.work(run="three")
        line = next(l for l in (self.home / "brief").read_text().splitlines() if "Earlier attempts" in l)
        self.assertTrue(line.endswith(": `feat/x`"), line)


class Stopping(Base):
    def setUp(self):
        super().setUp()
        self.add("t")

    def test_the_time_limit_ends_a_worker_that_ignores_it(self):
        self.limit(worker_hours=3 / 3600)
        started = time.time()
        result = self.work("deaf", grace=1, BRANCH="feat/slow")
        self.assertLess(time.time() - started, 15)
        self.assertFalse(self.alive())
        self.assertEqual((result["status"], result["branch"]), ("failed", "feat/slow"))
        self.assertIn("stopped after", result["error"])

    def test_stopping_the_script_ends_the_worker_and_is_not_an_attempt(self):
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            (self.home / "working").unlink(missing_ok=True)
            p = self.start("work", "--run", sig.name, FAKE="slow")
            self.wait_for("working")
            p.send_signal(sig)
            _, err = p.communicate(timeout=50)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(sig.name, err)
            self.assertFalse(self.alive())
            self.assertEqual(self.ledger()[-1]["status"], "stopped")
        self.assertEqual(self.work(run="next")["attempt"], 1)

    def test_a_worker_waits_an_hour_for_its_agents(self):
        """Claude Code stops those in the background after 10 minutes, and a review takes longer."""
        self.env["CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"] = "1"  # of the session that autopilot was started from
        self.work()
        self.assertEqual(json.loads((self.home / "calls").read_text())["waits"], "3600000")

    def test_what_a_worker_started_ends_with_it(self):
        self.limit(worker_hours=3 / 3600)
        self.assertEqual(self.work("stubborn", grace=1)["status"], "failed")
        self.assertGone(int((self.home / "shell").read_text()))

    def test_a_long_sleep_does_not_make_a_running_task_look_crashed(self):
        self.limit(stale_claim_hours=0)
        p = self.start("work", "--run", "n", FAKE="slow")
        self.addCleanup(p.communicate)
        self.addCleanup(p.terminate)
        self.wait_for("working")
        self.assertEqual(self.call("list")["running"], ["t"])
        p.terminate()
        p.communicate()
        self.assertEqual(self.call("list")["running"], [])

    def test_a_ledger_that_was_cut_short_is_read_on(self):
        self.work("empty")
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write('{"type": "cla')
        self.assertEqual(self.work()["attempt"], 2)
        lines = (self.home / "ledger.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(l)["type"] for l in lines if l != '{"type": "cla'], ["claim", "result"] * 2)

    def test_a_command_that_hangs_is_ended_with_what_it_started(self):
        code = (f"import sys; sys.path[:0] = {PATHS}; import shell; shell.PATIENCE = 0.5; "
                f"print(shell.run('sh', '-c', 'sleep 62 & echo $! > {self.home}/shell; wait')[0])")
        self.assertEqual(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True, timeout=20).strip(), "124")
        self.assertGone(int((self.home / "shell").read_text()))

    def test_a_worker_that_cannot_start_does_not_stall_the_queue(self):
        result = self.work(AUTOPILOT_CLAUDE="/nowhere/claude")
        self.assertEqual(result["status"], "failed")  # not "stopped", which would be tried again for ever
        self.assertIn("nowhere", result["error"])
        self.assertEqual(self.call("list")["running"], [])
        self.assertEqual(self.work()["attempt"], 2)

    def test_a_task_removed_while_it_is_being_picked_does_not_run(self):
        self.add("u", source="docs/b.md")
        code = f"""import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot, store, tasks
pick = tasks.pick
def slow(*args):
    found = pick(*args)
    if found["next"]["id"] == "t":
        (store.QUEUE / "t.toml").unlink()
    return found
tasks.pick = slow
autopilot.main()"""
        out = subprocess.check_output([sys.executable, "-c", code, "work", "--run", "n"], env=self.env, cwd=self.root / "one", text=True)
        self.assertEqual(json.loads(out)["task"], "u")
        self.assertEqual([c["task"] for c in self.ledger("claim")], ["u"])

    def test_a_running_task_cannot_be_retried(self):
        self.limit(attempts=1)
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.assertIn("isn't stuck: running", self.call("retry", "t"))
        p.terminate()
        p.communicate(timeout=50)

    def test_a_task_can_be_removed_unless_something_needs_it(self):
        self.add("after", "--after", "t")
        self.assertIn("first remove after", self.call("remove", "t"))
        self.assertIn("no task called", self.call("remove", "../t"))
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.call("remove", "after")
        self.assertIn("is running", self.call("remove", "t"))
        p.terminate()
        p.communicate(timeout=50)
        kept = Path(self.call("remove", "t")["kept_as"])
        self.assertEqual(self.states(), {})
        self.assertIn("Build it.", kept.read_text())

    def test_two_runs_cannot_overlap(self):
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.assertEqual(self.work()["reason"], "another run is at work")
        self.assertEqual(self.call("list")["running"], ["t"])
        p.terminate()
        p.communicate(timeout=50)
        self.assertEqual(len(self.ledger("claim")), 1)
