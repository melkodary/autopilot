"""Asking the session of a finished task to solve the conflicts of its PR."""
import json
import subprocess

from test_alongside import Several
from test_follow_up import PR, Following
from test_stacking import Stacking

SOLVED = {"where": "The list", "how": "Both are kept.", "yours": False}
YOURS = {"where": "The order", "how": "One wants A first, the other B.", "yours": True}


def solve(task, session, **more):
    return f"actions.solve({ {'task': task, 'session': session, 'now': False} | more!r})"


class Conflicting(Following):
    """The task `t` is done, and main has changed the same file as its PR."""

    def setUp(self):
        super().setUp()
        self.want({1: "", 3: ""}, "open")
        for where, text in ((self.tree, "ours"), (self.root / "one", "theirs")):
            (where / "docs/a.md").write_text(f"{text}\n")
            self.git(where, "commit", "-qam", text)
        self.git("one", "push", "-q", "origin", "main", self.branch)
        self.github(mergeable="CONFLICTING", mergeStateStatus="DIRTY")
        self.report(conflicts=[SOLVED], built="All of it")

    def github(self, **pr):
        (self.home / "github.json").write_text(json.dumps({"pr": pr}))

    def solve(self, **more):
        return self.ui(solve("t", self.session, **more))

    def need(self):
        return self.ui("data.queue()['needs']")[0]


class Solving(Conflicting):
    def test_the_same_session_merges_main_into_its_branch(self):
        self.want({2: "Mine"})
        before = self.git("one", "rev-parse", f"origin/{self.branch}")
        self.assertEqual((self.merge_text()["conflict"], self.merge_text()["can"]), (True, False))
        self.assertIsNone(self.solve())
        self.assertIn("asked to resolve the conflicts", self.merge_text()["text"])
        queue = self.ui("data.queue()")
        self.assertEqual([(t["name"], t["changes"], t["conflict"]) for t in queue["tonight"]], [("T: conflicts", 1, True)])
        self.assertEqual((queue["sent"]["t"]["sent"]["conflict"], queue["needs"]), (True, []))
        (self.home / "solve").write_text(json.dumps({"docs/a.md": "ours and theirs\n"}))
        ran = self.follow()
        args, said = self.calls()[-1]["args"], self.calls()[-1]["said"]
        self.assertEqual(args[args.index("--resume") + 1], self.session)
        self.assertIn("conflicts", json.loads(args[args.index("--json-schema") + 1])["required"])
        for text in ("# Conflicts to solve", f"{PR} has to take in `main`", "\ngit merge origin/main\n"):
            self.assertIn(text, said)
        for text in ("merge-recursive", "cut off", "The owner wants", "What the owner says"):
            self.assertNotIn(text, said)
        self.assertEqual((ran["branch"], ran["pr"]), (self.branch, PR))
        self.git("one", "fetch", "-q")
        head = f"origin/{self.branch}"
        for commit in (before, "origin/main"):  # only commits were added
            self.git("one", "merge-base", "--is-ancestor", commit, head)
        self.assertEqual(self.git("one", "show", f"{head}:docs/a.md"), "ours and theirs")
        need = self.need()
        self.assertEqual((need["came"]["text"], need["conflicts"], need["text"]), ("1 conflict resolved", [SOLVED], "All of it"))
        self.assertEqual([d["what"] for d in need["decisions"]], ["What 1", "What 2", "What 3"])
        self.assertEqual(self.marks(), {"2": "change"})  # not sent, and not lost
        self.assertTrue(self.finished())
        ran = self.ui("data.nights()[0]['tasks']")[-1]
        self.assertEqual((ran["name"], ran["status"], ran["changed"], ran["conflicts"]), ("T: conflicts", "Done", "1 conflict resolved", [SOLVED]))

    def test_one_that_is_left_to_the_owner_can_be_answered(self):
        self.report(conflicts=[SOLVED, YOURS])
        self.solve()
        self.follow()
        need = self.need()
        self.assertEqual((need["came"]["text"], need["conflicts"]), ("1 conflict for you to decide", [SOLVED, YOURS]))
        self.assertTrue(self.merge_text()["conflict"])
        self.assertIsNone(self.solve(words="A first\n"))
        self.follow()
        self.assertTrue(self.calls()[-1]["said"].endswith("They want it like this:\n\nA first"))

    def test_what_is_left_to_the_owner_and_their_answer_are_kept(self):
        self.report(conflicts=[SOLVED, YOURS])
        self.solve()
        self.follow()
        self.want({1: "Mine"})
        self.answers({1: "Now 1"}, left=())
        self.send({"1": "Mine"})
        self.follow()
        self.assertEqual(self.need()["conflicts"], [YOURS])
        self.solve(words="A first")
        self.back()
        self.assertEqual(self.need()["answer"], "A first")
        self.solve(words="B first")
        self.follow("error:boom")
        self.assertEqual(self.need()["answer"], "B first")
        self.report(conflicts=[])
        self.solve(words="B first")
        self.follow()
        need = self.need()
        self.assertEqual((need.get("answer"), need["conflicts"], need["came"]["text"], need["came"]["conflict"]), (None, [], "No conflict found", True))

    def test_a_merge_that_an_earlier_round_left_is_told_to_the_next(self):
        subprocess.run(["git", "merge", "origin/main"], cwd=self.tree, env=self.env, capture_output=True)
        self.solve()
        self.follow()
        self.assertTrue(self.calls()[-1]["said"].startswith("Your worktree holds a merge that isn't committed"))
        self.want({1: "Mine"})
        self.send({"1": "Mine"})
        self.follow()
        self.assertTrue(self.calls()[-1]["said"].startswith("Your worktree holds a merge that isn't committed"))
        self.git(self.tree, "merge", "--abort")
        self.want({2: "Mine"})
        self.want({1: ""}, "open")
        self.send({"2": "Mine"})
        self.follow()
        self.assertNotIn("holds a merge", self.calls()[-1]["said"])

    def test_changes_can_be_sent_after_it(self):
        self.solve()
        self.follow()
        self.want({1: "Mine"})
        self.answers({1: "Now 1"}, left=())
        self.assertIsNone(self.send({"1": "Mine"}))
        self.assertEqual(self.follow()["round"], 2)
        self.assertEqual((self.marks(), self.need()["came"]["text"], self.need()["conflicts"]), ({"1": "changed"}, "1 changed", []))


class SolvingAlongside(Several, Conflicting):
    def test_they_are_solved_next_to_another_task(self):
        self.add("u")
        self.go("u")
        (self.home / "fake-t").write_text("steps")
        self.assertIsNone(self.solve(now=True))
        self.assertEqual([(r["id"], r["name"], r["conflict"]) for r in self.ui("data.queue()['runs']")], [("u", "U", False), ("t", "T: conflicts", True)])
        self.finish("t")
        self.until(lambda: len(self.ledger()) == 2, "the conflicts are solved")  # its first result is from before
        self.assertEqual((self.runs(), self.need()["came"]["text"]), (["u"], "1 conflict resolved"))

    def test_they_are_refused_next_to_a_review_of_the_same_pr(self):
        self.add("review", source=PR)
        self.go("review")
        self.assertIn("working on this PR now", self.solve(now=True))
        self.assertEqual(self.ui("list(history.sent())"), [])


class Unsolvable(Conflicting):
    def test_what_cannot_be_asked(self):
        self.github()
        self.assertIn("Nothing was sent. No checks ran on it", self.solve())
        self.github(isCrossRepository=True, mergeable="CONFLICTING")
        self.assertIn("comes from a fork", self.solve())
        self.github(mergeable="CONFLICTING", isDraft=True)
        self.assertIn("another report", self.ui(solve("t", "older")))
        self.assertIsNone(self.solve())
        self.assertIn("take it back first", self.solve())
        self.assertIn("asked to resolve the conflicts", self.send({"1": "Mine"}))
        self.assertIn("nothing can be marked", self.ui(f"actions.decide({ {'task': 't', 'session': self.session, 'number': 2, 'mark': 'kept'}!r})"))
        self.assertIsNone(self.back())
        self.assertTrue(self.finished())
        self.assertEqual(len(self.ledger("changes")), 1)
        (self.dir / f"transcripts/p/{self.session}.jsonl").unlink()
        self.assertIn("deleted the session", self.solve())
        self.assertEqual(self.need()["hindered"]["kind"], "session")

    def test_a_task_without_decisions_can_go_on_too(self):
        ledger = self.home / "ledger.jsonl"
        lines = [json.loads(line) for line in ledger.read_text().splitlines()]
        next(e for e in lines if e["type"] == "result")["report"]["decisions"] = []
        ledger.write_text("".join(json.dumps(e) + "\n" for e in lines))
        need = self.need()
        self.assertEqual((need["cards"], need["session"], need["hindered"], need["forgotten"]), (None, self.session, None, False))
        self.assertIsNone(self.solve())
        self.follow()
        self.assertEqual(self.need()["came"]["text"], "1 conflict resolved")

    def test_one_that_fails_or_is_cut_off(self):
        self.solve()
        self.follow("error:You've hit your session limit")
        self.follow("error:boom")
        said = self.calls()[-1]["said"]
        self.assertIn("You were cut off while you solved", said)
        need = self.need()
        self.assertEqual((need["sent"]["conflict"], need["sent"]["failed"], need["sent"]["error"]), (True, True, "Boom"))
        self.assertTrue(self.finished())
        self.assertIsNone(self.solve())  # again

    def test_the_other_side_is_looked_up_when_it_runs(self):
        self.solve()
        self.prs({})
        calls = len(self.calls())
        self.follow()
        self.assertEqual((self.ledger()[-1]["status"], self.ledger()[-1]["error"], len(self.calls())), ("failed", "GitHub can't be read now", calls))
        self.prs({PR: [self.branch, "OPEN"]})
        self.assertIsNone(self.solve())
        (self.home / "github.json").write_text(json.dumps({"name": "o/other"}))
        self.follow()
        self.assertIn("isn't in the GitHub repo", self.ledger()[-1]["error"])
        self.assertEqual(len(self.calls()), calls)


class StackSolving(Stacking):
    """`b` is built on the PR of `a`, and both changed the same file since."""

    def setUp(self):
        super().setUp()
        self.build("a")
        self.commit_to(self.open["a"][0], "shared.txt", "from a\n")
        self.b = self.build("b")
        (self.home / "report.json").write_text(json.dumps({"conflicts": [SOLVED]}))

    def says(self, **pr):
        (self.home / "github.json").write_text(json.dumps({"pr": pr}))
        return self.ui("__import__('merging').about(__import__('store').load_config(), 'b')")

    def solve(self, files):
        (self.home / "solve").write_text(json.dumps(files))
        self.assertIsNone(self.ui(solve("b", self.b["session"])))
        self.assertEqual(self.work(PR=self.pr["b"])["task"], "b")
        said = [json.loads(line)["said"] for line in (self.home / "calls").read_text().splitlines()][-1]
        return said, (self.home / "marked").read_text()

    def test_it_takes_in_the_branch_below(self):
        self.commit_to(self.b["branch"], "same.txt", "b\n")
        self.assertNotIn("conflict", self.says())
        self.commit_to(self.open["a"][0], "same.txt", "a\n")
        self.assertEqual(self.says(mergeable="CONFLICTING")["text"], "It conflicts with the PR it is built on.")
        self.catch_up()
        found = self.says()  # GitHub may be behind, but autopilot has seen it
        self.assertEqual((found["text"], found["conflict"]), ("", True))
        self.assertTrue(self.hint("b").endswith("It conflicts with what changed there since."))
        said, _ = self.solve({"same.txt": "a and b\n"})
        self.assertIn(f"git merge origin/{self.open['a'][0]}\n", said)
        self.assertEqual(self.remote_git("show", f"{self.b['branch']}:same.txt"), "a and b")
        self.assertEqual([e["how"] for e in self.ledger("stack")], ["conflict", "solved"])
        self.assertNotIn("conflict", self.hint("b"))  # at once
        self.assertNotIn("conflict", self.says())

    def test_a_conflict_that_cannot_be_looked_at_is_not_called_solved(self):
        (self.dir / "one.git/refs/heads").joinpath(self.open["a"][0]).unlink()
        self.assertIn("can\u2019t be told now", self.says(mergeable="CONFLICTING")["text"])

    def test_after_a_squash_below_it_sees_only_what_really_conflicts(self):
        self.commit_to(self.b["branch"], "shared.txt", "from b\n")  # a plain merge would call this a conflict
        self.commit_to(self.b["branch"], "same.txt", "b\n")
        self.squash("a")
        found = self.says(mergeable="CONFLICTING", baseRefName="main")
        self.assertNotIn("conflict", found)
        self.assertIn("can merge this by itself", found["text"])
        self.commit_to("main", "same.txt", "main\n")
        self.assertEqual(self.says(mergeable="CONFLICTING", baseRefName="main")["text"], "It conflicts with main.")
        # A review of it doesn't know what it is built on, but the task that made it does.
        sides = self.ui(f"__import__('stacking').sides(__import__('pathlib').Path({str(self.root / 'one')!r}), {{'pr': {self.pr['b']!r}}})")
        self.assertEqual((sides[1], bool(sides[2]), sides[3]), ("main", True, self.pr["a"]))
        said, marked = self.solve({"same.txt": "main and b\n"})
        self.assertIn("git merge-recursive ", said)
        self.assertTrue(marked.startswith("same.txt\n"), marked)
        self.assertNotIn("shared.txt", marked)
        for file, text in (("same.txt", "main and b"), ("shared.txt", "from b"), ("elsewhere.txt", "main went on before a")):
            self.assertEqual(self.remote_git("show", f"{self.b['branch']}:{file}"), text)
        self.assertEqual(self.remote_git("merge-base", "main", self.b["branch"]), self.remote_git("rev-parse", "main"))
        # Told again after it was cut off between the merge and the push, it finds nothing to do.
        tree = self.root / "one/.claude/worktrees" / self.b["branch"].removeprefix("worktree-")
        subprocess.run(said.split("```")[1], shell=True, cwd=tree, env=self.env, capture_output=True)
        self.assertEqual(self.git(tree, "status", "--porcelain"), "")
