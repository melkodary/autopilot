"""Merging a PR from the page, and pulling main after it."""
import json
import subprocess
import sys

from base import Base, PATHS

PR = "https://github.com/o/one/pull/1"


class Merging(Base):
    """A finished task whose PR is open, in a repo with a remote."""
    def setUp(self):
        super().setUp()
        self.remote("one")
        self.add("t")
        self.branch = self.work(PR=PR)["branch"]
        self.git("one", "push", "-q", "origin", self.branch)
        self.prs({PR: [self.branch, "OPEN"]})
        self.head = self.git("one", "rev-parse", self.branch)

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, merging, store; merging.time.sleep = lambda s: None; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def github(self, **more):
        (self.home / "github.json").write_text(json.dumps(more))

    def about(self, **pr):
        self.github(pr=pr)
        return self.ui("merging.about(store.load_config(), 't')")

    def merge(self, head=None, failed=False):
        """(why it was refused, why main was not pulled)"""
        return self.ui(f"(lambda sent: [actions.merge(sent), sent.get('answer')])({ {'task': 't', 'head': head or self.head, 'failed': failed}!r})")

    def on_github(self):
        return subprocess.check_output(["git", "rev-parse", "main"], cwd=self.dir / "one.git", text=True).strip()

    def checkout(self):
        return [self.git("one", *a) for a in (["rev-parse", "HEAD"], ["rev-parse", "main"], ["status", "--porcelain", "--branch", "--ignored"], ["diff"], ["stash", "list"])]

    def push(self, file, text):
        """Another commit on the PR."""
        tree = self.root / "one/.claude/worktrees" / self.branch.removeprefix("worktree-")
        (tree / file).write_text(text)
        for args in (["add", "-f", "."], ["commit", "-qm", "more"], ["push", "-q", "origin", f"HEAD:{self.branch}"]):
            subprocess.run(["git", *args], cwd=tree, env=self.env, check=True)
        self.head = self.git("one", "rev-parse", self.branch)


class Forks(Merging):
    def test_a_pr_from_a_fork_says_so(self):
        """Its link is only the worker's word, and a text that misled the worker may have given it."""
        self.assertEqual(self.about()["tone"], "soft")
        said = self.about(isCrossRepository=True, statusCheckRollup=[{"name": "x", "status": "COMPLETED", "conclusion": "SUCCESS"}])
        self.assertEqual((said["can"], said["tone"]), (True, "amber"))
        self.assertIn("comes from a fork", said["text"])

    def test_a_fork_with_the_same_branch_name_is_not_its_pr(self):
        fork = "https://github.com/o/one/pull/9"
        find = f"data.github.find_pr(merging.Path({str(self.root / 'one')!r}), {self.branch!r})"
        self.prs({fork: [self.branch, "OPEN"], PR: [self.branch, "OPEN"]})
        self.github(forks=[fork])
        self.assertEqual(self.ui(find), PR)
        self.prs({fork: [self.branch, "OPEN"]})
        self.assertIsNone(self.ui(find))
        self.git("one", "remote", "set-url", "origin", "git@github.com:them/one.git")  # unless the checkout is that fork
        self.assertEqual(self.ui(find), fork)


class Pulling(Merging):
    def test_it_merges_and_pulls(self):
        for method in ("squash", "rebase"):
            self.github(method=method.upper())
            self.assertEqual(self.ui("merging.about(store.load_config(), 't')")["how"], method)
        before = self.on_github()
        self.assertEqual(self.merge(), [None, ""])
        self.assertNotEqual(self.on_github(), before)
        self.assertEqual(self.git("one", "rev-parse", "HEAD"), self.on_github())
        self.assertIn("merge_method=rebase", json.loads((self.home / "merges").read_text()))
        queue = self.ui("data.queue()")
        self.assertEqual((queue["needs"], [(r["id"], r["how"]) for r in queue["recent"]]), ([], [("t", "merged")]))
        self.assertIn("merged already", self.merge()[0])
        self.assertEqual(len(self.ledger("merge")), 1)

    def test_it_shows_as_merged_also_when_github_cannot_be_read_after_it(self):
        sent = {"task": "t", "head": self.head, "failed": False}
        self.assertEqual(self.ui(f"[setattr(data.github, 'ask_pr', lambda *a: None), actions.merge({sent!r}), data.queue()['became']][1:]"), [None, {"t": "merged"}])
        (self.home / "merged.json").unlink()  # such as by hand
        self.assertEqual(self.ui("data.queue()['became']"), {"t": "merged"})

    def test_an_old_result_that_was_just_merged_is_still_shown(self):
        ledger = self.home / "ledger.jsonl"
        old = [e | {"at": "2026-01-01T00:00:00+00:00"} for e in map(json.loads, ledger.read_text().splitlines())]
        done = next(e for e in old if e["type"] == "result")
        newer = [done | {"task": f"x{i}", "session": f"x{i}", "pr": "", "branch": "", "head": "", "at": f"2026-01-02T00:00:0{i}+00:00"} for i in range(6)]
        ledger.write_text("".join(json.dumps(e) + "\n" for e in old + newer))
        self.assertEqual(self.merge(), [None, ""])
        self.assertEqual(self.ui("data.queue()['recent'][0]['id']"), "t")

    def test_another_branch_and_unsaved_edits_stay(self):
        self.git("one", "switch", "-qc", "mine")
        (self.root / "one/docs/a.md").write_text("my edit\n")
        head, _, status, diff, stash = self.checkout()
        self.assertEqual(self.merge(), [None, ""])
        self.assertEqual(self.checkout(), [head, self.on_github(), status, diff, stash])

    def test_the_owners_merge_options_do_not_count(self):
        self.git("one", "config", "branch.main.mergeoptions", "--squash")
        self.assertEqual(self.merge(), [None, ""])
        self.assertEqual(self.git("one", "rev-parse", "HEAD"), self.on_github())

    def test_edits_on_main_stay_when_they_are_not_in_the_way(self):
        self.git("one", "config", "merge.autoStash", "true")
        (self.root / "one/docs/a.md").write_text("my edit\n")
        diff = self.git("one", "diff")
        self.assertEqual(self.merge(), [None, ""])
        self.assertEqual((self.git("one", "rev-parse", "HEAD"), self.git("one", "diff")), (self.on_github(), diff))

    def test_what_is_in_the_way_stops_the_pull_only(self):
        def edit():
            self.push("docs/a.md", "from the PR\n")
            self.git("one", "config", "merge.autoStash", "true")
            (self.root / "one/docs/a.md").write_text("my edit\n")
            return "docs/a.md"

        def ignored():
            (self.root / "one/.git/info/exclude").write_text("secret\n")
            self.push("secret", "from the PR\n")
            (self.root / "one/secret").write_text("mine\n")
            return "secret"

        def commit():
            (self.root / "one/docs/b.md").write_text("mine\n")
            self.commit("one")
            return "commits that aren"

        def worktree():
            self.git("one", "switch", "-qc", "mine")
            self.git("one", "worktree", "add", "-q", str(self.dir / "tree"), "main")
            return "another worktree"
        def squash():
            self.git("one", "config", "branch.main.mergeoptions", "--squash")
            return edit()
        for i, prepare in enumerate((edit, ignored, commit, worktree, squash)):
            with self.subTest(prepare.__name__):
                if i:
                    self.doCleanups()
                    self.setUp()
                why, before = prepare(), self.checkout()
                refused, left = self.merge()
                self.assertIsNone(refused)
                self.assertIn(why, left)
                self.assertEqual(self.checkout(), before)
                self.assertNotEqual(self.on_github(), before[1])


class Refusing(Merging):
    def test_two_runs_with_one_name_hide_no_failure(self):
        runs = [{"name": "a", "workflowName": "CI", "startedAt": at, "status": "COMPLETED", "conclusion": how} for at, how in (("1", "FAILURE"), ("2", "SUCCESS"))]
        self.assertTrue(self.about(statusCheckRollup=runs, mergeStateStatus="UNSTABLE")["failed"])

    def test_an_unclear_answer_is_not_called_a_refusal(self):
        self.github(refuse="Bad gateway", status="502")
        self.assertIn("may be merged or not", self.merge()[0])

    def test_what_changed_since_the_page_read_it_is_not_merged(self):
        seen, before = self.head, self.on_github()
        self.push("late.txt", "x\n")
        self.assertIn("something was pushed", self.merge(seen)[0])
        self.github(pr={"statusCheckRollup": [{"name": "e2e", "status": "COMPLETED", "conclusion": "FAILURE"}]})
        self.assertIn("1 of 1 check failed: e2e", self.merge()[0])
        self.assertEqual(self.on_github(), before)
        self.assertEqual(self.merge(failed=True), [None, ""])

    def test_what_cannot_be_merged_is_refused(self):
        before = self.on_github()
        for says, pr in (("draft", {"isDraft": True}), ("conflicts", {"mergeable": "CONFLICTING", "mergeStateStatus": "DIRTY"}), ("rule", {"mergeStateStatus": "BLOCKED"}),
                         ("up to date", {"mergeStateStatus": "BEHIND"}), ("working out", {"mergeable": "UNKNOWN"}), ("goes into other", {"baseRefName": "other"}),
                         ("closed", {"state": "CLOSED"}), ("GitHub repo of your checkout", {"url": "https://github.com/o/else/pull/1"})):
            with self.subTest(says):
                found = self.about(**pr)
                self.assertFalse(found["can"])
                self.assertIn(says, found["text"])
                self.assertIn(found["text"], self.merge()[0])
        self.github()
        self.prs({})
        self.assertTrue(self.ui("merging.about(store.load_config(), 't')")["again"])
        self.assertIn("be read now", self.merge()[0])
        self.assertFalse(self.ui("merging.about(store.load_config(), 'nope')")["can"])
        self.assertEqual(self.on_github(), before)

    def test_a_pr_that_a_running_task_works_on_waits(self):
        self.add("review", source=PR)
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.assertIn("review is working on this PR", self.merge()[0])
        p.terminate()
        p.communicate()

    def test_github_refuses_or_its_answer_is_lost(self):
        self.github(refuse="Required status check is expected.")
        self.assertIn("GitHub says: Required status check", self.merge()[0])
        self.assertEqual(self.ledger("merge"), [])
        self.github(lost=True)
        self.assertEqual(self.merge(), [None, ""])
        self.assertEqual(self.git("one", "rev-parse", "HEAD"), self.on_github())

    def test_checks_are_counted_once(self):
        def ran(name, how, at="1", **more):
            return {"name": name, "workflowName": "CI", "startedAt": at, "status": "COMPLETED", "conclusion": how} | more
        for text, tone, *rollup in (
                ("No checks ran on it.", "soft"), ("Its one check passed.", "green", ran("a", "FAILURE"), ran("a", "SUCCESS", "2")),
                ("All 3 checks passed.", "green", ran("a", "SUCCESS"), ran("b", "SKIPPED"), {"context": "old", "state": "SUCCESS"}),
                ("1 of 2 checks is still running.", "amber", ran("a", "SUCCESS"), ran("b", "", status="IN_PROGRESS")),
                ("1 of 3 checks failed: a. 1 still running.", "red", ran("a", "CANCELLED"), ran("b", "SUCCESS"), {"context": "old", "state": "PENDING"})):
            found = self.about(statusCheckRollup=rollup)
            self.assertEqual((found["can"], found["text"], found["tone"], found["failed"]), (True, text, tone, tone == "red"))
