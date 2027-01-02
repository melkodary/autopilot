"""Sending changes to the session that made a decision, and what comes back."""
import json
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from base import Base, PATHS
from test_always import Watching

PR = "https://github.com/o/one/pull/1"


def decision(what):
    return {"what": what, "why": "y", "other_way": f"Other {what}", "size": "small", "if_you_disagree": "i"}


class Following(Watching):
    """A finished task `t` with three decisions, of which two are to be changed. Its PR is open, in a repo with a remote."""

    def setUp(self):
        super().setUp()
        self.env["AUTOPILOT_CHECK"] = "0.3"
        self.remote("one")
        self.report(decisions=[decision(f"What {i}") for i in "123"])
        self.add("t")
        self.first = self.work(PR=PR)
        self.session, self.branch = self.first["session"], self.first["branch"]
        self.git("one", "push", "-q", "origin", self.branch)
        self.prs({PR: [self.branch, "OPEN"]})
        self.transcript(f"p/{self.session}.jsonl", minutes=120)
        self.tree = self.root / "one/.claude/worktrees" / self.branch.removeprefix("worktree-")
        self.want({1: "Mine", 3: "Third"})
        self.answers({1: "Now 1"}, [decision("New")])

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, decisions, history, merging, store; merging.time.sleep = lambda s: None; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def report(self, **more):
        (self.home / "report.json").write_text(json.dumps(more))

    def answers(self, done, new=(), left=(3,)):
        """What the follow-up reports: {number: how it is now}, its new decisions, and what it left as it was."""
        self.report(asked=[{"decision": n, "done": True, "now": now, "why": ""} for n, now in done.items()]
                    + [{"decision": n, "done": False, "now": "", "why": "It can't"} for n in left], decisions=list(new), built="All of it")

    def want(self, wants, mark="change"):
        for number, want in wants.items():
            self.assertIsNone(self.ui(f"actions.decide({ {'task': 't', 'session': self.session, 'number': number, 'mark': mark, 'want': want}!r})"))

    def send(self, asked=None, now=False):
        sent = {"task": "t", "session": self.session, "asked": asked or {"1": "Mine", "3": "Third"}, "now": now}
        return self.ui(f"actions.send({sent!r})")

    def back(self):
        return self.ui("actions.ACTIONS['/take-back']({'task': 't'})")

    def marks(self):
        return {n: d["mark"] for n, d in self.ui("data.marks()").get(self.session, {}).items()}

    def follow(self, fake="done", **options):
        """Lets the follow-up run to its end."""
        ran = self.work(fake, **options)
        self.assertEqual((ran.get("session"), ran.get("round")), (self.session, max(e["round"] for e in self.ledger("changes"))), ran)
        return ran

    def last(self):
        return self.ui("history.last_results()['t']")

    def calls(self):
        return [json.loads(line) for line in (self.home / "calls").read_text().splitlines()]

    def finished(self):
        return (self.home / "queue/finished/t.toml").exists() and not (self.home / "queue/t.toml").exists()

    def merge_text(self, task="t"):
        return self.ui(f"merging.about(store.load_config(), {task!r})")


class Sending(Following):
    def test_the_same_session_makes_them_and_reports_on_all(self):
        file = (self.home / "queue/finished/t.toml").read_text()
        self.assertIsNone(self.send())
        self.assertEqual(self.states(), {"t": "ready"})
        ran = self.follow()
        args, said = self.calls()[-1]["args"], self.calls()[-1]["said"]
        self.assertEqual(args[args.index("--resume") + 1], self.session)
        self.assertNotIn("--worktree", args)
        for text in ("Decision 1: What 1\nThe owner wants: Mine", "Decision 3: What 3\nThe owner wants: Third", PR, "Never rewrite"):
            self.assertIn(text, said)
        self.assertNotIn("cut off", said)
        self.assertEqual((ran["branch"], ran["pr"], ran["model"]), (self.branch, PR, self.first["model"]))
        self.assertTrue(self.finished())
        self.assertEqual((self.home / "queue/finished/t.toml").read_text(), file)
        self.assertEqual(self.states(), {})
        queue = self.ui("data.queue()")
        self.assertEqual([(n["task"], n["text"], n["came"]["text"]) for n in queue["needs"]], [("t", "All of it", "1 changed, 1 not changed, 1 new decision")])
        one, two, three, new = queue["needs"][0]["decisions"]
        self.assertEqual((one["what"], one["was"], one["other_way"]), ("Now 1", "What 1", "Put it back as it was: What 1"))
        self.assertEqual(two, decision("What 2"))
        self.assertEqual((three["what"], three["tried"]), ("What 3", {"want": "Third", "why": "It can't", "at": self.ledger()[-1]["at"]}))
        self.assertEqual((new["what"], new["new"]), ("New", True))
        self.assertEqual(self.marks(), {"1": "changed", "3": "not"})

    def test_two_in_a_row_keep_the_numbers_and_their_own_cost(self):
        lines = [{"type": "user", "timestamp": datetime.now(timezone.utc).isoformat()}, {"type": "cost-state", "totalCostUSD": 5}]
        (self.dir / f"transcripts/p/{self.session}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
        (self.home / "spends").write_text(json.dumps([{"told": 7}, {"told": 10}]))  # of the two that follow
        time.sleep(1.1)  # the ledger's times are whole seconds
        self.send()
        self.follow()
        time.sleep(1.1)
        self.want({4: "Newer", 1: "Back"})
        self.want({3: ""}, "kept")
        self.assertIsNone(self.send({"1": "Back", "4": "Newer"}))
        self.answers({4: "Now 4"}, [decision("Newest")], left=())  # and says nothing of 1
        self.follow()
        self.assertFalse(any(t["resumed"] for t in self.ui("data.nights()")[0]["tasks"]))
        self.assertIn("Decision 4: New\nThe owner wants: Newer", self.calls()[-1]["said"])
        self.assertNotIn("Third", self.calls()[-1]["said"])
        found = self.last()["report"]["decisions"]
        self.assertEqual([d["what"] for d in found], ["Now 1", "What 2", "What 3", "Now 4", "Newest"])
        self.assertIn("didn\u2019t say", found[0]["tried"]["why"])
        self.assertEqual([bool(d.get("new")) for d in found], [False] * 4 + [True])
        self.assertEqual(self.marks(), {"1": "not", "3": "kept", "4": "changed"})
        night = self.ui("data.nights()")[0]
        self.assertEqual([(t["name"], t["status"], t["cost"], bool(t["cards"]), t["changed"]) for t in night["tasks"]], [
            ("T", "Done", "$5.00 at API prices", False, ""), ("T: 2 changes", "Done", "$2.00 at API prices", False, "1 made, 1 not made"),
            ("T: 2 changes", "Done", "$3.00 at API prices", True, "1 made, 1 not made")])
        self.assertEqual((night["headline"], night["summary"]), ("One finished, two follow-ups finished", "One task and two follow-ups ran. "))

    def test_what_cannot_be_sent(self):
        for asked in ({"1": "Mine"}, {"1": "Mine", "3": "older"}, {"1": "Mine", "2": "x", "3": "Third"}):
            self.assertIn("different by now", self.send(asked))
        (self.dir / f"transcripts/p/{self.session}.jsonl").unlink()
        self.assertIn("deleted the session", self.send())
        self.assertEqual(self.ui("data.queue()['needs'][0]['hindered']['kind']"), "session")
        self.transcript(f"p/{self.session}.jsonl")
        file = self.home / "queue/finished/t.toml"
        file.rename(self.home / "kept")
        self.assertIn("task file isn't", self.send())
        self.assertEqual(self.ui("data.queue()['needs'][0]['hindered']['kind']"), "file")
        (self.home / "kept").rename(file)
        self.assertEqual((self.ledger("changes"), self.states()), ([], {}))
        self.assertIsNone(self.send())
        self.assertIn("sent already", self.send())
        self.assertIn("nothing can be marked", self.ui(f"actions.decide({ {'task': 't', 'session': self.session, 'number': 2, 'mark': 'kept'}!r})"))
        self.assertIn("Take them back first", self.call("edit", "t", "--task", "x"))

    def test_they_go_after_paused_ones_and_before_the_rest(self):
        self.limit(unreviewed_per_repo=9)
        self.add("p", repo="two")
        self.start_and_pause("p")
        for name in "xyz":
            self.add(name, repo="two")
        self.call("order", "z", "y")
        self.send()
        queue = self.ui("data.queue()")
        self.assertEqual(([t["id"] for t in queue["paused"]], [t["id"] for t in queue["tonight"]]), (["p"], ["t", "z", "y", "x"]))
        self.assertEqual((queue["tonight"][0]["name"], queue["tonight"][0]["changes"]), ("T: 2 changes", 2))
        self.assertEqual((queue["needs"], list(queue["sent"]), "t" in queue["edit"]), ([], ["t"], False))
        self.assertEqual([self.work()["task"] for _ in range(3)], ["p", "t", "z"])

    def start_and_pause(self, name):
        (self.home / "fake").write_text("steps")
        ran = self.start("work", "--run", "n")
        self.wait_for("working")
        session = self.ledger("claim")[-1]["session"]
        (self.home / "pause").mkdir(exist_ok=True)
        (self.home / "pause" / session).write_text("a mark")
        ran.communicate(timeout=50)
        self.assertEqual((self.ledger()[-1]["task"], self.ledger()[-1]["status"]), (name, "paused"))
        for used in ("fake", "working"):
            (self.home / used).unlink()

    def test_results_that_wait_for_review_do_not_hold_them(self):
        self.report()
        self.add("u")
        self.work(PR=PR[:-1] + "2")
        self.prs({PR: [self.branch, "OPEN"], PR[:-1] + "2": ["u", "OPEN"]})
        self.add("v")
        self.send()
        self.assertEqual(self.states()["t"], "ready")
        self.assertIn("wait for your review", self.states()["v"])

    def test_a_ledger_from_before_it_named_the_agent(self):
        ledger = self.home / "ledger.jsonl"
        self.assertEqual({e["agent"] for kind in ("claim", "result") for e in self.ledger(kind)}, {"claude"})
        ledger.write_text("".join(json.dumps({k: v for k, v in json.loads(line).items() if k != "agent"}) + "\n" for line in ledger.read_text().splitlines()))
        self.assertIsNone(self.send())
        self.assertEqual(self.follow()["status"], "done")
        self.assertIn(self.session, self.calls()[-1]["args"])

    def test_what_reading_the_session_again_costs(self):
        self.assertIsNone(self.ui("data.queue()['needs'][0]['reading']"))
        used = {"input_tokens": 5, "cache_creation_input_tokens": 5000, "cache_read_input_tokens": 159995, "output_tokens": 900}
        with (self.dir / f"transcripts/p/{self.session}.jsonl").open("a") as f:
            f.write(json.dumps({"type": "assistant", "message": {"id": "m", "model": "claude-opus-5-6", "usage": used}}) + "\n")
        self.assertEqual(self.ui("data.queue()['needs'][0]['reading']"), 1.32)

    def test_make_them_now(self):
        (self.home / "controls.json").write_text('{"held": true}')
        self.use(5, five=87)
        self.assertIn("87% used", self.send(now=True))
        self.assertTrue(self.finished())  # nothing is left waiting that the owner didn't queue
        self.assertEqual(self.ui("list(history.sent())"), [])
        self.use(5, five=75)
        self.assertIsNone(self.send(now=True))
        self.until(lambda: len(self.ledger()) == 2, "the follow-up")
        self.assertTrue(self.ledger("claim")[-1]["run"].endswith("-by-hand"))
        self.assertEqual(self.ledger()[-1]["status"], "done")

    def test_a_sent_change_is_shown_and_told(self):
        self.watch()
        self.says("Nothing")
        self.send()
        self.until(lambda: len(self.ledger()) == 2, "the follow-up")
        self.wait_for("osascript")
        self.assertEqual([json.loads(line)[-2:] for line in (self.home / "osascript").read_text().splitlines()],
                         [["The follow-up of t is done", "1 changed, 1 not changed, 1 new decision"]])


class Ending(Following):
    def dependent(self):
        self.add("after", "--after", "t")

    def still_done(self):
        self.assertIn("waits for t to be merged", self.states()["after"])
        self.assertEqual((self.last()["status"], self.last()["pr"], self.last().get("round")), ("done", PR, None))

    def test_one_that_fails_leaves_the_task_done(self):
        self.dependent()
        self.send()
        self.follow("error:boom")
        self.still_done()
        self.assertTrue(self.finished())
        need = self.ui("data.queue()['needs']")[0]
        self.assertEqual((need["sent"]["failed"], need["sent"]["error"], need["text"]), (True, "Boom", "x"))
        self.assertEqual(self.marks(), {"1": "change", "3": "change"})
        self.assertEqual(self.ui("data.nights()[0]['headline']"), "One finished, one follow-up failed")
        self.use(5, five=87)
        self.assertIn("87% used", self.send(now=True))
        self.assertEqual(self.ui("data.queue()['needs']")[0]["sent"]["error"], "Boom")  # still known
        self.assertIsNone(self.send())  # try again
        self.assertEqual(self.follow()["round"], 3)

    def test_a_failed_one_can_be_taken_back(self):
        self.send()
        self.follow("error:boom")
        self.assertIsNone(self.back())
        self.assertNotIn("sent", self.ui("data.queue()['needs']")[0])
        self.assertIn("no changes", self.back())

    def test_after_a_usage_limit_it_goes_on_by_itself_and_a_second_one_waits_for_its_own_reset(self):
        self.dependent()
        self.send()
        self.follow("error:You've hit your session limit")
        self.still_done()
        self.assertEqual(self.states()["t"], "ready")
        self.follow("error:You've hit your session limit")
        self.assertIn("You were cut off", self.calls()[-1]["said"])
        self.assertIn("The owner wants: Mine", self.calls()[-1]["said"])
        first, second = [r for r in self.ledger() if r["status"] == "limited"]
        waits = self.ui("(lambda w, load: [setattr(w, 'over', lambda c, f: []), (lambda e: [setattr(store, 'events', lambda kind=None: e[:1]), w.after_a_limit(load()), "
                        "setattr(store, 'events', lambda kind=None: e), w.after_a_limit(load())])([%r, %r])][1])(__import__('always').Watch(), store.load_config)"
                        % (first, second | {"at": (datetime.fromisoformat(second["at"]) + timedelta(hours=5)).isoformat()}))
        self.assertGreater(waits[3], waits[1] + 4 * 3600)
        self.follow()
        self.assertEqual(self.marks(), {"1": "changed", "3": "not"})

    def test_a_stop_is_free_and_two_kills_in_a_row_wait_for_the_owner(self):
        self.dependent()
        self.send()
        ran = self.start("work", "--run", "n", FAKE="wait")
        self.wait_for("working")
        ran.terminate()
        ran.communicate(timeout=50)
        self.assertEqual(self.ledger()[-1]["status"], "stopped")
        self.still_done()
        for n, waits in ((1, True), (2, False)):
            (self.home / "working").unlink()
            ran = self.start("work", "--run", "n", FAKE="wait")
            self.wait_for("working")
            ran.kill()
            ran.communicate()
            self.ui("len(__import__('worker').tidy_up(store.load_config()))")
            self.assertEqual((self.ledger()[-1]["orphan"], self.ledger()[-1]["round"]), (True, 1))
            self.still_done()
            self.assertEqual("t" in self.states(), waits, n)
        self.assertTrue(self.finished())
        self.assertTrue(self.ui("data.queue()['needs'][0]['sent']['failed']"))

    def test_one_that_runs_away_waits_for_the_owner(self):
        self.dependent()
        self.send()
        self.limit(stop_at_dollars_per_10_minutes=20)
        ran = self.start("work", "--run", "n", FAKE="wait")
        self.wait_for("working")
        self.spend(30)
        ran.communicate(timeout=50)
        self.assertEqual(self.ledger()[-1]["status"], "runaway")
        self.still_done()
        self.assertTrue(self.finished())

    def spend(self, dollars, minutes=0):
        at = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
        with (self.dir / f"transcripts/p/{self.session}.jsonl").open("a") as f:
            f.write(json.dumps({"type": "assistant", "timestamp": at, "message": {"id": f"m{at}", "model": "claude-opus-5-6", "usage": {"output_tokens": dollars * 50000}}}) + "\n")

    def test_the_brake_does_not_count_what_the_worker_used_before(self):
        self.spend(19, minutes=1)
        self.send()
        ran = self.start("work", "--run", "n", FAKE="wait")
        self.wait_for("working")
        self.spend(5)
        time.sleep(1)
        self.assertIsNone(ran.poll())
        self.spend(16)
        ran.communicate(timeout=50)
        self.assertEqual(self.ledger()[-1]["status"], "runaway")

    def pause(self):
        (self.home / "finish").unlink(missing_ok=True)
        ran = self.start("work", "--run", "n", FAKE="steps")
        self.wait_for("working")
        self.assertIsNone(self.ui("actions.pause('t', True)"))
        ran.communicate(timeout=50)
        self.assertEqual((self.ledger()[-1]["status"], self.ledger()[-1]["round"]), ("paused", max(e["round"] for e in self.ledger("changes"))))
        (self.home / "working").unlink()

    def test_a_paused_one_goes_on_with_the_same_step(self):
        self.dependent()
        self.send()
        self.pause()
        self.still_done()
        self.assertEqual(self.states()["t"], "paused by you")
        self.assertIn("nothing ready", str(self.work()))
        self.assertEqual(self.call("run", "t")["round"], 1)
        self.assertEqual(self.calls()[-1]["said"], "")
        self.assertEqual(self.marks(), {"1": "changed", "3": "not"})

    def test_a_pause_that_was_taken_back_is_gone(self):
        self.send()
        self.pause()
        self.assertIsNone(self.back())
        self.assertTrue(self.finished())
        self.want({3: ""}, "kept")
        self.want({1: "Else"})
        self.assertIsNone(self.send({"1": "Else"}))
        self.assertEqual(self.states(), {"t": "ready"})
        self.assertEqual(self.follow()["round"], 2)
        said = self.calls()[-1]["said"]
        self.assertIn("The owner wants: Else", said)
        for old in ("Mine", "Third", "cut off"):
            self.assertNotIn(old, said)

    def test_removing_it_takes_the_changes_back(self):
        self.dependent()
        self.send()
        self.call("remove", "t")
        self.assertTrue(self.finished())
        self.assertEqual((self.ui("list(history.sent())"), self.marks()), ([], {"1": "change", "3": "change"}))


class Hindered(Following):
    def gone(self, kind):
        """No worker makes the changes, nothing starts by itself, and the page offers a new task."""
        before = len(self.ledger("claim"))
        self.assertIsNone(self.work().get("next"))
        self.assertIn("can't run now", self.call("run", "t"))
        self.assertEqual(len(self.ledger("claim")), before)
        self.assertEqual(self.ui("data.queue()['sent']['t']['hindered']['kind']"), kind)
        form = {"repo": "one", "name": "more", "task": "x", "sources": PR, "after": "", "model": "opus", "effort": "low",
                "changes": {"task": "t", "session": self.session, "asked": {"1": "Mine", "3": "Third"}}}
        self.assertIsNone(self.ui(f"actions.add_task({form!r})"))
        self.assertEqual((self.marks(), self.ui("list(history.sent())"), self.finished()), ({"1": "task", "3": "task"}, [], True))

    def test_a_worktree_that_is_gone_is_made_again(self):
        def removed():
            self.git("one", "worktree", "remove", "--force", str(self.tree))

        def deleted():
            shutil.rmtree(self.tree)

        def locked():
            self.git("one", "worktree", "lock", str(self.tree))
            shutil.rmtree(self.tree)

        def only_on_github():
            removed()
            self.git("one", "branch", "-D", self.branch)
        for go in (removed, deleted, locked, only_on_github):
            with self.subTest(go.__name__):
                go()
                self.assertIsNone(self.send())
                self.assertEqual(self.follow()["status"], "done")
                on = subprocess.check_output(["git", "branch", "--show-current"], cwd=self.tree, text=True).strip()
                self.assertEqual((on, (self.tree / f"{self.tree.name}-2.txt").exists()), (self.branch, True))
                self.want({1: "Mine", 3: "Third"})

    def test_a_branch_open_in_the_owners_checkout(self):
        self.git("one", "worktree", "remove", "--force", str(self.tree))
        self.git("one", "switch", "-q", self.branch)
        self.send()
        self.assertEqual(self.states()["t"], "Switch your checkout to another branch first")
        self.assertIsNone(self.work().get("next"))
        self.git("one", "switch", "-q", "main")
        self.follow()

    def test_a_branch_that_is_gone(self):
        self.git("one", "worktree", "remove", "--force", str(self.tree))
        self.git("one", "branch", "-D", self.branch)
        self.git("one", "push", "-q", "origin", f":{self.branch}")
        self.send()
        self.gone("branch")

    def test_a_deleted_session(self):
        self.send()
        (self.dir / f"transcripts/p/{self.session}.jsonl").unlink()
        self.gone("session")

    def test_a_session_that_turns_out_to_be_gone_is_not_tried_again(self):
        (self.home / f"session-{self.session}").unlink()
        self.send()
        self.assertEqual(self.follow()["status"], "failed")
        self.assertIsNone(self.work().get("next"))
        need = self.ui("data.queue()['needs'][0]")
        self.assertIn("No conversation found", need["sent"]["error"])
        self.assertIsNone(need["hindered"])  # its file is there, so it may work the next time

    def test_a_pr_merged_or_closed_after_sending(self):
        self.send()
        self.prs({PR: [self.branch, "CLOSED"]})
        self.assertEqual(self.states()["t"], "its PR is closed")
        self.prs({PR: [self.branch, "MERGED"]})
        self.gone("merged")

    def test_a_pr_merged_into_the_one_below(self):
        """It counts as open until that one is merged too, but nothing can be pushed to it any more."""
        ledger = self.home / "ledger.jsonl"
        base = {"task": "b", "session": "b", "branch": "b", "pr": PR + "0", "head": "h"}
        ledger.write_text("".join(json.dumps(e | ({"base": base} if e["type"] == "result" else {})) + "\n" for e in map(json.loads, ledger.read_text().splitlines())))
        self.prs({PR: [self.branch, "MERGED", "b"], PR + "0": ["b", "OPEN"]})
        self.assertEqual(self.ui("[data.check('t'), data.queue()['needs'][0]['hindered']['kind']][1]"), "merged")

    def test_without_github_it_goes_on_its_branch(self):
        (self.home / "report.json").write_text(json.dumps({"decisions": [decision("What 1")]}))
        self.add("alone", repo="two")
        ran = self.work()
        self.transcript(f"p/{ran['session']}.jsonl")
        for name, sent in (("decide", {"number": 1, "mark": "change", "want": "x"}), ("send", {"asked": {"1": "x"}, "now": False})):
            self.assertIsNone(self.ui(f"actions.{name}({sent | {'task': 'alone', 'session': ran['session']}!r})"))
        self.assertEqual(self.work()["session"], ran["session"])
        self.assertIn("There is no PR", self.calls()[-1]["said"])


class MergingMeanwhile(Following):
    def test_merge_is_refused_while_changes_wait_or_run_also_for_a_review(self):
        self.report()
        self.add("review", "--source", PR)
        self.work(PR=PR)
        self.answers({1: "Now 1"})
        head = self.git("one", "rev-parse", self.branch)
        self.assertTrue(self.merge_text()["can"])
        self.send()
        for task in ("t", "review"):
            self.assertIn("take it back first", self.merge_text(task)["text"])
            self.assertIn("Not merged", self.ui(f"actions.merge({ {'task': task, 'head': head, 'failed': False}!r})"))
        ran = self.start("work", "--run", "n", FAKE="steps")
        self.wait_for("working")
        for task in ("t", "review"):
            self.assertIn("working on this PR now", self.merge_text(task)["text"])
        self.assertIn("being made now", self.back())
        self.ui("actions.pause('t', True)")
        ran.communicate(timeout=50)
        self.assertFalse(self.merge_text()["can"])
        self.assertIsNone(self.back())
        self.assertTrue(self.merge_text()["can"] and self.merge_text("review")["can"])


class StackedChanges(Base):
    def test_a_stacked_pr_is_still_pointed_at_main(self):
        self.remote("one")
        low, high = "https://github.com/o/one/pull/1", "https://github.com/o/one/pull/2"
        self.add("a")
        self.add("b", "--after", "a", "--stack")
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, stacking, store; print(json.dumps(%s))"

        def ui(what):
            return json.loads(subprocess.check_output([sys.executable, "-c", code % what], env=self.env, text=True))
        a = self.work(PR=low)
        self.git("one", "push", "-q", "origin", a["branch"])
        self.prs({low: [a["branch"], "OPEN"]})
        (self.home / "report.json").write_text(json.dumps({"decisions": [decision("What")]}))
        b = self.work(PR=high)
        self.git("one", "push", "-q", "origin", b["branch"])
        prs = {low: [a["branch"], "OPEN"], high: [b["branch"], "OPEN", a["branch"]]}
        self.prs(prs)
        for name, sent in (("decide", {"number": 1, "mark": "change", "want": "x"}), ("send", {"asked": {"1": "x"}, "now": False})):
            self.assertIsNone(ui(f"actions.{name}({sent | {'task': 'b', 'session': b['session']}!r})"))
        self.work("error:You've hit your session limit")
        env = {k: v for k, v in self.env.items()} | {"AUTOPILOT_HOME": str(self.home)}
        name, number = low.split("/")[4::2]
        subprocess.run(["gh", "api", "-X", "PUT", f"repos/o/{name}/pulls/{number}/merge", "-f", "merge_method=squash", "-f", f"sha={a['head']}"], env=env, check=True, capture_output=True)
        ui("stacking.catch_up(store.load_config())")
        self.assertEqual(json.loads((self.home / "prs.json").read_text())[high], prs[high])  # not between what it commits and pushes
        ran = self.work()
        self.assertEqual((ran["session"], ran["base"]), (b["session"], b["base"]))
        ui("stacking.catch_up(store.load_config())")
        self.assertEqual(json.loads((self.home / "prs.json").read_text())[high][2], "main")
        self.assertEqual(self.ledger("stack")[-1]["how"], "updated")
