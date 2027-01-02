"""The queue: what is added, what waits, and what runs."""
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from base import Base, PATHS, PATIENCE, ROOT


class Queue(Base):
    def test_a_task_runs_with_its_model_and_moves_to_finished(self):
        self.add("t", "--model", "fable", "--effort", "max", task='Phase "2" only – ✓')
        self.env["CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"] = "1"  # of the session that autopilot was started from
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
        # Claude Code stops agents in the background after 10 minutes, and a review takes longer.
        self.assertEqual(json.loads((self.home / "calls").read_text())["waits"], "3600000")
        self.assertTrue((self.home / "queue/finished/t.toml").exists())
        self.assertEqual(self.states(), {})

    def test_add_takes_what_could_run_and_refuses_the_rest(self):
        self.assertIn("no known task", self.add("x", "--after", "nope"))
        self.assertIn("gpt", self.add("x", "--model", "gpt"))
        self.assertIn("fable", self.add("x", "--model", "fable", repo="two").lower())
        self.assertIn("no such file", self.add("x", source="docs/zzz.md"))
        for path in (str(self.root / "one/docs/a.md"), "../two/docs/a.md"):
            self.assertIn("from the repo's root", self.add("x", source=path))
        self.assertIn("empty", self.add("x", task=" "))
        self.assertIn("letters a to z or digits", self.add("!"))
        (self.root / "one/docs/a.md").write_text("edited")
        self.assertIn("differs", self.add("x"))
        self.assertFalse((self.home / "queue").exists())
        self.add("t", source="./docs/b.md")
        self.assertEqual(self.states(), {"t": "ready"})
        self.assertEqual(self.add("t", source=None)["queued"], "t-2")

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
        (self.home / "config.json").unlink()
        self.assertIn("config.example.json", self.call("list"))

    def test_limits_per_repo_and_order(self):
        for id, repo in (("a1", "one"), ("b1", "two"), ("a2", "one"), ("a3", "one")):
            self.add(id, repo=repo)
            path = self.home / f"queue/{id}.toml"
            path.write_text(re.sub("queued = .*", f"queued = 2026-01-01T00:00:0{'a1 b1 a2 a3'.split().index(id)}", path.read_text()))
        self.assertEqual([self.work().get("task") for _ in range(4)], ["a1", "a2", "b1", None])
        self.assertIn("wait for your review", self.states()["a3"])

    def test_a_removed_task_is_put_back_as_it_was(self):
        def restore(kept):
            code = f"import sys, json; sys.path[:0] = {PATHS}; import store, tasks\ntry: print(json.dumps(tasks.restore(sys.argv[1])))\nexcept store.Refused as e: print(json.dumps(str(e)))"
            return json.loads(self.run_code(code, kept))
        self.add("t")
        self.add("s")
        text = (self.home / "queue/t.toml").read_text()
        kept = Path(self.call("remove", "t")["kept_as"]).name
        for name in ("../queue/s.toml", f"removed/{kept}", "t-20000101-000000.toml", "t.toml", ""):
            self.assertIn("no removed task", restore(name), name)
        self.assertEqual(restore(kept), {"restored": "t"})
        self.assertEqual((self.home / "queue/t.toml").read_text(), text)
        self.assertEqual(json.loads((self.home / "queue/order.json").read_text()), ["s", "t"])  # at the end of the line
        kept = Path(self.call("remove", "t")["kept_as"]).name
        self.add("t", task="Another one.")
        new = (self.home / "queue/t.toml").read_text()
        self.assertEqual(restore(kept), "a task called t is in the queue again")
        self.assertEqual((self.home / "queue/t.toml").read_text(), new)
        # Nor over one that is written between the look and the move.
        late = f"import sys; sys.path[:0] = {PATHS}; import store, tasks\nlook = tasks.line\ntasks.line = lambda config: [look(config), (store.QUEUE / 't.toml').write_text('late')][0]\ntry: tasks.restore(sys.argv[1])\nexcept store.Refused as e: print(e)"
        (self.home / "queue/t.toml").rename(self.home / "aside")
        self.assertIn("in the queue again", self.run_code(late, kept))
        self.assertEqual((self.home / "queue/t.toml").read_text(), "late")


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
        file.write_text('repo = "one"\ntask = "x"\nqueued = 2026-01-01 00:00:00\n')
        self.call("edit", "t", "--task", "y")
        self.assertNotIn("orchestrator", file.read_text())  # the default model is left to the config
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

    def test_what_changes_while_a_task_is_being_picked_counts(self):
        def work(change):
            code = f"""import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot, store, tasks
pick = tasks.pick
def slow(*args):
    found = pick(*args)
    file = store.QUEUE / (found["next"]["id"] + ".toml")
    {change}
    return found
tasks.pick = slow
autopilot.main()"""
            return json.loads(subprocess.check_output([sys.executable, "-c", code, "work", "--run", "n"], env=self.env, cwd=self.root / "one", text=True))
        self.limit(unreviewed_per_repo=9)
        self.add("t")
        work('file.write_text(file.read_text().replace("Build it.", "Build less."))')
        self.assertIn("Build less.", (self.home / "brief").read_text())
        self.assertEqual(len(self.ledger("claim")), 1)
        self.add("u")
        self.add("v", source="docs/b.md")
        self.assertEqual(work('file.unlink() if file.stem == "u" else None')["task"], "v")  # the removed one does not run
        self.assertEqual([c["task"] for c in self.ledger("claim")], ["t", "v"])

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
        self.assertEqual(self.work(run="o")["task"], "a1")  # a3 has had its attempts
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

class Prerequisites(Base):
    def setUp(self):
        super().setUp()
        self.add("p")
        self.add("d", "--after", "p", source="docs/b.md")

    def test_only_a_done_and_merged_one_releases_it(self):
        self.work("blocked")
        self.assertIn("waits for p to be done", self.states()["d"])
        self.call("retry", "p")
        result = self.work()
        self.assertIn("waits for p to be merged", self.states()["d"])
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

    def test_a_usage_limit_is_no_attempt_and_two_failures_hold_the_task(self):
        texts = ["usage limit reached", "You've hit your session limit · resets 3pm", "You've hit your Fable limit",
                 "input exceed context limit", "output token limit exceeded"]
        code = f"import sys; sys.path[:0] = {PATHS}; import claude; print([bool(claude.USAGE_LIMIT.search(t)) for t in {texts!r}])"
        self.assertEqual(self.run_code(code).strip(), "[True, True, True, False, False]")
        result = self.work("error:" + texts[1])
        self.assertEqual((result["status"], result["attempt"]), ("limited", 1))
        for n, text in enumerate(texts[3:], 1):
            result = self.work("error:" + text)
            self.assertEqual((result["status"], result["attempt"]), ("failed", n))
        self.assertIn("failed 2 times", self.states()["t"])
        self.assertIsNone(self.work()["next"])
        self.assertEqual(self.call("retry", "t"), {"retried": "t"})
        self.assertEqual(self.work()["attempt"], 1)

    def test_other_limits_are_failures_and_two_hold_the_task(self):
        for n, text in enumerate(("input exceed context limit", "output token limit exceeded"), 1):
            result = self.work("error:" + text)
            self.assertEqual((result["status"], result["attempt"]), ("failed", n))
        self.assertIn("failed 2 times", self.states()["t"])
        self.assertIsNone(self.work()["next"])

    def test_a_retry_is_told_the_branches_that_hold_work(self):
        self.work("partial", BRANCH="feat/x")
        self.call("retry", "t")
        self.work("empty", run="two")
        self.work(run="three")
        line = next(l for l in (self.home / "brief").read_text().splitlines() if "Earlier attempts" in l)
        self.assertTrue(line.endswith(": `feat/x`"), line)


class Again(Base):
    """A task that waits for the owner goes on in the session of its last run."""

    def setUp(self):
        super().setUp()
        self.add("t")

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, session; print(json.dumps({code}))"
        return json.loads(self.run_code(code))

    def keep(self, *lines):
        """Claude Code still has the session of the last run, with these lines. Returns its id."""
        last = self.ledger("claim")[-1]
        folder = self.dir / "transcripts/p"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{last['session']}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
        (self.home / f"session-{last['session']}").write_text(f"{last['branch'].removeprefix('worktree-')} {self.ledger()[-1]['branch']}")
        return last["session"]

    def fail(self, fake="error:input exceed context limit", times=2, **options):
        """Runs until it waits for the owner. Returns its session, which is kept."""
        for _ in range(times):
            self.work(fake, **options)
        return self.keep()

    def card(self):
        return next(n for n in self.ui("data.queue()")["needs"] if n["task"] == "t")

    def press(self, session=None, words="", task="t"):
        return self.ui(f"actions.ACTIONS['/retry']({{'task': {task!r}, 'session': {session!r}, 'words': {words!r}}})")

    def last_call(self):
        return json.loads((self.home / "calls").read_text().splitlines()[-1])

    def assertResumed(self, session, call=None):
        args = (call or self.last_call())["args"]
        self.assertEqual(args[args.index("--resume") + 1], session)
        self.assertNotIn("--worktree", args)

    def test_it_goes_on_with_the_note_and_a_second_failure_waits(self):
        session = self.fail()
        can = self.card()["go_on"]
        self.assertEqual((can["can"], can["why"], can["session"]), (True, None, session))
        self.assertIsNone(self.press(session, can["note"]))
        line = self.ledger("retry")[0]
        self.assertEqual((line["session"], line["words"], line["version"]), (session, can["note"], self.call("next", "--run", "x")["next"]["version"]))
        shown, = self.ui("data.queue()")["tonight"]
        self.assertIn("in the session of its last run", shown["note"])
        self.assertEqual(self.work("empty", run="two")["status"], "failed")
        call = self.last_call()
        self.assertResumed(session, call)
        self.assertEqual(call["said"], can["note"])
        first = json.loads((self.home / "calls").read_text().splitlines()[0])["args"]
        for what in ("--model", "--effort"):
            self.assertEqual(call["args"][call["args"].index(what) + 1], first[first.index(what) + 1])
        for part in ("ended without a report: input exceed context limit.", "has 2 commits"):
            self.assertIn(part, call["said"])
        self.assertIsNone(self.work(run="three")["next"])
        self.assertEqual(self.card()["kind"], "Failed")
        self.call("retry", "t")  # a fresh start has its own attempts
        self.assertEqual([self.work("empty", run=str(n))["attempt"] for n in range(2)], [1, 2])

    def test_a_session_that_is_gone_by_then_starts_over_with_the_words(self):
        session = self.fail()
        self.press(session, "Use the other library.")
        (self.home / f"session-{session}").unlink()
        result = self.work(run="two")
        self.assertEqual((result["status"], result["lost"]), ("stopped", True))
        self.assertEqual(self.work("empty", run="three")["attempt"], 1)
        brief = (self.home / "brief").read_text()
        self.assertTrue(brief.index("Earlier attempts") < brief.index("The last run ended") < brief.index("The owner says:\n\nUse the other library."))
        self.assertNotIn("--resume", self.last_call()["args"])
        self.assertIn("waiting for you", self.states()["t"])  # once, and not as often as a task may try

    def test_an_edit_gives_the_session_up(self):
        session = self.fail()
        self.press(session, "Go on.")
        self.call("edit", "t", "--task", "Build less.")
        self.work(run="two")
        args = self.last_call()["args"]
        self.assertNotIn(args[args.index("--session-id") + 1], [session])
        self.assertIn("Build less.", self.last_call()["said"])

    def test_what_cannot_go_on(self):
        session = self.fail()
        self.assertIn("Say what", self.press(session, " "))
        self.assertIn("run again since", self.press("another", "x"))
        file, = (self.dir / "transcripts/p").glob("*.jsonl")
        text = file.read_text()
        file.unlink()
        self.assertEqual(self.card()["go_on"], {"can": False, "why": "Claude Code doesn't have its session any more.", "note": "", "reading": None, "session": None})
        self.assertIn("doesn't have its session", self.press(session, "x"))
        self.assertEqual(self.ledger("retry"), [])
        file.write_text(text)
        branch = self.ledger()[-1]["branch"]
        self.git("one", "worktree", "remove", "--force", f".claude/worktrees/{branch.removeprefix('worktree-')}")
        self.assertTrue(self.card()["go_on"]["can"])  # it is made again from its branch
        self.git("one", "branch", "-D", branch)
        self.assertEqual(self.card()["go_on"]["why"], "Its branch is gone.")
        self.press(words="Look at the parser.")
        self.work(run="two")
        brief = self.last_call()["said"]
        self.assertIn("The last run ended without a report: input exceed context limit.", brief)
        self.assertIn("The owner says:\n\nLook at the parser.", brief)

    def test_a_pr_that_is_merged_before_it_goes_on(self):
        url = "https://github.com/o/one/pull/7"
        self.prs({url: ["feat/x", "OPEN"]})
        self.env |= {"PR": url, "BRANCH": "feat/x"}
        session = self.fail("partial", 1)
        self.assertEqual((self.card()["go_on"]["can"], self.card()["go_on"]["note"].splitlines()[0]), (True, "You reported it partly done."))
        self.press(session, "Do the rest.")
        self.prs({url: ["feat/x", "MERGED"]})
        self.env |= {"PR": "", "BRANCH": "feat/y"}
        self.work(run="two")
        self.assertNotIn("--resume", self.last_call()["args"])
        self.assertIn("The owner says:\n\nDo the rest.", self.last_call()["said"])

    def test_killed_or_at_a_usage_limit_it_goes_on_again(self):
        session = self.fail()
        self.press(session, "Finish it.")
        (self.home / "working").unlink(missing_ok=True)
        ran = self.start("work", "--run", "one", FAKE="wait")
        self.wait_for("working")
        ran.kill()
        ran.communicate(timeout=50)
        self.assertEqual(self.work("error:You've hit your session limit", run="two")["status"], "limited")
        self.assertIn("paused", self.states()["t"])
        self.assertEqual(self.work(run="last")["status"], "done")
        for call in [json.loads(line) for line in (self.home / "calls").read_text().splitlines()][-3:]:
            self.assertResumed(session, call)
            self.assertEqual(call["said"], "Finish it.")
        self.assertEqual([r["status"] for r in self.ledger()[-3:]], ["stopped", "limited", "done"])

    def end_worker(self, run):
        """Only Claude Code is killed, and not autopilot."""
        (self.home / "working").unlink(missing_ok=True)
        ran = self.start("work", "--run", run, FAKE="wait")
        self.wait_for("working")
        os.kill(int((self.home / "pid").read_text()), signal.SIGKILL)
        ran.communicate(timeout=50)

    def test_its_worker_is_killed_twice(self):
        session = self.fail()
        self.press(session, "Finish it.")
        self.end_worker("one")
        last = self.ledger()[-1]
        self.assertEqual((last["status"], last["killed"], last.get("lost")), ("stopped", True, None))
        self.end_worker("two")  # it went on in that session
        self.assertResumed(session)
        self.assertIsNone(self.work(run="three")["next"])
        self.assertTrue(self.card()["go_on"]["can"])

    def test_its_branch_is_open_elsewhere_by_then(self):
        session = self.fail()
        self.press(session, "Finish it.")
        branch = self.ledger()[-1]["branch"]
        self.git("one", "worktree", "remove", "--force", f".claude/worktrees/{branch.removeprefix('worktree-')}")
        self.git("one", "checkout", "-q", branch)
        self.assertIsNone(self.work(run="two")["next"])
        self.assertIn("Switch your checkout", self.states()["t"])
        self.git("one", "checkout", "-q", "main")
        self.assertEqual(self.work(run="three")["status"], "done")
        self.assertResumed(session)

    def test_a_group_starts_over(self):
        self.add("u")
        group = self.call("group", "t", "u")["grouped"]
        for n in "12":
            self.work("empty", run=n)
        session = self.keep()
        card, = self.ui("data.queue()")["needs"]
        self.assertEqual((card["kind"], card["go_on"]["can"], card["go_on"]["why"]), ("Failed", False, "A group starts over."))
        self.assertIn("A group starts over", self.press(session, "x", group))
        self.assertIsNone(self.press(task=group))

    def test_a_line_from_before_starts_over(self):
        session = self.fail("partial", 1)
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "retry", "task": "t", "at": datetime.now(timezone.utc).isoformat()}) + "\n")
        self.assertEqual(self.work(run="two")["attempt"], 1)
        self.assertNotIn("--resume", self.last_call()["args"])
        self.assertNotEqual(self.ledger("claim")[-1]["session"], session)


class Stopping(Base):
    def setUp(self):
        super().setUp()
        self.add("t")

    def test_the_time_limit_ends_a_worker_that_ignores_it_and_what_it_started(self):
        self.limit(worker_hours=2 / 3600)
        started = time.time()
        result = self.work("stubborn", grace=1, BRANCH="feat/slow")
        self.assertLess(time.time() - started, 15)
        self.assertFalse(self.alive())
        self.assertGone(int((self.home / "shell").read_text()))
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

    def test_a_stop_that_python_drops_still_ends_the_worker(self):
        """What a signal raises while an object is cleared away is lost, and the next signals are not listened to."""
        code = f"""import os, signal, sys; sys.path[:0] = {PATHS}; import autopilot, sampling
class Cleared:
    def __del__(self):
        os.kill(os.getpid(), signal.SIGTERM)
        [n for n in range(1000)]  # Python hears the signal here
sampling.Sampler.look = lambda self: Cleared() and None
autopilot.main()"""
        p = subprocess.run([sys.executable, "-c", code, "work", "--run", "n"], env=self.env | {"FAKE": "slow"}, capture_output=True, text=True, timeout=PATIENCE)
        self.assertIn("Exception ignored", p.stderr)
        self.assertIn("stopped from outside (SIGTERM)", p.stderr.splitlines()[-1])
        self.assertFalse(self.alive())
        self.assertEqual(self.ledger()[-1]["status"], "stopped")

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

    def test_what_runs_or_is_needed_is_left_alone(self):
        self.limit(stale_claim_hours=0, attempts=1)  # a long sleep must not make it look crashed
        self.add("after", "--after", "t")
        self.assertIn("isn't stuck: ready", self.call("retry", "t"))
        self.assertIn("no task called", self.call("retry", "nope"))
        self.assertIn("first remove after", self.call("remove", "t"))
        self.assertIn("no task called", self.call("remove", "../t"))
        p = self.start("work", "--run", "n", FAKE="slow")
        self.addCleanup(p.communicate)
        self.addCleanup(p.terminate)
        self.wait_for("working")
        self.assertEqual(self.call("list")["running"], ["t"])
        self.assertEqual(self.work()["reason"], "another run is at work")
        self.assertIn("isn't stuck: running", self.call("retry", "t"))
        self.assertIn("is running", self.call("edit", "t", "--task", "x"))
        self.call("remove", "after")
        self.assertIn("is running", self.call("remove", "t"))
        p.terminate()
        p.communicate(timeout=50)
        self.assertEqual((len(self.ledger("claim")), self.call("list")["running"]), (1, []))
        kept = Path(self.call("remove", "t")["kept_as"])
        self.assertEqual(self.states(), {})
        self.assertIn("Build it.", kept.read_text())
