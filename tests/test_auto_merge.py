"""A task that merges by itself: its switch, what it waits for, and the merge."""
import fcntl
import json
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from base import PATHS, PATIENCE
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
        return json.loads(self.run_code(code))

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
    def test_it_asks_little_while_it_waits_and_reads_the_pr_again_before_it_merges(self):
        def asked():
            """What one look asks GitHub, in its order."""
            count = "setattr(merging.shell, 'gh', (lambda real: lambda repo, *args: asked.append(' '.join(args[:2])) or real(repo, *args))(merging.shell.gh))"
            return self.ui(f"(lambda asked: [{count}, auto_merge.look(store.load_config(), lambda *a: None), asked][2])([])")
        self.github(pr={"statusCheckRollup": [{"name": "ci", "status": "IN_PROGRESS"}]})
        self.assertEqual(asked(), ["repo view", "pr view"])
        self.github(pr={"statusCheckRollup": [GREEN]})
        before = asked()
        before = before[:before.index("api -X")]
        self.assertEqual((before.count("repo view"), before.count("pr view")), (3, 3))  # to see it, in the lock, and after it asked about stacks
        self.assertEqual(before[len(before) - 1 - before[::-1].index("pr view"):], ["pr view", "pr list", "api -i"])

    def test_one_look_merges_it_and_says_so(self):
        more = {"left": ["Look"], "checks": [{"what": "x", "result": "failed", "note": ""}], "noticed": ["y"], "decisions": [{"what": "z", "size": "large"}]}
        self.rewrite(lambda e: e | {"misfit": "Odd.", "report": e["report"] | more} if e["type"] == "result" else e)  # none of it holds it back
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

    def test_what_ci_github_and_the_task_say_holds_it(self):
        for checks, pr, how, text in (([BUSY], {"mergeStateStatus": "UNSTABLE"}, "ci", ""),
                                      ([GREEN | {"conclusion": "FAILURE"}], {"mergeStateStatus": "UNSTABLE"}, "failed", "Tests"),
                                      ([GREEN | {"conclusion": "FAILURE"}], {"mergeStateStatus": "BLOCKED"}, "failed", "Tests"),
                                      ([GREEN], {"mergeStateStatus": "UNSTABLE"}, "failed", ""),  # only GitHub knows of it
                                      ([GREEN], {"mergeable": "CONFLICTING"}, "now", "conflicts with main"),
                                      ([GREEN], {"isDraft": True}, "now", "still a draft"),
                                      ([GREEN], {"mergeStateStatus": "BLOCKED"}, "now", "A rule of the repo"),
                                      ([GREEN], {"mergeable": "UNKNOWN"}, "now", "still working out")):
            with self.subTest(how, **pr):
                self.github(pr={"statusCheckRollup": checks} | pr)
                self.waits()
                said = self.state()
                self.assertEqual(said[0], how)
                self.assertIn(text, said[1])
        self.github(pr={"statusCheckRollup": [GREEN]})
        self.prs({PR: [self.branch, "OPEN", "other"]})
        self.waits()
        how, text = self.state()
        self.assertEqual((how, "into other, not into main" in text), ("now", True))
        self.prs({PR: [self.branch, "OPEN"]})
        self.ages(4)  # CI gets its time to begin
        self.waits()
        self.assertEqual(self.state()[0], "ci")
        self.ages(6)
        ledger = (self.home / "ledger.jsonl").read_text()
        for change in (lambda e: e | {"status": "partial"} if e["type"] == "result" else e,
                       lambda e: {k: v for k, v in e.items() if k != "auto_merge"}):  # only a task that is done, and has the switch
            self.rewrite(change)
            self.waits()
            self.assertIsNone(self.state()[0])
            (self.home / "ledger.jsonl").write_text(ledger)
        self.github(pr={"statusCheckRollup": [GREEN | {"conclusion": "SKIPPED"}]})  # only skipped ones are enough
        self.assertEqual(len(self.look()), 1)

    def test_nothing_merges_while_autopilot_is_off_or_stopped_itself(self):
        self.assertIsNone(self.ui("store.CONTROLS.write_text('{\"held\": true}') and None"))
        self.waits()
        self.ui("store.CONTROLS.unlink()")
        self.assertEqual(self.look("setattr(history, 'stopped_itself', lambda: 'two failed')"), [])
        self.assertEqual(self.ledger("merge"), [])
        self.assertEqual(len(self.look()), 1)

    def test_the_owner_can_take_it_back_and_switch_it_on_later(self):
        off, on = "actions.ACTIONS['/dont-merge']({'task': 't'})", "actions.ACTIONS['/merge-by-itself']({'task': 't', 'on': True})"
        self.assertIsNone(self.ui(off))
        self.waits()
        self.assertIsNone(self.state()[0])
        need = self.ui("data.queue()['needs'][0]")
        self.assertEqual((need["auto_merge"], need["can_merge"]), (False, True))
        self.assertIn("doesn't merge by itself", self.ui(off))
        self.assertIsNone(self.ui(on))
        self.assertEqual(self.look(), [["t was merged by itself", "x"]])
        self.assertIn("merged or closed already", self.ui(on))

    def test_only_what_autopilot_pushed_counts_as_the_same_work(self):
        head = self.ledger()[-1]["head"]
        self.assertEqual(self.ui("auto_merge.updated(history.last_results()['t'])[0]"), head)
        session = self.ledger()[-1]["session"]
        for before, after in (("someone", "else"), (head, "ours")):
            self.ui(f"store.append({ {'type': 'stack', 'task': 't', 'session': session, 'how': 'updated', 'onto': 'o', 'from': before, 'head': after}!r})")
        self.assertEqual(self.ui("auto_merge.updated(history.last_results()['t'])[0]"), "ours")

    def test_it_looks_again_inside_the_lock(self):
        """What changes after the first look: each is done by the second time that the PR is read."""
        again = "(lambda real, calls: setattr(merging, 'about', lambda *a, **how: (calls.append(1), len(calls) == 2 and {}, real(*a, **how))[2]))(merging.about, [])"
        for change in ("auto_merge.turn_off('t')", "store.CONTROLS.write_text('{\"held\": true}')"):
            with self.subTest(change):
                self.assertEqual(self.look(again.format(change)), [])
                self.assertEqual(self.ledger("merge"), [])
                self.ui("store.CONTROLS.unlink(missing_ok=True)")
                self.switch("t")
        busy = json.dumps({"pr": {"statusCheckRollup": [BUSY]}})
        self.assertEqual(self.look(again.format(f"(store.LOCAL / 'github.json').write_text({busy!r})")), [])
        self.assertEqual(self.ledger("merge"), [])

    def test_a_merge_waits_for_one_of_another_process(self):
        with (self.home / "merge.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            code = f"""import sys, fcntl; sys.path[:0] = {PATHS}; import auto_merge, store
real = fcntl.flock
def flock(file, how):
    if str(getattr(file, "name", "")).endswith("merge.lock"):
        print("at the lock", flush=True)
    return real(file, how)
fcntl.flock = flock
auto_merge.look(store.load_config(), lambda *a: None)"""
            other = subprocess.Popen([sys.executable, "-c", code], env=self.env, stdout=subprocess.PIPE, text=True)
            self.addCleanup(other.stdout.close)
            self.addCleanup(other.kill)
            self.assertEqual(other.stdout.readline(), "at the lock\n")
            with self.assertRaises(subprocess.TimeoutExpired):
                other.wait(1)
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

    def test_only_the_pr_of_its_own_branch_at_its_own_commit_merges(self):
        file, other, fork = self.home / "ledger.jsonl", "https://github.com/o/one/pull/2", "https://github.com/o/one/pull/9"
        ledger = file.read_text()
        self.git("one", "push", "-q", "origin", f"{self.branch}:refs/heads/theirs")
        for why, more, prs, github in (
                ("not the PR of this task", {"pr": other}, {PR: [self.branch, "OPEN"], other: ["theirs", "OPEN"]}, {}),
                # It only looked at their PR, which is then the PR of the branch its worktree is on, at the same commit.
                ("another branch than", {"pr": other, "branch": "theirs"}, {PR: [self.branch, "OPEN"], other: ["theirs", "OPEN"]}, {}),
                ("own branch was found", {"pr": fork}, {fork: [self.branch, "OPEN"]}, {"isCrossRepository": True}),
                ("not at the commit", {"head": None}, {PR: [self.branch, "OPEN"]}, {})):
            with self.subTest(why):
                file.write_text(ledger)
                self.prs(prs)
                self.github(pr={"statusCheckRollup": [GREEN]} | github, forks=[fork])
                self.rewrite(lambda e: e | more if e["type"] == "result" else e)
                self.held(why)
        file.write_text(ledger)
        self.prs({PR: [self.branch, "OPEN"]})
        self.github(pr={"statusCheckRollup": [GREEN]})
        line = next(e for e in self.ledger("claim") if e["task"] == "t")
        self.ui(f"store.append({line | {'branch': 'worktree-later', 'run': 'later'}!r})")
        self.ui(f"store.append({self.ledger()[-1]!r})")
        self.ages(6)
        self.assertEqual(len(self.look()), 1)  # an earlier attempt's branch counts as its own

    def test_a_push_after_it_ended_holds_it(self):
        """Also when it comes between the looks, or just before the merge."""
        old = self.head
        self.push("more.txt", "x\n")
        self.held("not at the commit")

        def given(head, first="None"):
            return f"(lambda real: setattr(together, 'merge', lambda c, t, _, *a, **k: ({first}, real(c, t, {head!r}, *a, **k))[1]))(together.merge)"
        new, branch = self.head, f"{self.branch}:refs/heads/{self.branch}"
        self.assertEqual(self.look(given(old)), [])
        # What the task ended on counts again inside the lock, also if the merge was given the new commit.
        self.git("one", "push", "-qf", "origin", f"{old}:refs/heads/{self.branch}")
        push = f"__import__('subprocess').check_call(['git', '-C', {str(self.root / 'one')!r}, 'push', '-q', 'origin', {branch!r}])"
        self.assertEqual(self.look(given(new, push)), [])
        self.assertEqual(self.ledger("merge"), [])
        self.assertEqual(self.merge(), [None, ""])  # the owner still can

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
        self.assertIsNone(self.press("one-new"))
        group = self.call("group", "one-new", "one-other")  # a group has none, and its tasks keep theirs
        rows = self.ui("data.queue()['tonight']")
        self.assertIn("merge by itself", self.press("one-new"))
        self.assertEqual([(t["auto_merge"], t["can_merge"]) for t in rows], [(False, False)], group)
        self.call("ungroup", rows[0]["id"])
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

    def test_what_keeps_it_on_and_what_turns_it_off(self):
        self.added(after="t", auto_merge=True)
        old = self.ui("data.queue()['edit']['one-new']")
        sent = {k: old[k] for k in ("task", "type", "sources", "after", "model", "effort", "stamp")} | {"id": "one-new"}
        self.assertIsNone(self.ui(f"actions.edit_task({sent | {'task': 'Changed on the page.'}!r})"))
        self.assertTrue(self.on())
        self.assertNotIn("auto_merge", self.call("edit", "one-new", "--model", "sonnet"))
        self.assertTrue(self.on())
        self.assertIn("auto_merge", self.call("edit", "one-new", "--task", "Something else."))
        self.assertFalse(self.on())
        self.call("edit", "one-new", "--task", "Do it.")
        self.assertFalse(self.on())
        self.assertIsNone(self.press("one-new"))
        self.assertIn("auto_merge", self.call("edit", "one-new", "--stack", "yes"))
        self.call("edit", "one-new", "--stack", "no")
        self.assertFalse(self.on())

    def test_it_can_be_switched_while_it_runs_or_is_paused(self):
        self.limit(unreviewed_per_repo=9)
        for how in ("runs", "paused"):
            with self.subTest(how):
                task, off = f"one-{how}", f"actions.ACTIONS['/dont-merge']({ {'task': f'one-{how}'}!r})"
                self.added(name=how, auto_merge=how == "paused")
                (self.home / "working").unlink(missing_ok=True)
                ran = self.start("run", task, FAKE="wait")
                self.addCleanup(ran.communicate)
                self.addCleanup(ran.terminate)
                self.wait_for("working")
                if how == "paused":
                    self.assertIsNone(self.ui(f"actions.ACTIONS['/pause']({ {'task': task, 'on': True}!r})"))
                    ran.terminate()
                    ran.wait()
                row = f"[(t['auto_merge'], t['can_merge']) for t in data.queue()[{how!r}]]"
                self.assertEqual(self.ui(row), [[how == "paused", True]])
                self.assertIsNone(self.press(task))
                self.assertEqual(self.ui(row), [[True, True]])
                self.assertIsNone(self.ui(off))
                self.assertEqual(self.ui(row), [[False, True]])
                self.assertIn("doesn't merge by itself", self.ui(off))
                if how == "runs":
                    (self.home / "finish").touch()
                    ran.wait()
                    (self.home / "finish").unlink()
                else:
                    self.call("run", task, FAKE="done")
                done = self.ui(f"(lambda r: [r['status'], auto_merge.has_it(r | {{'pr': 'x'}})])(history.last_results()[{task!r}])")
                self.assertEqual(done, ["done", False])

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
        self.assertTrue(self.ui("data.nights()[0]['tasks']")[-1]["auto_merge"])
