"""PRs that are built on each other: which are together on the page, and merging them through a stack on GitHub."""
import json
import subprocess

from base import PATHS
from test_stacking import Stacking


class Together(Stacking):
    """a, b and c are done, each on the PR of the one before."""

    BUILT = "abc"

    def setUp(self):
        super().setUp()
        for id in self.BUILT:
            self.build(id)

    def ui(self, code, before=""):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, decisions, history, merging, stacking, stacks, store, together; together.time.sleep = lambda s: None\n{before}\nprint(json.dumps({code}))"
        return json.loads(self.run_code(code))

    def github(self, **more):
        (self.home / "github.json").write_text(json.dumps(more))

    def heads(self, ids):
        return {i: self.remote_git("rev-parse", self.open[i][0]) for i in ids}

    def about(self, id="c"):
        return self.ui(f"together.answer(store.load_config(), {id!r}).get('stack')")

    def sent(self, ids, heads=None, failed=(), how="squash"):
        return {"task": ids[-1], "heads": heads or self.heads(ids), "failed": {i: i in failed for i in ids}, "how": how}

    def merge(self, ids, before="", **more):
        """(why it was refused, what became of it)"""
        why, said = self.ui(f"(lambda sent: [actions.ACTIONS['/merge-stack'](sent), sent.get('answer')])({self.sent(ids, **more)!r})", before)
        return why, said and json.loads(said)

    def calls(self, kind=""):
        file = self.home / "stack-calls"
        return [c for c in map(json.loads, file.read_text().splitlines()) if kind in c[1] and c[0] != "GET"] if file.exists() else []

    def there(self):
        file = self.home / "stacks.json"
        return json.loads(file.read_text()) if file.exists() else {}

    def became(self):
        return self.ui("data.queue()['became']")

    def merged(self):
        return [e["task"] for e in self.ledger("merge")]

    def commits(self):
        return int(self.remote_git("rev-list", "--count", "main"))

    def states(self, id="c"):
        return [p["state"] for p in self.about(id)["prs"]]

    def prs_now(self):
        return json.loads((self.home / "prs.json").read_text())

    def takes(self, **fields):
        """What GitHub says of some of the PRs, by their task."""
        return {"prs": {self.pr[i][-1]: pr for i, pr in fields.items()}}


class StackShown(Together):
    BUILT = ""

    def cards(self):
        return {n["task"]: (n.get("stacked"), n.get("on")) for n in self.ui("data.queue()['needs']")}

    def test_which_are_together(self):
        def made(task, below=None, at="1"):
            base = {"pr": f"pr-{below}", "task": below, "session": f"s-{below}"} if below else None
            return {"task": task, "status": "done", "pr": f"pr-{task}", "base": base, "session": f"s-{task}", "at": at}
        results = {r["task"]: r for r in (made("a"), made("b", "a"), made("c", "b"), made("twin", "a", "2"), made("own"))}

        def lines(**how):
            code = f"[(lambda how: stacking.stacks({results!r}, lambda r: how.get(r['task'], 'open')))({how!r})]"
            return self.ui(code)[0]
        line = list("abc")
        self.assertEqual(lines(), dict.fromkeys(line, line))
        # A merged one keeps its place, a closed one ends the stack, and one merged into the PR below is passed over.
        self.assertEqual(lines(a="merged"), dict.fromkeys(line, line))
        self.assertEqual(lines(b="closed", twin="closed"), {})
        self.assertEqual(lines(b="inside", twin="closed"), dict.fromkeys("ac", ["a", "c"]))
        self.assertEqual(lines(a="merged", b="merged", c="merged", twin="merged"), {})

    def test_one_on_a_group_is_together_with_it_and_merged_one_by_one(self):
        for id in "dcba":
            self.call("remove", id)
        for id in "xy":
            self.add(id)
        group, done = self.call("group", "x", "y")["grouped"], {"status": "done", "built": "b", "changes": [], "commits": [], "decisions": [], "left": [], "branch": "", "question": {"ask": "", "why": "", "recommend": ""}}
        self.add("z", "--after", "x", "--stack")
        self.pr |= {group: self.pr["a"], "z": self.pr["b"]}
        (self.home / "report.json").write_text(json.dumps({"tasks": {"x": done, "y": done}}))
        self.build(group)
        (self.home / "report.json").unlink()
        self.build("z")
        self.assertEqual(self.cards()["z"], ([group, "z"], "X, and 1 more"))
        found = self.about("z")
        self.assertEqual((found["can"], found["how"], [p["name"] for p in found["prs"]]), ([group], "merge", ["X, and 1 more", "Z"]))
        self.assertIn("one by one", found["says"]["text"])
        self.assertIn("one by one", self.merge([group, "z"])[0])
        self.assertEqual(self.merge([group], how="merge")[1]["merged"], [group])
        self.assertEqual((self.calls(), self.merged()), ([], [group]))


class StackMerged(Together):
    def test_github_is_asked_once_for_each_answer(self):
        count = "import shell; real, asked = shell.gh, []; shell.gh = lambda repo, *args: asked.append([*args[:2], args[2].rsplit('/', 1)[-1], args[-1][:6]]) or real(repo, *args)"
        asked = self.ui("[together.answer(store.load_config(), 'c'), sorted(asked)][1]", count)
        each = [["pr", "view", n, fields] for n in "123" for fields in ("number", "state,")]  # how it can be merged, and where it is in the stack
        self.assertEqual(asked, sorted([*each, ["repo", "view", "--json", "nameWi"]]))
        self.assertIsNone(self.merge("ab")[0])
        asked = self.ui("[together.answer(store.load_config(), 'c'), sorted(asked)][1]", count)
        self.assertEqual([a[2] for a in asked if a[0] == "pr"], ["3", "3"])  # a merged one stays as it is

    def test_a_merge_reads_again_what_the_page_just_read(self):
        """In one process, as the page is: how the repo merges, and what was pushed."""
        change = "def change(what, merge):\n    together.answer(store.load_config(), 'c')\n    what()\n    return merge()"
        other = f"lambda: open({str(self.home / 'github.json')!r}, 'w').write({json.dumps({'method': 'REBASE'})!r})"
        one = {"task": "a", "head": self.heads("a")["a"], "failed": False, "how": "squash"}
        for press, sent in (("/merge-stack", self.sent("ab")), ("/merge", one)):
            self.github()
            self.assertIn("merge in another way" if press != "/merge" else "merge it in another way", self.ui(f"change({other}, lambda: actions.ACTIONS[{press!r}]({sent!r}))", change))
        self.github()
        push = f"lambda: __import__('subprocess').run(['git', '-C', {str(self.dir / 'one.git')!r}, 'update-ref', 'refs/heads/' + {self.open['b'][0]!r}, 'main'], check=True)"
        self.assertIn("something was pushed", self.ui(f"change({push}, lambda: actions.ACTIONS['/merge-stack']({self.sent('ab')!r}))", change))
        self.assertEqual((self.merged(), self.calls()), ([], []))

    def test_all_three_at_once(self):
        found, before = self.about(), self.commits()
        self.assertEqual((found["can"], found["how"], {p["word"] for p in found["prs"]}), (list("abc"), "squash", {"Ready"}))
        top = self.heads("c")["c"]
        pulls = "real, pulls = merging.pull, []\nmerging.pull = lambda *a: pulls.append(1) or real(*a)"
        sent = self.sent("abc")
        why, said, pulled = self.ui(f"(lambda sent: [actions.merge_stack(sent), json.loads(sent['answer']), len(pulls)])({sent!r})", pulls)
        self.assertEqual((why, said["merged"], said["text"], pulled), (None, list("abc"), "All 3 are merged, and main is up to date in your checkout.", 1))
        self.assertEqual(self.calls(), [["POST", "stacks", "pull_requests[]=1", "pull_requests[]=2", "pull_requests[]=3"],
                                        ["PUT", "pulls/3/merge-async", f"sha={top}", "merge_method=squash", "merge_action=direct_merge"]])
        self.assertEqual((self.commits() - before, self.merged()), (3, list("abc")))
        self.assertEqual(self.git("one", "rev-parse", "HEAD"), self.remote_git("rev-parse", "main"))
        # GitHub still names the branch below as where the upper two went, and is asked again.
        self.assertNotEqual(self.goes_into("b"), "main")
        self.assertEqual(self.ui("[[data.check(i) for i in 'abc'], data.queue()['became']][1]"), dict.fromkeys("abc", "merged"))
        self.assertIsNone(self.about())
        self.assertIn("different by now", self.merge("abc", heads=sent["heads"])[0])  # another tab

    def test_two_of_three_leave_the_third_as_it_is(self):
        before = self.heads("c")
        self.assertEqual(self.merge("ab")[1]["text"], "Both are merged, and main is up to date in your checkout.")
        self.assertEqual(self.calls()[0], ["POST", "stacks", "pull_requests[]=1", "pull_requests[]=2"])
        self.assertEqual((self.heads("c"), self.goes_into("b"), self.goes_into("c")), (before, self.open["a"][0], self.open["b"][0]))
        self.assertEqual(self.states(), ["merged", "merged", "elsewhere"])
        self.catch_up()
        self.assertEqual((self.goes_into("c"), self.states(), self.about()["can"]), ("main", ["merged", "merged", "ready"], ["c"]))
        self.assertEqual(self.remote_git("diff", "--name-only", f"main...{self.open['c'][0]}").count("-c-"), 2)

    def test_what_was_pushed_since_is_not_merged(self):
        heads, before = self.heads("abc"), self.commits()
        self.commit_to(self.open["a"][0], "late.txt", "x\n")
        self.assertIn("something was pushed to A", self.merge("abc", heads=heads)[0])
        self.assertEqual(self.calls(), [])
        self.catch_up()
        self.github(**{"late-push": self.pr["a"]})
        self.assertIn("pushed to one of them just now", self.merge("abc")[0])
        self.assertEqual((self.there(), self.commits(), self.merged(), self.calls("merge-async")), ({}, before, [], []))

    def test_up_to_where_they_can_be_merged(self):
        self.commit_to(self.open["a"][0], "same.txt", "a\n")
        self.assertEqual((self.states(), self.about()["can"]), (["ready", "updating", "waits"], ["a"]))
        self.assertIn("B:", self.merge("ab")[0])
        self.commit_to(self.open["b"][0], "same.txt", "b\n")
        self.catch_up()
        found = self.about()
        self.assertEqual((self.states(), found["can"]), (["ready", "conflict", "waits"], ["a"]))
        self.assertIn("It conflicts with A".lower(), found["says"]["text"].lower())
        self.assertTrue(self.ui("merging.about(store.load_config(), 'b')")["conflict"])

    def test_what_holds_one_of_them(self):
        """Where it goes, a draft, a partly done task, changes that were sent, and failed checks that weren't shown."""
        self.open["c"][2] = "main"
        self.sync()
        self.assertEqual((self.states(), self.about()["can"]), (["ready", "ready", "elsewhere"], ["a", "b"]))
        self.assertIn("C: It goes into main", self.merge("abc")[0])
        self.open["c"][2] = self.open["b"][0]
        self.sync()
        self.github(**self.takes(b={"isDraft": True, "mergeStateStatus": "DRAFT"}))
        self.assertEqual((self.states(), self.about()["can"]), (["ready", "draft", "waits"], ["a"]))
        self.github()
        file = self.home / "ledger.jsonl"
        ledger = file.read_text()
        lines = [json.loads(line) for line in ledger.splitlines()]
        file.write_text("".join(json.dumps(e | ({"status": "partial"} if e["type"] == "result" and e["task"] == "b" else {})) + "\n" for e in lines))
        self.assertEqual(self.states(), ["ready", "partly", "waits"])
        file.write_text(ledger)
        sent = {"type": "changes", "task": "a", "session": self.ledger()[0]["session"], "round": 1, "changes": []}
        self.ui(f"store.append({sent!r})")
        self.assertEqual((self.states(), self.about()["can"]), (["busy", "waits", "waits"], []))
        self.assertIn("was sent to the session", self.merge("abc")[0])
        file.write_text(ledger)
        failed = {"statusCheckRollup": [{"name": "e2e", "status": "COMPLETED", "conclusion": "FAILURE"}]}
        self.github(**self.takes(a=failed, b=failed))
        self.assertEqual([p["failed"] for p in self.about()["prs"]], [True, True, False])
        self.assertIn("B: 1 of 1 check failed: e2e", self.about()["says"]["text"])
        self.assertIn("B: 1 of 1 check failed", self.merge("abc", failed="a")[0])
        self.assertEqual((self.calls(), self.merged()), ([], []))
        self.assertIsNone(self.merge("abc", failed="ab")[0])


class StackHindered(Together):
    def test_a_refused_stack_is_merged_one_by_one_until_something_changes(self):
        def kept(after):
            return self.ui("[actions.merge_stack(SENT), together.about_stack(store.load_config(), 'c'), AFTER(), together.about_stack(store.load_config(), 'c')]",
                           f"SENT = {self.sent('abc')!r}\nimport os, subprocess\n"
                           f"def AFTER():\n    {after}")
        update = f"subprocess.run(['git', '-C', {str(self.dir / 'one.git')!r}, 'update-ref', 'refs/heads/main', "
        make = f"subprocess.check_output(['git', '-C', {str(self.dir / 'one.git')!r}, 'commit-tree', 'main^{{tree}}', '-p', 'main', '-m', 'x'], text=True).strip()"
        for refuses in ({"stack-refuse": "It isn't linear"}, {"stop-after": 0, "says": "It isn't linear"}):
            self.github(**refuses)
            why, held, _, after = kept("pass")
            self.assertIn("merge it one by one. It says: \u201c", why)
            self.assertIn("It isn't linear", why)
            self.assertEqual((held["can"], held["says"]["text"], after["can"]), (["a"], why, ["a"]))
            self.assertEqual((self.there(), self.merged()), ({}, []))
            expires = f"{update}{make}])" if "stack-refuse" in refuses else "together.time.monotonic = lambda real=together.time.monotonic: real() + 3601"
            self.assertEqual(kept(expires)[3]["can"], list("abc"))  # main moved, or an hour went by
        self.assertEqual(self.ledger("stack_merge")[-1]["over"], True)

    def test_it_stops_partway(self):
        self.github(**{"stop-after": 1})
        why, said = self.merge("abc")
        self.assertEqual((why, said["merged"], said["rest"]), (None, ["a"], ["b", "c"]))
        self.assertEqual(said["text"], "GitHub merged A, and then stopped at B. It says: \u201cBase branch was modified.\u201d")
        self.assertEqual((self.merged(), self.there()), (["a"], {"70": [1]}))
        self.github()
        found = self.about()
        self.assertEqual((found["can"], found["stopped"], [p["state"] for p in found["prs"]], found["says"]["text"]), (["b", "c"], True, ["merged", "stopped", "ready"], said["text"]))
        self.assertEqual(self.merge("bc")[1]["merged"], ["b", "c"])
        self.assertEqual(self.ui("[[data.check(i) for i in 'abc'], data.queue()['became']][1]"), dict.fromkeys("abc", "merged"))

    def test_it_takes_long_and_goes_on_without_the_page(self):
        self.github(slow=True, **{"not-found": True})  # a merge that is not found yet is not over
        before = self.heads("abc")
        self.assertEqual(self.merge("abc")[1]["text"], "GitHub is still merging these.")
        found = self.about()
        self.assertEqual((found["pending"], found["can"], self.calls("unstack")), (True, [], []))
        self.assertIn("still merging", self.ui("merging.about(store.load_config(), 'a')")["text"])
        self.commit_to(self.open["a"][0], "late.txt", "x\n")
        self.catch_up()
        self.assertEqual(self.heads("bc"), {i: before[i] for i in "bc"})
        self.assertIn("may be merging", self.ui("actions.change(decisions.send_conflicts, task='a', session=history.last_results()['a']['session'])"))
        self.assertIn("still merging", self.merge("a")[0])
        self.github()
        self.assertEqual(self.about()["finished"], "All 3 are merged, and main is up to date in your checkout.")
        self.assertEqual((self.merged(), set(self.became().values()), self.calls("unstack")), (list("abc"), {"merged"}, []))
        self.assertIsNone(self.about())

    def test_the_owners_own_stack_is_left_alone(self):
        other = "https://github.com/o/one/pull/8"
        self.open["x"], self.pr["x"] = [self.open["c"][0], "OPEN"], other
        self.sync()
        (self.home / "stacks.json").write_text('{"9": [8, 1]}')  # with others below, which were not shown
        self.assertIn("on top of #8", self.merge("a")[0])
        self.assertEqual((self.calls(), self.merged()), ([], []))
        (self.home / "stacks.json").write_text('{"9": [1, 2, 3]}')
        why = self.merge("abc")[0]
        self.assertIn("You made a stack", why)
        self.assertEqual(self.merge("a")[1]["text"], "Merged, and main is up to date in your checkout.")
        self.assertEqual((self.there(), self.merged(), self.calls("unstack")), ({"9": [1, 2, 3]}, ["a"], []))

    def test_a_stack_that_could_not_be_undone_is_undone_first(self):
        self.github(**{"stop-after": 0, "undo-fails": True})
        self.assertIn("one by one", self.merge("abc")[0])
        self.assertEqual(self.there(), {"70": [1, 2, 3]})
        self.assertIn("can\u2019t be undone now", self.merge("a")[0])
        self.github()
        self.assertEqual(self.merge("abc")[1]["merged"], list("abc"))
        self.assertEqual([c[1] for c in self.calls()][-3:], ["stacks/70/unstack", "stacks", "pulls/3/merge-async"])

    def test_the_answers_to_making_it_and_to_the_merge_are_lost(self):
        self.github(lost=True, **{"make-lost": True})
        self.assertEqual(self.merge("abc")[1]["merged"], list("abc"))

    def test_a_refusal_after_a_lost_answer_ends_nothing(self):
        for code in (403, 408, 429):
            self.github(lost=True, slow=True, then=code)
            (self.home / "asked-once").unlink(missing_ok=True)
            if code == 403:
                self.assertIn("It may be merged or not", self.merge("ab")[0])
            self.assertEqual((self.calls("unstack"), self.merged(), self.about()["pending"]), ([], [], True))
        self.assertEqual(self.ui("together.go_on(store.load_config())", "together.LOST = 0"), "")  # GitHub doesn't undo it, as it still merges
        self.github()
        self.ui("stacks.look('" + str(self.root / "one") + "', 'o/one', 2, 'u0')")  # it ends there
        # It ends there, and whoever looks after PRs goes on with it, without the page.
        self.assertEqual(self.ui("together.go_on(store.load_config())"), "Both are merged, and main is up to date in your checkout.")
        self.assertEqual(self.merged(), ["a", "b"])

    def test_a_task_and_a_merge_do_not_work_on_one_pr(self):
        self.add("review", source=self.pr["a"])
        at_work = "real = stacking.at_work\nworks = []\nstacks_make = stacks.make\nstacks.make = lambda *a: (works.append(1), stacks_make(*a))[1]\n" \
                  f"stacking.at_work = lambda c: [({{'task': 'review'}}, {{{self.pr['a']!r}}})] if works else real(c)"
        self.assertIn("the task review just started", self.merge("ab", at_work)[0])
        self.assertEqual((self.there(), self.merged()), ({}, []))
        self.github(slow=True)
        self.merge("ab")
        self.assertIn("GitHub is still merging PR #1", str(self.work()))
        self.assertIn("GitHub is still merging PR #1", str(self.ui("actions.run_now('review')")))
        self.assertFalse([c for c in self.ledger("claim") if c["task"] == "review"])

    def test_nothing_can_be_read_after_it(self):
        self.github(lost="all")
        self.assertIn("It may be merged or not", self.merge("abc")[0])
        self.assertEqual(self.merged(), [])
        self.assertIn("It may be merged or not", self.about()["says"]["text"])
        self.github()
        self.assertIn("All 3 are merged", self.about()["finished"])
        self.assertEqual(self.merged(), list("abc"))

    def test_one_that_somebody_merged_into_the_branch_below_is_not_called_merged(self):
        self.github(slow=True)
        self.merge("ab")
        self.squash("b", into=self.open["a"][0], keep=True)
        self.github(**{"stop-after": 0})
        self.about()
        self.assertEqual(self.merged(), [])


class StackByItself(Together):
    """`a`, the lowest, has the switch to merge by itself."""
    BUILT = "ab"

    def setUp(self):
        super().setUp()
        file = self.home / "ledger.jsonl"
        lines = [json.loads(line) for line in file.read_text().splitlines()]
        file.write_text("".join(json.dumps(e | ({"at": "2026-01-01T00:00:00+00:00"} if e["type"] == "result" else {}) | ({"auto_merge": True} if e.get("task") == "a" else {})) + "\n" for e in lines))
        self.ui("store.append({'type': 'auto_merge', 'task': 'a', 'on': True, 'of': 'x'})")

    def look(self):
        return self.ui("[said := [], auto_merge.look(store.load_config(), lambda *a: said.append(a[0]))][0]", "import auto_merge")

    def shown(self):
        return self.ui("auto_merge.about(store.load_config(), 'a')", "import auto_merge")

    def ages_a_while(self):
        """So that CI has had its time."""
        file = self.home / "ledger.jsonl"
        lines = [json.loads(line) for line in file.read_text().splitlines()]
        file.write_text("".join(json.dumps(e | ({"at": "2026-01-01T00:00:00+00:00"} if e["type"] in ("result", "stack") else {})) + "\n" for e in lines))

    def test_the_one_on_top_merges_by_itself_once_the_one_below_is_in_main(self):
        found = self.shown()
        self.assertEqual((found["auto"], found["stack"]["can"]), ("ci", ["a", "b"]))
        self.ui("auto_merge.switch('b', True)", "import auto_merge")
        self.assertEqual((self.look(), self.merged()), (["a was merged by itself"], ["a"]))  # only the lowest goes
        self.assertEqual(([e["auto"] for e in self.ledger("merge")], self.calls()), ([True], []))
        file = self.home / "prs.json"
        before = file.read_text()
        prs = self.prs_now()  # GitHub points b at main before anything of main is in it
        prs[self.pr["b"]][2:] = ["main"]
        file.write_text(json.dumps(prs))
        self.ages_a_while()
        self.assertEqual(self.look(), [])
        self.assertIn("merged below it", self.ui("auto_merge.about(store.load_config(), 'b')", "import auto_merge")["why"])
        file.write_text(before)
        self.catch_up()  # autopilot pushes the merge of main to b
        self.assertEqual((self.goes_into("b"), self.about("b")["can"]), ("main", ["b"]))
        self.assertEqual((self.look(), self.merged()), ([], ["a"]))  # CI gets its time again
        self.ages_a_while()
        self.assertEqual((self.look(), self.merged()), (["b was merged by itself"], ["a", "b"]))

    def test_it_waits_while_github_merges_the_stack(self):
        self.github(slow=True)
        self.merge("ab")
        self.assertEqual((self.look(), self.merged(), self.shown()["auto"]), ([], [], "now"))
        self.github()
        self.assertIn("Both are merged", self.shown()["stack"]["finished"])
        self.assertEqual((self.look(), self.merged()), ([], ["a", "b"]))

    def test_the_owners_stack_and_a_switch_turned_off_meanwhile_hold_it(self):
        (self.home / "stacks.json").write_text('{"9": [1, 2]}')
        self.assertEqual((self.look(), self.merged(), self.calls()), ([], [], []))
        found = self.shown()
        self.assertEqual((found["auto"], found["why"]), ("now", "You made a stack with it on GitHub."))
        (self.home / "stacks.json").unlink()
        off = """import auto_merge
real = together.clear
together.clear = lambda *a: (auto_merge.turn_off("a"), real(*a))[1]"""  # while GitHub is asked about stacks
        self.assertEqual(self.ui("[said := [], auto_merge.look(store.load_config(), lambda *a: said.append(a[0]))][0]", off), [])
        self.assertEqual(self.merged(), [])


class StackRewritten(Together):
    BUILT = "ab"

    def setUp(self):
        super().setUp()
        self.result = self.ledger()[-1]
        self.tree = self.root / "one/.claude/worktrees" / self.open["b"][0].removeprefix("worktree-")
        self.old, other = self.result["head"], self.dir / "other"
        self.commit_to("main", "new.txt", "x\n")
        for args in (["fetch", "-q"], ["checkout", "-q", "-B", "x", f"origin/{self.open['b'][0]}"], ["rebase", "-q", "origin/main"], ["push", "-qf", "origin", f"HEAD:{self.open['b'][0]}"]):
            subprocess.run(["git", *args], cwd=other, env=self.env, check=True, capture_output=True)
        self.send_changes()

    def send_changes(self):
        sent = {"type": "changes", "task": "b", "session": self.result["session"], "round": 1, "changes": [{"decision": 1, "what": "x", "want": "y"}]}
        self.ui(f"store.append({sent!r})")
        if (file := self.home / "queue/finished/b.toml").exists():
            file.rename(self.home / "queue/b.toml")

    def test_the_worktree_follows_unless_something_is_not_committed(self):
        (self.tree / "mine.txt").write_text("mine\n")
        ran = self.call("run", "b")
        self.assertEqual((ran["status"], ran["error"]), ("failed", "Its branch was rewritten on GitHub, and its worktree has changes that aren\u2019t committed."))
        self.assertEqual((self.git(self.tree, "rev-parse", "HEAD"), (self.tree / "mine.txt").read_text()), (self.old, "mine\n"))
        (self.tree / "mine.txt").unlink()
        self.send_changes()
        ran = self.call("run", "b")
        self.assertEqual((ran["status"], self.git(self.tree, "rev-parse", "HEAD")), ("done", self.heads("b")["b"]), ran)
