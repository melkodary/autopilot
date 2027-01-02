"""Ready-made tasks: their files, queueing one, and where each is for a repo."""
import json
import re
import subprocess
import sys
from datetime import datetime

from base import Base, PATHS, ROOT

PR = "https://github.com/o/one/pull/1"
EXAMPLES = ["dependency-check", "doc-survey", "stale-branches"]


class ReadyMade(Base):
    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data, decisions, history, readymade, store, tasks; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def press(self, id="doc-survey", repo="one", path="/add", **sent):
        """What the page would say: why it was refused, and the answer."""
        sent = sent or {"ready_made": id, "repo": repo}
        return self.ui(f"(lambda sent: [actions.ACTIONS[{path!r}](sent), sent.get('answer')])({sent!r})")

    def queue(self, id="doc-survey", *args, repo="one"):
        return self.call("add", "--repo", repo, "--ready-made", id, *args)

    def own(self, id, text=None, /, **fields):
        folder = self.home / "ready-made"
        folder.mkdir(exist_ok=True)
        fields = {"name": "Mine", "type": "custom", "task": "Do it."} | fields
        (folder / f"{id}.toml").write_text(text or "".join(f"{k} = {json.dumps(v)}\n" for k, v in fields.items()))

    def file(self, id, folder="queue"):
        return (self.home / folder / f"{id}.toml").read_text()

    def where(self, id="doc-survey", repo="one"):
        made = self.ui("data.queue()['ready_made']")
        return next(m for m in made["all"] if m["id"] == id)["in"][repo]

    def done(self, id="doc-survey", *args, only_report=False, **options):
        """One that ran, with an open PR or only a report."""
        if only_report:
            (self.home / "files").write_text("{}")
        task = self.queue(id, *args)["queued"]
        result = self.call("run", task, **({} if only_report else {"PR": PR}), **options)
        (self.home / "files").unlink(missing_ok=True)
        if not only_report:
            self.prs({PR: [result["branch"], "OPEN", "main"]})
        return task, result

    def test_the_examples_are_listed_and_a_file_of_yours_wins(self):
        before = sorted(p.name for p in self.home.iterdir())
        said = self.call("ready-made")
        self.assertEqual(([m["id"] for m in said["ready_made"]], said["cannot_be_used"]), (EXAMPLES, []))
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), before)
        self.own("doc-survey", name="A survey of mine")
        said = self.call("ready-made")["ready_made"]
        self.assertEqual([(m["id"], m["name"]) for m in said], [("doc-survey", "A survey of mine"), ("dependency-check", "Dependency check"), ("stale-branches", "Stale branches")])
        self.assertIn('task = "Do it."', self.file(self.queue()["queued"]))

    def test_a_press_queues_it_and_its_run_keeps_where_it_came_from(self):
        self.own("look", 'name = "Look around"\ntype = "research"\ntask = """\nLook at $HOME and `this`.\nThen "that".\n"""\nsources = ["docs/a.md"]\n[orchestrator]\nmodel = "sonnet"\neffort = "low"\n')
        problem, id = self.press("look")
        day = f"{datetime.now().day}-{datetime.now():%b}".lower()
        self.assertEqual((problem, id), (None, f"one-look-around-{day}"))
        task, = self.ui("data.queue()")["tonight"]
        self.assertEqual((task["name"], task["task"], task["type"], task["led"], task["sources"], task["made_from"]),
                         (f"Look around {day.replace('-', ' ')}", 'Look at $HOME and `this`.\nThen "that".', "research", "Sonnet, low effort", ["docs/a.md"], "Look around"))
        self.assertIn('ready_made = "look"', self.file(id))
        self.work()
        self.assertEqual([e["ready_made"] for kind in ("claim", "result") for e in self.ledger(kind)], ["look"] * 2)

    def test_an_edit_keeps_where_it_came_from(self):
        id = self.queue()["queued"]
        self.assertEqual(self.call("edit", id, "--task", "Only the README.", "--effort", "low"), {"edited": id})
        self.assertIn('ready_made = "doc-survey"', self.file(id))
        self.assertIn("Only the README.", self.file(id))

    def test_one_that_was_cut_off_or_got_changes_keeps_where_it_came_from(self):
        id = self.queue()["queued"]
        p = self.start("run", id, FAKE="slow")
        self.wait_for("working")
        p.kill()
        p.communicate()
        self.wait_for(f"pid-{id}")
        (self.home / "report.json").write_text(json.dumps({"decisions": [{"what": "w", "why": "y", "other_way": "o", "size": "small", "if_you_disagree": "i"}]}))
        done = self.call("run", id, PR=PR)  # which first writes down how the other one ended
        self.assertEqual([(r["status"], r["ready_made"]) for r in self.ledger()], [("stopped", "doc-survey"), ("done", "doc-survey")])
        self.prs({PR: [done["branch"], "OPEN", "main"]})
        (self.home / "report.json").write_text(json.dumps({"asked": [{"decision": 1, "done": True, "now": "n", "why": ""}]}))
        self.ui(f"[decisions.decide({id!r}, {done['session']!r}, 1, 'change', 'Else'), decisions.send({id!r}, {done['session']!r}, {{'1': 'Else'}})] and None")
        self.assertEqual(self.where(), {"task": id})
        self.assertIn("is there for one already", self.queue())
        self.call("run", id, PR=PR)
        self.assertEqual(self.ledger()[-1]["round"], 1)
        self.assertEqual((self.ledger()[-1]["ready_made"], self.ui("history.last_results()")[id]["ready_made"]), ("doc-survey",) * 2)
        self.assertEqual(self.where(), {"task": id})

    def test_one_in_a_group_opens_the_group_and_keeps_where_it_came_from(self):
        id = self.queue()["queued"]
        self.add("one-b")
        group = self.call("group", "one-b", id)["grouped"]
        self.assertEqual(self.where(), {"task": group})
        self.assertIn("is there for one already", self.press()[0])
        section = {"status": "done", "built": "b", "changes": [], "commits": [], "left": [], "branch": "", "phases": [], "decisions": [], "file": "", "question": {"ask": "", "why": "", "recommend": ""}}
        (self.home / "report.json").write_text(json.dumps({"tasks": {"one-b": section, id: section}}))
        done = self.call("run", group, PR=PR)
        self.prs({PR: [done["branch"], "OPEN", "main"]})
        last = self.ui("history.last_results()")
        self.assertEqual((last[id]["ready_made"], last[group]["ready_mades"], "ready_made" in last["one-b"]), ("doc-survey", {id: "doc-survey"}, False))
        self.assertEqual(self.where(), {"task": group})
        self.assertIn("is there for one already", self.queue())
        self.prs({PR: [done["branch"], "CLOSED", "main"]})
        self.ui(f"data.check({group!r})")
        self.assertEqual(list(self.where()), ["last"])

    def test_one_that_was_cut_off_in_a_group_keeps_where_it_came_from(self):
        id = self.queue()["queued"]
        self.add("one-b")
        group = self.call("group", id, "one-b")["grouped"]
        p = self.start("run", group, FAKE="slow")
        self.wait_for("working")
        p.kill()
        p.communicate()
        self.work()
        self.assertEqual(self.ledger()[0]["ready_mades"], {id: "doc-survey"})

    def test_it_is_queued_also_when_it_has_to_wait(self):
        self.limit(unreviewed_per_repo=2)
        for n in (1, 2):
            self.add(f"one-{n}")
            self.call("run", f"one-{n}")
        self.assertEqual(self.press()[0], None)
        task, = self.ui("data.queue()")["waiting"]
        self.assertEqual(task["note"], "2 results in one wait for your review")

    def test_two_at_once_queue_one(self):
        code = f"import sys; sys.path[:0] = {PATHS}; import actions; print(actions.ACTIONS['/add']({{'ready_made': 'doc-survey', 'repo': 'one'}}))"
        both = [*(subprocess.Popen([sys.executable, "-c", code], env=self.env, stdout=subprocess.PIPE, text=True) for _ in range(3)), self.start("add", "--repo", "one", "--ready-made", "doc-survey")]
        for p in both:
            p.communicate()
        self.assertEqual(len(list((self.home / "queue").glob("*.toml"))), 1)

    def test_one_that_ends_during_a_press_is_not_queued_twice(self):
        """It writes its result and then moves its file, without the lock of a press."""
        id, _ = self.done()
        self.ui(f"(store.FINISHED / {id + '.toml'!r}).rename(store.QUEUE / {id + '.toml'!r}) and None")
        code = f"""import sys; sys.path[:0] = {PATHS}; import decisions, history, store, tasks
plain, over = store.events, []
store.events = lambda kind=None, **more: [e for e in plain(kind, **more) if over or e['type'] != 'result']
def then_it_ends(read):  # after the first of the two readings
    def reads(*args):
        found = read(*args)
        if not over:
            over.append(1)
            decisions.put_away({id!r})
        return found
    return reads
history.last_results, tasks.readymade.queued = then_it_ends(history.last_results), then_it_ends(tasks.readymade.queued)
try:
    print(tasks.add('one', ready_made='doc-survey'))
except store.Refused as err:
    print(err)"""
        self.assertIn("is there for one already", subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def test_a_press_keeps_what_git_last_said(self):
        self.add("one-a")
        self.ui("data.queue()")
        before = (self.home / "git.json").read_text()
        self.assertGreater(len(before), 10)
        self.press()
        self.assertEqual((self.home / "git.json").read_text(), before)

    def test_one_at_a_time_for_each_repo(self):
        self.limit(attempts=1)
        id = self.queue()["queued"]
        self.assertEqual((self.where(), self.where(repo="two")), ({"task": id}, {}))
        self.assertIn("is there for one already", self.queue())
        self.assertEqual(self.press(repo="two")[0], None)
        p = self.start("run", id, FAKE="wait")
        self.wait_for("working")
        self.assertEqual(self.where(), {"task": id})
        self.assertIn("is there for one already", self.queue())
        (self.home / "finish").touch()
        p.communicate()
        (self.home / "finish").unlink()
        self.ui(f"store.append({{'type': 'leave', 'task': {id!r}, 'session': 'x'}})")
        self.assertEqual(self.where(), {"task": id})  # its branch is there and isn't merged
        self.assertIn("waits for you", self.queue())
        stuck = self.queue("stale-branches")["queued"]
        self.call("run", stuck, FAKE="empty")
        self.assertEqual(self.where("stale-branches"), {"task": stuck})
        self.assertIn("is there for one already", self.queue("stale-branches"))
        self.call("remove", stuck)
        self.assertEqual(list(self.where("stale-branches")), ["last"])

    def test_it_queues_again_after_a_merge_a_close_and_got_it(self):
        self.remote("one")
        (self.home / "push").touch()
        (self.home / "files").write_text('{"x.txt": "x"}')
        id, _ = self.done()
        self.assertEqual(self.where(), {"task": id})
        self.ends(PR)
        self.assertIn("is there for one already", self.queue())  # as it was last seen
        self.ui(f"data.check({id!r})")
        at = datetime.fromisoformat(self.ledger()[-1]["at"]).timestamp() * 1000
        self.assertEqual(self.where(), {"last": at})
        again = self.queue()["queued"]
        self.assertEqual(again, f"{id}-2")
        self.assertRegex(self.ui("data.queue()")["tonight"][0]["name"], r"^Doc survey \d+ \w+ 2$")
        self.call("remove", again)
        (self.home / "files").write_text('{"y.txt": "y"}')
        closed, _ = self.done()
        self.ends(PR, "CLOSED")
        self.ui(f"data.check({closed!r})")
        self.assertIn("queued", self.queue())
        other, _ = self.done("stale-branches", only_report=True)
        self.assertEqual(self.where("stale-branches"), {"task": other})
        self.assertIn("is there for one already", self.queue("stale-branches"))
        self.assertEqual(self.press(path="/leave", task=other)[0], None)
        self.assertEqual(list(self.where("stale-branches")), ["last"])
        self.assertIn("queued", self.queue("stale-branches"))

    def test_undo_takes_it_back_until_it_started(self):
        _, id = self.press()
        self.assertEqual(self.press(path="/undo", task=id), [None, None])
        self.assertEqual((self.ui("data.queue()['tonight']"), self.where()), ([], {}))
        _, id = self.press()
        p = self.start("run", id, FAKE="steps")
        self.wait_for("working")
        self.assertEqual(self.press(path="/undo", task=id)[0], "It has started, so it can't be taken back.")
        self.press(path="/pause", task=id, on=True)
        p.communicate()
        self.assertEqual((self.ledger()[-1]["status"], self.ledger()[-1]["ready_made"]), ("paused", "doc-survey"))
        self.assertIn("It has started", self.press(path="/undo", task=id)[0])  # "Remove" would give up what it did
        self.assertEqual(self.where(), {"task": id})

    def test_a_file_that_breaks_a_rule_cannot_be_used_and_the_others_can(self):
        for name, fields, want in (("a-build", {"type": "build"}, "a build needs a spec"), ("a-review", {"type": "review"}, "a review needs a PR"), ("a-field", {"repos": ["one"]}, "unknown field: repos"),
                                   ("a-text", {"task": " \n"}, "task must be text"), ("a-type", {"type": ["custom"]}, "type must be one of"), ("a-name", {"name": "x" * 41}, "at most 40"), ("a-sign", {"name": "!?"}, "name needs"),
                                   ("a-gives", {"gives": "x" * 61}, "at most 60"), ("a-source", {"sources": "docs/a.md"}, "sources must be a list"), ("a-repo", {"repo": "one"}, "unknown field: repo")):
            self.own(name, **fields)
            with self.subTest(name):
                self.assertIn(want, {b["id"]: b["problem"] for b in self.call("ready-made")["cannot_be_used"]}[name])
                self.assertIn("can't be used", self.queue(name))
                self.assertIn("can't be used", self.press(name)[0])
        self.own("a-half", 'name = "x')
        self.own("a-below", 'name = "x"\ntype = "custom"\ntask = "x"\n[orchestrator]\neffort = "low"\nsources = ["docs/a.md"]\n')
        self.own("a-model", 'name = "x"\ntype = "custom"\ntask = "x"\n[orchestrator]\nmodel = "gpt"\n')
        made = self.ui("data.queue()['ready_made']")
        problems = {b["id"]: b["problem"] for b in made["broken"]}
        self.assertEqual(len(problems), 13)
        for name, want in (("a-half", "can't read the file"), ("a-below", "unknown field in orchestrator: sources"), ("a-model", "unknown model gpt")):
            self.assertIn(want, problems[name])
        self.assertEqual([m["id"] for m in made["all"]], EXAMPLES)
        self.assertFalse((self.home / "queue").exists())
        self.assertIn("queued", self.queue())

    def test_only_a_name_in_the_list_is_taken(self):
        self.own("x")
        (self.home / "ready-made/x.toml").rename(self.home / "x.toml")
        for name in ("../x", "x", "", "doc-survey.toml", "ready-made/doc-survey"):
            self.assertIn("there is no ready-made task called", self.queue(name))
            self.assertIn("There is no ready-made task called", self.press(name)[0])
        self.assertFalse((self.home / "queue").exists())

    def test_what_comes_from_its_file_cannot_be_given(self):
        for option, value in (("--id", "x"), ("--type", "custom"), ("--task", "x"), ("--source", "docs/a.md")):
            self.assertIn(f"leave out {option}", self.queue("doc-survey", option, value))
        self.assertIn("with --id", self.call("add", "--repo", "one", "--type", "custom", "--task", "x"))
        self.assertFalse((self.home / "queue").exists())
        self.add("one-first")
        said = self.queue("stale-branches", "--after", "one-first", "--stack", "--effort", "low")
        self.assertEqual((said["model"], said["effort"], said["stack"]), ("sonnet", "low", True))

    def test_a_long_name_is_cut_and_not_its_day(self):
        name, repo = "A name of forty characters, which is long", "a-repo-with-a-name-that-is-rather-long"
        self.repo(repo)
        self.config["repos"].append({"name": repo})
        self.save_config()
        self.own("long", name=name[:40])
        self.own("other", name=name[:39])
        day = f"{datetime.now().day}-{datetime.now():%b}".lower()
        first, second = (self.queue(id, repo=repo)["queued"] for id in ("long", "other"))
        self.assertTrue(first.startswith(f"{repo}-a-name") and first.endswith(f"-{day}"), first)
        self.assertEqual(second, f"{first}-2")
        self.assertLessEqual(len(first), 60)

    def test_what_the_repo_does_not_allow_is_refused(self):
        self.own("strong", 'name = "x"\ntype = "custom"\ntask = "x"\n[orchestrator]\nmodel = "fable"\n')
        self.own("lost", sources=["docs/none.md"])
        self.assertIn("does not let fable implement", self.press("strong", "two")[0])
        self.assertIn("No such file in one: docs/none.md", self.press("lost")[0])
        self.assertIn("is not in config.json", self.press(repo="three")[0])
        self.assertEqual(list((self.home / "queue").glob("*.toml")) if (self.home / "queue").exists() else [], [])

    def test_each_example_follows_the_rules(self):
        files = sorted((ROOT / "ready-made").glob("*.toml"))
        self.assertEqual([f.stem for f in files], EXAMPLES)
        for file in files:
            self.assertTrue(re.search(r'(?m)^gives = "', file.read_text()), file.stem)
        self.assertEqual(self.ui("[m['problem'] for m in readymade.every().values()]"), [None] * 3)

    # The screen that changes them

    def change(self, do, id=None, **sent):
        """Why the page's press was refused, or None."""
        return self.ui(f"actions.ACTIONS['/ready-made']({sent | {'do': do} | ({} if id is None else {'id': id})!r})")

    def form(self, id=None, **typed):
        """What the form sends, with what is typed in it. With an `id` it is filled in from that one."""
        found = next(m for m in self.ui("data.queue()['ready_made']")["all"] if m["id"] == id) if id else {"name": "", "gives": "", "type": "custom", "task": "Do it.", "sources": "", "model": "", "effort": ""}
        return {k: v for k, v in found.items() if k not in ("id", "in")} | typed

    def save(self, id=None, **typed):
        return self.change("save", id, **self.form(id, **typed))

    def mine(self, folder="ready-made"):
        return sorted(p.stem for p in (self.home / folder).glob("*.toml"))

    def names(self):
        """In the list, for the panel and for the command, which are the same."""
        listed = [m["id"] for m in self.call("ready-made")["ready_made"]]
        self.assertEqual(sorted(m["id"] for m in self.ui("data.queue()['ready_made']")["all"]), sorted(listed))
        return sorted(listed)

    def test_an_example_that_is_edited_becomes_yours(self):
        example = (ROOT / "ready-made/doc-survey.toml").read_bytes()
        id, _ = self.done(only_report=True)
        self.press(path="/leave", task=id)
        last = self.where()
        self.assertEqual(list(last), ["last"])
        self.assertIsNone(self.save("doc-survey"))
        self.assertEqual(self.mine(), [])  # nothing was changed, so it goes on following updates
        text = 'Look at `a\\b` and """this""".\n\n  Then\t"that\\'
        self.assertIsNone(self.save("doc-survey", name="A survey", task=text + "\n", sources="docs/a.md\n\n https://a.b/c \n", model="sonnet", effort=""))
        self.assertEqual((self.mine(), (ROOT / "ready-made/doc-survey.toml").read_bytes()), (["doc-survey"], example))
        now = self.form("doc-survey")
        self.assertEqual([now[k] for k in ("name", "gives", "type", "task", "sources", "model", "effort")],
                         ["A survey", "One PR that corrects the docs", "custom", text, "docs/a.md\nhttps://a.b/c", "sonnet", ""])
        self.assertEqual(self.where(), last)
        self.assertIsNone(self.save("doc-survey", sources=""))
        self.press()
        task, = self.ui("data.queue()")["tonight"]
        self.assertEqual((task["task"], task["led"].split(",")[0]), (text, "Sonnet"))

    def test_a_new_one_never_takes_a_name_that_is_there(self):
        self.change("remove", "stale-branches")
        for name in ("New", "Doc survey", "Stale branches", "Doc survey"):
            self.assertIsNone(self.save(name=name))
        self.assertEqual(self.mine(), ["doc-survey-2", "doc-survey-3", "new-2", "stale-branches-2"])
        for typed, want in (({"name": "!?"}, "Name needs a letter"), ({"name": "x" * 41}, "at most 40"), ({"name": "x", "task": " \n"}, "The text is empty"),
                            ({"name": "x", "type": "build"}, "A build needs a spec"), ({"name": "x", "model": "gpt"}, "Unknown model")):
            self.assertIn(want, self.save(**typed))
        self.assertEqual(len(self.mine()), 4)

    def test_a_file_called_new_has_to_get_another_name(self):
        self.own("new")
        self.assertIn("another name than new.toml", self.call("ready-made")["cannot_be_used"][0]["problem"])

    def test_a_removed_example_is_nowhere_until_it_is_put_back(self):
        self.assertIsNone(self.change("remove", "doc-survey"))
        self.assertEqual((self.names(), self.ui("data.queue()['ready_made']['removed']")), (["dependency-check", "stale-branches"], 1))
        self.assertIn("there is no ready-made task called", self.queue())
        self.assertIsNone(self.change("put back"))
        self.assertEqual((self.names(), self.mine(), self.mine("ready-made/removed"), self.ui("data.queue()['ready_made']['removed']")), (EXAMPLES, [], [], 0))
        self.save("doc-survey", task="Mine.")
        self.own("look")
        for id in ("doc-survey", "look"):
            self.assertIsNone(self.change("remove", id))
        self.assertEqual((self.mine(), self.names()), ([], ["dependency-check", "stale-branches"]))
        self.assertIsNone(self.change("put back"))
        self.assertEqual((self.form("doc-survey")["task"], self.mine(), self.mine("ready-made/removed")), ("Mine.", ["doc-survey"], ["look"]))

    def test_nothing_that_was_removed_is_overwritten(self):
        self.own("look", task="First.")
        self.change("remove", "look")
        for n in range(3):  # the same second, or nearly
            self.own("look", task=f"Again {n}.")
            self.assertIsNone(self.change("remove", "look"))
        self.assertEqual(len(self.mine("ready-made/removed")), 4)
        kept = "".join(p.read_text() for p in (self.home / "ready-made/removed").glob("*.toml"))
        for text in ("First.", "Again 0.", "Again 1.", "Again 2."):
            self.assertIn(text, kept)
        self.assertIn("Again 2.", (self.home / "ready-made/removed/look.toml").read_text())
        # One of yours by hand counts again while the removed one stays where it is.
        self.change("remove", "doc-survey")
        self.own("doc-survey", task="By hand.")
        self.assertIn("doc-survey", self.names())
        self.assertIsNone(self.change("put back"))
        self.assertEqual(self.form("doc-survey")["task"], "By hand.")
        self.assertIn("doc-survey", self.mine("ready-made/removed"))

    def test_a_name_that_differs_only_in_case_is_the_same_file(self):
        self.change("remove", "doc-survey")
        (self.home / "ready-made/removed/doc-survey.toml").write_text('name = "Kept"\ntype = "custom"\ntask = "Kept."\n')
        self.own("Doc-Survey", task="By hand.")
        self.assertIsNone(self.change("put back"))
        self.assertEqual(self.names(), ["Doc-Survey", "dependency-check", "stale-branches"])
        self.assertEqual((self.form("Doc-Survey")["task"], self.mine("ready-made/removed")), ("By hand.", ["doc-survey"]))
        (self.home / "ready-made/removed/doc-survey.toml").unlink()
        self.assertEqual(self.names(), ["Doc-Survey", "dependency-check", "stale-branches"])
        self.assertIsNone(self.change("remove", "Doc-Survey"))
        self.assertEqual(self.names(), ["dependency-check", "stale-branches"])
        self.assertIsNone(self.change("put back"))
        self.assertEqual((self.mine(), self.form("Doc-Survey")["task"]), (["Doc-Survey"], "By hand."))

    def test_a_file_that_changed_meanwhile_is_not_overwritten(self):
        typed = self.form("doc-survey", task="Typed.")
        self.own("doc-survey", task="Elsewhere.")
        before = (self.home / "ready-made/doc-survey.toml").read_text()
        self.assertIn("This file was changed elsewhere", self.change("save", "doc-survey", **typed))
        self.assertEqual((self.home / "ready-made/doc-survey.toml").read_text(), before)
        self.own("doc-survey", type="build")
        self.assertIn("This file was changed elsewhere", self.change("save", "doc-survey", **typed))
        self.change("remove", "doc-survey")
        self.assertIn("was removed elsewhere", self.change("save", "doc-survey", **typed))
        self.assertEqual(self.mine(), [])

    def test_only_a_name_in_the_list_is_changed_or_opened(self):
        opener = self.dir / "bin/open"
        opener.write_text(f'#!/bin/sh\necho "$@" >> {self.home}/opened\n')
        opener.chmod(0o755)
        self.own("x")
        outside = self.home / "x.toml"
        (self.home / "ready-made/x.toml").rename(outside)
        before = outside.read_text()
        for id in ("../x", str(outside.with_suffix("")), "removed/../../x", "x", "doc-survey.toml", ""):
            sent = self.form("doc-survey", task="Else.")
            for do, more in (("save", sent), ("remove", {}), ("open", {})):
                with self.subTest(f"{do} {id}"):
                    self.assertTrue(self.change(do, id, **more))
        self.assertEqual((outside.read_text(), self.mine(), (self.home / "ready-made/removed").exists(), (self.home / "opened").exists()), (before, [], False, False))
        self.own("a-half", 'name = "x')
        self.assertIsNone(self.change("open", "a-half"))
        self.assertEqual((self.home / "opened").read_text().split(), ["-t", str(self.home / "ready-made/a-half.toml")])
