"""The queue: what is added, what waits, and what runs."""
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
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

    def test_a_removed_task_is_put_back_as_it_was(self):
        def restore(kept):
            code = f"import sys, json; sys.path[:0] = {PATHS}; import store, tasks\ntry: print(json.dumps(tasks.restore(sys.argv[1])))\nexcept store.Refused as e: print(json.dumps(str(e)))"
            return json.loads(subprocess.check_output([sys.executable, "-c", code, kept], env=self.env, text=True))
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
        self.assertIn("in the queue again", subprocess.check_output([sys.executable, "-c", late, kept], env=self.env, text=True))
        self.assertEqual((self.home / "queue/t.toml").read_text(), "late")
        (self.home / "aside").replace(self.home / "queue/t.toml")
        self.work(run="n")  # the new one runs, and is done
        self.work(run="n")
        self.assertFalse((self.home / "queue/t.toml").exists())
        self.assertEqual(restore(kept), "a task called t is in the queue again")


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


class Again(Base):
    """A task that waits for the owner goes on in the session of its last run."""

    def setUp(self):
        super().setUp()
        self.add("t")

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, session; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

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
        for part in ("ended without a report: input exceed context limit.", "has 2 commits"):
            self.assertIn(part, call["said"])
        self.assertIsNone(self.work(run="three")["next"])
        self.assertEqual(self.card()["kind"], "Failed")
        self.call("retry", "t")  # a fresh start has its own attempts
        self.assertEqual([self.work("empty", run=str(n))["attempt"] for n in range(2)], [1, 2])

    def test_a_question_is_answered(self):
        (self.home / "report.json").write_text(json.dumps({"question": {"ask": "May it hold addresses?", "why": "x", "recommend": "Leave them out."}}))
        session = self.fail("blocked", 1)
        card = self.card()
        self.assertEqual((card["kind"], card["recommend"], card["hint"], card["go_on"]["can"]), ("Question", "Leave them out.", "", True))
        self.assertIn("ended with a question: \u201cMay it hold addresses?\u201d", card["go_on"]["note"])
        words = "The owner answers your question \u201cMay it hold addresses?\u201d: Leave them out.\nGo on with your task and report."
        self.assertIsNone(self.press(session, words))
        self.assertEqual(self.work(run="two")["status"], "done")
        self.assertResumed(session)
        self.assertEqual(self.last_call()["said"], words)

    def test_what_stopped_it_as_too_fast_does_not_count_again(self):
        self.limit(stop_at_dollars_per_10_minutes=5)
        (self.home / "spends").write_text(json.dumps([{"lead": 9}]))
        self.env["AUTOPILOT_TICK"] = "0.1"
        self.assertEqual(self.work("slow", grace=1)["status"], "runaway")
        last = self.ledger("claim")[0]
        (self.home / f"session-{last['session']}").write_text(f"{last['branch'].removeprefix('worktree-')} {last['branch']}")
        can = self.card()["go_on"]
        self.assertIn("Autopilot stopped you, because it used $9", can["note"])
        time.sleep(1.1)  # the ledger has whole seconds
        self.press(last["session"], can["note"])
        (self.home / "fake").write_text("steps")
        ran = self.start("work", "--run", "two")
        self.addCleanup(ran.communicate)
        self.addCleanup((self.home / "finish").touch)
        (self.home / "working").unlink(missing_ok=True)
        self.wait_for("working")
        time.sleep(1)  # several looks of the brake
        self.ui("actions.pause('t', True)")  # and it doesn't count either once that goes on after a pause
        ran.communicate(timeout=50)
        self.assertEqual(self.ledger()[-1]["status"], "paused")
        began = next(iter(sorted(self.ui("{s: sorted(v) for s, v in __import__('brake').starts().items()}")[last["session"]], reverse=True)[1:]))
        self.assertGreaterEqual(began, datetime.fromisoformat(self.ledger("claim")[1]["at"]).timestamp())
        (self.home / "finish").touch()
        self.assertEqual(self.call("run", "t")["status"], "done")
        self.assertEqual({c["session"] for c in self.ledger("claim")}, {last["session"]})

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

    def test_a_pr_that_is_merged_or_closed(self):
        url = "https://github.com/o/one/pull/7"
        self.prs({url: ["feat/x", "OPEN"]})
        self.env |= {"PR": url, "BRANCH": "feat/x"}
        session = self.fail("partial", 1)
        self.assertEqual((self.card()["go_on"]["can"], self.card()["go_on"]["note"].splitlines()[0]), (True, "You reported it partly done."))
        for state in ("closed", "merged"):
            self.prs({url: ["feat/x", state.upper()]})
            self.ui("data.check('t')")
            self.assertEqual((self.card()["go_on"]["can"], self.card()["go_on"]["why"]), (False, f"Its PR is {state}."))
            self.assertIn(f"Its PR is {state}", self.press(session, "x"))

    def test_a_pr_that_is_merged_before_it_goes_on(self):
        url = "https://github.com/o/one/pull/7"
        self.prs({url: ["feat/x", "OPEN"]})
        self.env |= {"PR": url, "BRANCH": "feat/x"}
        self.press(self.fail("partial", 1), "Do the rest.")
        self.prs({url: ["feat/x", "MERGED"]})
        self.env |= {"PR": "", "BRANCH": "feat/y"}
        self.work(run="two")
        self.assertNotIn("--resume", self.last_call()["args"])
        self.assertIn("The owner says:\n\nDo the rest.", self.last_call()["said"])

    def test_stopped_from_outside_it_goes_on_again(self):
        session = self.fail()
        self.press(session, "Finish it.")
        for how in (signal.SIGTERM, signal.SIGKILL):
            (self.home / "working").unlink(missing_ok=True)
            ran = self.start("work", "--run", how.name, FAKE="wait")
            self.wait_for("working")
            ran.send_signal(how)
            ran.communicate(timeout=50)
        self.assertEqual(self.work(run="last")["status"], "done")
        calls = [json.loads(line) for line in (self.home / "calls").read_text().splitlines()][-3:]
        for call in calls:
            self.assertResumed(session, call)
            self.assertEqual(call["said"], "Finish it.")
        self.assertEqual([r["status"] for r in self.ledger()[-3:]], ["stopped", "stopped", "done"])

    def end_worker(self, run):
        """Only Claude Code is killed, and not autopilot."""
        (self.home / "working").unlink(missing_ok=True)
        ran = self.start("work", "--run", run, FAKE="wait")
        self.wait_for("working")
        os.kill(int((self.home / "pid").read_text()), signal.SIGKILL)
        ran.communicate(timeout=50)

    def test_its_worker_is_killed(self):
        session = self.fail()
        self.press(session, "Finish it.")
        self.end_worker("one")
        last = self.ledger()[-1]
        self.assertEqual((last["status"], last["killed"], last.get("lost")), ("stopped", True, None))
        self.assertEqual(self.work(run="two")["status"], "done")
        self.assertResumed(session)

    def test_its_worker_is_killed_twice(self):
        session = self.fail()
        self.press(session, "Finish it.")
        self.end_worker("one")
        self.end_worker("two")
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

    def test_a_lost_session_hides_nothing_from_a_fresh_one(self):
        (self.home / "report.json").write_text(json.dumps({"built": "HALF"}))
        session = self.fail("partial", 1)
        self.press(session, "Do the rest.")
        (self.home / f"session-{session}").unlink()
        self.work(run="two")
        self.work(run="three")
        self.assertIn("The last run reported it partly done: HALF.", self.last_call()["said"])
        self.assertIn("The owner says:\n\nDo the rest.", self.last_call()["said"])

    def test_what_its_session_was_told_is_not_told_again(self):
        self.press(self.fail(), "Your last run failed.")
        self.work("error:second thing", run="two")
        self.call("edit", "t", "--task", "Build less.")
        self.work(run="three")
        self.assertIn("without a report: second thing.", self.last_call()["said"])
        self.assertNotIn("The owner says", self.last_call()["said"])

    def test_the_night_keeps_what_each_run_reported(self):
        (self.home / "report.json").write_text(json.dumps({"built": "HALF"}))
        self.press(self.fail("partial", 1), "Do the rest.")
        (self.home / "report.json").write_text(json.dumps({"built": "WHOLE"}))
        self.work(run="two")
        rows = [t for night in self.ui("__import__('nights').nights()") for t in night["tasks"]]
        self.assertEqual(sorted((t["status"], t["built"]) for t in rows), [("Done", "WHOLE"), ("Partly done", "HALF")])

    def test_after_autopilot_was_stopped_on_it_twice(self):
        for n in range(2):
            (self.home / "working").unlink(missing_ok=True)
            ran = self.start("work", "--run", str(n), FAKE="slow")
            self.wait_for("working")
            ran.kill()
            ran.communicate(timeout=50)
        self.work(run="tidy")
        self.assertEqual([r["model"] for r in self.ledger()], [None, None])
        self.assertIn("twice", self.states()["t"])
        session = self.keep()
        self.assertIsNone(self.press(session, "Go on."))
        self.assertEqual(self.work(run="last")["status"], "done")
        self.assertResumed(session)
        args, first = self.last_call()["args"], json.loads((self.home / "calls").read_text().splitlines()[0])["args"]
        for what in ("--model", "--effort"):
            self.assertEqual(args[args.index(what) + 1], first[first.index(what) + 1])

    def test_a_usage_limit_keeps_the_session(self):
        session = self.fail()
        self.press(session, "Finish it.")
        self.assertEqual(self.work("error:You've hit your session limit", run="two")["status"], "limited")
        self.assertIn("paused", self.states()["t"])
        self.assertEqual(self.work(run="three")["status"], "done")
        self.assertResumed(session)

    def test_the_note_names_an_agent_that_was_cut_off(self):
        self.fail()

        def line(kind, *content, **more):
            return {"type": kind, "timestamp": (datetime.now(timezone.utc) + timedelta(seconds=5)).isoformat(), "message": {"content": list(content)}, **more}
        asked = line("assistant", {"type": "tool_use", "id": "1", "name": "Agent", "input": {"description": "Reviewer"}})
        started = line("user", {"type": "tool_result", "tool_use_id": "1", "content": "Async agent launched"}, toolUseResult={"isAsync": True})
        session = self.keep(asked, started)
        folder = self.dir / f"transcripts/p/{session}/subagents"
        folder.mkdir(parents=True)
        (folder / "agent-r.meta.json").write_text(json.dumps({"description": "Reviewer", "model": "opus", "toolUseId": "1"}))
        (folder / "agent-r.jsonl").write_text(json.dumps(line("assistant", {"type": "tool_use", "id": "a", "name": "Read", "input": {"file_path": "x"}})) + "\n")
        self.assertIn("The agent you started, Reviewer, was cut off and gave no answer.", self.card()["go_on"]["note"])
        self.keep(asked, line("user", {"type": "tool_result", "tool_use_id": "1", "content": "It is fine."}))
        self.assertNotIn("Reviewer", self.card()["go_on"]["note"])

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

    def test_a_task_of_a_group_starts_over(self):
        self.add("u")
        self.call("group", "t", "u")
        section = {"status": "done", "built": "x", "changes": [], "commits": [], "left": [], "branch": "", "phases": [], "decisions": [], "file": "", "question": {"ask": "", "why": "", "recommend": ""}}
        (self.home / "report.json").write_text(json.dumps({"tasks": {"t": section | {"status": "blocked", "question": {"ask": "Which?", "why": "", "recommend": "A"}}, "u": section}}))
        self.work()
        self.keep()
        self.assertEqual((self.card()["kind"], self.card()["go_on"]["why"]), ("Question", "A group starts over."))
        self.assertIn("Add your answer", self.card()["hint"])

    def test_going_on_now_that_cannot_start_stays_queued(self):
        session = self.fail()
        (self.home / "usage").write_text("Current session: 99% used\nCurrent week (all models): 5% used\n")
        self.assertIsNone(self.press(session, "Go on."))
        self.assertIn("can't run now", self.ui("actions.ACTIONS['/run']({'task': 't'})"))
        self.assertEqual(self.ledger("retry")[0]["session"], session)
        self.assertEqual(len(self.ledger("claim")), 2)
        self.assertEqual(self.states()["t"], "ready")

    def test_every_try_is_listed(self):
        self.call("run", "t", FAKE="empty")
        self.work("empty")
        session = self.keep()
        self.press(session, "Go on.")
        self.call("run", "t", FAKE="empty")
        tries = self.card()["tries"]
        self.assertEqual([(t["n"], t["how"], t["by_itself"], t["went_on"], t["there"]) for t in tries],
                         [(3, "Failed", False, True, True), (2, "Failed", True, False, True), (1, "Failed", False, False, False)])
        self.assertEqual([t["why"] for t in tries][1:], ["the worker gave no report"] * 2)
        self.assertTrue(all(type(t["took"]) is int for t in tries))

    def test_a_line_from_before_starts_over(self):
        session = self.fail()
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "retry", "task": "t", "at": datetime.now(timezone.utc).isoformat()}) + "\n")
        self.assertEqual(self.work(run="two")["attempt"], 1)
        self.assertNotIn("--resume", self.last_call()["args"])
        self.assertNotEqual(self.ledger("claim")[-1]["session"], session)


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
