"""The sessions that are open in the owner's repos: what Claude Code says of them, what is kept and what the page is told."""
import json
import subprocess
import sys
import time

from base import PATHS
from test_always import Watching


def id_of(n):
    return f"00000000-0000-4000-8000-{n:012}"


class Listed(Watching):
    """With a list of open sessions that a test makes up."""

    def setUp(self):
        super().setUp()
        self.env["AUTOPILOT_SESSIONS"] = "0.2"

    def python(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import agent, data; {code}"
        return subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).strip()

    def opened(self, *entries):
        """What Claude Code lists, in one step, as `watch` may be reading it. An entry has a folder under the repos' root, or a whole path."""
        listed = [{"cwd": str(self.root / e.pop("at", "one")), "sessionId": id_of(n), "startedAt": 1e12 + n, "kind": "interactive", "pid": n} | e for n, e in enumerate(entries)]
        self.prints(json.dumps(listed))

    def prints(self, text):
        draft = self.home / "agents.next"
        draft.write_text(text)
        draft.replace(self.home / "agents.json")

    def page(self):
        return json.loads(self.python("print(json.dumps(data.answers['/sessions'].get()))"))

    def look(self, patience=20):
        """What the page is told after one look."""
        return json.loads(self.python(f"import claude, sessions; claude.PATIENCE = {patience}; sessions.look(); print(json.dumps(data.answers['/sessions'].get()))"))

    def kept(self):
        return json.loads((self.home / "sessions.json").read_text())


class Sessions(Listed):
    def test_only_those_in_the_repos_are_listed_and_the_others_are_counted(self):
        for name in ("one/.claude/worktrees/x", "one-more", "two/deep"):
            (self.root / name).mkdir(parents=True)
        (self.dir / "link").symlink_to(self.root / "two")
        self.opened({"name": "A"}, {"at": "one/.claude/worktrees/x", "name": "B"}, {"at": "one-more", "name": "Secret 1"}, {"at": self.dir / "secret", "name": "Secret 2"},
                    {"at": self.dir / "link/deep", "name": "C"}, {"at": "two/gone", "name": "D"})
        said = self.look()
        self.assertEqual([(s["name"], s["repo"]) for s in said["sessions"]], [("D", "two"), ("C", "two"), ("B", "one"), ("A", "one")])
        self.assertEqual((said["others"], said["unread"], said["failed"]), (2, 0, None))
        text = (self.home / "sessions.json").read_text()
        for private in ("ecret", "one-more"):
            self.assertNotIn(private, text)

    def test_each_state_and_the_order(self):
        self.opened({"status": "busy"}, {"status": "waiting"}, {"status": "idle"}, {"state": "blocked", "status": "idle"}, {"state": "working"}, {"status": "napping"}, {}, {"status": ["busy"]}, {"state": "done"})
        self.assertEqual([(int(s["id"][-2:]), s["state"]) for s in self.look()["sessions"]], [
            (3, "Waits for you"), (1, "Waits for you"), (4, "Working"), (0, "Working"), (8, "Idle"), (7, "Open"), (6, "Open"), (5, "Open"), (2, "Idle")])

    def test_what_is_missing_or_odd(self):
        self.opened({"name": "  "}, {"name": "No folder", "cwd": None}, {"name": "Odd", "sessionId": "../x", "startedAt": "yesterday"}, {"name": "Relative", "cwd": "one"}, {"name": 7, "sessionId": None})
        said = self.look()
        self.assertEqual([(s["id"], s["name"], s["since"], s["folder"]) for s in said["sessions"]], [(None, "", 1e12 + 4, "one"), (id_of(0), "", 1e12, "one"), (None, "Odd", None, "one")])
        self.assertEqual(said["unread"], 2)
        self.prints('[7, {"cwd": "/", "startedAt": NaN}]')
        said = self.look()
        self.assertEqual((said["sessions"], said["others"], said["unread"]), ([], 1, 1))
        self.prints("[]")
        said = self.look()
        self.assertEqual((said["sessions"], said["others"], said["failed"], said["at"] > 0), ([], 0, None, True))

    def test_reading_the_usage_is_not_listed(self):
        self.opened({"name": "autopilot: usage"}, {"name": "autopilot: usage", "at": self.dir}, {"name": "mine"})
        said = self.look()
        self.assertEqual(([s["name"] for s in said["sessions"]], said["others"], said["unread"]), (["mine"], 0, 0))
        self.opened({"name": "autopilot: one-task"}, {"name": "autopilot: usage too", "at": self.dir})  # such as a copy of a worker's that the owner opened
        said = self.look()
        self.assertEqual(([(s["name"], s["task"]) for s in said["sessions"]], said["others"]), ([("autopilot: one-task", None)], 1))
        self.python("import datetime; agent.of().usage(datetime.datetime.now().astimezone())")
        args = json.loads((self.home / "usage-args").read_text())
        self.assertEqual(args[args.index("--name") + 1], "autopilot: usage")

    def test_autopilots_own_are_marked(self):
        self.add("one-task")
        self.work()
        session = self.ledger("claim")[0]["session"]
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "copy", "task": "one-task", "session": session, "copy": id_of(50), "at": "2026-01-01T00:00:00+00:00"}) + "\n")
        self.opened({"sessionId": session, "name": "autopilot: one-task"}, {"sessionId": id_of(50), "name": "autopilot: a question"}, {"sessionId": id_of(51), "name": "Mine"}, {"name": "Later"})
        self.assertEqual([(s["name"], s["task"]) for s in self.look()["sessions"]], [("Later", None), ("Mine", None), ("A question about Task", "one-task"), ("Task", "one-task")])
        with (self.home / "ledger.jsonl").open("a") as f:  # a task that starts after the last look
            f.write(json.dumps({"type": "claim", "task": "one-new", "repo": "one", "session": id_of(3), "run": "n", "at": "2026-01-01T00:00:00+00:00"}) + "\n")
        self.assertEqual([(s["name"], s["task"]) for s in self.page()["sessions"]][0], ("Later", "one-new"))

    def test_a_question_to_a_group_is_called_after_what_it_is_about(self):
        group = {"one-dark": "1", "one-menu": "1"}
        events = [{"type": "claim", "task": "one-group-dark", "repo": "one", "session": id_of(0), "run": "n", "group": group},
                  {"type": "copy", "task": "one-group-dark", "session": id_of(0), "copy": id_of(1)}, {"type": "copy", "task": "one-menu", "session": id_of(0), "copy": id_of(2)}]
        with (self.home / "ledger.jsonl").open("a") as f:
            f.writelines(json.dumps(e | {"at": "2026-01-01T00:00:00+00:00"}) + "\n" for e in events)
        self.opened(*({"name": f"autopilot: {name}"} for name in ("one-group-dark", "a question", "a question")))
        one, whole, run = (s["name"] for s in self.look()["sessions"])
        self.assertEqual((one, whole), ("A question about Menu", f"A question about {run}"))
        self.assertTrue(run.startswith("Dark"), run)

    def test_a_folder_in_other_capitals_is_the_same_one(self):
        if not (self.dir / "ROOT").exists():
            self.skipTest("here they are two folders")
        self.config["root"] = str(self.dir / "ROOT")
        self.save_config()
        self.opened({"name": "A"})
        self.assertEqual([s["repo"] for s in self.look()["sessions"]], ["one"])

    def test_a_list_that_cannot_be_read_leaves_the_last_one(self):
        self.opened({"name": "A"})
        good = self.look()
        (self.home / "agents-error").write_text("\nerror: unknown option '--json'\nmore")
        self.assertEqual(self.look(), good | {"failed": "error: unknown option '--json'"})
        (self.home / "agents-error").unlink()
        for text, why in (("{}", "It didn't give a list"), ("  acme-secret  busy  /clients/acme\nmore", "It didn't give a list"), ("", "It didn't give a list"), ('[{"title": "Secret"', "It didn't give a list"),
                          ('[{"title": "Secret"}]', "None of the sessions in it could be read")):
            self.prints(text)
            self.assertEqual(self.look(), good | {"failed": why})
        self.assertNotIn("secret", (self.home / "sessions.json").read_text().lower())
        self.env["AUTOPILOT_CLAUDE"] = str(self.dir / "bin/fails")  # it says what is wrong where a list would be
        (self.dir / "bin/fails").write_text("#!/bin/sh\necho '- acme-secret (busy)'\nexit 3\n")
        (self.dir / "bin/fails").chmod(0o755)
        self.assertEqual(self.look(), good | {"failed": "It ended with exit code 3"})
        del self.env["AUTOPILOT_CLAUDE"]
        (self.home / "agents-hang").touch()
        self.assertEqual(self.look(patience=1), good | {"failed": "It took over 1 seconds"})
        self.assertGone((self.home / "agents-hang").read_text())
        (self.home / "agents-hang").unlink()
        self.env["AUTOPILOT_CLAUDE"] = str(self.dir / "none")
        self.assertEqual(self.look(), good | {"failed": "Claude Code can't be started: No such file or directory"})
        del self.env["AUTOPILOT_CLAUDE"]
        self.opened({"name": "B"})
        said = self.look()
        self.assertEqual(([s["name"] for s in said["sessions"]], said["failed"]), (["B"], None))

    def test_one_that_was_never_read(self):
        self.assertEqual(self.page(), {"at": None, "sessions": [], "others": 0, "unread": 0, "failed": None, "watching": False, "adopts": False, "closed": []})
        (self.home / "agents-error").write_text("no")
        said = self.look()
        self.assertEqual((said["at"], said["sessions"], said["failed"]), (None, [], "no"))

    def test_watch_keeps_it_up_to_date_also_when_it_is_switched_off(self):
        (self.home / "controls.json").write_text('{"held": true}')
        self.opened({"name": "A"})
        p = self.watch()
        self.until(lambda: (self.home / "sessions.json").exists() and self.kept()["sessions"], "the list")
        self.assertTrue(self.page()["watching"])
        self.opened()
        self.until(lambda: self.kept()["sessions"] == [], "the closed one is gone")
        config = (self.home / "config.json").read_text()
        (self.home / "config.json").write_text("{cut")
        time.sleep(0.5)
        (self.home / "config.json").write_text(config)
        self.opened({"name": "B"})
        self.until(lambda: self.kept()["sessions"], "it goes on after a mistake")
        p.kill()
        p.wait()
        self.assertFalse(self.page()["watching"])

    def test_the_page_asks_for_it_without_starting_a_program(self):
        code = f"import sys; sys.path[:0] = {PATHS}; import data, subprocess; subprocess.Popen = None; print(data.answers['/sessions'].get()['at'])"
        self.assertEqual(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).strip(), "None")
