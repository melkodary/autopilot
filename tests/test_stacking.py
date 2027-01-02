"""PRs: which count, and tasks that start from the PR of another one."""
import json
import shutil
import subprocess
import sys

from base import Base, PATHS


class PullRequests(Base):
    URL = "https://github.com/o/r.x/pull/7"

    def setUp(self):
        super().setUp()
        self.remote("one")
        self.add("p")
        self.add("d", "--after", "p", source="docs/b.md")

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps({code}))"
        return json.loads(self.run_code(code))

    def test_the_link_is_found_in_any_wrapping(self):
        texts = [f"<{self.URL}>", f"{self.URL}.", f"[#7]({self.URL})", self.URL + "/files"]
        self.assertEqual(self.ui(f"[__import__('github').PR_URL.search(t)[0] for t in {texts!r}]"), [self.URL] * len(texts))

    def test_a_pr_and_its_review_count_once(self):
        other = self.URL.replace("7", "8")
        self.prs({self.URL: ["feat/p", "OPEN"], other: ["feat/o", "OPEN"]})
        self.work(PR=self.URL, LEFT="two findings")
        (self.home / "queue/d.toml").unlink()
        self.add("review", "--source", self.URL + "/files")
        self.assertEqual(self.work(PR=self.URL)["task"], "review")
        self.add("o")
        self.assertEqual(self.states()["o"], "ready")  # two results, but one PR
        self.work(PR=other)
        self.add("new")
        self.add("again", "--source", other)
        self.assertIn("2 results", self.states()["new"])
        self.assertEqual(self.states()["again"], "ready")  # adds no PR to read
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps(data.queue()['needs']))"
        needs = json.loads(self.run_code(code))
        self.assertEqual([(n["task"], n["pr"]) for n in needs], [("p", self.URL), ("review", self.URL), ("o", other)])
        self.assertEqual((needs[0]["text"], needs[0]["left"]), ("x", ["two findings"]))

    def test_the_list_never_asks_github_and_opening_a_task_does(self):
        other = self.URL.replace("7", "8")
        self.prs({self.URL: ["feat/p", "OPEN"], other: ["feat/d", "OPEN"]})
        self.work(PR=self.URL)
        (self.home / "queue/d.toml").unlink()
        self.add("o")
        self.work(PR=other)
        code = f"""import sys, json; sys.path[:0] = {PATHS}; import data, shell
asked, real = [], shell.run
def run(*cmd, cwd=None):
    if cmd[0] == "gh" or "fetch" in cmd:
        asked.append(cmd[3] if cmd[0] == "gh" else "fetch")
    return real(*cmd, cwd=cwd)
shell.run = run
def needs():
    return [n["task"] for n in data.queue()["needs"]]
def opened(id):
    asked.clear()
    return data.check(id)["read"], list(asked), needs()
print(json.dumps([needs(), list(asked), opened("p"), opened("p"), opened("nope"), data.queue()["became"]]))"""

        def page():
            return json.loads(self.run_code(code))
        both = ["p", "o"]
        self.assertEqual(page(), [both, [], [True, [self.URL], both], [True, [self.URL], both], [True, [], both], {"p": "open", "o": "open"}])
        # Both are merged on GitHub: the list finds out about the one that is opened, and never asks about that again.
        merged = ["MERGED", "main", "c1", "2026-01-01T00:00:00Z"]
        self.prs({self.URL: ["feat/p", *merged], other: ["feat/d", *merged]})
        self.assertEqual(page(), [both, [], [True, [self.URL], ["o"]], [True, [], ["o"]], [True, [], ["o"]], {"p": "merged", "o": "open"}])
        # GitHub can't be read: everything stays as it was.
        self.prs({})
        self.assertEqual(self.ui("[data.check('o'), [n['task'] for n in data.queue()['needs']]]"), [{"read": False}, ["o"]])

    def test_the_page_lists_what_was_merged_or_closed_lately(self):
        other = self.URL.replace("7", "8")
        self.prs({self.URL: ["feat/p", "OPEN"], other: ["feat/o", "OPEN"]})
        self.work(PR=self.URL)
        self.add("o")
        self.work(PR=other)
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; data.check('p'); data.check('o'); q = data.queue(); print(json.dumps([q['recent'], q['needs']]))"

        def page():
            recent, needs = json.loads(self.run_code(code))
            return [(r["name"], r["how"], r["pr"]) for r in recent], [n["task"] for n in needs]
        self.assertEqual(page(), ([], ["p", "o"]))  # it still waits for the owner, so it is shown once, there
        self.prs({self.URL: ["feat/p", "MERGED"], other: ["feat/o", "OPEN"]})
        self.assertEqual(page(), ([("P", "merged", self.URL)], ["o"]))
        self.prs({self.URL: ["feat/p", "MERGED"], other: ["feat/o", "CLOSED"]})
        self.assertEqual(page(), ([("O", "closed without a merge", other), ("P", "merged", self.URL)], []))

    def test_a_pr_the_worker_did_not_report_is_looked_up_and_noticed_when_merged(self):
        self.assertIsNone(self.work(BRANCH="feat/p")["pr"])
        self.assertIn("to be merged", self.states()["d"])
        self.prs({self.URL: ["feat/p", "MERGED"]})
        self.assertEqual(self.states()["d"], "ready")
        other = self.URL.replace("7", "8")
        self.prs({self.URL: ["feat/p", "MERGED"], other: ["feat/d", "OPEN"]})
        result = self.work("error:boom", BRANCH="feat/d")
        self.assertEqual((result["task"], result["status"], result["pr"]), ("d", "failed", other))


class Stacking(Base):
    """Tasks a, b, c and d in one repo with a remote, each on the open PR of the one before."""
    def setUp(self):
        super().setUp()
        self.remote("one")
        self.pr = {n: f"https://github.com/o/one/pull/{i}" for i, n in enumerate("abcd", 1)}
        self.add("a")
        for before, id in ("ab", "bc", "cd"):
            self.add(id, "--after", before, "--stack")
        self.open = {}

    def build(self, id, **env):
        """Lets the task run, and pushes what it made as the worker would."""
        ran = self.work(PR=self.pr[id], **env)
        self.assertEqual((ran["task"], ran["status"]), (id, "done"))
        self.git("one", "push", "-q", "origin", ran["branch"])
        self.open[id] = [ran["branch"], "OPEN", (ran.get("base") or {}).get("branch", "main")]
        self.sync()
        return ran

    def sync(self):
        self.prs({self.pr[i]: p for i, p in self.open.items()})

    def goes_into(self, id):
        return json.loads((self.home / "prs.json").read_text())[self.pr[id]][2]

    def hint(self, id):
        """What the page says once this task was opened."""
        return next(n["hint"] for n in self.ui(f"[data.check({id!r}), data.queue()['needs']][1]") if n["task"] == id)

    def on_main(self, id):
        return f"-{id}-" in self.remote_git("ls-tree", "--name-only", "main")

    def commit_to(self, branch, file, text):
        """A commit on GitHub, made elsewhere."""
        other = self.dir / "other"
        if not other.exists():
            subprocess.run(["git", "clone", "-q", self.dir / "one.git", other], env=self.env, check=True)
        for args in (["fetch", "-q"], ["checkout", "-q", "-B", "x", f"origin/{branch}"]):
            subprocess.run(["git", *args], cwd=other, env=self.env, check=True)
        (other / file).write_text(text)
        for args in (["add", "."], ["commit", "-qm", "c"], ["push", "-q", "origin", f"HEAD:{branch}"]):
            subprocess.run(["git", *args], cwd=other, env=self.env, check=True)

    def squash(self, id, into="main", keep=False):
        """Merges the PR as GitHub does with "Squash and merge", and deletes its branch. GitHub keeps its last commit."""
        branch, other = self.open[id][0], self.dir / "other"
        self.commit_to("main", "elsewhere.txt", f"main went on before {id}\n")
        for args in (["fetch", "-q"], ["checkout", "-q", "-B", "x", f"origin/{into}"], ["merge", "-q", "--squash", f"origin/{branch}"],
                     ["commit", "-qm", "squashed"], ["push", "-q", "origin", f"HEAD:{into}"],
                     ["push", "-q", "origin", f"origin/{branch}:refs/pull/{self.pr[id][-1]}/head"], *([] if keep else [["push", "-q", "origin", f":{branch}"]])):
            subprocess.run(["git", *args], cwd=other, env=self.env, check=True, capture_output=True)
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=other, text=True).strip()
        self.merges = getattr(self, "merges", 0) + 1
        for i in self.open:
            self.open[i][2] = self.goes_into(i)
        self.open[id] = [branch, "MERGED", into, commit, f"2026-01-01T00:00:0{self.merges}Z"]
        self.sync()
        return commit

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps({code}))"
        return json.loads(self.run_code(code))

    def remote_git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir / "one.git", capture_output=True, text=True).stdout.strip()

    def catch_up(self, says=""):
        code = f"import sys; sys.path[:0] = {PATHS}; import stacking, store; stacking.catch_up(store.load_config())"
        p = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)
        self.assertIn(says, p.stderr)
        self.assertEqual(bool(p.stderr), bool(says), p.stderr)


class StackStarting(Stacking):
    def test_it_waits_unless_told_and_needs_an_open_pr_in_the_same_repo(self):
        self.call("edit", "b", "--stack", "no")
        self.assertNotIn("stack", (self.home / "queue/b.toml").read_text())
        self.build("a")
        self.assertEqual(self.states()["b"], "waits for a to be merged")
        self.call("edit", "b", "--stack", "yes")
        self.assertEqual(self.states()["b"], "ready")
        self.add("other", "--after", "a", "--stack", repo="two")
        self.assertEqual(self.states()["other"], "waits for a to be merged")
        # A source may be in the PR below.
        self.commit_to(self.open["a"][0], "docs/new.md", "spec\n")
        self.git("one", "fetch", "-q")
        self.add("s", "--after", "a", "--stack", source="docs/new.md")
        self.assertEqual(self.states()["s"], "ready")
        self.add("w", "--after", "a", source="docs/new.md")
        self.assertIn("to reach main", self.states()["w"])
        self.open["a"][1] = "CLOSED"
        self.sync()
        self.assertEqual(self.states()["b"], "waits for a to be merged")
        self.call("edit", "b", "--after", "")
        self.assertNotIn("stack", (self.home / "queue/b.toml").read_text())

    def test_it_starts_from_the_pr_below_and_a_stack_counts_once(self):
        self.limit(unreviewed_per_repo=1)
        self.assertEqual(self.states()["b"], "waits for a to be done")
        a = self.build("a")
        self.add("z")
        self.assertIn("1 results", self.states()["z"])
        b = self.build("b")
        self.assertEqual(self.git("one", "merge-base", a["head"], b["head"]), a["head"])
        self.assertEqual((b["base"]["branch"], b["base"]["head"]), (a["branch"], a["head"]))
        said = (self.home / "brief").read_text()
        self.assertIn(f"--base {a['branch']}", said)
        self.assertIn(self.pr["a"], said)
        self.build("c")
        self.assertEqual(self.states()["d"], "waits for a to be merged, because 3 PRs are stacked on each other")
        needs = {n["task"]: n["hint"] for n in self.ui("[[data.check(id) for id in 'abc'], data.queue()['needs']][1]")}
        self.assertEqual((needs["a"], needs["b"]), ("", "Built on A, which goes to main first."))

    def test_of_two_prs_it_needs_one_that_holds_both(self):
        self.build("a")
        self.build("b")
        self.add("both", "--after", "a", "--after", "b", "--stack")
        self.assertEqual(self.states()["both"], "ready")
        self.add("e")
        self.pr["e"] = "https://github.com/o/one/pull/9"
        self.call("order", "e")
        self.limit(unreviewed_per_repo=9)
        self.build("e")
        self.add("apart", "--after", "a", "--after", "e", "--stack")
        self.assertIn("can't start from its PR", self.states()["apart"])


class StackKeptUp(Stacking):
    def test_a_squashed_pr_below_leaves_only_its_own_changes(self):
        self.build("a")
        # b changes a line that a added, which a plain merge of main would call a conflict
        self.commit_to(self.open["a"][0], "shared.txt", "from a\n")
        b = self.build("b")
        self.commit_to(b["branch"], "shared.txt", "from b\n")
        self.commit_to(self.open["a"][0], "late.txt", "added to a while b was open\n")
        commit = self.squash("a")
        self.git("one", "fetch", "-q", "--prune")  # so only GitHub knows how far a went
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{b['branch']}:shared.txt"), "from b")
        self.assertEqual(self.remote_git("show", f"{b['branch']}:late.txt"), "added to a while b was open")
        self.assertEqual(self.remote_git("merge-base", commit, b["branch"]), commit)
        own = self.remote_git("diff", "--name-only", f"main...{b['branch']}").split()
        self.assertEqual([f for f in own if not f.startswith("autopilot-b-")], ["shared.txt"])
        self.assertEqual(json.loads((self.home / "prs.json").read_text())[self.pr["b"]][2], "main")
        self.git("one", "fetch", "-q", "--prune")
        after = self.remote_git("rev-parse", b["branch"])
        self.commit_to("main", "more.txt", "x\n")
        self.catch_up()
        self.assertEqual(self.remote_git("rev-parse", b["branch"]), after)  # once is enough
        self.assertEqual([e["how"] for e in self.ledger("stack")], ["updated"])
        self.assertIn("before that", self.hint("b"))

    def test_a_change_below_goes_all_the_way_up_and_a_conflict_is_left_for_the_owner(self):
        self.build("a")
        b = self.build("b")
        self.build("c")
        self.commit_to(self.open["a"][0], "fix.txt", "fixed\n")
        self.catch_up()
        for id in "bc":
            self.assertEqual(self.remote_git("show", f"{self.open[id][0]}:fix.txt"), "fixed")
        self.commit_to(b["branch"], "same.txt", "b\n")
        self.commit_to(self.open["a"][0], "same.txt", "a\n")
        before, kept = self.remote_git("rev-parse", b["branch"]), len(self.ledger("stack"))
        self.catch_up()
        self.catch_up()
        self.assertEqual(self.remote_git("rev-parse", b["branch"]), before)
        self.assertEqual([e["how"] for e in self.ledger("stack")[kept:] if e["task"] == "b"], ["conflict"])
        self.assertIn("conflicts", self.hint("b"))

    def test_merged_too_late_into_the_pr_below_never_gets_to_main(self):
        self.build("a")
        self.build("b")
        self.call("edit", "c", "--stack", "no")
        self.squash("a", keep=True)
        self.assertIn("Don't merge it yet", self.hint("b"))
        self.squash("b", into=self.open["a"][0], keep=True)
        self.assertFalse(self.on_main("b"))
        (self.home / "github.json").write_text(json.dumps({"no-event": True}))  # also a merge without its event is read
        self.assertEqual(self.states()["c"], "waits for b to be merged")
        self.assertIn("not on main", self.hint("b"))
        self.assertEqual(json.loads((self.home / "merged.json").read_text())[self.pr["b"]]["into"], self.open["a"][0])

    def test_a_stack_merged_on_github_is_on_main(self):
        """GitHub goes on naming the branch below as where the upper one goes, and the branch here doesn't have all that was merged."""
        self.build("a")
        self.build("b")
        self.call("edit", "c", "--stack", "no")
        own = next(f for f in self.remote_git("ls-tree", "--name-only", self.open["b"][0]).splitlines() if "-b-" in f)
        self.commit_to(self.open["b"][0], own, "changed elsewhere\n")
        below = self.open["b"][2]
        self.squash("a", keep=True)
        self.squash("b")
        self.open["b"][2] = below
        self.sync()
        (self.home / "went.json").write_text(json.dumps({self.pr["b"]: "main"}))
        (self.home / "github.json").write_text(json.dumps({"no-target": True}))
        self.assertEqual(self.states()["c"], "waits for b to be merged")  # where it went can't be read, so nothing is kept of it
        (self.home / "github.json").unlink()
        (self.home / "went.json").unlink()
        self.ui("data.check('b')")  # what the version before kept: the branch below, and not that it is sure
        kept = json.loads((self.home / "merged.json").read_text())
        del kept[self.pr["b"]]["sure"]
        (self.home / "merged.json").write_text(json.dumps(kept))
        (self.home / "went.json").write_text(json.dumps({self.pr["b"]: "main"}))
        (self.home / "github.json").write_text(json.dumps({"no-target": True}))
        self.assertIn("not on main", self.hint("b"))  # without an answer it stays as it was
        (self.home / "github.json").unlink()
        self.assertEqual(self.states()["c"], "ready")
        self.assertEqual(self.ui("[data.check('b'), [n['task'] for n in data.queue()['needs']], data.queue()['became']['b']][1:]"), [[], "merged"])


class StackOddly(Stacking):
    def test_a_pr_a_running_task_works_on_is_left_alone(self):
        self.build("a")
        b = self.build("b")
        self.add("fix", source=self.pr["b"])
        self.call("order", "fix")
        self.commit_to(self.open["a"][0], "late.txt", "x\n")
        ran = self.start("work", "--run", "n", FAKE="wait", PR=self.pr["b"])
        self.wait_for("working")
        before = self.remote_git("rev-parse", b["branch"])
        self.catch_up()
        self.assertEqual(self.remote_git("rev-parse", b["branch"]), before)
        (self.home / "finish").write_text("")
        ran.communicate(timeout=50)
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{b['branch']}:late.txt"), "x")

    def test_a_conflict_still_points_it_at_main(self):
        self.build("a")
        b = self.build("b")
        self.commit_to(b["branch"], "elsewhere.txt", "b\n")
        self.squash("a", keep=True)
        (self.home / "no-edit").touch()
        self.catch_up(says="can't point it at main")
        self.catch_up(says="can't point it at main")
        self.assertIn("Don't merge it yet", self.hint("b"))
        (self.home / "no-edit").unlink()
        self.catch_up()
        self.assertEqual(self.goes_into("b"), "main")
        self.assertEqual([e["how"] for e in self.ledger("stack")], ["failed", "conflict"])

    def test_merged_from_the_top_down(self):
        a = self.build("a")
        b = self.build("b")
        c = self.build("c")
        self.commit_to(b["branch"], "line.txt", "b\n")
        self.catch_up()
        self.commit_to(c["branch"], "line.txt", "c\n")
        self.squash("b", into=a["branch"], keep=True)
        self.catch_up()
        self.assertEqual(self.goes_into("c"), a["branch"])
        self.squash("a", keep=True)
        self.catch_up()
        self.assertEqual(self.goes_into("c"), "main")
        self.assertEqual(self.remote_git("merge-base", "main", c["branch"]), self.remote_git("rev-parse", "main"))
        self.assertEqual(self.remote_git("show", f"{c['branch']}:line.txt"), "c")
        self.squash("c")
        self.assertTrue(self.on_main("c"))
        self.assertNotIn("conflict", [e["how"] for e in self.ledger("stack")])

    def test_what_it_pushes_and_what_it_does_not(self):
        self.build("a")
        b = self.build("b")

        def below(text):
            self.commit_to(self.open["a"][0], "fix.txt", text)
            return self.remote_git("rev-parse", b["branch"])
        hook = self.root / "one/.git/hooks/pre-push"  # the repo's own hooks don't run
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        below("fixed\n")
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{b['branch']}:fix.txt"), "fixed")
        hook.unlink()
        # A PR of another repo: its branch may have the name of one here, and only the worker said that this is its PR.
        before = below("two\n")
        (self.home / "github.json").write_text(json.dumps({"name": "o/other"}))
        self.catch_up(says="isn't in the GitHub repo")
        self.assertEqual(self.remote_git("rev-parse", b["branch"]), before)
        (self.home / "github.json").unlink()
        real, fake = shutil.which("git"), self.dir / "bin/git"  # git failing is not a conflict
        fake.write_text(f'#!/bin/sh\n[ "$1" = merge-tree ] && exit 129\nexec {real} "$@"\n')
        fake.chmod(0o755)
        self.catch_up(says="git can't merge")
        self.assertEqual((self.ledger("stack")[-1]["how"], self.remote_git("rev-parse", b["branch"])), ("failed", before))
        fake.unlink()
        # It pushes only to the branch that GitHub names.
        file = self.home / "ledger.jsonl"
        file.write_text(file.read_text().replace(f'"branch": "{b["branch"]}"', '"branch": "main"'))
        main = self.remote_git("rev-parse", "main")
        self.catch_up()
        self.assertEqual(self.remote_git("rev-parse", "main"), main)
        self.assertEqual(self.remote_git("show", f"{b['branch']}:fix.txt"), "two")
        self.open["b"][0] = "main"
        self.sync()
        below("again\n")
        self.catch_up(says="doesn't push to")
        self.assertEqual(self.remote_git("rev-parse", "main"), main)

    def test_what_main_removed_stays_removed(self):
        self.build("a")
        b = self.build("b")
        self.commit_to("main", "bad.txt", "bad\n")
        other = self.dir / "other"
        for args in (["fetch", "-q"], ["checkout", "-q", "-B", "x", f"origin/{b['branch']}"], ["merge", "-q", "--no-edit", "origin/main"],
                     ["push", "-q", "origin", f"HEAD:{b['branch']}"], ["checkout", "-q", "-B", "x", "origin/main"], ["rm", "-q", "bad.txt"],
                     ["commit", "-qm", "revert"], ["push", "-q", "origin", "HEAD:main"]):
            subprocess.run(["git", *args], cwd=other, env=self.env, check=True, capture_output=True)
        self.squash("a")
        self.catch_up()
        self.assertNotIn("bad.txt", self.remote_git("ls-tree", "--name-only", b["branch"]))

    def test_a_worker_that_paused_keeps_what_it_was_built_on(self):
        self.build("a")
        ran = self.start("work", "--run", "n", FAKE="steps", PR=self.pr["b"])
        self.wait_for("working")
        (self.home / "pause").mkdir(exist_ok=True)
        (self.home / "pause" / f"{self.ledger('claim')[-1]['session']}.asked").touch()  # the page's Pause
        self.assertEqual(json.loads(ran.communicate(timeout=50)[0])["status"], "paused")
        (self.home / "finish").write_text("")
        done = self.call("run", "b", FAKE="steps", PR=self.pr["b"])
        self.assertEqual((done["task"], done["status"], done["base"]["task"]), ("b", "done", "a"))
