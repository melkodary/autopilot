"""What type a task is: its rules, its brief, what is checked of its result, and what the queue says of it."""
import json
import subprocess
import sys

from base import Base, PATHS, ROOT

PR = "https://github.com/o/one/pull/1"
OTHER = "https://github.com/o/one/pull/2"
TYPES = ("research", "spec", "build", "review", "custom")


class Types(Base):
    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, history, store, taskfile; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def queue(self):
        return self.ui("data.queue()")

    def file(self, id, folder="queue"):
        return (self.home / folder / f"{id}.toml").read_text()

    def typed(self, id, kind, **more):
        source = PR if kind == "review" else more.pop("source", "docs/a.md")
        return self.add(id, type=kind, source=source, **more)

    def wants(self, **files):
        (self.home / "files").write_text(json.dumps({path.replace("__", "/") + ".md": "x\n" for path in files}))

    def github_repo(self):
        self.remote("one")
        (self.home / "push").touch()

    def test_the_type_is_kept_and_shown_and_picks_the_brief(self):
        self.prs({PR: ["feat", "OPEN"]})
        for kind in TYPES:
            self.assertEqual(self.typed(kind, kind)["queued"], kind)
            self.assertTrue(self.file(kind).startswith(f'type = "{kind}"\n'))
        self.assertEqual({t["id"]: t["type"] for t in self.call("list")["tasks"]}, {k: k for k in TYPES})
        self.assertEqual({t["id"]: t["type"] for t in self.queue()["tonight"]}, {k: k for k in TYPES})
        headings = {kind: (ROOT / f"agents/types/{kind}.md").read_text().splitlines()[0] + "\n" for kind in TYPES}
        for kind in TYPES:
            self.limit(unreviewed_per_repo=9)
            self.call("order", kind)
            self.assertEqual(self.work(PR=PR if kind == "review" else "")["task_type"], kind)
            brief = (self.home / "brief").read_text()
            self.assertNotIn("{type}", brief)
            for other, heading in headings.items():
                self.assertEqual(f"\n{heading}" in brief, other == kind, f"{kind} has {other}")
        self.assertEqual({e["task"]: e["task_type"] for e in self.ledger("claim")}, {k: k for k in TYPES})
        queue = self.queue()
        self.assertEqual({c["task"]: c["type"] for c in queue["needs"]}, {k: k for k in TYPES})

    def test_add_refuses_what_its_type_cannot_do(self):
        self.assertIn("research", self.call("add", "--repo", "one", "--id", "x", "--task", "y"))
        for kind, source, task, want in (("idea", "docs/a.md", "y", "use one of research, spec, build, review, custom"),
                                         ("build", None, "y", "needs its spec in the sources"),
                                         ("review", "docs/a.md", "y", "link of a GitHub PR"),
                                         ("research", None, "", "task is empty"), ("custom", "docs/a.md", " ", "task is empty"),
                                         ("spec", None, "", "task is empty")):
            self.assertIn(want, self.add("x", type=kind, source=source, task=task), kind)
        self.assertFalse((self.home / "queue").exists())

    def test_a_text_left_empty_is_written_and_follows_the_type(self):
        for id, kind, source, text in (("b", "build", "docs/a.md", "Build this spec."), ("r", "review", PR, "Review this PR and fix the real problems."),
                                       ("s", "spec", "docs/a.md", "Write a spec for the idea in the sources.")):
            self.call("add", "--repo", "one", "--id", id, "--type", kind, "--source", source)
            self.assertIn(text, self.file(id))
        self.call("edit", "b", "--type", "spec")
        self.assertIn('type = "spec"', self.file("b"))
        self.assertIn("Write a spec for the idea", self.file("b"))
        self.call("edit", "b", "--task", "My words.")
        self.call("edit", "b", "--type", "build")
        self.assertIn("My words.", self.file("b"))
        self.call("edit", "b", "--task", "")
        self.assertIn("Build this spec.", self.file("b"))
        self.assertIn("link of a GitHub PR", self.call("edit", "b", "--type", "review"))
        self.assertIn("needs its spec", self.call("edit", "b", "--source", ""))
        self.assertIn("use one of", self.call("edit", "b", "--type", "idea"))

    def test_the_form_sends_the_type(self):
        form = {"repo": "one", "name": "n", "task": "x", "sources": "", "after": "", "model": "opus", "effort": "low"}
        self.assertIsNone(self.ui(f"actions.add_task({form!r})"))  # a tab from before the update
        self.assertIn('type = "custom"', self.file("one-n"))
        self.assertIsNone(self.ui(f"actions.add_task({form | {'type': 'research'}!r})"))
        self.assertIn('type = "research"', self.file("one-n-2"))
        old = self.queue()["edit"]["one-n-2"]
        self.assertEqual(old["type"], "research")
        sent = {k: old[k] for k in ("sources", "after", "model", "effort", "stamp")} | {"id": "one-n-2", "task": "z"}
        self.assertIsNone(self.ui(f"actions.edit_task({sent!r})"))  # no type: it stays
        self.assertIn('type = "research"', self.file("one-n-2"))
        self.assertEqual({t["id"]: t["type"] for t in self.queue()["tonight"]}["one-n-2"], "research")
        sent |= {"type": "custom", "stamp": self.queue()["edit"]["one-n-2"]["stamp"]}
        self.assertIsNone(self.ui(f"actions.edit_task({sent!r})"))
        self.assertEqual({t["id"]: t["type"] for t in self.queue()["tonight"]}["one-n-2"], "custom")

    def test_a_task_file_that_breaks_a_rule_waits_and_can_be_mended(self):
        (self.home / "queue").mkdir()
        (self.home / "queue/b.toml").write_text('type = "build"\nrepo = "one"\ntask = "x"\n')
        self.assertIn("needs its spec", self.states()["b"])
        self.assertEqual(self.queue()["waiting"][0]["type"], "build")
        self.assertEqual(self.call("edit", "b", "--type", "custom"), {"edited": "b"})
        self.assertEqual(self.states()["b"], "ready")

    def test_tasks_from_before_the_types_go_on_as_they_were(self):
        (self.home / "queue").mkdir()
        files = {name: f'repo = "one"\ntask = "Do {name}."\n' for name in ("stuck", "paused", "ready")}
        for name, text in files.items():
            (self.home / f"queue/{name}.toml").write_text(text)
        lines = []
        for name, status in (("stuck", "blocked"), ("paused", "paused")):
            same = {"task": name, "repo": "one", "version": self.ui(f"taskfile.version({files[name]!r}, 0)"), "session": name}
            lines += [{"type": "claim", "run": "n", "branch": "b", "pid": 1, "model": "opus", "effort": "high", **same},
                      {"type": "result", "status": status, "error": "x", "branch": "b", "pr": None, "head": None, "seconds": 1,
                       "by_owner": True, "model": "opus", "effort": "high", "models": [], "report": None, **same}]
        (self.home / "ledger.jsonl").write_text("".join(json.dumps(e | {"at": "2026-01-01T00:00:00+00:00"}) + "\n" for e in lines))
        self.assertEqual(self.states(), {"paused": "paused by you", "ready": "ready", "stuck": "blocked, waiting for you to edit it or try again"})
        queue = self.queue()
        self.assertEqual({t.get("id", t.get("task")): t["type"] for k in ("needs", "paused", "tonight") for t in queue[k]},
                         {"stuck": "", "paused": "", "ready": ""})
        self.assertEqual({name: self.file(name) for name in files}, files)
        result = self.work()
        self.assertEqual(result["task"], "ready")
        self.assertNotIn("task_type", result)
        brief = (self.home / "brief").read_text()
        self.assertIn("## What the PR holds\n\n- **A build**", brief)
        self.assertNotIn("misfit", result)
        self.assertNotIn("only_report", result)

    def test_a_result_that_does_not_fit_its_type_says_so(self):
        self.github_repo()
        self.limit(unreviewed_per_repo=9)
        cases = (("ok", "research", {"docs__research__x": 1}, "docs/research/x.md", ""),
                 ("extra", "research", {"docs__research__y": 1, "src__search": 1}, "docs/research/y.md", "also changed src/search.md"),
                 ("none", "research", {"notes": 1}, "notes.md", "had added none there"),
                 ("spec", "spec", {"docs__specs__s": 1, "docs__specs__mock": 1}, "docs/specs/s.md", ""),
                 ("nospec", "spec", {"docs__specs__t": 1}, "docs/specs/other.md", "had not changed docs/specs/other.md"),
                 ("build", "build", {"src__b": 1}, "", ""))
        for number, (id, kind, files, file, want) in enumerate(cases, 1):
            url = f"https://github.com/o/one/pull/{number}"
            self.prs({url: [f"feat-{id}", "OPEN"]})
            self.wants(**files)
            (self.home / "report.json").write_text(json.dumps({"file": file}))
            self.typed(id, kind)
            result = self.work(PR=url, BRANCH=f"feat-{id}")
            self.assertEqual((result["task"], result["status"]), (id, "done"))
            if want:
                self.assertIn(want, result["misfit"], id)
            else:
                self.assertNotIn("misfit", result, id)
            if id == "extra":
                card, = [c for c in self.queue()["needs"] if c["task"] == "extra"]
                self.assertEqual((card["kind"], card["misfit"]), ("Review", result["misfit"]))
        self.typed("nopr", "build")
        self.assertIn("had none", self.work()["misfit"])

    def test_a_review_works_on_the_pr_in_its_sources(self):
        self.prs({PR: ["feat", "OPEN"], OTHER: ["new", "OPEN"]})
        self.typed("same", "review")
        self.assertNotIn("misfit", self.work(PR=PR))
        self.typed("other", "review")
        result = self.work(PR=OTHER)
        self.assertEqual(result["status"], "done")
        self.assertIn(f"this one reported {OTHER}", result["misfit"])

    def test_the_hooks_of_a_fork_are_not_taken_up(self):
        """Claude Code runs those of whatever is checked out. Only the owner's own settings are loaded then, and the guard."""
        self.prs({PR: ["feat", "OPEN"], OTHER: ["new", "OPEN"]})
        (self.home / "github.json").write_text(json.dumps({"forks": [OTHER]}))
        self.limit(unreviewed_per_repo=9)
        for id, source, task, foreign in (("own", PR, "x", False), ("fork", OTHER, "x", True), ("gone", PR + "9", "x", True), ("file", "docs/a.md", "x", False),
                                          ("elsewhere", "https://www.github.com/o/two/pull/1", "x", True), ("said", "docs/a.md", f"Look at {OTHER}.", True)):
            self.prs({PR: ["feat", "OPEN"], OTHER: ["new", "OPEN"], "https://github.com/o/two/pull/1": ["x", "OPEN"]})
            self.add(id, source=source, task=task)
            self.work()
            self.assertEqual("--setting-sources user" in (self.home / "args").read_text(), foreign, id)
            self.assertEqual("don't check it out" in (self.home / "brief").read_text(), foreign, id)

    def test_without_a_remote_the_branch_stands_in_for_the_pr(self):
        self.wants(docs__research__x=1)
        (self.home / "report.json").write_text(json.dumps({"file": "docs/research/x.md"}))
        self.typed("r", "research")
        self.assertNotIn("misfit", self.work())
        self.wants()
        self.typed("b", "build")
        self.assertIn("had none", self.work()["misfit"])

    def test_a_stacked_result_that_took_in_a_newer_main_is_not_off(self):
        self.github_repo()
        self.prs({PR: ["first", "OPEN"], OTHER: ["second", "OPEN", "first"]})
        self.typed("a", "build")
        self.work(PR=PR, BRANCH="first")
        (self.root / "one/docs/newer.md").write_text("new\n")
        self.commit("one")
        self.git("one", "push", "-q", "origin", "main")
        self.wants(docs__research__x=1)
        (self.home / "report.json").write_text(json.dumps({"file": "docs/research/x.md"}))
        (self.home / "merge-main").touch()
        self.typed("b", "research", task="Look.")
        self.call("edit", "b", "--after", "a", "--stack", "yes")
        result = self.work(PR=OTHER, BRANCH="second")
        self.assertEqual((result["task"], result["base"]["pr"]), ("b", PR))
        self.assertNotIn("misfit", result)

    def test_a_custom_task_with_only_a_report_is_to_read_until_got_it(self):
        self.github_repo()
        self.prs({PR: ["first", "OPEN"]})
        self.typed("a", "build")
        self.work(PR=PR, BRANCH="first")
        self.wants()  # it changes nothing
        for id, after in (("plain", []), ("stacked", ["--after", "a", "--stack"])):
            self.add(id, *after)
            result = self.work()
            self.assertEqual((result["task"], result["only_report"]), (id, True))
        self.add("next", "--after", "stacked")
        self.assertEqual(self.states()["next"], "ready")
        queue = self.queue()
        self.assertEqual({c["task"]: c["kind"] for c in queue["needs"]}, {"a": "Review", "plain": "To read", "stacked": "To read"})
        self.assertEqual(queue["recent"], [])
        self.assertIsNone(self.ui("actions.leave('plain')"))
        self.assertIsNone(self.ui("actions.leave('plain')"))
        self.assertEqual(len(self.ledger("leave")), 1)
        queue = self.queue()
        self.assertEqual([(r["id"], r["how"], r["type"]) for r in queue["recent"]], [("plain", "done", "custom")])
        self.assertNotIn("plain", [c["task"] for c in queue["needs"]])
        self.assertIn("no report", self.ui("actions.leave('a')"))

    def test_a_report_is_still_to_read_when_main_cant_be_fetched(self):
        self.remote("one")
        self.add("t")
        code = f"import sys; sys.path[:0] = {PATHS}; import fits, github, pathlib\n" \
               "def gone(repo): raise RuntimeError('git fetch failed')\n" \
               "github.main_ref = gone\n" \
               f"repo = pathlib.Path({str(self.root / 'one')!r})\n" \
               "print(fits.look(repo, {'type': 'custom'}, {'pr': None, 'branch': 'main'}))"
        self.assertEqual(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).strip(), "{'only_report': True}")

    def test_a_run_that_changed_nothing_is_done_and_not_merged(self):
        (self.home / "files").write_text("{}")  # the worker commits nothing
        self.add("t", type="build")
        self.assertNotIn("only_report", self.work())  # only a custom task answers with its report
        self.assertEqual([(r["id"], r["how"]) for r in self.queue()["recent"]], [("t", "done")])

    def test_a_spec_cant_lose_the_sources_its_text_points_at(self):
        self.add("s", type="spec", source="docs/a.md", task="")
        self.assertIn("empty", self.call("edit", "s", "--source", ""))
        self.assertIn("docs/a.md", self.file("s"))

    def test_a_custom_task_with_commits_and_no_pr_waits_for_review(self):
        self.add("t")
        self.assertNotIn("only_report", self.work())
        self.assertEqual(self.states(), {})
        self.assertEqual([c["kind"] for c in self.queue()["needs"]], ["Review"])

    def test_every_row_of_the_queue_has_its_type(self):
        self.limit(unreviewed_per_repo=9)
        self.prs({PR: ["feat", "OPEN"]})
        self.typed("done", "build")
        self.work(PR="")
        self.typed("stuck", "spec")
        self.work("blocked")
        self.typed("held", "research", task="Look.")
        p = self.start("work", "--run", "n", FAKE="steps")
        self.wait_for("working")
        self.assertEqual(self.queue()["running"]["type"], "research")
        (self.home / "queue/held.toml").rename(self.home / "held.toml")
        self.assertEqual(self.queue()["running"]["type"], "research")  # from the claim
        (self.home / "held.toml").rename(self.home / "queue/held.toml")
        self.assertIsNone(self.ui("actions.pause('held', True)"))
        p.communicate(timeout=50)
        (self.home / "queue/finished/done.toml").unlink()
        queue = self.queue()
        self.assertEqual({t["id"]: t["type"] for t in queue["paused"]}, {"held": "research"})
        self.assertEqual({c["task"]: c["type"] for c in queue["needs"]}, {"done": "build", "stuck": "spec"})
        self.assertEqual([t["type"] for n in self.ui("data.nights()") for t in n["tasks"]], ["build", "spec", "research"])

    def test_a_follow_up_keeps_what_was_said_of_the_result(self):
        report = {"decisions": [{"what": "w", "if_you_disagree": "i"}]}
        before = {"type": "result", "task": "t", "session": "s", "status": "done", "misfit": "Off.", "task_type": "build", "report": report}
        after = {"type": "result", "task": "t", "session": "s", "round": 1, "status": "done", "task_type": "build", "report": {"asked": [], "decisions": []}}
        (self.home / "ledger.jsonl").write_text("".join(json.dumps(e) + "\n" for e in (before, after)))
        self.assertEqual(self.ui("history.last_results()['t']['misfit']"), "Off.")
