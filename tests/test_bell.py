"""The bell: what gets a row, and what counts as seen."""
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from base import Base, PATHS
from shots import free_port

GROUP = {"a": "1", "b": "2"}


class Bell(Base):
    def python(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, always, bell, brake, data, history, nights; print(json.dumps({code}))"
        return json.loads(self.run_code(code))

    def rows(self):
        return self.python("bell.answer()")["rows"]

    def told(self):
        return [(r["name"], r["word"], r["text"]) for r in self.rows()]

    def write(self, *lines, days=0):
        """Adds these to the ledger, as if they were written so many days ago."""
        at = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        with (self.home / "ledger.jsonl").open("a") as f:
            f.writelines(json.dumps({"at": at, **line}) + "\n" for line in lines)

    def claim(self, task, session=None, night="2027-01-01", **more):
        return {"type": "claim", "task": task, "repo": "one", "session": session or f"s-{task}", "run": night, "branch": "b", **more}

    def result(self, task, status="done", session=None, error=None, **more):
        said = {"built": f"Built {task}."} if status in ("done", "partial") else {"question": {"ask": "Which?"}} if status == "blocked" else None
        return {"type": "result", "task": task, "repo": "one", "session": session or f"s-{task}", "status": status, "error": error, "report": said, **more}

    def ran(self, task, status="done", night="2027-01-01", **more):
        self.write(self.claim(task, night=night), self.result(task, status, **more))

    def length(self):
        return len((self.home / "ledger.jsonl").read_text().splitlines())

    def seen(self):
        return json.loads((self.home / "bell.json").read_text())["seen"]

    def see(self, upto):
        self.python(f"actions.ACTIONS['/looked']({{'upto': {upto}}})")

    def test_what_ended_since_is_new_until_the_owner_looks(self):
        self.ran("old")
        self.assertFalse(any(r["new"] for r in self.rows()))  # the first time everything counts as seen
        self.assertEqual(self.seen(), 2)
        self.ran("a")
        self.ran("b", "blocked")
        answer = self.python("bell.answer()")
        self.assertEqual([(r["name"], r["word"], r["text"], r["new"]) for r in answer["rows"]],
                         [("B", "Question", "Which?", True), ("A", "Done", "Built a.", True), ("Old", "Done", "Built old.", False)])
        self.ran("late")  # while the list is open
        self.see(answer["upto"])
        self.assertEqual([(r["name"], r["new"]) for r in self.rows()], [("Late", True), ("B", False), ("A", False), ("Old", False)])

    def test_the_mark_never_goes_back_or_past_the_end(self):
        self.ran("a")
        self.ran("b")
        self.python("bell.begin()")
        self.see(1)
        self.assertEqual(self.seen(), 4)
        self.ran("c")
        self.see(999)
        self.assertEqual(self.seen(), 6)
        lines = (self.home / "ledger.jsonl").read_text().splitlines(keepends=True)
        (self.home / "ledger.jsonl").write_text("".join(lines[:2]))  # an old copy was put back
        self.assertEqual([r["new"] for r in self.rows()], [False])
        self.assertEqual(self.seen(), 2)
        self.ran("d")
        self.assertEqual([(r["name"], r["new"]) for r in self.rows()], [("D", True), ("A", False)])
        for broken in ("{cut", "[]", '{"seen": "x"}', '{"seen": -1}'):
            (self.home / "bell.json").write_text(broken)
            self.assertFalse(any(r["new"] for r in self.rows()), broken)
            self.assertEqual(self.seen(), 4)

    def test_a_task_has_one_row_for_its_latest_run(self):
        self.write(self.claim("t"), self.result("t", "paused", error="the 5-hour limit is 85% used"))
        self.assertEqual(self.told(), [("T", "Paused", "Paused, because the 5-hour limit is 85% used.")])
        self.write(self.claim("t"))
        self.assertEqual(self.told(), [])
        self.write(self.result("t", "paused", error="you paused it", by_owner=True))
        self.assertEqual(self.told(), [])
        self.ran("t")
        self.assertEqual(self.told(), [("T", "Done", "Built t.")])
        self.assertEqual([(r["task"], r["night"], r["n"]) for r in self.rows()], [("t", "2027-01-01", 3)])
        self.assertEqual(self.python("nights.nights()[0]['tasks'][2]['status']"), "Done")  # the third one on that night
        self.ran("u", "failed", error="stopped after 4 hours")
        self.assertEqual(self.told()[0], ("U", "Failed", "Stopped after 4 hours"))

    def test_a_group_takes_the_place_of_its_tasks(self):
        def part(status, ask="", **more):
            return {"status": status, "question": {"ask": ask}, "built": "x", **more}
        self.ran("a", "failed", error="x")
        self.ran("c")
        self.write(self.claim("g", group=GROUP))
        self.assertEqual([t[0] for t in self.told()], ["C"])
        self.write(self.result("g", group=GROUP) | {"report": {"tasks": {"a": part("done"), "b": part("blocked", "Which?")}}})
        self.assertEqual(self.told()[0], ("A, and 1 more", "Question", "1 done, 1 question"))
        self.assertEqual(self.rows()[0]["task"], "b")
        self.ran("b")  # alone after that
        self.assertEqual([t[0] for t in self.told()], ["B", "A, and 1 more", "C"])
        self.write(self.claim("g", group=GROUP), self.result("g", "blocked", group=GROUP) | {"report": {"tasks": {
            "a": part("blocked", "First?"), "b": part("blocked", back=True)}}})
        self.assertEqual((self.told()[0][1:], self.rows()[0]["task"]), (("Question", "1 question, 1 back in line"), "a"))
        self.write(self.claim("g", group=GROUP), self.result("g", "failed", group=GROUP, error="the worker gave no report"))
        self.assertEqual((self.told()[0], self.rows()[0]["task"]), (("A, and 1 more", "Failed", "The worker gave no report"), "g"))

    def test_autopilot_has_a_row_each_time_it_stopped_itself(self):
        self.write({"type": "on"})
        self.ran("a", "failed", error="x")
        self.ran("b", "failed", error="x", night="2027-01-02")
        self.assertEqual(self.told()[0], ("Autopilot", "Stopped itself", "Two tasks in a row failed. Nothing starts until you switch it on."))
        first = self.rows()[0]
        self.assertEqual(([t[0] for t in self.told()], first["night"], first["n"], first["task"]), (["Autopilot", "B", "A"], "2027-01-02", None, None))
        self.ran("c", "failed", error="x")  # run by hand: it had stopped already
        self.assertEqual([t[0] for t in self.told()], ["C", "Autopilot", "B", "A"])
        self.python("always.switch(True)")
        self.assertEqual(self.told()[1][2], "Two tasks in a row failed.")
        for task in "def":
            self.ran(task, "limited", error="x")
        self.assertEqual([t[2] for t in self.told() if t[0] == "Autopilot"],
                         ["Three tasks in a row hit a usage limit. Nothing starts until you switch it on.", "Two tasks in a row failed."])

    def test_a_session_has_a_row_for_the_last_thing_that_happened_to_it(self):
        def brake(what, **more):
            return {"type": "brake", "session": "x", "title": "Big idea", "what": what, **more}
        self.write(brake("stopped", dollars=31.4, agents=24))
        used = "used $31 of tokens at API prices within 10 minutes, with 24 subagents"
        self.assertEqual(self.told(), [("Big idea", "Stopped", f"Your session. It {used}.")])
        self.assertEqual([(r["session"], r["task"], r["night"]) for r in self.rows()], [("x", None, None)])
        self.write(brake("goes on", dollars=31.4, agents=24), {"type": "let_go", "session": "x", "title": "Big idea"})
        self.assertEqual(self.told(), [("Big idea", "Still going", f"Your session. Autopilot stopped it, but it {used} since. End it yourself.")])
        self.write(brake("uses a lot", dollars=31.4, agents=24))
        self.assertEqual(self.told(), [("Big idea", "Using a lot", f"Your session. It {used}. Autopilot can't stop it, because its hook isn't switched on.")])

    def test_only_the_page_marks_it_as_seen_and_the_server_begins_the_file(self):
        self.ran("a")
        port = free_port()
        page = self.start("page", "--port", str(port))
        self.addCleanup(page.communicate)
        self.addCleanup(page.terminate)
        self.assertIn(str(port), page.stdout.readline())
        url = f"http://localhost:{port}"

        def asked(path, body=None, **headers):
            request = urllib.request.Request(f"{url}/api{path}", body and json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
            try:
                with urllib.request.urlopen(request) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as err:
                return err.code, ""
        asked("/program")
        self.assertEqual(self.seen(), 2)  # nobody asked for the bell yet
        self.ran("b")

        def new():
            return [r["name"] for r in json.loads(asked("/bell")[1])["rows"] if r["new"]]
        self.assertEqual(new(), ["B"])
        self.assertEqual((asked("/looked", {"upto": 4})[0], new()), (403, ["B"]))
        self.assertEqual((asked("/looked", {"upto": 4}, Origin=url)[0], new()), (200, []))
