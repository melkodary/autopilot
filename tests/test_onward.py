"""What comes after research or a spec that was merged: when it is offered, and queueing it."""
import json
import subprocess
import sys
import threading

from base import Base, PATHS

URL = "https://github.com/o/one/pull/"
SPEC = "docs/specs/s.md"


def decided(*names):
    return [{"what": f"What {n}", "why": "y", "other_way": f"Other {n}", "size": "small", "if_you_disagree": "i"} for n in names]


class Landed(Base):
    """Tasks whose PRs are merged or closed, and what the page says of them. Only helpers: a group that others build on isn't run itself."""

    def setUp(self):
        super().setUp()
        self.remote("one")
        (self.home / "push").touch()
        self.limit(unreviewed_per_repo=99)
        self.pulls, self.sessions = {}, {}

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, history, onward; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def done(self, id, kind="spec", file=SPEC, names=("1", "2"), phases=(), run=None, **said):
        """A finished task of this type with an open PR."""
        if not run:
            self.add(id, type=kind)
        (self.home / "files").write_text(json.dumps({file: f"{id}\n"} if file else {f"{id}.txt": "x\n"}))
        (self.home / "report.json").write_text(json.dumps({"file": file, "phases": list(phases), "decisions": decided(*names), "changes": ["c"]} | said))
        url = f"{URL}{len(self.pulls) + 1}"
        result = self.call("run", run or id, PR=url)
        self.assertEqual(result["status"], "done", result)
        self.pulls[id], self.sessions[id] = url, result["session"]
        self.prs({u: [self.ledger()[n]["branch"], "OPEN"] for n, u in enumerate(self.pulls.values())} | self.states_of_prs())
        return result

    def states_of_prs(self):
        return {u: pr for u, pr in json.loads((self.home / "prs.json").read_text()).items() if pr[1] != "OPEN"}

    def became(self, id, state="MERGED"):
        self.ends(self.pulls[id], state)

    def merged(self, id, *more, **said):
        self.done(id, *more, **said)
        self.became(id)
        self.queue(id)

    def queue(self, opened=None):
        return self.ui(f"[data.check({opened!r}), data.queue()][1]" if opened else "data.queue()")

    def steps(self, id, queue=None):
        queue = queue or self.queue()
        return next(t["next"] for t in queue["onward"] + queue["recent"] + queue["needs"] if t.get("id", t.get("task")) == id)

    def state(self, id):
        return self.steps(id)[0]["state"]

    def offered(self):
        return [t["id"] for t in self.queue()["onward"]]

    def decide(self, id, number, mark="change", want="Mine", session=None):
        self.assertIsNone(self.ui(f"actions.decide({dict(task=id, session=session or self.sessions[id], number=number, mark=mark, want=want)!r})"))

    def marks(self, session):
        return {n: d["mark"] for n, d in self.ui("data.marks()")[self.sessions.get(session, session)].items()}

    def press(self, id, asked=(), phases=(0,), text="Build this spec.", session=None):
        """(why it was refused, the first new task)"""
        sent = {"task": id, "session": session or self.sessions[id], "asked": dict(asked), "tasks": [{"phase": n, "text": f"{text} {n}"} for n in phases]}
        return self.ui(f"(lambda s: [actions.go_on(s), s.get('answer')])({sent!r})")

    def file(self, id):
        return (self.home / f"queue/{id}.toml").read_text()

    def own(self, id, number, want="Mine", name="own"):
        """Puts this change in a task of its own."""
        form = {"repo": "one", "name": name, "type": "custom", "task": "x", "sources": "", "after": "", "model": "opus", "effort": "low",
                "changes": {"task": id, "session": self.sessions[id], "asked": {str(number): want}}}
        self.assertIsNone(self.ui(f"actions.add_task({form!r})"))


class Onward(Landed):
    def test_a_press_queues_one_build_and_removing_it_brings_the_offer_back(self):
        self.done("one-menu-spec")
        self.assertEqual((self.state("one-menu-spec"), self.offered()), ("open", []))
        self.became("one-menu-spec")
        queue = self.queue("one-menu-spec")
        step, = self.steps("one-menu-spec", queue)
        self.assertEqual([t["id"] for t in queue["onward"]], ["one-menu-spec"])
        self.assertEqual((queue["recent"], queue["needs"]), ([], []))
        self.assertEqual({k: step[k] for k in ("state", "type", "from", "file", "numbers", "stem", "left", "phases", "queued", "waits")},
                         {"state": "offered", "type": "build", "from": "spec", "file": SPEC, "numbers": [1, 2], "stem": "Menu", "left": False, "phases": [], "queued": [], "waits": []})
        self.decide("one-menu-spec", 1)
        self.assertIn("different by now", self.press("one-menu-spec")[0])
        self.assertIn("another report", self.press("one-menu-spec", session="../x")[0])
        said = []
        both = [threading.Thread(target=lambda: said.append(self.press("one-menu-spec", {"1": "Mine"}))) for _ in range(2)]
        for t in both:
            t.start()
        for t in both:
            t.join()
        self.assertEqual(sorted(said, key=str)[1], [None, "one-menu-build"])
        self.assertRegex(sorted(said, key=str)[0][0], "queued already")
        self.assertEqual(set(self.states()), {"one-menu-build"})
        text = self.file("one-menu-build")
        for part in ('type = "build"', f'sources = ["{SPEC}"]', "Build this spec."):
            self.assertIn(part, text)
        self.assertNotIn("after", text)
        queue = self.queue()
        self.assertEqual((queue["onward"], [t["id"] for t in queue["recent"]]), ([], ["one-menu-spec"]))
        self.assertEqual(self.steps("one-menu-spec", queue)[0]["queued"], [{"id": "one-menu-build", "name": "Menu build", "over": False}])
        self.assertEqual(self.ui("data.marks()")[self.sessions["one-menu-spec"]]["1"]["task"]["id"], "one-menu-build")
        self.call("remove", "one-menu-build")
        self.assertEqual((self.offered(), self.marks("one-menu-spec")), (["one-menu-spec"], {"1": "change"}))

    def test_phases_wait_for_each_other_and_share_the_changes(self):
        self.merged("one-s", phases=("Phase 1 only: a.", "Phase 2 only: b.", "Phase 3 only: c."))
        self.decide("one-s", 1)
        for phases in ((), (0,), (3, 1), (1, 1), (4,)):
            self.assertIn("phases are different", self.press("one-s", {"1": "Mine"}, phases)[0])
        self.assertEqual(self.press("one-s", {"1": "Mine"}, (1, 3)), [None, "one-s-phase-1"])
        self.assertEqual(set(self.states()), {"one-s-phase-1", "one-s-phase-3"})
        self.assertNotIn("after", self.file("one-s-phase-1"))
        self.assertIn('after = ["one-s-phase-1"]', self.file("one-s-phase-3"))
        self.assertNotIn("stack", self.file("one-s-phase-3"))
        self.assertEqual(self.ui("data.marks()")[self.sessions["one-s"]]["1"]["task"]["id"], "one-s-phase-1")
        self.assertIn("first remove", self.call("remove", "one-s-phase-1"))
        self.call("remove", "one-s-phase-3")
        self.assertEqual(self.state("one-s"), "queued")
        self.call("remove", "one-s-phase-1")
        self.assertEqual((self.state("one-s"), self.marks("one-s")), ("offered", {"1": "change"}))
        self.feature(stack_by_default=True)
        self.press("one-s", {"1": "Mine"}, (2, 3))
        self.assertNotIn("stack", self.file("one-s-phase-2"))
        self.assertIn("stack = true", self.file("one-s-phase-3"))

    def test_a_change_in_a_task_of_its_own_is_waited_for(self):
        self.feature(stack_by_default=True)
        self.merged("one-s")
        self.decide("one-s", 1)
        self.decide("one-s", 2)
        self.own("one-s", 1)
        self.assertEqual(self.steps("one-s")[0]["waits"], [{"id": "one-own", "name": "Own", "n": 1}])
        self.assertEqual(self.press("one-s", {"2": "Mine"}), [None, "one-s-build"])
        self.assertIn('after = ["one-own"]', self.file("one-s-build"))
        self.assertNotIn("stack", self.file("one-s-build"))  # from its PR it would begin with the file as it was
        self.assertIn("one-own to be done", self.states()["one-s-build"])
        self.call("remove", "one-s-build")
        self.done("one-own", file="", names=(), run="one-own")
        self.assertEqual(len(self.steps("one-s")[0]["waits"]), 1)
        self.became("one-own")
        self.queue("one-s")
        self.assertEqual(self.steps("one-s")[0]["waits"], [])
        self.press("one-s", {"2": "Mine"})
        self.assertNotIn("after", self.file("one-s-build"))

    def test_a_change_whose_own_task_was_closed_is_to_be_made_again(self):
        self.merged("one-s")
        self.decide("one-s", 1)
        self.own("one-s", 1)
        self.done("one-own", file="", names=(), run="one-own")
        self.became("one-own", "CLOSED")
        self.queue("one-s")
        self.assertEqual((self.marks("one-s"), self.steps("one-s")[0]["waits"]), ({"1": "change"}, []))
        self.press("one-s", {"1": "Mine"})
        self.assertNotIn("after", self.file("one-s-build"))

    def test_a_copy_of_the_file_that_is_older_refuses_it_and_queues_nothing(self):
        self.merged("one-s", phases=("Phase 1.", "Phase 2."))
        self.decide("one-s", 1)
        old = self.root / "one" / SPEC
        old.parent.mkdir(parents=True)
        old.write_text("older\n")
        self.assertIn("differs from the one on origin/main", self.press("one-s", {"1": "Mine"}, (1, 2))[0])
        self.assertEqual((self.states(), self.marks("one-s"), self.offered()), ({}, {"1": "change"}, ["one-s"]))

    def test_research_stays_until_it_is_left(self):
        self.merged("one-r-research", "research", "docs/research/r.md", names=())
        for n in range(6):
            self.add(f"x{n}", type="build")
            (self.home / "files").write_text("{}")
            self.work()
        queue = self.queue()
        self.assertEqual(([t["id"] for t in queue["onward"]], len(queue["recent"])), (["one-r-research"], 5))
        self.assertEqual(self.steps("one-r-research", queue)[0]["type"], "spec")
        self.assertIsNone(self.ui("actions.leave('one-r-research')"))
        self.assertIsNone(self.ui("actions.leave('one-r-research')"))
        self.assertEqual(len(self.ledger("leave")), 1)
        queue = self.queue()
        self.assertEqual(queue["onward"], [])
        step, = self.steps("one-r-research", queue)
        self.assertEqual((step["state"], step["left"]), ("offered", True))
        self.assertIn("no next step", self.ui("actions.leave('x1')"))
        self.assertEqual(self.press("one-r-research", text="Write a spec."), [None, "one-r-spec"])  # it can still be queued there
        self.assertIn('type = "spec"', self.file("one-r-spec"))

    def test_nothing_is_offered_without_a_file_or_a_type_or_when_closed(self):
        self.merged("one-nofile", file="")
        self.merged("one-b", "build", "docs/specs/b.md")
        self.done("one-closed", file="docs/specs/c.md")
        self.became("one-closed", "CLOSED")
        queue = self.queue("one-closed")
        self.assertEqual((queue["onward"], [t["next"] for t in queue["recent"]]), ([], [[], [], []]))
        self.assertIn("isn't merged", self.press("one-closed")[0])

    def test_a_file_that_is_gone_says_so_only_once_main_was_fetched(self):
        self.done("one-s")
        self.became("one-s")
        self.ui("__import__('github').pr_view(__import__('pathlib').Path(%r), %r)" % (str(self.root / "one"), self.pulls["one-s"]))  # as `watch` may have
        self.assertEqual((self.state("one-s"), self.offered()), ("reading", []))
        self.assertIn("wasn't fetched", self.press("one-s")[0])
        self.assertEqual(self.steps("one-s", self.queue("one-s"))[0]["state"], "offered")
        self.git("one", "pull", "-q", "origin", "main")
        self.git("one", "rm", "-q", SPEC)
        self.git("one", "commit", "-qm", "gone")
        self.git("one", "push", "-q", "origin", "main")
        self.assertEqual((self.state("one-s"), self.offered()), ("gone", []))
        self.assertIn("isn't on main any more", self.press("one-s")[0])

    def test_changes_that_were_sent_hold_the_offer_back(self):
        self.done("one-s")
        self.decide("one-s", 1)
        sent = {"task": "one-s", "session": self.sessions["one-s"], "asked": {"1": "Mine"}, "now": False}
        self.assertIsNone(self.ui(f"actions.send({sent!r})"))
        self.became("one-s")
        queue = self.queue("one-s")
        self.assertEqual((queue["onward"], list(queue["sent"])), ([], ["one-s"]))
        self.assertIn("take them back", self.press("one-s", {"1": "Mine"})[0])
        self.call("remove", "one-s")
        self.assertEqual((self.offered(), self.marks("one-s")), (["one-s"], {"1": "change"}))

    def test_a_follow_up_that_names_no_file_keeps_the_offer(self):
        self.done("one-s", phases=("Phase 1.", "Phase 2."))
        self.decide("one-s", 1)
        self.add("early", type="build", source=SPEC, task="Before the changes.")  # its file is only on the branch
        sent = {"task": "one-s", "session": self.sessions["one-s"], "asked": {"1": "Mine"}, "now": False}
        self.ui(f"actions.send({sent!r})")
        (self.home / "report.json").write_text(json.dumps({"asked": [{"decision": 1, "done": True, "now": "Now", "why": ""}], "file": "", "phases": []}))
        self.call("run", "one-s", PR=self.pulls["one-s"])
        self.became("one-s")
        step, = self.steps("one-s", self.queue("one-s"))
        self.assertEqual((step["file"], len(step["phases"]), step["state"], [q["id"] for q in step["queued"]]), (SPEC, 2, "queued", ["early"]))
        self.call("remove", "early")
        self.assertEqual(self.offered(), ["one-s"])

    def session_commits(self):
        """What its session does to the spec when it makes a change. The stand-in only writes a report then."""
        tree = self.root / "one/.claude/worktrees" / self.ledger("result")[-1]["branch"].removeprefix("worktree-")
        (tree / SPEC).write_text("changed\n")
        for args in (["commit", "-qam", "change"], ["push", "-q", "origin", "HEAD"]):
            subprocess.run(["git", "-C", str(tree), *args], env=self.env, check=True)

    def test_a_change_made_after_the_merge_is_still_to_be_made(self):
        self.done("one-s")
        self.decide("one-s", 1)
        self.ui(f"actions.send({dict(task='one-s', session=self.sessions['one-s'], asked={'1': 'Mine'}, now=False)!r})")
        head = self.ledger("result")[-1]["head"]
        self.session_commits()
        (self.home / "report.json").write_text(json.dumps({"asked": [{"decision": 1, "done": True, "now": "Now", "why": ""}], "file": SPEC, "phases": []}))
        self.assertEqual(self.call("run", "one-s", PR=self.pulls["one-s"])["status"], "done")
        self.ends(self.pulls["one-s"], head=head)  # while its session was making the change
        self.assertEqual(self.marks("one-s"), {"1": "changed"})
        self.queue("one-s")
        self.assertEqual((self.state("one-s"), self.marks("one-s")), ("offered", {"1": "change"}))
        self.assertTrue(self.ui("data.marks()")[self.sessions["one-s"]]["1"]["late"])
        self.assertIn("different by now", self.press("one-s")[0])
        self.assertEqual(self.press("one-s", {"1": "Mine"}), [None, "one-s-build"])

    def test_a_change_made_before_the_merge_is_not_made_again(self):
        self.done("one-s")
        self.decide("one-s", 1)
        self.ui(f"actions.send({dict(task='one-s', session=self.sessions['one-s'], asked={'1': 'Mine'}, now=False)!r})")
        self.session_commits()
        (self.home / "report.json").write_text(json.dumps({"asked": [{"decision": 1, "done": True, "now": "Now", "why": ""}], "file": SPEC, "phases": []}))
        self.call("run", "one-s", PR=self.pulls["one-s"])
        self.became("one-s")
        self.queue("one-s")
        self.assertEqual((self.state("one-s"), self.marks("one-s")), ("offered", {"1": "changed"}))

    def test_what_was_said_of_the_decisions_and_cannot_be_read_is_told(self):
        self.merged("one-s")
        self.decide("one-s", 1)
        self.assertFalse(self.steps("one-s")[0]["unread"])
        (self.home / f"decisions/{self.sessions['one-s']}.json").write_text('{"decisions": {"1"')
        self.assertTrue(self.steps("one-s")[0]["unread"])
        self.assertIn("can't be read", self.press("one-s")[0])
        self.assertEqual(self.states(), {})

    def test_a_file_deleted_since_main_was_read_is_refused(self):
        self.merged("one-s")
        other = self.dir / "other"
        subprocess.run(["git", "clone", "-q", str(self.dir / "one.git"), str(other)], env=self.env, check=True)
        for args in (["rm", "-q", SPEC], ["commit", "-qm", "gone"], ["push", "-q", "origin", "HEAD:main"]):
            subprocess.run(["git", "-C", str(other), *args], env=self.env, check=True)
        self.assertEqual(self.state("one-s"), "offered")
        self.assertIn("isn't on main any more", self.press("one-s")[0])
        self.assertEqual(self.states(), {})

    def test_odd_task_files_and_folders_do_not_break_the_queue(self):
        self.merged("one-s")
        self.merged("one-folder", file="docs/specs/x.md")
        ledger = self.home / "ledger.jsonl"
        ledger.write_text(ledger.read_text().replace('"docs/specs/x.md"', '"docs/specs/"'))
        (self.home / "queue/finished").mkdir(exist_ok=True)
        for odd in ("3", "true", '"x"'):
            (self.home / "queue/finished/odd.toml").write_text(f'type = "build"\nrepo = "one"\ntask = "x"\nsources = {odd}\n')
            self.assertEqual(self.offered(), ["one-s"])

    def test_a_file_is_not_called_gone_when_its_pr_was_found_by_its_branch(self):
        self.done("one-s")
        ledger = self.home / "ledger.jsonl"
        ledger.write_text(ledger.read_text().replace(f'"{self.pulls["one-s"]}"', '""'))
        self.queue("one-s")
        self.became("one-s")
        self.ui("__import__('github').pr_view(__import__('pathlib').Path(%r), %r)" % (str(self.root / "one"), self.pulls["one-s"]))
        self.assertEqual(self.state("one-s"), "reading")

    def test_a_build_queued_another_way_counts_and_an_older_one_does_not(self):
        self.merged("one-s")
        (self.home / "queue/finished").mkdir(exist_ok=True)
        (self.home / "queue/finished/broken.toml").write_text("type = ")
        text = f'type = "build"\nrepo = "one"\ntask = "x"\nsources = ["./{SPEC}"]\n'
        for queued, state in (("queued = 2020-01-01T10:00:00\n", "offered"), ('queued = "x"\n', "queued"), ("", "queued"), ("queued = 2999-01-01T10:00:00\n", "queued")):
            (self.home / "queue/finished/b.toml").write_text(text + queued)
            self.assertEqual(self.state("one-s"), state, queued)

    def test_a_later_review_of_its_pr_is_named(self):
        self.done("one-s")
        self.add("one-look", type="review", source=self.pulls["one-s"])
        (self.home / "files").unlink()
        (self.home / "report.json").write_text(json.dumps({"changes": ["Fixed a word."]}))
        ledger = self.home / "ledger.jsonl"
        ledger.write_text("".join(json.dumps(e | ({"at": "2026-01-01T00:00:00+00:00"} if e["type"] == "result" else {})) + "\n" for e in map(json.loads, ledger.read_text().splitlines())))
        self.call("run", "one-look", PR=self.pulls["one-s"])
        self.became("one-s")
        self.assertEqual(self.steps("one-s", self.queue("one-s"))[0]["later"], {"id": "one-look", "name": "Look"})

    def group(self):
        """A merged group of a spec, research and a build, with a decision in each."""
        for id, kind in (("one-a", "spec"), ("one-b", "build"), ("one-c", "research")):
            self.add(id, type=kind)
        name = self.call("group", "one-a", "one-b", "one-c")["grouped"]
        files = {"one-a": SPEC, "one-b": "b.txt", "one-c": "docs/research/c.md"}
        said = {id: {"status": "done", "built": id, "changes": ["c"], "commits": [], "left": [], "branch": "", "phases": [], "question": {"ask": "", "why": "", "recommend": ""},
                     "decisions": decided(id), "file": file if "docs" in file else "", "files": {file: "x\n"}} for id, file in files.items()}
        self.done(name, file="", run=name, tasks=said)
        self.became(name)
        self.queue(name)
        return name

    def test_a_group_has_a_step_for_each_document_and_stays_until_both_are_over(self):
        name = self.group()
        steps = self.steps(name)
        self.assertEqual([(s["task"], s["type"], s["numbers"], s["state"]) for s in steps], [("one-a", "build", [1], "offered"), ("one-c", "spec", [3], "offered")])
        for n in (1, 2, 3):
            self.decide(name, n, want=f"Mine {n}")
        session = self.sessions[name]
        self.assertIn("different by now", self.press("one-c", {"1": "Mine 1"}, session=session)[0])
        self.assertEqual(self.press("one-c", {"3": "Mine 3"}, session=session), [None, "one-c-spec"])
        self.assertEqual((self.marks(name), self.offered()), ({"1": "change", "2": "change", "3": "task"}, [name]))
        self.assertIsNone(self.ui("actions.leave('one-a')"))
        self.assertEqual((self.offered(), [t["id"] for t in self.queue()["recent"]]), ([], [name]))

    def test_leaving_both_of_a_group_writes_a_line_for_each(self):
        name = self.group()
        self.assertIn("no next step", self.ui(f"actions.leave({name!r})"))
        for id in ("one-a", "one-c"):
            self.assertEqual(self.offered(), [name])
            self.assertIsNone(self.ui(f"actions.leave({id!r})"))
        self.assertEqual([e["task"] for e in self.ledger("leave")], ["one-a", "one-c"])
        self.assertEqual((self.offered(), [t["id"] for t in self.queue()["recent"]]), ([], [name]))

    def test_a_long_name_keeps_what_comes_after_it(self):
        id = "one-" + "x" * 56
        self.merged(id, phases=("Phase 1.",))
        new = self.press(id, phases=(1,))[1]
        self.assertTrue(new.endswith("x-phase-1") and len(new) == 60, new)
