"""Asking the session about a decision: a copy of it answers, which can only read."""
import json
import os
import signal
import subprocess
import time

from test_follow_up import PR, Following

TOOLS = ["--tools", "Read,Grep,Glob"]


class Asking(Following):
    def ask(self, number, words, **more):
        """Why it was refused, or None."""
        return self.ui(f"actions.ACTIONS['/ask']({self.sent(number) | {'words': words} | more!r})")

    def sent(self, number):
        return {"task": "t", "session": self.session, "number": number}

    def thread(self, number):
        return self.ui(f"data.marks({self.session!r})").get(self.session, {}).get(str(number), {}).get("thread", [])

    def kept(self):
        return json.loads((self.home / f"decisions/{self.session}.json").read_text())

    def until_kept(self, true, what):
        self.until(lambda: true(self.kept().get("asked", [])), what)

    def answered(self, n):
        self.until_kept(lambda asked: sum("a" in q for q in asked) == n, f"{n} answers")

    def mode(self, text):
        (self.home / "asked").write_text(text)

    def questions(self):
        return [c for c in self.calls() if "--tools" in c["args"]]

    def copies(self):
        return [e["copy"] for e in self.ledger("copy")]

    def no_process(self):
        self.until(lambda: not self.ui(f"__import__('asking').alive({self.session!r})"), "the end of what answers")


class Answers(Asking):
    def test_one_copy_answers_all_in_order_and_can_only_read(self):
        file = self.dir / f"transcripts/p/{self.session}.jsonl"
        before = file.read_bytes()
        self.mode("wait")
        self.assertIsNone(self.ask(1, " Why <script>? "))
        self.assertIsNone(self.ask(2, "And this?"))
        self.assertIsNone(self.ask(1, "Sure?"))
        self.wait_for("answering")
        self.assertEqual([("began" in q, "a" in q) for q in self.kept()["asked"]], [(True, False), (False, False), (False, False)])
        (self.home / "reply").touch()
        self.answered(3)
        self.assertEqual([(q["q"], q["a"], q["change"], q["place"]) for q in self.thread(1)], [("Why <script>?", "To Why <script>?", "Do so", 0), ("Sure?", "To Sure?", "Do so", 2)])
        self.assertEqual([q["a"] for q in self.thread(2)], ["To And this?"])
        calls, [copy] = self.questions(), self.copies()
        self.assertEqual([c["said"].splitlines()[-1] for c in calls], ["Why <script>?", "And this?", "Sure?"])
        for call, resumed in zip(calls, (["--resume", self.session, "--fork-session", "--session-id", copy], *[["--resume", copy]] * 2), strict=True):
            text = " ".join(call["args"])
            for part in (TOOLS, resumed, ["--model", self.first["model"], "--effort", "low"], ["--strict-mcp-config"]):
                self.assertIn(" ".join(part), text)
            self.assertNotIn("auto", call["args"])
            self.assertEqual(call["cwd"], str(self.tree))
        self.assertIn("What 1", calls[0]["said"])
        self.assertEqual(file.read_bytes(), before)
        self.assertEqual(self.marks()["2"], "open")  # an answer marks nothing
        # It is neither the owner's work nor a session to stop.
        self.transcript(f"own/{copy}.jsonl")
        self.assertIsNone(self.ui("__import__('owner').active(30)"))
        self.assertTrue(self.ui(f"__import__('brake').Others.since()[{copy!r}] > 1e12"))
        # Until the owner opens the card, an answer is news.
        self.assertFalse(any(q.get("seen") for q in self.thread(1)))
        self.ui(f"actions.ACTIONS['/saw']({self.sent(1)!r})")
        self.assertEqual(([q["seen"] for q in self.thread(1)], [q.get("seen") for q in self.thread(2)]), ([True, True], [None]))

    def test_usage_over_the_mark_for_pausing_or_unknown_starts_nothing(self):
        self.use(5, five=87)
        self.assertIn("87% used", self.ask(1, "Why?"))
        (self.home / "usage.json").unlink()
        (self.home / "usage").write_text("?")
        self.assertIn("can't be read", self.ask(1, "Why?"))
        self.assertEqual((self.questions(), self.thread(1)), ([], []))
        self.use(5, five=75)  # over "Start below"
        self.assertIsNone(self.ask(1, "Why?"))
        self.answered(1)

    def test_what_cannot_be_asked(self):
        for number, words in ((0, "x"), (4, "x"), ("1", "x"), (1, " \n")):
            self.assertTrue(self.ask(number, words), (number, words))
        self.assertIn("another report", self.ask(1, "x", session="../x"))
        self.assertIn("nothing was asked", self.call("ask", "../x"))
        self.send()
        self.assertIn("nothing can be asked now", self.ask(1, "Why?"))
        self.back()
        (self.dir / f"transcripts/p/{self.session}.jsonl").unlink()
        self.assertIn("deleted the session", self.ask(1, "Why?"))
        self.assertTrue(self.ui("data.queue()['needs'][0]['forgotten']"))
        self.assertEqual(self.questions(), [])


class Choices(Asking):
    def taken(self, number, words="ok, do that", mode="choice"):
        """The line of the thread, once it is answered."""
        self.mode(mode)
        answered = sum("a" in q for q in self.thread(number))
        self.assertIsNone(self.ask(number, words))
        self.until(lambda: sum("a" in q for q in self.thread(number)) > answered, "the answer")
        return self.thread(number)[-1]

    def mark(self, number):
        return self.ui(f"data.marks({self.session!r})")[self.session][str(number)]

    def test_a_request_marks_the_decision_and_a_question_does_not(self):
        self.assertNotIn("took", self.taken(2, "Why?", mode=""))
        self.assertEqual(self.mark(2)["mark"], "open")
        self.assertNotIn("took", self.taken(2, mode="choice-empty"))
        self.assertEqual(self.mark(2)["mark"], "open")
        self.ui(f"__import__('decisions').decide('t', {self.session!r}, 2, 'kept')")
        self.assertTrue(self.taken(2)["took"])
        self.assertEqual((self.mark(2)["mark"], self.mark(2)["want"]), ("change", "Do so"))
        self.assertIn("The owner says:", self.questions()[-1]["said"])

    def test_a_request_that_was_stopped_or_overtaken_by_sending_marks_nothing(self):
        self.mode("wait-choice")
        before = self.marks().get("2", "open")
        self.assertIsNone(self.ask(2, "ok, do that"))
        self.wait_for("answering")
        self.send()
        self.no_process()
        self.assertEqual(self.thread(2)[-1]["failed"], "You stopped it.")
        self.assertEqual(self.marks().get("2", "open"), before)


class Unanswered(Asking):
    def spend(self, session, dollars, minutes=0):
        at = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - minutes * 60 + 1))
        with (self.dir / f"transcripts/p/{session}.jsonl").open("a") as f:
            f.write(json.dumps({"type": "assistant", "timestamp": at, "message": {"id": os.urandom(4).hex(), "model": "claude-opus-5-6", "usage": {"output_tokens": dollars * 50000}}}) + "\n")

    def test_the_brake_counts_from_the_question(self):
        self.spend(self.session, 19, minutes=1)
        self.mode("wait")
        self.ask(1, "Why?")
        self.wait_for("answering")
        [copy] = self.copies()
        self.spend(copy, 5)
        time.sleep(0.8)  # a few looks
        self.assertNotIn("failed", self.thread(1)[0])
        self.spend(copy, 16)
        self.until_kept(lambda asked: "failed" in asked[0], "the brake")
        self.assertIn("it used $21", self.thread(1)[0]["failed"])
        self.assertGone((self.home / "answering").read_text())

    def test_stopped_cut_off_or_too_long_it_can_be_asked_again(self):
        self.mode("wait")
        self.ask(1, "Why?")
        self.wait_for("answering")
        self.assertIn("already", self.ask(1, "", again=0))
        self.ui(f"actions.ACTIONS['/stop-asking']({self.sent(1) | {'place': 0}!r})")
        self.assertEqual(self.thread(1)[0]["failed"], "You stopped it.")
        self.assertGone((self.home / "answering").read_text())
        self.no_process()
        # Killed, with a question that waits behind it.
        (self.home / "answering").unlink()
        self.assertIsNone(self.ask(1, "", again=0))
        self.wait_for("answering")
        rows = subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True).stdout.splitlines()
        [asker] = [int(r.split()[0]) for r in rows if f"autopilot.py ask -- {self.session}" in r]
        left = (self.home / "answering").read_text()
        os.kill(asker, signal.SIGKILL)
        self.until(lambda: "cut off" in self.thread(1)[0].get("failed", ""), "a question that was cut off")
        self.assertGone(left)  # nobody watches it any more
        (self.home / "reply").touch()
        self.assertIsNone(self.ask(2, "And this?"))
        self.answered(1)
        self.assertIn("cut off", self.thread(1)[0]["failed"])
        self.no_process()
        # Too long, and then it works.
        (self.home / "reply").unlink()
        self.env["AUTOPILOT_ANSWER"] = "0.6"
        self.assertIsNone(self.ask(1, "", again=0))
        self.until_kept(lambda asked: "longer than" in asked[0].get("failed", ""), "the time limit")
        del self.env["AUTOPILOT_ANSWER"]
        self.mode("")
        self.assertIsNone(self.ask(1, "", again=0))
        self.answered(2)
        self.assertEqual([(q["q"], q["a"]) for q in self.thread(1)], [("Why?", "To Why?")])


class Copies(Asking):
    def test_changes_stop_a_question_and_the_next_one_gets_a_new_copy(self):
        self.ask(1, "Why?")
        self.answered(1)
        self.ask(2, "Not sent")
        self.answered(2)
        self.mode("wait")
        (self.home / "answering").unlink()
        self.ask(3, "Too late?")
        self.wait_for("answering")
        self.assertIsNone(self.send())
        self.assertGone((self.home / "answering").read_text())
        self.assertEqual(self.thread(3)[0]["failed"], "You stopped it.")
        self.follow()
        said = self.calls()[-1]["said"]
        self.assertIn("The owner wants: Mine\nBefore that, the owner asked a copy of you about it:\n- They asked: Why?\n  The copy said: To Why?\n  It suggested: Do so", said)
        self.assertNotIn("Not sent", said)
        self.assertNotIn("Too late", said)
        self.mode("")
        self.ask(4, "And now?")
        self.answered(3)
        last = self.questions()[-1]
        self.assertIn("--fork-session", last["args"])
        self.assertIn("the owner asked: Why?\nThe answer: To Why?", last["said"])
        self.assertEqual(len(set(self.copies())), 2)

    def test_one_that_dies_gets_no_new_copy_and_its_words_are_shown(self):
        self.ask(1, "Why?")
        self.answered(1)
        self.no_process()
        self.mode("dies:Segmentation fault")
        self.ask(1, "Again?")
        self.until_kept(lambda asked: "failed" in asked[1], "the failure")
        self.assertEqual(self.thread(1)[1]["failed"], "Segmentation fault")
        self.assertEqual((len(self.questions()), len(self.copies())), (2, 1))

    def test_asking_does_not_bring_back_a_branch_that_was_given_up(self):
        """Without a PR, a result is closed once its branch is removed here, whatever GitHub still has."""
        ledger = self.home / "ledger.jsonl"
        ledger.write_text(ledger.read_text().replace(PR, ""))
        self.prs({})
        self.git("one", "worktree", "remove", "--force", str(self.tree))
        self.git("one", "branch", "-D", self.branch)
        self.ask(1, "Why?")
        self.answered(1)
        self.assertEqual((self.git("one", "branch", "--list", self.branch), self.tree.is_dir()), ("", False))
