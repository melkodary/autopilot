"""The specs and research on main that nobody built yet: how they are read, what state each is in, and going on with one."""
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from base import PATHS
from test_onward import Landed

HEAD = f"import sys, json, time; sys.path[:0] = {PATHS}; import actions, data, ideas, store\n"
# Asks as the page does, until the reading is done.
LOOK = """def look():
    while (found := ideas.answer(store.load_config()))["reading"]:
        time.sleep(0.05)
    return found
"""
SPEC = "docs/specs/s.md"


def spec(status, title="A title"):
    return f"# {title}\n\n**Status:** {status}\n\n## More\n"


class Ideas(Landed):
    def python(self, code):
        out = subprocess.run([sys.executable, "-c", f"{HEAD}{LOOK}{code}"], env=self.env, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def look(self, again=True):
        """What the page shows. Each call is a new program, so with `again` it reads the repos first."""
        if again:
            (self.home / "ideas.json").unlink(missing_ok=True)
        return self.python("print(json.dumps(look()))")

    def listed(self, again=True):
        """{file: its state, or "later" if it is put off}"""
        return {i["file"]: "later" if i.get("until") else i["state"] for i in self.look(again)["ideas"]}

    def one(self, file=SPEC, again=True):
        return next(i for i in self.look(again)["ideas"] if i["file"] == file)

    def act(self, name, **sent):
        """(why it was refused, its answer)"""
        return self.python(f"sent = {dict(repo='one') | sent!r}\nlook()\nprint(json.dumps([actions.ACTIONS[{name!r}](sent), sent.get('answer')]))")

    def test_the_status_line_says_what_state_a_spec_is_in(self):
        states = {"approved, not built": "build", "draft, not approved and not built": "approve", "**Draft** of 1 January": "approve", "Not approved yet": "approve",
                  "Phases 1 and 2 were built. Phase 3 is not built.": "build", "built on 31 December": "built", "NOT BUILT": "build", "it isn't built yet": "build",
                  "chosen by the owner.\nNot built\nyet. Open the mockups.": "build", "phase 1 is built. Phases 2\nand 3 are not. Open it.": "build",
                  "phase 1 is built. The phases are not equal.": "built", "built.\n\nThe draft was not built on that.": "built", "built.\nReplaces: the draft": "built", "Nothing of it is built yet": "build", "unbuilt": "build"}
        self.write("one", {f"docs/specs/{n}.md": spec(text) for n, text in enumerate(states)} | {
            "docs/specs/plain.md": "# Plain\n\nstatus: not built\n", "docs/specs/front.md": "---\nstatus: built\ndraft: false\n---\n# F\n", "docs/specs/late.md": "# Late\n" + "\n" * 14 + "**Status:** built\n",
            "docs/specs/mockups/a.md": spec("not built"), "docs/specs/a.html": "x", "docs/other.md": spec("not built")})
        found = self.listed()
        self.assertEqual([found.pop(f"docs/specs/{n}.md") for n in range(len(states))], list(states.values()))
        self.assertEqual(found, {"docs/specs/plain.md": "build", "docs/specs/front.md": "built", "docs/specs/late.md": "build"})

    def test_a_row_has_a_title_a_line_and_an_age(self):
        self.write("one", {"docs/specs/2026-12-01-no-title-design.md": "Only **words** and [a link](x). More.\n"}, 3)
        self.write("one", {SPEC: spec("approved, [not](x) `built`.\nGo on.", "The `title`")}, 12)
        self.write("one", {"docs/research/r.md": "# R\n\n## Under\n\nIt found\none thing. And another.\n"})
        found = {i["file"]: i for i in self.look()["ideas"]}
        self.assertEqual({i["name"]: i["line"] for i in found.values()}, {"No title": "Only words and a link.", "The title": "Approved, not built. Go on.", "R": "It found one thing."})
        days = [(datetime.now().timestamp() * 1000 - found[f]["at"]) // 864e5 for f in (SPEC, "docs/specs/2026-12-01-no-title-design.md", "docs/research/r.md")]
        self.assertEqual(days, [12, 3, 0])
        self.assertEqual(found[SPEC]["url"], f"https://github.com/o/one/blob/main/{SPEC}")
        self.write("one", {SPEC: spec("built"), "docs/research/r.md": None})
        self.assertEqual(self.listed(), {SPEC: "built", "docs/specs/2026-12-01-no-title-design.md": "build"})

    def test_build_this_queues_one_build_and_it_is_on_its_way(self):
        self.write("one", {"docs/specs/2026-12-01-lists-design.md": spec("approved, not built")})
        file = "docs/specs/2026-12-01-lists-design.md"
        self.assertEqual(self.one(file)["state"], "build")
        self.assertEqual(self.act("/build-idea", file=file), [None, "one-lists-build"])
        text = self.file("one-lists-build")
        for part in ('type = "build"', f'sources = ["{file}"]', 'task = "Build this spec."', 'model = "opus"', 'effort = "high"'):
            self.assertIn(part, text)
        entry = self.one(file)
        self.assertEqual((entry["state"], entry["tasks"]), ("way", [{"id": "one-lists-build", "type": "build", "merged": False}]))
        self.assertRegex(self.act("/build-idea", file=file)[0], "on its way already, in one-lists-build")
        self.assertRegex(self.act("/build-idea", file="docs/specs/none.md")[0], "isn't on main")
        self.assertRegex(self.act("/build-idea", file=file, repo="other")[0], "isn't on main")
        self.assertEqual(set(self.states()), {"one-lists-build"})
        self.call("remove", "one-lists-build")
        self.assertEqual(self.one(file)["state"], "build")

    def test_building_a_draft_says_that_the_owner_approved_it(self):
        self.write("one", {SPEC: spec("draft, not built"), "docs/research/r.md": "# R\n\nWords.\n"})
        self.assertEqual(self.act("/build-idea", file=SPEC), [None, "one-s-build"])
        today = datetime.now()
        self.assertIn(f"The owner approved this draft on {today.day} {today:%B %Y}", self.file("one-s-build"))
        self.assertEqual(self.act("/build-idea", file="docs/research/r.md"), [None, "one-r-spec"])
        text = self.file("one-r-spec")
        self.assertIn('type = "spec"', text)
        self.assertNotIn("approved", text)

    def test_not_now_hides_it_for_14_days_and_leave_it_for_good(self):
        self.write("one", {SPEC: spec("not built")})
        self.assertEqual(self.act("/idea", file=SPEC, how="later"), [None, None])
        entry = self.one()
        self.assertAlmostEqual((entry["until"] - entry["off"]) / 864e5, 14, places=3)
        ledger = self.home / "ledger.jsonl"
        past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(timespec="seconds")
        kept = ledger.read_text()
        ledger.write_text(re.sub(r'"until": "[^"]+"', f'"until": "{past}"', kept))
        self.assertEqual(self.listed(), {SPEC: "build"})
        ledger.write_text(kept)
        self.assertEqual(self.listed(), {SPEC: "later"})
        for how, state in (("back", "build"), ("left", "left"), ("back", "build")):
            self.act("/idea", file=SPEC, how=how)
            self.assertEqual(self.listed(), {SPEC: state})
        self.act("/idea", file=SPEC, how="left")
        self.assertRegex(self.act("/build-idea", file=SPEC)[0], "built or left")

    def test_the_queue_counts_where_no_status_line_does(self):
        self.write("one", {SPEC: "# S\n\nWords.\n", "docs/specs/more.md": spec("phase 2 is not built"), "docs/research/r.md": "# R\n\nWords.\n"})
        self.assertEqual(self.listed(), {SPEC: "build", "docs/specs/more.md": "build", "docs/research/r.md": "spec"})
        for id, kind, source in (("one-a", "build", SPEC), ("one-b", "build", "docs/specs/more.md"), ("one-c", "spec", "docs/research/r.md")):
            self.add(id, type=kind, source=source)
            self.done(id, file="", run=id)
        self.assertEqual(set(self.listed().values()), {"way"})  # their results wait for the owner
        for id in ("one-a", "one-b", "one-c"):
            self.became(id)
            self.queue(id)
        self.assertEqual(self.listed(), {SPEC: "built", "docs/specs/more.md": "build", "docs/research/r.md": "built"})

    def test_a_build_merged_after_the_reading_is_not_offered_again(self):
        self.write("one", {SPEC: spec("not built")})
        self.add("one-a", type="build", source=SPEC)
        self.done("one-a", file="", run="one-a")
        self.look()
        self.became("one-a")
        prs = json.loads((self.home / "prs.json").read_text())
        prs[self.pulls["one-a"]][4] = (datetime.now(timezone.utc) + timedelta(seconds=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.prs(prs)
        self.queue("one-a")
        entry, = self.python("print(json.dumps(ideas.answer(store.load_config())))")["ideas"]
        self.assertEqual((entry["state"], entry["tasks"]), ("way", [{"id": "one-a", "type": "build", "merged": True}]))

    def test_a_merged_result_is_listed_once_and_shares_what_is_left(self):
        self.merged("one-s", phases=("Phase 1.", "Phase 2."))
        entry, = self.look()["ideas"]
        self.assertEqual((entry["state"], entry["step"], entry["from"]), ("build", "one-s", {"id": "one-s", "name": "S"}))
        self.assertRegex(self.act("/build-idea", file=SPEC)[0], "was merged, so its phases")
        self.assertIsNone(self.ui("actions.leave('one-s')"))
        self.assertEqual((self.listed(), self.offered()), ({SPEC: "left"}, []))
        self.act("/idea", file=SPEC, how="back")
        self.assertEqual((self.listed(), self.offered()), ({SPEC: "build"}, ["one-s"]))
        self.assertIsNone(self.ui("actions.leave('one-s')"))
        self.assertEqual((self.listed(), self.offered()), ({SPEC: "left"}, []))
        self.act("/idea", file=SPEC, how="back")
        self.press("one-s", phases=(1, 2))
        entry, = self.look()["ideas"]
        self.assertEqual((entry["state"], entry["step"], len(entry["tasks"])), ("way", None, 2))

    def test_a_merge_on_github_is_seen_before_its_build_is_queued(self):
        self.done("one-s", phases=("Phase 1.", "Phase 2."))
        self.became("one-s")  # and nobody opened it since
        self.assertRegex(self.act("/build-idea", file=SPEC)[0], "was merged, so its phases")
        self.assertEqual((self.states(), self.one()["step"]), ({}, "one-s"))

    def test_it_waits_while_changes_are_made_to_it(self):
        self.done("one-s")
        self.decide("one-s", 1)
        self.assertIsNone(self.ui(f"actions.send({dict(task='one-s', session=self.sessions['one-s'], asked={'1': 'Mine'}, now=False)!r})"))
        self.became("one-s")
        self.queue("one-s")
        entry = self.one()
        self.assertEqual((entry["state"], entry["tasks"][0]["id"]), ("way", "one-s"))
        self.assertRegex(self.act("/build-idea", file=SPEC)[0], "on its way already")

    def test_a_file_that_left_main_since_is_not_queued(self):
        self.write("one", {SPEC: spec("not built")})
        self.look()
        self.write("one", {SPEC: None})
        self.assertRegex(self.act("/build-idea", file=SPEC)[0], "isn't on main any more")
        self.assertEqual(self.states(), {})

    def test_what_was_left_before_it_was_written_anew_is_an_idea_again(self):
        self.write("one", {SPEC: spec("not built")})
        self.act("/idea", file=SPEC, how="left")
        ledger = self.home / "ledger.jsonl"
        ledger.write_text(re.sub(r'"at": "20\d\d', '"at": "2020', ledger.read_text()))
        self.merged("one-s")
        self.assertEqual(self.listed(), {SPEC: "build"})
        self.git("one", "pull", "-q", "origin", "main")
        self.assertEqual(self.press("one-s"), [None, "one-s-build"])
        self.assertEqual(self.listed(), {SPEC: "way"})

    def test_a_report_is_put_away_also_when_its_file_was_left(self):
        self.write("one", {SPEC: spec("not built")})
        (self.home / "files").write_text("{}")
        (self.home / "report.json").write_text(json.dumps({"file": SPEC}))
        self.add("one-look", source=None)
        self.call("run", "one-look")
        self.act("/idea", file=SPEC, how="left")
        for _ in range(2):
            self.assertIsNone(self.ui("actions.leave('one-look')"))
        self.assertEqual(len(self.ledger("leave")), 1)

    def test_without_a_remote_a_merged_build_is_not_offered_again(self):
        self.write("two", {"docs/specs/t.md": "# T\n\n**Status:** not built\n"})
        (self.home / "push").unlink()
        self.add("two-t", repo="two", type="build", source="docs/specs/t.md")
        (self.home / "report.json").write_text(json.dumps({"changes": ["c"]}))
        branch = self.call("run", "two-t")["branch"]
        file = "docs/specs/t.md"
        self.assertEqual(self.one(file)["state"], "way")
        self.git("two", "merge", "-q", "--no-edit", branch)
        entry, = self.python("print(json.dumps(ideas.answer(store.load_config())))")["ideas"]
        self.assertEqual((entry["state"], entry["tasks"][0]["merged"]), ("way", True))

    def test_files_show_without_an_age_when_github_does_not_give_it(self):
        self.write("one", {SPEC: spec("not built"), "docs/specs/caf\u00e9 \"x\".md": spec("not built")})
        (self.home / "github.json").write_text('{"no-dates": 1}')
        found = self.look()
        self.assertEqual(([i["at"] for i in found["ideas"]], found["repos"][0]["failed"]), ([None, None], False))

    def test_a_repo_that_cannot_be_read_shows_its_last_reading(self):
        self.write("one", {SPEC: spec("not built")})
        self.write("two", {"docs/specs/t.md": spec("not built")})  # it has no remote, so git is asked
        before = self.look()
        self.assertEqual([(r["name"], r["failed"]) for r in before["repos"]], [("one", False), ("two", False)])
        (self.home / "github.json").write_text(json.dumps({"down": ["one"]}))
        kept = json.loads((self.home / "ideas.json").read_text())
        kept["one"]["at"] -= 3600_000
        kept["two"]["at"] -= 3600_000
        (self.home / "ideas.json").write_text(json.dumps(kept))
        self.write("two", {"docs/specs/u.md": spec("not built")})
        found = self.look(again=False)
        self.assertEqual({i["file"] for i in found["ideas"]}, {SPEC, "docs/specs/t.md", "docs/specs/u.md"})
        one, two = found["repos"]
        self.assertEqual((one["failed"], one["at"], two["failed"]), (True, kept["one"]["at"], False))
        self.assertGreater(two["at"], kept["two"]["at"])
        self.assertIsNone(next(i["url"] for i in found["ideas"] if i["repo"] == "two"))

    def test_the_repos_are_read_once_in_ten_minutes_and_in_the_background(self):
        self.write("one", {SPEC: spec("not built")})
        first = self.python("print(json.dumps(ideas.answer(store.load_config())))")
        self.assertEqual((first["ideas"], first["reading"], first["repos"][0]["at"]), ([], True, None))
        (self.home / "asked-github").unlink(missing_ok=True)
        self.look()
        self.assertEqual((self.home / "asked-github").read_text(), "one\none\n")  # the files, and when they were changed
        self.look(again=False)
        self.assertEqual((self.home / "asked-github").read_text(), "one\none\n")

    def test_a_repo_can_name_its_own_folders(self):
        self.config["repos"][0] |= {"specs": ["docs/design/", "docs/plans"], "research": "docs/notes"}
        self.save_config()
        self.write("one", {"docs/design/a.md": spec("not built"), "docs/plans/b.md": spec("not built"), "docs/notes/c.md": "# C\n", SPEC: spec("not built")})
        found = self.look()
        self.assertEqual({i["file"]: i["type"] for i in found["ideas"]}, {"docs/design/a.md": "spec", "docs/plans/b.md": "spec", "docs/notes/c.md": "research"})
        self.assertEqual(found["repos"][0]["folders"], ["docs/design/", "docs/plans/", "docs/notes/"])
