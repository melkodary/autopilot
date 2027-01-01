"""PRs that are built on each other: which are together on the page, and merging them through a stack on GitHub."""
import json
import subprocess
import sys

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
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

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
        self.limit(unreviewed_per_repo=9)
        self.build("a")
        self.assertEqual(self.cards(), {"a": (None, None)})
        self.build("b")
        self.assertEqual(self.cards(), {"a": (["a", "b"], None), "b": (["a", "b"], "A")})
        self.build("c")
        self.call("remove", "d")
        for n, (id, more) in enumerate((("twin", ["--after", "a", "--stack"]), ("own", [])), 5):
            self.add(id, *more)
            self.pr[id] = f"https://github.com/o/one/pull/{n}"
            self.build(id)
        line = list("abc")
        self.assertEqual(self.cards(), {"a": (line, None), "b": (line, "A"), "c": (line, "B"), "twin": (None, "A"), "own": (None, None)})

    def test_a_merged_one_keeps_its_number_and_a_closed_one_ends_the_stack(self):
        for id in "abc":
            self.build(id)
        self.squash("a")
        self.ui("[data.check(i) for i in 'abc']")
        self.assertEqual(self.cards(), {"b": (list("abc"), None), "c": (list("abc"), "B")})
        self.assertEqual(self.ui("data.queue()['recent'][0]['stacked']"), list("abc"))
        self.open["b"][1] = "CLOSED"
        self.sync()
        self.ui("data.check('b')")
        self.assertEqual(self.cards(), {"c": (None, None)})

    def test_one_merged_into_the_pr_below_is_passed_over(self):
        for id in "abc":
            self.build(id)
        self.squash("b", into=self.open["a"][0], keep=True)
        self.ui("[data.check(i) for i in 'abc']")
        self.assertEqual(self.cards()["c"][0], ["a", "c"])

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

    def test_one_that_was_pointed_elsewhere(self):
        self.open["c"][2] = "main"
        self.sync()
        self.assertEqual((self.states(), self.about()["can"]), (["ready", "ready", "elsewhere"], ["a", "b"]))
        self.assertIn("C: It goes into main", self.merge("abc")[0])

    def test_drafts_partly_done_ones_and_running_ones(self):
        self.github(**self.takes(b={"isDraft": True, "mergeStateStatus": "DRAFT"}))
        self.assertEqual((self.states(), self.about()["can"]), (["ready", "draft", "waits"], ["a"]))
        self.github()
        file = self.home / "ledger.jsonl"
        lines = [json.loads(line) for line in file.read_text().splitlines()]
        file.write_text("".join(json.dumps(e | ({"status": "partial"} if e["type"] == "result" and e["task"] == "b" else {})) + "\n" for e in lines))
        self.assertEqual(self.states(), ["ready", "partly", "waits"])
        self.add("review", source=self.pr["a"])
        self.call("order", "review")
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.assertEqual((self.states(), self.about()["can"]), (["busy", "partly", "waits"], []))
        p.terminate()
        p.communicate()

    def test_each_failed_check_was_shown(self):
        failed = {"statusCheckRollup": [{"name": "e2e", "status": "COMPLETED", "conclusion": "FAILURE"}]}
        self.github(**self.takes(a=failed, b=failed))
        self.assertEqual([p["failed"] for p in self.about()["prs"]], [True, True, False])
        self.assertIn("B: 1 of 1 check failed: e2e", self.about()["says"]["text"])
        self.assertIn("B: 1 of 1 check failed", self.merge("abc", failed="a")[0])
        self.assertEqual((self.calls(), self.merged()), ([], []))
        self.assertIsNone(self.merge("abc", failed="ab")[0])

    def test_changes_that_were_sent_hold_them(self):
        sent = {"type": "changes", "task": "a", "session": self.ledger()[0]["session"], "round": 1, "changes": []}
        self.ui(f"store.append({sent!r})")
        self.assertEqual((self.states(), self.about()["can"]), (["busy", "waits", "waits"], []))
        self.assertIn("was sent to the session", self.merge("abc")[0])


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
            self.assertEqual(kept(f"{update}{make}])")[3]["can"], list("abc"))  # main moved
            self.assertEqual(kept("together.time.monotonic = lambda real=together.time.monotonic: real() + 3601")[3]["can"], list("abc"))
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
        self.github(slow=True)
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

    def test_who_looks_after_prs_goes_on_with_it_too(self):
        self.github(slow=True)
        self.merge("ab")
        self.github()
        self.ui("[together.go_on(store.load_config()), stacking.catch_up(store.load_config())]")
        self.assertEqual((self.merged(), self.goes_into("c")), (["a", "b"], "main"))

    def test_the_owners_own_stack_is_left_alone(self):
        (self.home / "stacks.json").write_text('{"9": [1, 2, 3]}')
        why = self.merge("abc")[0]
        self.assertIn("You made a stack", why)
        self.assertEqual(self.merge("a")[1]["text"], "Merged, and main is up to date in your checkout.")
        self.assertEqual((self.there(), self.merged(), self.calls("unstack")), ({"9": [1, 2, 3]}, ["a"], []))

    def test_a_stack_with_others_below_merges_nothing_that_was_not_shown(self):
        other = "https://github.com/o/one/pull/8"
        self.open["x"], self.pr["x"] = [self.open["c"][0], "OPEN"], other
        self.sync()
        (self.home / "stacks.json").write_text('{"9": [8, 1]}')
        self.assertIn("on top of #8", self.merge("a")[0])
        self.assertEqual((self.calls(), self.merged()), ([], []))

    def test_a_stack_that_could_not_be_undone_is_undone_first(self):
        self.github(**{"stop-after": 0, "undo-fails": True})
        self.assertIn("one by one", self.merge("abc")[0])
        self.assertEqual(self.there(), {"70": [1, 2, 3]})
        self.assertIn("can\u2019t be undone now", self.merge("a")[0])
        self.github()
        self.assertEqual(self.merge("abc")[1]["merged"], list("abc"))
        self.assertEqual([c[1] for c in self.calls()][-3:], ["stacks/70/unstack", "stacks", "pulls/3/merge-async"])

    def test_the_answer_to_making_it_is_lost(self):
        self.github(**{"make-lost": True})
        self.assertEqual(self.merge("abc")[1]["merged"], list("abc"))

    def test_the_answer_to_the_merge_is_lost(self):
        self.github(lost=True)
        self.assertEqual(self.merge("ab")[1]["merged"], ["a", "b"])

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
        self.assertEqual(self.about()["finished"], "Both are merged, and main is up to date in your checkout.")
        self.assertEqual(self.merged(), ["a", "b"])

    def test_a_merge_that_is_not_found_yet_is_not_over(self):
        self.github(slow=True, **{"not-found": True})
        self.assertEqual(self.merge("ab")[1]["text"], "GitHub is still merging these.")
        self.assertEqual((self.about()["pending"], self.calls("unstack")), (True, []))
        self.github()
        self.assertIn("Both are merged", self.about()["finished"])

    def test_github_says_late_that_some_are_merged(self):
        self.github(**{"stop-after": 2})
        late = """real, asked = together.github.ask_pr, []
def ask(repo, pr):
    asked.append(pr)
    return real(repo, pr) | ({"state": "open", "commit": None} if len(asked) < 4 else {})
together.github.ask_pr = ask"""
        self.assertEqual(self.merge("abc", late)[1]["merged"], ["a", "b"])
        self.assertEqual(self.merged(), ["a", "b"])

    def test_slow_answers_end_after_two_minutes(self):
        self.github(slow=True)
        said, looks = self.ui(f"(lambda sent: [actions.merge_stack(sent), json.loads(sent['answer'])['pending'], len(looks)][1:])({self.sent('ab')!r})", """now, looks, real = [0], [], stacks.look
together.time.monotonic = lambda: now[0]
def look(*a):
    looks.append(1)
    now[0] += 50
    return real(*a)
stacks.look = look""")
        self.assertEqual((said, looks), (True, 3))

    def test_no_task_starts_on_one_that_is_being_merged(self):
        self.add("review", source=self.pr["a"])
        self.github(slow=True)
        self.merge("ab")
        self.assertIn("GitHub is still merging PR #1", str(self.work()))
        self.assertIn("GitHub is still merging PR #1", str(self.ui("actions.run_now('review')")))
        self.assertFalse([c for c in self.ledger("claim") if c["task"] == "review"])

    def test_one_that_a_task_just_started_on_is_not_merged(self):
        at_work = "real = stacking.at_work\nworks = []\nstacks_make = stacks.make\nstacks.make = lambda *a: (works.append(1), stacks_make(*a))[1]\n" \
                  f"stacking.at_work = lambda c: [({{'task': 'review'}}, {{{self.pr['a']!r}}})] if works else real(c)"
        self.assertIn("the task review just started", self.merge("ab", at_work)[0])
        self.assertEqual((self.there(), self.merged()), ({}, []))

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

    def test_only_the_lowest_goes_and_the_next_follows(self):
        found = self.shown()
        self.assertEqual((found["auto"], found["stack"]["can"]), ("ci", ["a", "b"]))
        self.assertEqual(self.look(), ["a was merged by itself"])
        self.assertEqual([(e["task"], e["auto"]) for e in self.ledger("merge")], [("a", True)])
        self.assertEqual(self.calls(), [])
        self.catch_up()
        self.assertEqual((self.goes_into("b"), self.about("b")["can"]), ("main", ["b"]))

    def ages_a_while(self):
        """So that CI has had its time."""
        file = self.home / "ledger.jsonl"
        lines = [json.loads(line) for line in file.read_text().splitlines()]
        file.write_text("".join(json.dumps(e | ({"at": "2026-01-01T00:00:00+00:00"} if e["type"] in ("result", "stack") else {})) + "\n" for e in lines))

    def test_the_one_on_top_merges_by_itself_once_the_one_below_is_in_main(self):
        self.ui("auto_merge.switch('b', True)", "import auto_merge")
        self.assertEqual((self.look(), self.merged()), (["a was merged by itself"], ["a"]))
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

    def test_it_is_not_merged_in_a_stack_of_the_owner(self):
        (self.home / "stacks.json").write_text('{"9": [1, 2]}')
        self.assertEqual((self.look(), self.merged(), self.calls()), ([], [], []))
        found = self.shown()
        self.assertEqual((found["auto"], found["why"]), ("now", "You made a stack with it on GitHub."))

    def test_switching_it_off_while_github_is_asked_about_stacks_counts(self):
        off = """import auto_merge
real = together.clear
together.clear = lambda *a: (auto_merge.turn_off("a"), real(*a))[1]"""
        self.assertEqual(self.ui("[said := [], auto_merge.look(store.load_config(), lambda *a: said.append(a[0]))][0]", off), [])
        self.assertEqual(self.merged(), [])

    def test_one_left_in_a_stack_of_autopilot_is_taken_out_first(self):
        self.github(**{"stop-after": 0, "undo-fails": True})
        self.assertIn("one by one", self.merge("ab")[0])
        self.github()
        self.assertEqual((self.look(), self.merged(), self.there()), (["a was merged by itself"], ["a"], {}))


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
        sent = {"type": "changes", "task": "b", "session": self.result["session"], "round": 1, "changes": [{"decision": 1, "what": "x", "want": "y"}]}
        self.ui(f"store.append({sent!r})")
        (self.home / "queue/finished/b.toml").rename(self.home / "queue/b.toml")

    def test_the_worktree_follows(self):
        ran = self.call("run", "b")
        self.assertEqual((ran["status"], self.git(self.tree, "rev-parse", "HEAD")), ("done", self.heads("b")["b"]), ran)

    def test_what_is_not_committed_stays(self):
        (self.tree / "mine.txt").write_text("mine\n")
        ran = self.call("run", "b")
        self.assertEqual((ran["status"], ran["error"]), ("failed", "Its branch was rewritten on GitHub, and its worktree has changes that aren\u2019t committed."))
        self.assertEqual((self.git(self.tree, "rev-parse", "HEAD"), (self.tree / "mine.txt").read_text()), (self.old, "mine\n"))
