"""What the page says that a session used, from made-up sessions."""
import json

from test_session import SECRET, Made


class Used(Made):
    """The claim of the session `s` is from an hour ago."""

    def used(self, session="s", brief=False, at=None):
        """`at` is how long ago it is asked."""
        clock = f"time.time = lambda: {self.now - at}; " if at is not None else ""
        return json.loads(self.python(f"import used, time, history; {clock}{self.works}print(json.dumps(used.used({session!r}, {brief})))"))
    works = NOT = "history.running = lambda config: []; "  # whether its worker is there

    def working(self):
        self.works = "history.running = lambda config: store.events('claim')[-1:]; "

    def ledger_line(self, line):
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps(line) + "\n")

    def ends(self, ago, session="s", status="done", **more):
        self.ledger_line({"type": "result", "task": "t", "repo": "one", "version": "v", "session": session, "status": status, "at": self.at(ago)} | more)

    def begins(self, ago, **more):
        """Another claim, with what the real ones have."""
        self.ledger_line({"type": "claim", "run": "n", "branch": "worktree-autopilot-t-s", "pid": 1, "task": "t", "repo": "one", "version": "v", "session": "s", "at": self.at(ago)} | more)

    def sample(self, ago, cpu, mb, session="s", **more):
        (self.home / "samples").mkdir(exist_ok=True)
        with (self.home / f"samples/{session}.jsonl").open("a") as f:
            f.write(json.dumps({"t": round(self.now - ago), "cpu": cpu, "mb": mb, "top": ["vitest", 4, 160.0, 1400], "load": 5.8, "free_mb": 1100} | more) + "\n")

    def times(self, said):
        return {t["kind"]: t["ms"] for t in said["time"]}

    def near(self, times, **wanted):
        """The ledger's times here have fractions, so each part may be a millisecond off."""
        self.assertEqual(times.keys(), wanted.keys())
        for kind, seconds in wanted.items():
            self.assertAlmostEqual(times[kind], seconds * 1000, delta=3, msg=kind)

    def fresh(self, ago):
        """Only this claim."""
        (self.home / "ledger.jsonl").unlink()
        self.begins(ago)

    def test_the_time_adds_up(self):
        self.fresh(600)
        self.write(self.step(600, "1", command="npm test", description="Check it"), self.result(360, "1"), self.step(360, "2", "Edit", file_path="a"), self.result(240, "2"),
                   self.step(240, "3", "Agent", description="Reviewer"), self.result(60, "3", status="completed"))
        self.agent("3", "Reviewer", self.step(240, "a", "Read", file_path="a"), self.result(60, "a"))
        self.ends(0)
        said = self.used()
        self.near(self.times(said), tests=240, editing=120, agents=180, thinking=60)
        self.assertEqual(sum(t["ms"] for t in said["time"]), said["worked"])
        self.assertEqual([t["kind"] for t in said["time"]], ["tests", "agents", "editing", "thinking"])
        self.assertEqual([(c["name"], c["ran"]) for c in said["commands"]], [("npm test", 1)])
        self.assertEqual([(lane["who"], [p[2] for p in lane["parts"]]) for lane in said["lanes"]], [("", ["tests", "editing", "agents", "thinking"]), ("Reviewer", ["reading"])])

    def test_the_time_it_was_paused_is_in_no_part(self):
        self.fresh(7200)
        self.write(self.step(7000, "1", command="make"))  # held back by the pause, and done after it
        self.ends(6000, status="paused")
        self.begins(2400)
        self.write(self.result(2000, "1"))
        self.ends(1200)
        said = self.used()
        self.assertEqual([[self.ago(t) for t in b] for b in said["breaks"]], [[6000, 2400]])
        self.near(self.times(said), other=1400, thinking=1000)
        self.assertEqual(sum(t["ms"] for t in said["time"]), said["worked"])
        self.assertTrue(all(p[1] <= said["breaks"][0][0] or p[0] >= said["breaks"][0][1] for lane in said["lanes"] for p in lane["parts"]))
        self.assertAlmostEqual(said["commands"][0]["ms"], 1400_000, delta=3)

    def test_a_step_that_a_pause_held_back_goes_on_after_it(self):
        self.fresh(3000)
        self.write(self.step(2500, "1", command="npm test"), {"type": "attachment", "timestamp": self.at(2500), "attachment": {"type": "hook_deferred_tool", "toolUseID": "1"}})
        self.ends(2400, status="paused")
        self.begins(1000)
        self.working()
        said = self.used(at=0)
        self.near(self.times(said), tests=1100, thinking=500)
        self.assertAlmostEqual(said["commands"][0]["ms"], 1100_000, delta=3)

    def test_an_open_step_ends_now_or_with_its_run(self):
        self.fresh(600)
        self.write(self.step(500, "1", command="npm run build"))
        self.working()
        self.near(self.times(self.used(at=100)), tests=400, thinking=100)
        self.works = self.NOT
        self.ends(300, status="paused")
        self.near(self.times(self.used(at=100)), tests=200, thinking=100)
        self.begins(200)
        self.write(self.step(150, "2", "Read", file_path="a"), self.result(140, "2"))
        self.ends(100)
        self.near(self.times(self.used()), tests=200, thinking=190, reading=10)

    def test_a_run_whose_script_was_gone_ends_with_its_last_line(self):
        self.fresh(600)
        self.write(self.step(500, "1", "Read", file_path="a"), self.result(400, "1"))
        self.assertAlmostEqual(self.used()["worked"], 200_000, delta=3)
        self.ends(10, status="stopped", orphan=True)
        self.assertAlmostEqual(self.used()["worked"], 200_000, delta=3)

    def test_the_oldest_open_step_counts(self):
        self.fresh(100)
        self.write(self.step(100, "1", "Read", file_path="a"), self.step(90, "2", command="npm test"), self.result(60, "1"), self.result(20, "2"))
        self.ends(0)
        self.near(self.times(self.used()), reading=40, tests=40, thinking=20)

    def test_agents_and_commands_in_the_background(self):
        self.fresh(1000)
        self.write(self.step(900, "t-a", "Agent", description="Reviewer"), self.result(900, "t-a", isAsync=True), self.over(700, "a"),
                   self.step(600, "w", command="npm run dev", run_in_background=True), self.result(600, "w", backgroundTaskId="bg"),
                   self.step(400, "m", "SendMessage", to="a"), self.result(400, "m"), self.over(200, "a"), self.over(100, "bg", "failed"))
        self.agent("a", "Reviewer", self.step(890, "1", "Read", file_path="a"), self.result(700, "1"), {**self.said(390, "Look again", "user"), "message": {"content": "Look again"}},
                   self.step(380, "2", "Read", file_path="b"), self.result(210, "2"))
        self.ends(0)
        said = self.used()
        self.near(self.times(said), agents=190 + 190, waiting=(600 - 390) + 100, thinking=110 + 100 + 100)
        self.assertEqual([[self.ago(p[0]), self.ago(p[1])] for p in said["lanes"][1]["parts"]][0][0], 890)
        self.assertAlmostEqual(said["who"][1]["time"], 380_000, delta=5)
        self.assertEqual([(c["name"], c["failed"], round(c["ms"] / 1000)) for c in said["commands"]], [("npm run dev", 1, 500)])

    def test_waiting_for_the_checks(self):
        self.fresh(100)
        self.write(self.step(100, "1", command="gh pr checks --watch"), self.result(0, "1"))
        self.ends(0)
        self.near(self.times(self.used()), waiting=100)

    def test_refused_is_only_what_the_rule_refused(self):
        self.fresh(400)
        self.write(self.step(300, "1", "Read", file_path="guard.py"), self.result(290, "1", "say('Autopilot rule: no')"))
        self.assertEqual(self.used()["look"], [])
        self.write(self.step(200, "2", command="git push origin main"), self.result(199, "2", "Autopilot rule: never push to main", failed=True))
        said = self.used()
        self.assertEqual([(x["text"], x["note"]) for x in said["look"]], [("1 step was refused", "By autopilot\u2019s rule.")])
        self.assertEqual(said["commands"], [])

    def test_a_command_that_kept_failing(self):
        for n in range(5):
            self.write(self.step(500 - 50 * n, str(n), command=f"npm test -- {n}"), self.result(460 - 50 * n, str(n), failed=n < 3))
        self.write(self.step(90, "x", command="npx tsc"), self.result(89, "x", failed=True), self.step(88, "y", command="npx tsc"), self.result(87, "y", failed=True))
        self.sample(490, 380.0, 3200)
        self.sample(440, 90.0, 800)
        self.ends(80)
        said = self.used()
        self.assertEqual([(c["name"], c["ran"], c["failed"], round(c["ms"] / 1000), c["cpu"], c["mb"]) for c in said["commands"]], [("npm test", 5, 3, 200, 380.0, 3200.0), ("npx tsc", 2, 2, 2, None, None)])
        self.assertIn("npm test failed 3 times", [x["text"] for x in said["look"]])
        self.assertNotIn("tsc", json.dumps(said["look"]))

    def test_a_long_wait_a_quiet_time_a_lost_agent_and_much_memory(self):
        self.write(self.step(3000, "t-a", "Agent", description="Reviewer"), self.result(3000, "t-a", isAsync=True))
        self.agent("a", "Reviewer", self.step(2990, "1", "Read", file_path="a"), self.result(2000, "1"))
        self.sample(2500, 1.0, 10 ** 8)
        self.ends(1900)
        said = self.used()
        self.assertEqual([x["text"] for x in said["look"]], ["18 minutes of waiting", "1 agent was cut off", "Memory went to 97656.2 GB", "Nothing new for 16 minutes"])
        self.assertAlmostEqual(said["quiet"], 990_000, delta=3)

    def test_similar_tasks(self):
        def did(name, minutes, pause=0, dollars=None, **more):
            kind = {"session": name, "task_type": "build", "model": "opus", "task": name} | more
            begun, half = did.at, minutes * 60 // (2 if pause else 1)
            self.begins(begun, **kind)
            self.ends(begun - half, **kind | {"status": "paused" if pause else "done"})
            if dollars:
                self.ledger_line(dict(type="spent", session=name, since=self.at(begun), task=name, cost=dollars, how="told"))
            if pause:
                self.begins(begun - half - pause, **kind)
                self.ends(begun - 2 * half - pause, **kind)
            did.at -= 10_000
        did.at = 200_000
        did("a", 10, dollars=2)
        did("b", 30, pause=3600)
        for more in ({"repo": "two"}, {"model": "sonnet"}, {"task_type": "spec"}):  # of another kind
            did(f"x{more}", 90, **more)
        did("mine", 60, dollars=7)
        self.assertIsNone(self.used("mine")["similar"])
        did("c", 50, dollars=3)
        self.begins(9000, session="c", task_type="build", model="opus", task="c", round=1)  # what came after it was done counts for nothing
        self.ends(1000, "c", round=1)
        said = self.used("mine")["similar"]
        self.assertEqual((said["time"], said["usual_time"], said["cost"], said["usual_cost"], len(said["runs"])), (3600_000, 1800_000, 7, None, 3))
        self.begins(3000, session="now", task_type="build", model="opus", task="now")  # one that is still at work
        self.working()
        self.assertAlmostEqual(self.used("now", at=0)["similar"]["time"], 3000_000, delta=3)
        self.works = self.NOT
        did("d", 50, dollars=4)
        self.assertEqual((self.used("mine")["similar"]["usual_time"], self.used("mine")["similar"]["usual_cost"]), (2400_000, 3))

    def test_what_is_left_of_a_session_whose_file_is_gone(self):
        self.ends(2400, peak={"cpu": 300.0, "mb": 2100, "load": 7.8, "free_mb": 900})
        self.ledger_line(dict(type="spent", session="s", since=self.at(3600), task="t", cost=7.4, how="told", models={"m": {"cost": 7.4, "in": 100, "write": 100, "write_1h": 100, "read": 700, "out": 100}},
                         lead=5, lead_tokens=800, agents=[{"id": "r", "role": "Reviewer", "kind": "claude", "model": "opus", "effort": "high", "cost": 2.4, "tokens": 200}]))
        said = self.used()
        self.assertEqual((said["state"], said["cost"], said["tokens"], said["cached"], said["peak_mb"], said["mac"]["load"], said["lanes"]), ("gone", 7.4, 1000, .7, 2100, 7.8, []))
        self.assertAlmostEqual(said["worked"], 1200_000, delta=3)
        self.assertEqual([(w["who"], w["tokens"], w["cost"], w["steps"]) for w in said["who"]], [("", 800, 5, None), ("Reviewer", 200, 2.4, None)])

    def test_an_older_line_has_no_tokens_of_each(self):
        self.write(self.step(3000, "1", "Read", file_path="a"), self.result(2999, "1"))
        self.agent("r", "Reviewer", self.step(2900, "1", "Read", file_path="a"), self.result(2899, "1"))
        self.ends(2400)
        self.ledger_line(dict(type="spent", session="s", since=self.at(3600), task="t", cost=3, how="told", models={}, lead=2, agents=[{"role": "Reviewer", "kind": "claude", "model": "opus", "effort": "", "cost": 1}]))
        self.assertEqual([(w["who"], w["tokens"], w["cost"], w["steps"]) for w in self.used()["who"]], [("", None, 2, 1), ("Reviewer", None, 1, 1)])

    def test_who_used_what_so_far(self):
        def answer(ago, id, **used):
            return {"type": "assistant", "timestamp": self.at(ago), "message": {"id": id, "model": "claude-opus-5-6", "content": [], "usage": used}}
        self.write(answer(3000, "a", input_tokens=10, cache_read_input_tokens=80, output_tokens=10))
        self.agent("r", "Reviewer", answer(2900, "b", output_tokens=100))
        said = self.used()
        self.assertEqual((said["tokens"], said["cached"], [(w["who"], w["tokens"]) for w in said["who"]]), (200, .4, [("", 100), ("Reviewer", 100)]))

    def test_the_samples(self):
        self.write(self.said(3590, "x"))
        for n in range(1000):
            self.sample(3500 - n, n % 7, n)
        self.working()
        said = self.used()
        self.assertLessEqual(len(said["samples"]), 300)
        self.assertEqual((max(s[1] for s in said["samples"]), said["samples"][-1][2], said["peak_mb"]), (6, 999, 999))
        self.sample(100, 182.0, 2100)
        now = self.used(brief=True)
        self.assertEqual((now.keys(), now["now"]["top"], len(now["samples"])), ({"state", "time", "now", "samples"}, {"name": "vitest", "count": 4, "cpu": 160.0, "mb": 1400}, 1))
        self.works = self.NOT
        self.assertIsNone(self.used(brief=True)["now"])

    def test_a_session_that_was_not_measured(self):
        self.write(self.said(3590, "x"))
        said = self.used()
        self.assertEqual((said["samples"], said["now"], said["peak_mb"], said["mac"]["load"]), ([], None, None, None))

    def test_what_cannot_be_read(self):
        self.working()
        self.assertEqual((self.used()["state"], self.used(brief=True)["state"]), ("starting", "starting"))
        self.write({"type": "a-new-kind"})
        self.assertEqual(self.used()["state"], "unread")

    def test_short_parts_go_to_the_one_before(self):
        parts = [[0, 100, "tests"], [100, 101, "reading"], [101, 200, "editing"], *([200 + 5 * n, 205 + 5 * n, "thinking" if n % 2 else "reading"] for n in range(8)), [300, 301, "other"]]
        said = json.loads(self.python(f"import used; print(json.dumps(used.drawn({parts!r}, 10)))"))
        self.assertEqual([p[2] for p in said], ["tests", "editing", "reading", "other"])
        self.assertEqual([p[:2] for p in said], [[0, 101], [101, 200], [200, 240], [300, 301]])

    def test_how_commands_are_sorted_and_named(self):
        calls = {"npm test -- a": ("test", "npm test"), "cd /x && A='b c' npm run build": ("build", "npm run build"), "timeout 60 python3 tests/a.py": ("test", "python3 tests/a.py"),
                 "npx tsc --noEmit": ("test", "npx tsc"), "gh pr checks --watch": ("ci", "gh pr"), "git -C /x status": ("other", "git status"), "git -c a=b commit -m x": ("other", "git commit"),
                 "python3 -m pytest x": ("test", "python3 -m pytest"), "python3 -c 'print(1)'": ("other", "python3 -c"), "rg 'a|b' src | head -5": ("read", "rg"), "cat a > b": ("other", "cat"),
                 "ls x 2>/dev/null; wc -l y": ("read", "ls"), "cat a && ./deploy": ("other", "cat"), "# why\n./x.sh a": ("other", "./x.sh"), "make": ("other", "make"), "set -e\nexport A=b && mkdir x; npm test": ("test", "npm test"), "mkdir x": ("other", "mkdir"), "": ("read", "")}
        said = json.loads(self.python(f"print(json.dumps([session.called('Bash', {{'command': c, 'description': 'Look'}}, '/t')[2:] for c in {list(calls)!r}]))"))
        self.assertEqual({c: tuple(s) for c, s in zip(calls, said, strict=True)}, calls)

    def test_nothing_secret_shows(self):
        self.write(self.step(300, "1", command=f"API_TOKEN={SECRET} ghp_{SECRET}"), self.result(200, "1"))
        self.agent("a", f"Look at ghp_{SECRET}", self.step(200, "1", "Read", file_path="a"))
        self.sample(250, 1.0, 1, top=[f"ghp_{SECRET}", 1, 1.0, 1])
        self.working()
        self.assertNotIn(SECRET, json.dumps(self.used()))

    def test_who_may_ask(self):
        self.write(self.said(3590, "x"))
        url = self.serve()
        self.assertEqual(self.get(url, "/api/used?session=s")[0], 200)
        self.assertEqual(json.loads(self.get(url, "/api/used?session=s&brief=1")[1]).keys(), {"state", "time", "now", "samples"})
        self.assertEqual(self.get(url, "/api/used?session=../s")[0], 404)
        self.assertEqual(self.get(url, "/api/used?session=s", **{"Sec-Fetch-Site": "cross-site"})[0], 403)
