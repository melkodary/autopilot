"""Groups: several tasks, one worker, one PR."""
import json
import os
import subprocess
import sys

from base import Base, PATHS


def section(status="done", ask="", **more):
    return {"status": status, "built": f"built {status}", "changes": ["c"], "commits": [], "decisions": [], "left": [],
            "question": {"ask": ask, "why": ask, "recommend": ""}, "branch": ""} | more


class Groups(Base):
    """Three ready tasks of one repo, grouped."""
    def setUp(self):
        super().setUp()
        for id, source, model in (("a", "docs/a.md", "sonnet"), ("b", "docs/b.md", "opus"), ("c", "docs/c.md", "haiku")):
            self.add(id, "--model", model, "--effort", "low" if id != "c" else "max", source=source, task=f"Build {id}.")

    def group(self, *names, **options):
        return self.call("group", *names, **options)

    def says(self, **sections):
        (self.home / "report.json").write_text(json.dumps({"tasks": sections}))

    def ran(self, fake="done", name="one-group-a", **sections):
        self.says(**sections or {n: section() for n in "abc"})
        return self.call("run", name, FAKE=fake)

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, queued; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def merge(self, branch):
        self.git("one", "merge", "-q", "--no-ff", "-m", "merge", branch)

    def queued(self):
        return {p.stem for p in (self.home / "queue").glob("*.toml")}

    def test_one_worker_gets_all_in_order_and_each_task_has_its_result(self):
        before = {n: (self.home / f"queue/{n}.toml").read_text() for n in "abc"}
        made = self.group("a", "b", "c", "--task", "Same menu.")
        name = made["grouped"]
        self.assertEqual((name, made["tasks"], made["model"], made["effort"]), ("one-group-a", ["a", "b", "c"], "opus", "max"))
        self.assertEqual({n: (self.home / f"queue/{n}.toml").read_text() for n in "abc"}, before)
        self.assertEqual(self.states(), {name: "ready", **dict.fromkeys("abc", "in the group A, and 2 more")})
        result = self.ran()
        self.assertEqual((result["task"], result["status"], list(result["group"])), (name, "done", ["a", "b", "c"]))
        self.assertEqual(result["report"]["built"], "3 done")
        brief, args = (self.home / "brief").read_text(), (self.home / "args").read_text()
        self.assertIn("A group of tasks", brief)
        self.assertLess(brief.index("Build a."), brief.index("Build b."))
        self.assertLess(brief.index("Build b."), brief.index("Build c."))
        self.assertIn("Same menu.", brief)
        self.assertIn('"tasks"', args)
        self.assertEqual(self.queued(), set())
        self.assertFalse(any(s.get("unmarked") for s in result["report"]["tasks"].values()))
        self.assertIn("is a group", self.add("x", "--after", name))
        self.assertTrue(self.add("x", "--after", "a")["queued"])
        self.assertEqual(self.add("a")["queued"], "a-2")

    def test_a_task_said_done_without_a_commit_says_so(self):
        self.group("a", "b")
        result = self.ran(a=section(), b=section(no_commit=True, commits=["abc"]))
        self.assertEqual({n: s.get("unmarked", False) for n, s in result["report"]["tasks"].items()}, {"a": False, "b": True})
        self.assertEqual(result["status"], "done")

    def test_what_cannot_run_is_refused_and_nothing_is_written(self):
        self.add("other", repo="two")
        self.add("later", "--after", "a")
        self.add("last", "--after", "later")
        self.add("review", "--source", "https://github.com/o/r/pull/1")
        for names, why in ((("a", "other"), "one repo"), (("a", "last"), "Add later"), (("a", "review"), "a PR that is there already"),
                           (("a", "a"), "two tasks or more"), (("a", "nope"), "no task called nope")):
            self.assertIn(why, self.group(*names))
        self.work("blocked")
        self.assertIn("waits for you", self.group("a", "b"))
        self.assertFalse((self.home / "queue/one-group-a.toml").exists())
        self.assertFalse((self.home / "queue/one-group-b.toml").exists())

    def test_an_edit_cannot_make_a_circle_through_a_group(self):
        self.add("x")
        self.add("y", "--after", "x")
        self.group("a", "y")
        self.assertIn("could never start", self.call("edit", "x", "--after", "a"))

    def test_commands_name_the_group_for_one_of_its_tasks(self):
        name = self.group("a", "b")["grouped"]
        for command in ("run", "retry", "order"):
            self.assertIn(f"in the group {name}", self.call(command, "a"))
        self.assertIn("Break it up first", self.call("remove", name))
        self.assertIn("belong to the tasks", self.call("edit", name, "--source", "docs/a.md"))
        self.call("edit", name, "--model", "haiku", "--task", "All.")
        self.assertEqual(self.call("list")["tasks"][[t["id"] for t in self.call("list")["tasks"]].index(name)]["model"], "haiku")

    def test_the_order_holds_the_group_and_breaking_up_puts_them_back(self):
        self.call("order", "c", "a", "b")
        name = self.group("a", "b")["grouped"]
        self.assertEqual(json.loads((self.home / "queue/order.json").read_text()), ["c", name])
        self.call("ungroup", name)
        self.assertEqual(json.loads((self.home / "queue/order.json").read_text()), ["c", "a", "b"])
        self.assertEqual(self.states(), dict.fromkeys("abc", "ready"))

    def test_taking_one_out_and_removing_one(self):
        name = self.group("a", "b", "c")["grouped"]
        self.call("ungroup", "b")
        self.assertEqual(self.states(), {name: "ready", "a": "in the group A, and 1 more", "c": "in the group A, and 1 more", "b": "ready"})
        self.call("remove", "c")  # one left: no group any more
        self.assertEqual(self.states(), {"a": "ready", "b": "ready"})

    def test_joining_keeps_the_first_group(self):
        first = self.group("a", "b", "--task", "Menu.")["grouped"]
        made = self.group(first, "c")
        self.assertEqual((made["grouped"], made["tasks"]), (first, ["a", "b", "c"]))
        self.assertIn('task = "Menu."', (self.home / f"queue/{first}.toml").read_text())

    def test_what_is_needed_goes_first(self):
        self.add("after-c", "--after", "c")
        self.assertEqual(self.group("after-c", "c")["tasks"], ["c", "after-c"])

    def test_done_partial_and_blocked_in_one_run(self):
        self.add("next", "--after", "a")
        name = self.group("a", "b", "c")["grouped"]
        result = self.ran(a=section(), b=section("partial"), c=section("blocked", ask="Which?"))
        self.assertEqual((result["status"], result["report"]["built"]), ("done", "1 done, 1 partly done, 1 question"))
        self.assertEqual(self.queued(), {"b", "c", "next"})
        self.assertTrue((self.home / "queue/finished/a.toml").exists())
        self.assertTrue((self.home / f"queue/finished/{name}.toml").exists())
        states = self.states()
        self.assertIn("partly", states["b"].replace("partial", "partly"))
        self.assertIn("blocked", states["c"])
        self.assertIn("to be merged", states["next"])
        needs = self.ui("data.queue()['needs']")
        self.assertEqual(sorted((n["task"], n["kind"]) for n in needs), [("b", "Partly done"), ("c", "Question"), (name, "Review")])
        self.assertEqual([s["word"] for n in needs if n["task"] == name for s in n["sections"]], ["Done", "Partly done", "Question"])
        night, = self.ui("data.nights()")
        self.assertEqual((len(night["tasks"]), night["headline"]), (1, "One finished, one partly done, one has a question"))
        self.call("retry", "b")
        self.assertIn("PR of its group", self.states()["b"])
        self.merge(result["branch"])
        self.assertEqual((self.states()["b"], self.states()["next"]), ("ready", "ready"))

    def test_a_blocked_task_that_needs_a_blocked_one_goes_back(self):
        self.add("d", "--after", "c", "--no-stack")
        self.group("c", "d")
        result = self.ran(name="one-group-c", c=section("blocked", ask="Which?"), d=section("blocked"))
        self.assertTrue(result["report"]["tasks"]["d"]["back"])
        self.assertEqual(result["report"]["built"], "1 question, 1 back in line")
        self.assertIn("waits for c to be done", self.states()["d"])
        self.assertEqual([n["task"] for n in self.ui("data.queue()['needs']")], ["c"])

    def test_all_blocked_leaves_only_questions(self):
        self.limit(unreviewed_per_repo=1)
        self.group("a", "b")
        self.assertEqual(self.ran(a=section("blocked", ask="?"), b=section("blocked", ask="?"))["status"], "blocked")
        self.assertEqual(self.states()["c"], "ready")
        self.assertEqual(sorted(n["kind"] for n in self.ui("data.queue()['needs']")), ["Question", "Question"])

    def test_a_group_counts_as_one_result_that_waits(self):
        self.limit(unreviewed_per_repo=2)
        self.add("d")
        self.add("e")
        self.group("a", "b")
        self.ran(a=section(), b=section())
        self.assertEqual(self.states()["c"], "ready")
        (self.home / "report.json").unlink()
        self.work()
        self.assertIn("2 results", self.states()["e"] if "e" in self.states() else self.states()["d"])

    def test_after_two_failures_it_can_be_broken_up_and_the_tasks_are_told(self):
        self.limit(unreviewed_per_repo=1)
        name = self.group("a", "b")["grouped"]
        first = self.ran("error:boom", a=section(), b=section("blocked"))
        self.assertEqual(first["status"], "failed")
        self.call("run", name, FAKE="error:boom")
        self.assertIn(f"`{first['branch']}` has commits of `a`", (self.home / "brief").read_text())
        self.assertIn("failed 2 times", self.states()[name])
        self.call("ungroup", name)
        self.assertEqual({k: v for k, v in self.states().items() if k in "abc"}, dict.fromkeys("abc", "ready"))
        (self.home / "report.json").unlink()
        self.call("run", "a")
        self.assertIn("Autopilot-Task: a`", (self.home / "brief").read_text())

    def test_editing_a_task_of_a_failed_group_gives_it_its_attempts_back(self):
        self.limit(attempts=1)
        name = self.group("a", "b")["grouped"]
        self.ran("error:boom", a=section(), b=section())
        self.assertIn("failed 1 times", self.states()[name])
        self.call("edit", "b", "--task", "Build it better.")
        self.assertEqual(self.states()[name], "ready")

    def test_a_group_with_a_fable_task_waits_at_the_fable_mark(self):
        self.add("f", "--model", "fable")
        name = self.group("a", "f", "--model", "opus")["grouped"]
        ran = self.call("work", "--run", "n", "--skip", "fable")
        self.assertEqual(ran["task"], "b")
        self.assertIn(f"{name}: fable is over its usage limit", ran["held"])

    def test_it_is_merged_in_a_way_that_keeps_its_commits_or_warns(self):
        self.remote("one")
        url = "https://github.com/o/one/pull/3"
        name = self.group("a", "b")["grouped"]
        self.says(a=section(), b=section())
        result = self.call("run", name, PR=url)
        self.git("one", "push", "-q", "origin", result["branch"])
        self.prs({url: [result["branch"], "OPEN", "main"]})
        about = f"merging.about(store.load_config(), {name!r})"
        code = f"import sys, json; sys.path[:0] = {PATHS}; import merging, store; print(json.dumps({about}))"

        def said():
            return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, cwd=self.root / "one", text=True))
        def way(**github):
            (self.home / "github.json").write_text(json.dumps(github))
            about = said()
            return about.get("how"), (about.get("way") or {}).get("tone"), (about.get("way") or about)["text"]
        linear = [{"type": "required_linear_history"}]
        for how, github in (("merge", {}), ("rebase", {"allowed": ["rebaseMerge", "squashMerge"]}), ("rebase", {"rules": linear}),
                            ("rebase", {"protection": {"required_linear_history": {"enabled": True}}}),
                            ("rebase", {"rules": [{"type": "pull_request", "parameters": {"allowed_merge_methods": ["squash", "rebase"]}}]})):
            self.assertEqual(way(**github)[:2], (how, "soft"), github)
        for github in ({"allowed": ["squashMerge"]}, {"rules": linear, "rebaseable": False}):
            how, tone, text = way(**github)
            self.assertEqual((how, tone), ("squash", "amber"))
            self.assertIn("one commit on main", text)
        self.assertIn("no other way", way(allowed=["rebaseMerge"], rebaseable=False)[2])
        self.assertIn("still working out", way(allowed=["rebaseMerge", "squashMerge"], rebaseable=None)[2])

    def test_merging_keeps_a_commit_for_each_task(self):
        """Also with a PR that is stacked on the group's: it is left with only its own changes."""
        self.remote("one")
        for id in "xy":
            self.add(id)
        for n, names, allowed in ((3, "ab", ["mergeCommit"]), (5, "xy", ["rebaseMerge", "squashMerge"])):
            url, above = (f"https://github.com/o/one/pull/{i}" for i in (n, n + 1))
            name = self.group(*names)["grouped"]
            self.says(**{n: section() for n in names})
            result = self.call("run", name, PR=url)
            self.git("one", "push", "-q", "origin", result["branch"])
            self.add(f"on-{names}", "--after", names[0], "--stack")
            self.prs({url: [result["branch"], "OPEN", "main"]})
            (self.home / "report.json").unlink()
            top = self.call("run", f"on-{names}", PR=above)
            self.git("one", "push", "-q", "origin", top["branch"])
            self.prs({url: [result["branch"], "OPEN", "main"], above: [top["branch"], "OPEN", result["branch"]]})
            own = self.git("one", "diff", "--name-only", f"{result['branch']}...{top['branch']}")
            (self.home / "github.json").write_text(json.dumps({"allowed": allowed}))
            head = self.git("one", "rev-parse", result["branch"])
            how = "merge" if "mergeCommit" in allowed else "rebase"
            sent = {"task": name, "head": head, "failed": False}
            self.assertIn("reload the page", self.ui(f"actions.merge({sent!r})"))
            sent["how"] = "squash"
            self.assertIn("in another way", self.ui(f"actions.merge({sent!r})"))
            self.assertIsNone(self.ui(f"actions.merge({sent | {'how': how}!r})"))
            log = self.git("one", "log", "--format=%B", "origin/main")
            for n in names:
                self.assertIn(f"Autopilot-Task: {n}", log)
            subprocess.run([sys.executable, "-c", f"import sys; sys.path[:0] = {PATHS}; import stacking, store; stacking.catch_up(store.load_config())"],
                           env=self.env, check=True, capture_output=True)
            self.git("one", "fetch", "-q", "origin")
            self.assertEqual(self.git("one", "diff", "--name-only", f"origin/main...origin/{top['branch']}"), own)
            self.assertEqual(json.loads((self.home / "prs.json").read_text())[above][2], "main")
            os.remove(self.home / "github.json")

    def test_the_page_makes_a_group_and_says_the_same_as_the_command(self):
        self.add("wait", "--after", "b", "--model", "fable", type="build")
        self.add("s", type="spec")
        self.add("a5", repo="two")
        said = self.ui("queued.would_be(['c', 'a', 's', 'wait'])")
        self.assertEqual(said["led"], "Fable, max effort")
        self.assertEqual(len(said["warnings"]), 3)  # it waits, a spec is with a build, and only some are led by Fable
        self.assertEqual(self.ui("queued.would_be(['a', 'a5'])"), {"refused": "One group works in one repo, and these are of one and two."})
        self.assertFalse(list((self.home / "queue").glob("*group*")))
        sent = "sent := {'tasks': ['c', 'a', 's', 'wait']}"
        self.assertEqual(self.ui(f"[({sent}), actions.group(sent), sent['answer']][1:]"), [None, "one-group-c"])
        group, = [t for t in self.ui("data.queue()['waiting']") if t.get("group")]
        self.assertEqual((group["warnings"], group["led"]), (said["warnings"], said["led"]))
        self.assertEqual([m["id"] for m in group["group"]], ["c", "a", "s", "wait"])
        self.assertIn("works in one repo", self.ui("actions.group({'tasks': ['b', 'a5']})"))

    def test_its_order_is_changed_and_what_is_needed_stays_first(self):
        self.add("d", "--after", "c")
        name = self.group("a", "b", "c", "d")["grouped"]
        file = self.home / f"queue/{name}.toml"

        def put(*names):
            return self.ui(f"[(sent := {{'task': {name!r}, 'tasks': {list(names)!r}}}), actions.arrange(sent), json.loads(sent.get('answer', '0'))][1:]")
        self.assertEqual(put("d", "b", "a", "c"), [None, ["b", "a", "c", "d"]])
        before = file.read_text()
        self.assertEqual(put("b", "a"), [None, ["b", "a", "c", "d"]])  # from a tab that didn't know the other two
        self.assertEqual((file.read_text(), self.states()["d"]), (before, "in the group B, and 3 more"))
        self.assertIn("no group called", self.ui("actions.arrange({'task': 'a', 'tasks': []})").lower())

    def test_a_group_and_its_tasks_are_edited_on_the_page(self):
        name = self.group("a", "b")["grouped"]
        file = self.home / f"queue/{name}.toml"

        def edit(id, **changes):
            now = self.ui(f"data.queue()['edit'][{id!r}]")
            form = {k: now.get(k, "") for k in ("task", "model", "effort", "stamp", "type", "sources", "after")} | {"id": id} | changes
            return self.ui(f"[(sent := {form!r}), actions.edit_task(sent), json.loads(sent.get('answer', '0'))][1:]")
        problem, now = edit(name, task="Same menu.", model="haiku")
        self.assertEqual((problem, now["edit"]["model"], now["edit"]["best"], now["about"]["led"]), (None, "haiku", {"model": "opus", "effort": "low"}, "Haiku, low effort"))
        self.assertIn('task = "Same menu."', file.read_text())
        edit(name, model="opus")
        self.assertIn('model = "opus"', file.read_text())  # also where that is the strongest anyway
        self.assertEqual(edit(name, model="", task="")[1]["about"]["led"], "Opus, low effort")
        self.assertNotIn("orchestrator", file.read_text())
        self.assertIsNone(edit("a", task="Build it well.")[0])
        self.assertIn("has changed", edit(name, stamp="old")[0])
        worker = self.start("run", name, FAKE="wait")
        self.wait_for("working")
        self.assertEqual(set(self.ui("data.queue()['edit']")), {"c"})
        self.assertIn("is running", self.ui(f"actions.arrange({{'task': {name!r}, 'tasks': ['b', 'a']}})"))
        (self.home / "finish").touch()
        worker.communicate()

    def test_two_changes_at_once_are_both_kept(self):
        self.add("d")
        name = self.group("a", "b", "c", "d")["grouped"]
        both = [self.start("ungroup", id) for id in "ab"]
        self.assertEqual([p.communicate()[1] for p in both], ["", ""])
        self.assertEqual(self.ui(f"[m['id'] for t in data.queue()['tonight'] if t['id'] == {name!r} for m in t['group']]"), ["c", "d"])

    def test_a_mistake_in_one_of_its_files_leaves_the_page(self):
        name = self.group("a", "b")["grouped"]
        file = self.home / "queue/a.toml"
        file.write_text(file.read_text().replace('effort = "low"', 'effort = "extreme"'))
        waiting = self.ui("data.queue()['waiting']")
        self.assertIn("unknown effort extreme", next(t["note"] for t in waiting if t["id"] == name))
        self.assertEqual(self.ui(f"data.queue()['edit'][{name!r}]['best']"), {"model": "opus", "effort": "low"})
        gone = {"id": "one-group-gone", "task": "", "model": "", "effort": "", "stamp": ""}
        self.assertIn("No task called", self.ui(f"actions.edit_task({gone!r})"))

    def test_changes_can_be_sent_to_a_group_with_a_task_left_out(self):
        decided = [{"what": "Newest first", "why": "w", "other_way": "Oldest first", "size": "small", "if_you_disagree": "i"}]
        name = self.group("a", "b")["grouped"]
        result = self.ran(a=section(decisions=decided), b=section("blocked", ask="?"))
        code = f"decisions.decide({name!r}, {result['session']!r}, 1, 'change', 'Oldest'); decisions.send({name!r}, {result['session']!r}, {{'1': 'Oldest'}})"
        subprocess.run([sys.executable, "-c", f"import sys; sys.path[:0] = {PATHS}; import decisions; {code}"], env=self.env, check=True)
        (self.home / "report.json").unlink()
        self.assertTrue(self.ui(f"data.check({name!r})")["read"])  # as when it is opened on the page
        self.assertEqual(self.call("run", name)["task"], name)

    def test_the_default_model_says_nothing_about_a_group(self):
        self.config["orchestrator"]["model"] = "fable"
        self.save_config()
        for id in "xy":
            self.add(id, "--model", "sonnet", repo="two")
        name = self.group("x", "y")["grouped"]
        self.assertEqual(self.states()[name], "ready")

    def test_a_group_file_with_a_mistake_can_be_broken_up(self):
        name = self.group("a", "b")["grouped"]
        with (self.home / f"queue/{name}.toml").open("a") as f:
            f.write('sources = ["docs/a.md"]\n')
        self.assertIn("unknown field", self.states()[name])
        self.call("ungroup", name)
        self.assertEqual(self.states(), dict.fromkeys("abc", "ready"))

    def test_a_partly_done_task_waits_for_the_pr_also_in_a_new_group(self):
        self.group("a", "b")
        self.ran(a=section(), b=section("partial"))
        self.call("retry", "b")
        name = self.group("b", "c")["grouped"]
        self.assertIn("PR of its group", self.states()[name])

    def test_opening_a_group_asks_about_what_its_tasks_wait_for(self):
        self.remote("one")
        url = "https://github.com/o/one/pull/3"
        first = self.group("a", "b")["grouped"]
        self.says(a=section(), b=section("partial"))
        result = self.call("run", first, PR=url)
        self.git("one", "push", "-q", "origin", result["branch"])
        self.prs({url: [result["branch"], "OPEN", "main"]})
        self.call("retry", "b")
        name = self.group("b", "c")["grouped"]
        self.prs({url: [result["branch"], "CLOSED", "main"]})

        def notes(opened):
            queue = self.ui(f"[data.check({opened!r}), data.queue()][1]")
            return [t["note"] for t in queue["tonight"] + queue["waiting"] if t["id"] == name]
        self.assertNotIn("PR of its group", notes("b")[0])  # by the address of one of its tasks

    def test_commits_that_leave_nothing_changed_are_still_judged(self):
        self.git("one", "checkout", "-q", "-b", "work")
        draft = self.root / "one/docs/research/draft.md"
        draft.parent.mkdir(parents=True, exist_ok=True)
        draft.write_text("x")
        self.git("one", "add", "docs")
        self.git("one", "commit", "-qm", "w\n\nAutopilot-Task: r")
        self.git("one", "rm", "-q", "docs/research/draft.md")
        self.git("one", "commit", "-qm", "w\n\nAutopilot-Task: r")
        self.git("one", "checkout", "-q", "main")
        result = {"pr": None, "branch": "work", "base": None,
                  "report": {"tasks": {"r": section(file="docs/research/draft.md")}}}
        code = f"import sys, json; sys.path[:0] = {PATHS}; import fits; print(json.dumps(fits.look({str(self.root / 'one')!r}, {{'group': [{{'id': 'r', 'type': 'research'}}]}}, {result!r})))"
        said = json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))
        self.assertIn("In r: ", said["misfit"])

    def test_no_circle_through_taking_out_or_two_groups(self):
        self.add("later", "--after", "a")
        self.add("last", "--after", "later")
        self.group("a", "later", "last")
        self.assertIn("could never start", self.call("ungroup", "later"))
        self.add("y", "--after", "b")
        self.add("x", "--after", "c")
        self.group("b", "x")
        self.assertIn("they can't start", self.group("c", "y"))

    def test_what_its_own_tasks_left_does_not_hold_a_group_back(self):
        self.limit(unreviewed_per_repo=1)
        left = self.work("error:boom")
        name = self.group("a", "b")["grouped"]
        self.assertEqual(self.states()[name], "ready")
        self.ran(name=name, a=section(), b=section())
        self.assertIn(f"`{left['branch']}` holds earlier work of `a`", (self.home / "brief").read_text())

    def test_each_task_of_a_group_is_judged_by_its_own_type_and_commits(self):
        self.add("d", type="research")
        self.add("e", type="build")
        name = self.group("d", "e")["grouped"]
        result = self.ran(name=name, d=section(file="docs/research/x.md", files={"docs/research/x.md": "x", "code.py": "x"}), e=section())
        brief = (self.home / "brief").read_text()
        self.assertEqual(brief.count("## What the PR holds: research"), 1)
        self.assertEqual(brief.count("## What the PR holds: a build"), 1)
        self.assertIn("In d: ", result["misfit"])
        self.assertIn("also changed code.py", result["misfit"])
        self.assertNotIn("In e: ", result["misfit"])

    def test_a_group_that_only_answers_is_read_and_holds_nothing(self):
        self.add("cu")
        self.add("bu", type="build")
        name = self.group("cu", "bu")["grouped"]
        result = self.ran("blocked", name, cu=section(no_commit=True), bu=section("blocked", "Which?"))
        self.assertTrue(result["only_report"])
        self.assertFalse(result["report"]["tasks"]["cu"].get("unmarked"))
        self.assertEqual(self.ui("__import__('history').last_results()['bu']['task_type']"), "build")
        self.assertEqual(self.ui("__import__('history').last_results()['cu']['only_report']"), True)

    def test_a_task_after_one_done_in_a_group_can_stack(self):
        self.group("a", "b")
        self.ran(a=section(), b=section())
        config = json.loads((self.home / "config.json").read_text())
        (self.home / "config.json").write_text(json.dumps(config | {"features": {"stack_by_default": True}}))
        self.assertTrue(self.add("next", "--after", "a")["stack"])
