"""What the owner thinks of a worker's decisions, and the new task that makes their changes."""
import json
import socket
import subprocess
import sys
import threading
import urllib.error
import urllib.request

from base import Base, PATHS

PR = "https://github.com/o/one/pull/1"


class Decisions(Base):
    def setUp(self):
        super().setUp()
        self.session = self.report("t")

    def report(self, task, n=6, **more):
        """A finished task with this many decisions. Returns its session."""
        self.add(task)
        self.work(PR=PR)
        result = self.ledger()[-1]
        result["report"]["decisions"] = [{"what": f"What {i}", "why": "y", "other_way": f"Other {i}", "size": "small", "if_you_disagree": "i"} for i in range(1, n + 1)]
        self.append(result | more)
        if more.get("status") == "partial":  # it stays in the queue
            (self.home / f"queue/finished/{task}.toml").rename(self.home / f"queue/{task}.toml")
        return result["session"]

    def append(self, event):
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps(event) + "\n")

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def decide(self, number, mark, want="", task="t", session=None):
        """(why it was refused, the marks of the page)"""
        sent = {"task": task, "session": session or self.session, "number": number, "mark": mark, "want": want}
        return self.ui(f"(lambda s: [actions.decide(s), json.loads(s.get('answer', 'null'))])({sent!r})")

    def queue(self, asked, name="t changes", **more):
        """(why it was refused, the new task)"""
        form = {"repo": "one", "name": name, "task": "x", "sources": PR, "after": "", "model": "opus", "effort": "low",
                "changes": {"task": "t", "session": self.session, "asked": asked} | more}
        return self.ui(f"(lambda s: [actions.add_task(s), s.get('answer')])({form!r})")

    def marks(self):
        return self.ui("data.marks()").get(self.session, {})

    def test_the_worker_is_asked_for_the_other_way(self):
        asked = self.ui("__import__('worker').REPORT['properties']['decisions']['items']")
        self.assertIn("other_way", asked["required"])

    def test_marks_and_words_are_kept(self):
        self.decide(1, "kept")
        self.decide(2, "kept")
        words = "Only <script>alert(1)</script>\nfor the \u201cowner\u201d"
        problem, now = self.decide(3, "change", f" {words} ")
        self.assertIsNone(problem)
        self.assertEqual(now, {"1": {"mark": "kept"}, "2": {"mark": "kept"}, "3": {"mark": "change", "want": words}})
        self.assertEqual(self.marks(), now)
        self.assertEqual(self.decide(1, "open")[1], {k: now[k] for k in "23"})
        self.assertEqual(self.decide(3, "kept")[1]["3"], {"mark": "kept"})  # the words are gone with the change

    def test_what_cannot_be_marked(self):
        for number, mark, want, more in ((0, "kept", "", {}), (7, "kept", "", {}), ("1", "kept", "", {}), (True, "kept", "", {}), (1, "gone", "", {}), (1, "change", " \n", {}),
                                         (1, "kept", "", {"session": "../../config"}), (1, "kept", "", {"task": "nope"})):
            with self.subTest(number=number, mark=mark, **more):
                self.assertTrue(self.decide(number, mark, want, **more)[0])
        self.assertEqual(self.marks(), {})
        (self.home / "decisions").mkdir(exist_ok=True)
        (self.home / f"decisions/{self.session}.json").write_text("cut o")
        self.assertIn("can't be read", self.decide(1, "kept")[0])
        self.assertEqual((self.home / f"decisions/{self.session}.json").read_text(), "cut o")

    def test_presses_at_the_same_moment_are_all_kept(self):
        code = f"import sys; sys.path[:0] = {PATHS}; import decisions; [decisions.decide('t', {self.session!r}, int(sys.argv[1]), 'change', str(i)) for i in range(50)]"
        both = [subprocess.Popen([sys.executable, "-c", code, n], env=self.env) for n in ("1", "2", "3")]
        self.assertEqual([p.wait() for p in both], [0, 0, 0])
        self.assertEqual(self.marks(), {n: {"mark": "change", "want": "49"} for n in "123"})

    def test_which_tasks_have_cards(self):
        self.report("partly", status="partial")
        self.report("none", n=0)
        self.prs({PR: ["b", "OPEN"]})
        queue, nights = self.ui("[data.queue(), data.nights()]")
        self.assertEqual({n["task"]: n.get("cards") for n in queue["needs"]}, {"t": self.session, "partly": None, "none": None})
        self.assertEqual(queue["became"], {"t": "open", "none": "open"})
        self.assertEqual({t["task"]: t["cards"] for t in nights[0]["tasks"]}, {"t": self.session, "partly": None, "none": None})
        self.append(next(r for r in self.ledger() if r["task"] == "t") | {"session": "newer", "report": None})
        self.assertIsNone(next(t for t in self.ui("data.nights()")[0]["tasks"] if t["task"] == "t")["cards"])  # another run reported since
        self.assertIn("another report", self.decide(1, "kept")[0])

    def test_a_merged_or_closed_one_still_has_them(self):
        for state, became in (("MERGED", "merged"), ("CLOSED", "closed")):
            self.prs({PR: ["b", state]})
            queue = self.ui("[data.check('t'), data.queue()][1]")
            self.assertEqual((queue["became"], [r["cards"] for r in queue["recent"]]), ({"t": became}, [self.session]))

    def test_changes_go_into_one_new_task(self):
        self.decide(1, "kept")
        self.decide(2, "change", "Mine")
        self.decide(3, "change", "Other 3")
        for asked in ({}, {"1": "x"}, {"2": "Mine", "4": "x"}, {"2": "older words"}):
            self.assertIn("different by now", self.queue(asked)[0])
        self.assertIn("another report", self.queue({"2": "Mine"}, session="../x")[0])
        self.assertIn("needs letters", self.queue({"2": "Mine"}, name="?")[0].lower())
        self.assertEqual((self.states(), self.marks()["2"]["mark"]), ({}, "change"))
        self.assertEqual(self.queue({"2": "Mine", "3": "Other 3"}), [None, "one-t-changes"])
        new = {"id": "one-t-changes", "name": "T changes", "done": False}
        self.assertEqual(self.marks()["2"], {"mark": "task", "want": "Mine", "task": new})
        self.assertIn("already", self.queue({"3": "Other 3"})[0])
        self.assertIn("one-t-changes makes this change", self.decide(2, "open")[0])
        self.assertEqual(set(self.states()), {"one-t-changes"})
        self.call("remove", "one-t-changes")
        self.assertEqual([self.marks()[n]["mark"] for n in "123"], ["kept", "change", "change"])
        self.assertEqual(self.queue({"2": "Mine"})[1], "one-t-changes")  # the same name again
        self.assertEqual([self.marks()[n]["mark"] for n in "23"], ["task", "change"])
        self.work(PR=PR)
        self.assertTrue(self.marks()["2"]["task"]["done"])

    def test_only_the_page_may_mark_or_send(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = self.start("page", "--port", str(port))
        self.addCleanup(p.communicate)
        self.addCleanup(p.terminate)
        p.stdout.readline()
        page = f"http://127.0.0.1:{port}"

        def post(path, body, **headers):
            try:
                with urllib.request.urlopen(urllib.request.Request(page + "/api" + path, json.dumps(body).encode(), {"Content-Type": "application/json"} | headers)) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as err:
                return err.code, err.read().decode()
        mark = {"task": "t", "session": self.session, "number": 1, "mark": "change", "want": "Mine"}
        form = {"repo": "one", "name": "n", "task": "x", "sources": "", "after": "", "model": "opus", "effort": "low",
                "changes": {"task": "t", "session": self.session, "asked": {"1": "Mine"}}}
        for path, body in (("/decide", mark), ("/add", form), ("/send", {"task": "t", "session": self.session, "asked": {}, "now": False}), ("/solve", {"task": "t", "session": self.session, "now": False}), ("/take-back", {"task": "t"}),
                           ("/ask", mark | {"words": "Why?"}), ("/stop-asking", mark | {"place": 0}), ("/saw", mark)):
            self.assertEqual([post(path, body)[0], post(path, body, Origin="http://evil.example")[0]], [403, 403])
        self.assertEqual((self.marks(), self.states()), ({}, {}))
        self.assertEqual(post("/decide", mark, Origin=page), (200, json.dumps({"1": {"mark": "change", "want": "Mine"}})))
        # Two windows add the same change at the same moment.
        said = []
        both = [threading.Thread(target=lambda: said.append(post("/add", form, Origin=page)[0])) for _ in range(2)]
        for t in both:
            t.start()
        for t in both:
            t.join()
        self.assertEqual(sorted(said), [200, 409])
        self.assertEqual(set(self.states()), {"one-n"})
        with urllib.request.urlopen(page + "/api/decisions") as r:
            self.assertEqual(json.load(r)[self.session]["1"]["mark"], "task")
