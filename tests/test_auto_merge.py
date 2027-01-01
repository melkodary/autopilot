"""A task that merges by itself: its switch, what it waits for, and the merge."""
import fcntl
import json
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from base import PATHS, PATIENCE
from test_follow_up import decision
from test_merging import PR, Merging

GREEN = {"name": "Tests", "status": "COMPLETED", "conclusion": "SUCCESS"}
BUSY = {"name": "Tests", "status": "IN_PROGRESS", "conclusion": ""}


class AutoMerge(Merging):
    """`t` is done with an open PR and has the switch. Its result is six minutes old."""
    def setUp(self):
        super().setUp()
        self.ages(6)
        self.switch("t")
        self.github(pr={"statusCheckRollup": [GREEN]})

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, auto_merge, data, history, merging, store, tasks, together; merging.time.sleep = lambda s: None; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def rewrite(self, change):
        file = self.home / "ledger.jsonl"
        file.write_text("".join(json.dumps(change(json.loads(line))) + "\n" for line in file.read_text().splitlines()))

    def ages(self, minutes):
        at = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
        self.rewrite(lambda e: e | {"at": at} if e["type"] == "result" else e)

    def switch(self, task):
        """As if it had the switch when its run began."""
        self.rewrite(lambda e: e | {"auto_merge": True} if e["type"] in ("claim", "result") and e["task"] == task else e)
        self.ui(f"store.append({ {'type': 'auto_merge', 'task': task, 'on': True, 'of': 'x'}!r})")

    def look(self, before="None"):
        """What the owner is told after one look."""
        return self.ui(f"[said := [], {before}, auto_merge.look(store.load_config(), lambda *a: said.append(a))][0]")

    def state(self):
        said = self.ui("auto_merge.about(store.load_config(), 't')")
        return said.get("auto"), said["text"]

    def waits(self):
        self.assertEqual((self.look(), self.ledger("merge")), ([], []))

    def form(self, **fields):
        return {"repo": "one", "name": "New", "task": "Do it.", "type": "custom", "sources": "", "after": "", "model": "opus", "effort": "low"} | fields

    def added(self, auto_merge=False, **fields):
        """Adds a task with the form, and then presses its switch."""
        self.assertIsNone(self.ui(f"actions.add_task({self.form(**fields)!r})"))
        if auto_merge:
            self.press(f"one-{fields.get('name', 'New').lower()}")

    def has(self, event):
        return self.ui(f"auto_merge.of_run({event!r})".replace("null", "None"))

    def press(self, task, on=True):
        return self.ui(f"actions.ACTIONS['/merge-by-itself']({ {'task': task, 'on': on}!r})")

    def on(self, task="one-new"):
        return self.ui("{t['id']: t['auto_merge'] for t in auto_merge.mark(__import__('taskfile').load_tasks(store.load_config()))}")[task]


class MergesByItself(AutoMerge):
    def test_one_look_merges_it_and_says_so(self):
        self.assertEqual(self.state()[0], "ci")
        self.assertEqual(self.look(), [["t was merged by itself", "x"]])
        [line] = self.ledger("merge")
        self.assertEqual((line["task"], line["pr"], line["auto"], "not_pulled" in line), ("t", PR, True, False))
        self.assertEqual(self.git("one", "rev-parse", "HEAD"), self.on_github())
        [row] = self.ui("data.queue()['recent']")
        self.assertEqual((row["how"], row["by_itself"], row["auto_merge"]), ("merged", True, True))
        self.assertEqual((self.look(), len(self.ledger("merge"))), ([], 1))

    def test_watch_looks_by_itself_and_notifies(self):
        watch = self.start("watch", AUTOPILOT_TICK="0.1")
        self.addCleanup(watch.communicate)
        self.addCleanup(watch.terminate)
        end = time.time() + PATIENCE
        while not (self.home / "osascript").exists():
            self.assertLess(time.time(), end, "nothing was said")
            time.sleep(0.1)
        self.assertIn("t was merged by itself", (self.home / "osascript").read_text())
        self.assertTrue(self.ledger("merge")[0]["auto"])

    def test_what_the_worker_reports_does_not_hold_it_back(self):
        more = {"left": ["Look"], "checks": [{"what": "x", "result": "failed", "note": ""}], "noticed": ["y"], "decisions": [{"what": "z", "size": "large"}]}
        self.rewrite(lambda e: e | {"misfit": "Odd.", "report": e["report"] | more} if e["type"] == "result" else e)
        self.assertEqual(len(self.look()), 1)

    def test_no_checks_or_only_skipped_ones_are_enough(self):
        self.github(pr={"statusCheckRollup": [GREEN | {"conclusion": "SKIPPED"}]})
        self.assertEqual(self.state()[0], "ci")
        self.github()
        self.assertEqual(self.state()[0], "ci")
        self.assertEqual(len(self.look()), 1)

    def test_it_waits_for_ci(self):
        self.github(pr={"statusCheckRollup": [BUSY], "mergeStateStatus": "UNSTABLE"})
        self.waits()
        self.assertEqual(self.state()[0], "ci")
        self.github(pr={"statusCheckRollup": [GREEN]})
        self.ages(4)
        self.waits()
        self.assertEqual(self.state()[0], "ci")
        self.ages(6)
        self.assertEqual(len(self.look()), 1)

    def test_a_failed_check_holds_it(self):
        for state in ("UNSTABLE", "BLOCKED"):
            self.github(pr={"statusCheckRollup": [GREEN | {"conclusion": "FAILURE"}], "mergeStateStatus": state})
            self.waits()
            how, text = self.state()
            self.assertEqual(how, "failed")
            self.assertIn("Tests", text)
        self.github(pr={"statusCheckRollup": [GREEN], "mergeStateStatus": "UNSTABLE"})  # only GitHub knows of it
        self.waits()

    def test_what_the_merge_button_refuses_holds_it(self):
        for pr, text in (({"mergeable": "CONFLICTING"}, "conflicts with main"), ({"isDraft": True}, "still a draft"), ({"mergeStateStatus": "BLOCKED"}, "A rule of the repo"),
                         ({"mergeStateStatus": "BEHIND"}, "brought up to date"), ({"baseRefName": "other"}, "not into main"), ({"mergeable": "UNKNOWN"}, "still working out")):
            with self.subTest(text):
                self.github(pr={"statusCheckRollup": [GREEN]} | pr)
                self.waits()
                how, said = self.state()
                self.assertEqual(how, "now")
                self.assertIn(text, said)

    def test_only_a_task_that_is_done_merges(self):
        self.rewrite(lambda e: e | {"status": "partial"} if e["type"] == "result" else e)
        self.waits()
        self.assertIsNone(self.state()[0])

    def test_nothing_merges_while_autopilot_is_off_or_stopped_itself(self):
        self.assertIsNone(self.ui("store.CONTROLS.write_text('{\"held\": true}') and None"))
        self.waits()
        self.ui("store.CONTROLS.unlink()")
        self.assertEqual(self.look("setattr(history, 'stopped_itself', lambda: 'two failed')"), [])
        self.assertEqual(self.ledger("merge"), [])
        self.assertEqual(len(self.look()), 1)

    def test_a_task_without_the_switch_stays(self):
        self.rewrite(lambda e: {k: v for k, v in e.items() if k != "auto_merge"})
        self.waits()
        self.assertIsNone(self.state()[0])

    def test_a_done_task_can_be_switched_on_later(self):
        self.rewrite(lambda e: {k: v for k, v in e.items() if k != "auto_merge"})
        self.ui("actions.ACTIONS['/dont-merge']({'task': 't'})")
        self.assertTrue(self.ui("data.queue()['needs'][0]['can_merge']"))
        self.assertIsNone(self.ui("actions.ACTIONS['/merge-by-itself']({'task': 't', 'on': True})"))
        self.assertEqual(self.look(), [["t was merged by itself", "x"]])
        self.assertIn("merged or closed already", self.ui("actions.ACTIONS['/merge-by-itself']({'task': 't', 'on': True})"))

    def test_only_what_autopilot_pushed_counts_as_the_same_work(self):
        head = self.ledger()[-1]["head"]
        self.assertEqual(self.ui("auto_merge.updated(history.last_results()['t'])[0]"), head)
        session = self.ledger()[-1]["session"]
        for before, after in (("someone", "else"), (head, "ours")):
            self.ui(f"store.append({ {'type': 'stack', 'task': 't', 'session': session, 'how': 'updated', 'onto': 'o', 'from': before, 'head': after}!r})")
        self.assertEqual(self.ui("auto_merge.updated(history.last_results()['t'])[0]"), "ours")

    def test_the_owner_can_take_it_back(self):
        off = "actions.ACTIONS['/dont-merge']({'task': 't'})"
        self.assertIsNone(self.ui(off))
        self.waits()
        self.assertIsNone(self.state()[0])
        self.assertFalse(self.ui("data.queue()['needs'][0]['auto_merge']"))
        self.assertIn("doesn't merge by itself", self.ui(off))

    def test_it_looks_again_inside_the_lock(self):
        """What changes after the first look: each is done by the second time that the PR is read."""
        again = "(lambda real, calls: setattr(merging, 'about', lambda *a: (calls.append(1), len(calls) == 2 and {}, real(*a))[2]))(merging.about, [])"
        for change in ("auto_merge.turn_off('t')", "store.CONTROLS.write_text('{\"held\": true}')"):
            with self.subTest(change):
                self.assertEqual(self.look(again.format(change)), [])
                self.assertEqual(self.ledger("merge"), [])
                self.ui("store.CONTROLS.unlink(missing_ok=True)")
                self.switch("t")
        busy = json.dumps({"pr": {"statusCheckRollup": [BUSY]}})
        self.assertEqual(self.look(again.format(f"(store.LOCAL / 'github.json').write_text({busy!r})")), [])
        self.assertEqual(self.ledger("merge"), [])

    def test_a_push_between_the_looks_is_not_merged(self):
        old = self.head
        self.push("more.txt", "x\n")
        self.assertEqual(self.look(f"(lambda real: setattr(together, 'merge', lambda c, t, head, *a, **k: real(c, t, {old!r}, *a, **k)))(together.merge)"), [])
        self.assertEqual(self.ledger("merge"), [])

    def test_a_merge_waits_for_one_of_another_process(self):
        with (self.home / "merge.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            code = f"import sys; sys.path[:0] = {PATHS}; import auto_merge, store; auto_merge.look(store.load_config(), print)"
            other = subprocess.Popen([sys.executable, "-c", code], env=self.env, stdout=subprocess.DEVNULL)
            self.addCleanup(other.kill)
            with self.assertRaises(subprocess.TimeoutExpired):
                other.wait(4)
            self.assertEqual(self.ledger("merge"), [])
        self.assertEqual((other.wait(30), len(self.ledger("merge"))), (0, 1))

    def test_it_says_that_main_was_not_pulled(self):
        self.git("one", "commit", "-q", "--allow-empty", "-m", "mine")
        [[_, text]] = self.look()
        self.assertIn("main was not pulled", text)
        self.assertTrue(self.ledger("merge")[0]["not_pulled"])
        self.assertTrue(self.ui("data.queue()['recent'][0]['not_pulled']"))

    def test_an_error_of_one_does_not_stop_the_others(self):
        self.ui("store.append({'type': 'result', 'task': 'a', 'repo': 'gone', 'session': 's', 'status': 'done', 'auto_merge': True, 'pr': 'x', 'report': None, 'branch': ''})")
        self.ui("store.append({'type': 'auto_merge', 'task': 'a', 'on': True, 'of': ''})")
        file = self.home / "ledger.jsonl"  # the broken one comes first
        lines = file.read_text().splitlines()
        file.write_text("\n".join([*lines[-2:], *lines[:-2]]) + "\n")
        self.ages(6)
        self.assertEqual(len(self.look()), 1)

    def held(self, why):
        """It doesn't merge, and the page says why it waits for the owner."""
        self.waits()
        said = self.ui("auto_merge.about(store.load_config(), 't')")
        self.assertEqual(said["auto"], "now")
        self.assertIn(why, said["why"])

    def test_a_pr_of_another_branch_is_held(self):
        other = "https://github.com/o/one/pull/2"
        self.git("one", "push", "-q", "origin", f"{self.branch}:refs/heads/theirs")
        self.prs({PR: [self.branch, "OPEN"], other: ["theirs", "OPEN"]})
        self.rewrite(lambda e: e | {"pr": other} if e["type"] == "result" else e)
        self.held("not the PR of this task")

    def test_a_worker_that_ended_on_the_branch_of_somebody_else_is_held(self):
        """It only looked at their PR, which is then the PR of the branch its worktree is on, at the same commit."""
        other = "https://github.com/o/one/pull/2"
        self.git("one", "push", "-q", "origin", f"{self.branch}:refs/heads/theirs")
        self.prs({PR: [self.branch, "OPEN"], other: ["theirs", "OPEN"]})
        self.rewrite(lambda e: e | {"pr": other, "branch": "theirs"} if e["type"] == "result" else e)
        self.held("another branch than")

    def test_an_earlier_attempt_s_branch_counts_as_its_own(self):
        line = next(e for e in self.ledger("claim") if e["task"] == "t")
        self.ui(f"store.append({line | {'branch': 'worktree-later', 'run': 'later'}!r})")
        line = self.ledger()[-1]
        self.ui(f"store.append({line!r})")
        self.ages(6)
        self.assertEqual(len(self.look()), 1)

    def test_a_fork_with_the_same_branch_name_is_held(self):
        fork = "https://github.com/o/one/pull/9"
        self.prs({fork: [self.branch, "OPEN"]})
        self.github(pr={"statusCheckRollup": [GREEN], "isCrossRepository": True}, forks=[fork])
        self.rewrite(lambda e: e | {"pr": fork} if e["type"] == "result" else e)
        self.held("own branch was found")

    def test_a_push_after_it_ended_holds_it(self):
        self.push("more.txt", "x\n")
        self.held("not at the commit")
        self.assertEqual(self.merge(), [None, ""])  # the owner still can

    def test_a_result_without_a_commit_is_held(self):
        self.rewrite(lambda e: e | {"head": None} if e["type"] == "result" else e)
        self.held("not at the commit")

    def test_a_push_just_before_the_merge_holds_it(self):
        """Also if the merge was given the new commit: what the task ended on counts again inside the lock."""
        old = self.head
        self.push("more.txt", "x\n")
        new, branch = self.head, f"{self.branch}:refs/heads/{self.branch}"
        self.git("one", "push", "-qf", "origin", f"{old}:refs/heads/{self.branch}")
        push = f"__import__('subprocess').check_call(['git', '-C', {str(self.root / 'one')!r}, 'push', '-q', 'origin', {branch!r}])"
        between = f"(lambda real: setattr(together, 'merge', lambda c, t, head, *a, **k: ({push}, real(c, t, {new!r}, *a, **k))[1]))(together.merge)"
        self.assertEqual(self.look(between), [])
        self.assertEqual(self.ledger("merge"), [])

    def test_another_base_than_main_holds_it(self):
        self.prs({PR: [self.branch, "OPEN", "other"]})
        self.waits()
        how, text = self.state()
        self.assertEqual((how, "into other, not into main" in text), ("now", True))

    def test_once_something_was_sent_to_it_the_owner_merges_it(self):
        ledger, result = (self.home / "ledger.jsonl").read_text(), self.ledger()[0]
        for how, more in (("done", {}), ("failed", {}), ("done", {"conflict": True})):
            with self.subTest(how, **more):
                (self.home / "ledger.jsonl").write_text(ledger)
                same = {"task": "t", "repo": "one", "session": result["session"], "round": 1, "version": "x"}
                for e in ({"type": "changes", "changes": [], **more}, {"type": "claim", "branch": self.branch, "auto_merge": True},
                          {"type": "result", "status": how, "error": None, "branch": self.branch, "pr": PR, "head": self.head, "auto_merge": True,
                           "report": result["report"] if how == "done" else None}):
                    self.ui(f"store.append({same | e!r})")
                self.ages(6)
                self.held("after it was done")


class Switch(AutoMerge):
    def test_the_button_on_the_task_switches_it_on_and_off(self):
        self.added(auto_merge=True)
        self.added(name="Other")
        self.assertEqual((self.on(), self.on("one-other")), (True, False))
        self.assertEqual([(t["auto_merge"], t["can_merge"]) for t in self.ui("data.queue()['tonight']")], [(True, True), (False, True)])
        self.assertIsNone(self.press("one-new", False))
        self.assertFalse(self.on())

    def test_a_task_that_is_stuck_has_the_button(self):
        self.added()
        self.work("blocked")
        [need] = [n for n in self.ui("data.queue()['needs']") if n["task"] == "one-new"]
        self.assertEqual((need["stuck"], need["can_merge"], need["auto_merge"]), (True, True, False))
        self.assertIsNone(self.press("one-new"))
        self.assertTrue(self.on())

    def test_a_change_on_the_page_keeps_it_on(self):
        self.added(auto_merge=True)
        old = self.ui("data.queue()['edit']['one-new']")
        sent = {k: old[k] for k in ("task", "type", "sources", "after", "model", "effort", "stamp")} | {"id": "one-new"}
        self.assertIsNone(self.ui(f"actions.edit_task({sent | {'task': 'Something else.'}!r})"))
        self.assertTrue(self.on())

    def stray(self, task):
        """A line in the ledger that fits this task, though the page would write none."""
        code = f"[store.append({{'type': 'auto_merge', 'task': t['id'], 'on': True, 'of': auto_merge.of_file(t | {{'task': t['instruction']}})}}) for t in __import__('taskfile').load_tasks(store.load_config()) if t['id'] == {task!r}]"
        self.assertEqual(len(self.ui(code)), 1)

    def test_only_builds_and_custom_tasks_have_one(self):
        pr = "https://github.com/o/one/pull/7"
        for kind in ("research", "spec", "review"):
            self.added(name=kind, type=kind, sources=pr if kind == "review" else "")
            self.assertIn("merge by itself", self.press(f"one-{kind}"))
        self.assertEqual([e["task"] for e in self.ledger("auto_merge")], ["t"])
        for kind in ("research", "spec", "review"):
            self.stray(f"one-{kind}")
            self.assertFalse(self.on(f"one-{kind}"), kind)
        self.added(name="build", type="build", sources="docs/a.md", auto_merge=True)
        self.assertTrue(self.on("one-build"))

    def test_a_stacked_task_has_one_too_and_waits_for_the_one_below(self):
        self.limit(unreviewed_per_repo=9)
        self.added(after="t", stack="on", auto_merge=True)
        self.assertTrue(self.on())
        self.work()
        ran = self.ledger()[-1]
        self.assertEqual((ran["task"], ran["base"]["task"], self.has(ran)), ("one-new", "t", True))

    def test_stacking_it_later_turns_it_off(self):
        self.added(after="t", auto_merge=True)
        self.assertTrue(self.on())
        self.assertIn("auto_merge", self.call("edit", "one-new", "--stack", "yes"))
        self.call("edit", "one-new", "--stack", "no")
        self.assertFalse(self.on())

    def test_its_branch_and_pr_are_not_the_ones_its_report_names(self):
        """A real run, from the form to main. Its report names the PR and the branch of somebody else."""
        other, mine = "https://github.com/o/one/pull/2", "https://github.com/o/one/pull/3"
        self.git("one", "branch", "theirs", self.branch)
        self.git("one", "push", "-q", "origin", "theirs")
        self.limit(unreviewed_per_repo=9)
        self.added(auto_merge=True)
        (self.home / "branch").write_text("mine")
        (self.home / "push").touch()
        (self.home / "report.json").write_text(json.dumps({"branch": "theirs"}))
        self.prs({PR: [self.branch, "CLOSED"], other: ["theirs", "OPEN"], mine: ["mine", "OPEN"]})
        ran = self.work(PR=other)
        self.assertEqual((ran["task"], ran["branch"], ran["pr"]), ("one-new", "mine", mine))
        self.ages(6)
        self.assertEqual(self.look(), [])  # its worktree is on "mine", but autopilot didn't make that branch
        self.assertIn("another branch than", self.ui("auto_merge.about(store.load_config(), 'one-new')")["why"])
        self.rewrite(lambda e: e | {"branch": "mine"} if e["type"] == "claim" and e["task"] == "one-new" else e)
        self.assertEqual([t for t, _ in self.look()], ["one-new was merged by itself"])
        prs = json.loads((self.home / "prs.json").read_text())
        self.assertEqual((prs[mine][1], prs[other][1]), ("MERGED", "OPEN"))

    def test_a_new_text_turns_it_off_and_a_new_model_does_not(self):
        self.added(auto_merge=True)
        self.assertNotIn("auto_merge", self.call("edit", "one-new", "--model", "sonnet"))
        self.assertTrue(self.on())
        self.assertIn("auto_merge", self.call("edit", "one-new", "--task", "Something else."))
        self.assertFalse(self.on())
        self.call("edit", "one-new", "--task", "Do it.")
        self.assertFalse(self.on())

    def test_a_group_has_none_and_its_tasks_keep_theirs(self):
        self.added(auto_merge=True)
        self.added(name="Other")
        group = self.call("group", "one-new", "one-other")
        rows = self.ui("data.queue()")
        self.assertIn("merge by itself", self.press("one-new"))
        self.assertFalse(rows["tonight"][0]["can_merge"])
        self.assertEqual([t["auto_merge"] for t in rows["tonight"]], [False], group)
        self.call("ungroup", rows["tonight"][0]["id"])
        self.assertTrue(self.on())

    def test_the_run_and_its_result_have_it(self):
        self.added(auto_merge=True)
        self.work()
        self.assertTrue(all(self.has(e) for e in (self.ledger("claim")[-1], self.ledger()[-1])))
        self.assertTrue(self.ui("data.nights()[0]['tasks']")[-1]["auto_merge"])

    def test_it_can_be_turned_off_while_it_runs_or_is_paused(self):
        self.limit(unreviewed_per_repo=9)
        for how in ("runs", "paused"):
            with self.subTest(how):
                task, off = f"one-{how}", f"actions.ACTIONS['/dont-merge']({ {'task': f'one-{how}'}!r})"
                self.added(name=how, auto_merge=True)
                (self.home / "working").unlink(missing_ok=True)
                ran = self.start("run", task, FAKE="wait")
                self.addCleanup(ran.communicate)
                self.addCleanup(ran.terminate)
                self.wait_for("working")
                if how == "paused":
                    self.assertIsNone(self.ui(f"actions.ACTIONS['/pause']({ {'task': task, 'on': True}!r})"))
                    ran.terminate()
                    ran.wait()
                self.assertTrue(self.ui(f"data.queue()[{how!r}][0]['auto_merge']"))
                if how == "paused":
                    self.assertTrue(self.ui("data.queue()['paused'][0]['can_merge']"))
                self.assertIsNone(self.press(task))
                self.assertTrue(self.ui(f"data.queue()[{how!r}][0]['auto_merge']"))
                self.assertIsNone(self.ui(off))
                self.assertFalse(self.ui(f"data.queue()[{how!r}][0]['auto_merge']"))
                self.assertIn("doesn't merge by itself", self.ui(off))
                if how == "runs":
                    (self.home / "finish").touch()
                    ran.wait()
                    (self.home / "finish").unlink()
                else:
                    self.call("run", task, FAKE="done")
                done = self.ui(f"(lambda r: [r['status'], auto_merge.has_it(r | {{'pr': 'x'}})])(history.last_results()[{task!r}])")
                self.assertEqual(done, ["done", False])

    def test_it_can_be_switched_on_while_it_runs(self):
        self.added()
        (self.home / "working").unlink(missing_ok=True)
        ran = self.start("run", "one-new", FAKE="wait")
        self.addCleanup(ran.communicate)
        self.addCleanup(ran.terminate)
        self.wait_for("working")
        now = lambda: [(t["auto_merge"], t["can_merge"]) for t in self.ui("data.queue()['runs']")]
        self.assertEqual(now(), [(False, True)])
        for on in (True, False, True):
            self.assertIsNone(self.press("one-new", on))
            self.assertEqual(now(), [(on, True)])
        (self.home / "finish").touch()
        ran.wait()
        self.assertTrue(self.has(self.ledger()[-1]))

    def test_a_worker_cannot_give_it_to_its_own_task(self):
        self.added()
        file = self.home / "queue" / "one-new.toml"
        file.write_text("auto_merge = true\n" + file.read_text())
        self.work()
        self.assertFalse(any(self.has(e) for e in self.ledger("claim") if e["task"] == "one-new"))
        self.assertEqual(self.ledger("auto_merge")[-1]["task"], "t")

    def test_a_run_that_was_killed_and_goes_on_keeps_it(self):
        self.added(auto_merge=True)
        ran = self.start("run", "one-new", FAKE="wait")
        self.wait_for("working")
        self.assertIsNone(self.ui("actions.ACTIONS['/pause']({'task': 'one-new', 'on': True})"))
        ran.send_signal(signal.SIGKILL)
        ran.communicate()
        self.assertEqual(self.call("run", "one-new", FAKE="done")["status"], "done")
        ends = [(e["status"], self.has(e)) for e in self.ledger() if e["task"] == "one-new"]
        self.assertEqual(ends, [("paused", True), ("done", True)])
        self.assertEqual([self.has(e) for e in self.ledger("claim") if e["task"] == "one-new"], [True, True])

    def test_a_follow_up_keeps_the_tag_and_waits_for_the_owner(self):
        self.rewrite(lambda e: e | {"report": e["report"] | {"decisions": [decision("A")]}} if e["type"] == "result" else e)
        session = self.ledger()[0]["session"]
        transcript = self.dir / "transcripts" / "p" / f"{session}.jsonl"
        transcript.parent.mkdir(parents=True, exist_ok=True)
        transcript.touch()
        self.assertIsNone(self.ui(f"actions.decide({ {'task': 't', 'session': session, 'number': 1, 'mark': 'change', 'want': 'B'}!r})"))
        self.assertIsNone(self.ui(f"actions.send({ {'task': 't', 'session': session, 'asked': {'1': 'B'}, 'now': False}!r})"))
        self.waits()  # while the changes are sent
        (self.home / "report.json").write_text(json.dumps({"asked": [{"decision": 1, "done": True, "now": "B", "why": ""}]}))
        self.work(PR=PR)
        self.assertTrue(self.ledger()[-1].get("round"))
        self.assertEqual((self.has(self.ledger("claim")[-1]), self.has(self.ledger()[-1])), (True, True))
        self.assertTrue(self.ui("data.queue()['needs'][0]['auto_merge']"))
        self.ages(6)
        self.waits()
