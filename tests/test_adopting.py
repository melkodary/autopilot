"""The owner's own sessions as tasks: adopting one, what is known of it, when it is over, and that nothing takes it for a worker's."""
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

from base import PATHS
from test_sessions import Listed, id_of

HOUR = 3600
IMPORTS = ("import abilities, actions, adopted, agent, always, brake, data, github, history, merging, meter, nights, sessions, store, tasks, ui; "
           "act = lambda path, **sent: (actions.ACTIONS[path](sent), sent.get('answer')); ")


def pr(number):
    return f"https://github.com/o/one/pull/{number}"


class Adopting(Listed):
    def setUp(self):
        super().setUp()
        self.env["AUTOPILOT_ADOPTED"] = "0.2"
        self.remote("one")
        self.prs({})

    # Made-up sessions

    def python(self, code):
        """What this gives, in a program of its own, as the page's server and `watch` are."""
        code = f"import sys, json; sys.path[:0] = {PATHS}; {IMPORTS}print(json.dumps({code}))"
        p = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout.splitlines()[-1])

    def page(self):
        return self.python("data.answers['/sessions'].get()")

    def listed(self, *entries, **changed):
        """`watch` read this list just now."""
        self.opened(*entries)
        self.python("sessions.look()")
        if changed:
            (self.home / "sessions.json").write_text(json.dumps(self.kept() | changed))

    def did(self, n, dollars=1, made=(), branch=None, agent="", id=None, minutes=60):
        """Adds to the file of session n, or of its subagent, a request and the PRs that it made."""
        file = self.dir / "transcripts/p" / (f"{id_of(n)}/subagents/agent-{agent}.jsonl" if agent else f"{id_of(n)}.jsonl")
        file.parent.mkdir(parents=True, exist_ok=True)
        at = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()
        lines = [{"type": "assistant", "timestamp": at, **({"gitBranch": branch} if branch else {}), "message": {
            "id": id or os.urandom(4).hex(), "model": "claude-fable-5-2", "usage": {"input_tokens": 0, "output_tokens": round(dollars * 25000)}}}]
        lines += [{"type": "pr-link", "prNumber": m, "prUrl": pr(m), "sessionId": id_of(n), "timestamp": at} for m in made]
        with file.open("a") as f:
            f.writelines(json.dumps(line) + "\n" for line in lines)
        return file

    def adopt(self, n=0):
        refused, task = self.python(f"act('/adopt', session={id_of(n)!r})")
        self.assertIsNone(refused)
        return task

    def lines(self):
        return [e for e in map(json.loads, (self.home / "ledger.jsonl").read_text().splitlines()) if e.get("origin") == "adopted"]

    def over(self):
        return [(e["task"], e["why"]) for e in self.lines() if e["type"] == "result"]

    def own(self, ask=True):
        """{task: what the page says of it}, after GitHub was asked."""
        if ask:
            self.python("[adopted.check(store.load_config(), t) for t in history.adopted()]")
        return {t["id"]: t for t in self.python("data.answers['/queue'].get()['adopted']")}

    def numbers(self, task="one-mine"):
        return [(p["number"], p["state"]) for p in self.own()[task]["prs"]]

    def branch(self, name, number=None, state="OPEN", at="one"):
        """A branch with a commit on GitHub, and its PR."""
        main = self.git("one", "rev-parse", "main")
        tree = self.dir / f"tree-{name}"
        self.git("one", "worktree", "add", "-q", "-b", name, str(tree), main)
        (tree / f"{name}.txt").write_text("x\n")
        for args in (["add", "."], ["commit", "-qm", name], ["push", "-q", "origin", name]):
            subprocess.run(["git", *args], cwd=tree, env=self.env, check=True)
        self.git("one", "worktree", "remove", str(tree))
        if number:
            self.set_pr(number, name, state)

    def set_pr(self, number, branch, state):
        file = self.home / "prs.json"
        self.prs(json.loads(file.read_text()) | {pr(number): [branch, state, "main"]})

    def closed_for(self, hours, *ns):
        """Session 0, or these, closed so long ago, and the list is new."""
        for file in (self.dir / "transcripts/p").glob("*.jsonl"):
            os.utime(file, (time.time() - 30 * HOUR,) * 2)
        self.listed(missing={id_of(n): time.time() - hours * HOUR for n in ns or (0,)})

    def look_over(self):
        self.python("adopted.look()")
        return self.over()

    # Adopting

    def test_adopting_writes_one_line_and_changes_nothing_in_the_session(self):
        file = self.did(0)
        self.listed({"name": "Export the orders as CSV", "status": "idle"}, {"name": "Other"})
        before = file.read_bytes(), file.stat().st_mtime_ns, sorted((self.dir / "transcripts").rglob("*"))
        self.assertEqual(self.adopt(), "one-export-the-orders-as-csv")
        [line] = self.lines()
        self.assertEqual({k: v for k, v in line.items() if k != "at"}, {"type": "claim", "origin": "adopted", "agent": "claude", "task": "one-export-the-orders-as-csv", "repo": "one", "session": id_of(0)})
        self.own()
        self.assertEqual((file.read_bytes(), file.stat().st_mtime_ns, sorted((self.dir / "transcripts").rglob("*"))), before)
        rows = {s["name"]: s["adopted"] for s in self.page()["sessions"]}
        self.assertEqual(rows, {"Other": None, "Export the orders as CSV": "one-export-the-orders-as-csv"})

    def test_two_presses_at_once_are_one(self):
        self.listed({"name": "Mine"})
        code = f"import sys; sys.path[:0] = {PATHS}; {IMPORTS}print(act('/adopt', session={id_of(0)!r}))"
        both = [subprocess.Popen([sys.executable, "-c", code], env=self.env, stdout=subprocess.PIPE, text=True) for _ in range(4)]
        self.assertEqual({p.communicate()[0].strip() for p in both}, {"(None, 'one-mine')"})
        self.assertEqual(len(self.lines()), 1)

    def test_what_cannot_be_adopted(self):
        tree = self.root / "one/.claude/worktrees/autopilot-one-x-1234"
        (tree / "deep").mkdir(parents=True)
        self.add("t")
        self.work()
        worker = self.ledger("claim")[0]["session"]
        self.assertEqual(self.ledger("claim")[0]["origin"], "worker")
        self.listed({"name": "Mine"}, {"at": tree / "deep", "name": "In a task"}, {"sessionId": worker, "name": "autopilot: t"}, {"sessionId": None, "name": "No ID"})
        self.assertEqual({s["name"]: s["in_task"] for s in self.page()["sessions"]}, {"Mine": False, "In a task": True, "T": False, "No ID": False})
        for session, why in ((id_of(9), "isn't open any more"), (id_of(1), "folder of an autopilot task"), (worker, "Autopilot started"), (None, "isn't open any more")):
            with self.subTest(why):
                self.assertIn(why, self.python(f"act('/adopt', session={session!r})")[0])
        for changed, why in (({"adopts": False}, "Autopilot was just updated. Try again when the running task has ended"), ({"at": time.time() - 180}, "isn't up to date")):
            kept = self.kept()
            (self.home / "sessions.json").write_text(json.dumps(kept | changed))
            self.assertIn(why, self.python(f"act('/adopt', session={id_of(0)!r})")[0])
            self.assertEqual(self.page()["adopts"], changed.get("adopts", True))
            (self.home / "sessions.json").write_text(json.dumps(kept))
        self.assertEqual(self.lines(), [])

    def test_its_name_is_like_any_tasks(self):
        self.add("one-mine")
        self.listed({"name": "Mine"}, {"name": ""}, {"name": "one: fix it"}, {"name": "Mine"})
        self.assertEqual([self.adopt(n) for n in range(4)], ["one-mine-2", "one-session-0000", "one-fix-it", "one-mine-3"])
        self.assertIn("one-session-0000", self.python("sorted(tasks.known_tasks())"))
        self.assertIn("a session of yours that you adopted", self.add("u", "--after", "one-mine-2"))
        self.assertIsNone(self.python("act('/add', repo='one', name='Session 0000', task='x', sources='', after='', model='', effort='')")[0])
        self.assertEqual([t for t in self.states() if "session" in t], ["one-session-0000-2"])

    def test_put_away_and_adopted_again(self):
        self.listed({"name": "Mine"})
        self.did(0, 2)
        self.adopt()
        self.assertEqual(self.python("act('/put-away', task='one-mine')")[0], None)
        self.assertEqual((self.over(), self.own(), self.page()["sessions"][0]["adopted"]), ([("one-mine", "put away")], {}, None))
        self.assertEqual(self.python("nights.nights()"), [])  # without a PR it leaves no trace
        self.assertIsNone(self.python("act('/put-away', task='one-mine')")[0])
        self.assertEqual(len(self.over()), 1)
        self.listed({"name": "Called something else"})
        self.assertEqual(self.adopt(), "one-mine")
        self.assertEqual(list(self.own()), ["one-mine"])

    def test_put_away_while_watch_ends_it(self):
        self.listed({"name": "Mine"})
        self.adopt()
        self.python("[adopted.end(c, why) for c in [history.adopted()['one-mine']] for why in ('put away', 'gone')]")
        self.assertEqual(self.over(), [("one-mine", "put away")])

    # Nothing takes it for a worker's

    def have(self, n, hours=2, **more):
        """One that was adopted so long ago."""
        at = datetime.now(timezone.utc) - timedelta(hours=hours)
        with (self.home / "ledger.jsonl").open("a") as f:
            for line in ({"type": "claim"}, *([{"type": "result", "status": "over", **more}] if more else [])):
                f.write(json.dumps(line | {"origin": "adopted", "task": f"one-mine-{n}", "repo": "one", "session": id_of(n), "at": at.isoformat(timespec="seconds")}) + "\n")

    def test_the_queue_is_as_without_them(self):
        self.add("t")
        self.add("u", "--after", "t")
        self.opened({"name": "Mine"})

        def said():
            queue = self.python("data.queue()")
            return self.call("list"), self.call("next"), {k: v for k, v in queue.items() if k != "adopted"}, self.python("[always.program()['kind'], history.running(store.load_config()), nights.nights()]")
        for n in (0, 1):
            self.did(n)
        before = said()
        self.have(0)
        self.have(1)
        self.assertEqual(said(), before)
        self.watch()
        self.until(lambda: self.ledger(), "the task ran")
        time.sleep(1)
        self.assertEqual([r["status"] for r in self.ledger()], ["done"])

    def test_its_prs_do_not_count_as_waiting_for_review(self):
        self.limit(unreviewed_per_repo=1)
        for n, number in ((0, 41), (1, 42)):
            self.did(n, made=[number])
            self.branch(f"b{n}", number)
        self.listed({"name": "A"}, {"name": "B"})
        self.adopt(0)
        self.adopt(1)
        self.own()
        self.add("t")
        self.watch()
        self.until(lambda: [r["status"] for r in self.ledger()] == ["done"], "the task ran")
        self.assertEqual(self.python("data.queue()['needs']")[0]["task"], "t")

    def test_your_work_in_it_counts_as_yours_and_the_brake_stops_it(self):
        self.have(0)
        self.opened({"name": "Mine"})
        self.add("t")
        self.did(0, 1, minutes=1)
        self.python("agent.of().connect(True)")
        self.watch()
        self.says("you're working")
        self.stays_adopted()
        self.did(0, 21, minutes=0)
        self.until(lambda: (self.home / "stopped" / id_of(0)).exists(), "the brake")

    def stays_adopted(self):
        time.sleep(1)
        self.assertEqual([e for e in self.ledger("claim") if e.get("origin") != "adopted"], [])

    def test_its_end_does_not_hide_a_failure(self):
        def failed(n):
            with (self.home / "ledger.jsonl").open("a") as f:
                for line in ({"type": "claim", "run": "n"}, {"type": "result", "status": "failed"}):
                    f.write(json.dumps(line | {"task": f"t{n}", "repo": "one", "session": f"s-{n}", "branch": "b", "at": "2026-01-01T00:00:00+00:00"}) + "\n")
        failed(1)
        self.assertEqual(self.python("history.stopped_itself()"), None)
        self.have(0, why="merged", prs=[], cost=1, agents=0)
        failed(2)
        self.assertEqual(len(self.python("history.in_a_row()")), 2)
        self.assertTrue(self.python("history.stopped_itself()"))

    # What it cost

    def test_its_cost_counts_all_of_it_once(self):
        file = self.did(0, 3, id="a", minutes=60 * 24 * 5)
        self.did(0, 3, id="a")
        self.did(0, 2, agent="1")
        self.did(0, 2, agent="2")
        self.listed({"name": "Mine"})
        self.adopt()
        mine = self.own()["one-mine"]
        self.assertEqual((mine["cost"], mine["agents"]), (7, 2))
        said = self.python(f"(lambda f, file: [f.read()[{id_of(0)!r}].cost, (at := f.sums.reader.lines.read_to[file]) == file.stat().st_size, file.open('a').write(file.read_text().splitlines()[0].replace('\"a\"', '\"b\"') + chr(10)) > 0, "
                           f"f.read()[{id_of(0)!r}].cost, f.sums.reader.lines.read_to[file] > at])(adopted.Files(), adopted.Path({str(file)!r}))")
        self.assertEqual(said, [7, True, True, 10, True])

    def test_a_copy_and_its_original_share_what_both_hold(self):
        self.did(0, 3, id="a")
        self.did(1, 3, id="a")
        self.did(1, 5)
        self.did(0, 1)
        self.listed({"name": "Mine"}, {"name": "Copy"})
        self.adopt(1)
        reads = "{s[-1]: t.cost for s, t in f.read().items()}"
        both = self.python(f"(lambda f: [{reads}, adopted.adopt({id_of(0)!r}), {reads}])(adopted.files)")
        self.assertEqual(both, [{"1": 8}, "one-mine", {"0": 4, "1": 5}])
        self.assertEqual(self.python(f"(lambda f: {reads})(adopted.Files())"), {"0": 4, "1": 5})

    # Its branch and its PRs

    def test_all_prs_it_made_and_the_one_of_its_branch(self):
        for name, number, state in (("a", 39, "MERGED"), ("b", 41, "CLOSED"), ("c", 44, "OPEN"), ("d", 50, "OPEN")):
            self.branch(name, number, state)
        self.did(0, made=[39, 41, 44], branch="c")
        self.did(1, branch="d")
        self.git("one", "checkout", "-q", "c")
        self.listed({"name": "Mine"}, {"name": "Gone", "at": "one/no-such-folder"})
        self.adopt(0)
        self.adopt(1)
        self.assertEqual(self.numbers(), [(44, "open"), (41, "closed"), (39, "merged")])
        self.assertEqual(self.numbers("one-gone"), [(50, "open")])  # the last branch in its file
        self.assertEqual([self.own(ask=False)[t]["branch"] for t in ("one-mine", "one-gone")], ["c", "d"])

    def test_a_pr_that_nobody_looked_at_has_no_state(self):
        self.did(0, made=[41])
        self.listed({"name": "Mine"})
        self.adopt()
        self.assertEqual([(p["number"], p["state"]) for p in self.own(ask=False)["one-mine"]["prs"]], [(41, None)])

    def test_github_is_not_asked_about_main_or_no_branch(self):
        self.did(0)
        self.listed({"name": "Mine"})
        self.adopt()
        asks = "[setattr(github, 'look_for_pr', lambda *a: sys.exit('asked')), adopted.check(store.load_config(), 'one-mine')][1]"
        self.assertTrue(self.python(asks))
        self.assertEqual(self.own()["one-mine"]["branch"], "main")
        self.assertEqual(self.can()["merge"], ["no", "No PR yet: its folder is on main."])
        self.git("one", "checkout", "-q", "--detach")
        self.assertTrue(self.python(asks))
        self.assertEqual((self.own()["one-mine"]["branch"], self.own()["one-mine"]["prs"]), ("", []))

    def test_a_workers_pr_is_not_its_own_but_one_it_made_stays(self):
        self.add("t")
        self.branch("mine", 41)
        done = self.work(PR=pr(40))
        self.git("one", "push", "-q", "origin", done["branch"])
        self.set_pr(40, done["branch"], "OPEN")
        self.add("r", "--source", pr(41), source=None, type="review")
        self.limit(unreviewed_per_repo=9)
        self.assertEqual(self.work(PR=pr(41)).get("pr"), pr(41))
        self.did(0, made=[41])
        self.did(1, branch=done["branch"])
        self.listed({"name": "Mine"}, {"name": "Beside", "at": "one/gone"})
        self.adopt(0)
        self.adopt(1)
        self.assertEqual((self.numbers(), self.numbers("one-beside")), ([(41, "open")], []))
        self.assertTrue(self.about(41)["can"])

    # What it can do

    def can(self, task="one-mine"):
        return {a["what"]: [a["can"], a["why"]] for a in self.own()[task]["can"]}

    def about(self, number, task="one-mine", link=None):
        return self.python(f"ui.adopted_pr({task!r}, {link or pr(number)!r})")

    def test_what_an_adopted_one_can_do(self):
        self.branch("a", 41)
        self.did(0, made=[41])
        self.did(1)
        self.git("one", "checkout", "-q", "-b", "no-pr")
        self.listed({"name": "Mine"}, {"name": "None"})
        self.adopt(0)
        self.adopt(1)
        self.assertEqual(self.can(), {"history": ["yes", "It is in the nights once it is over. Its cost is counted apart from the workers\u2019."], "merge": ["yes", "PR 41 is open, and can be merged from here."],
                                      "report": ["no", "A session that autopilot didn\u2019t start was never asked for a report."], "follow_up": ["no", "Started outside autopilot"]})
        self.assertEqual(self.can("one-none")["merge"], ["no", "No PR yet."])
        self.config["repos"] = [r for r in self.config["repos"] if r["name"] != "one"]
        self.save_config()
        self.python("sessions.look()")
        self.assertEqual((self.can()["merge"], self.page()["sessions"], self.page()["closed"]), (["lost", "The repo one isn\u2019t in config.json any more."], [], []))
        self.assertIn("isn\u2019t in config.json", self.python(f"act('/merge', task='one-mine', pr={pr(41)!r}, head='x', failed=False)")[0])

    def test_none_of_its_prs_is_open(self):
        self.branch("a", 41, "CLOSED")
        self.did(0, made=[41])
        self.listed({"name": "Mine"})
        self.adopt()
        self.assertEqual(self.can()["merge"], ["no", "None of its PRs is open."])

    def test_what_a_workers_task_can_do(self):
        def can(event):
            return self.python(f"{{k: [a.can, a.why] for k, a in abilities.of(store.load_config(), {event!r}).items()}}")
        self.add("t")
        self.assertEqual(can({"task": "t", "repo": "one", "session": "s", "status": "failed"}), {
            "history": ["yes", ""], "merge": ["no", "It has no PR."], "report": ["no", "It hasn\u2019t reported yet."], "follow_up": ["no", "It isn\u2019t done yet."]})
        done = self.work(PR=pr(40))
        (self.dir / "transcripts/p").mkdir()
        (self.dir / f"transcripts/p/{done['session']}.jsonl").write_text("{}\n")
        last = self.ledger()[-1]
        self.assertEqual({k: v[0] for k, v in can(last).items()}, dict.fromkeys(("history", "merge", "report", "follow_up"), "yes"))
        (self.dir / f"transcripts/p/{done['session']}.jsonl").unlink()
        self.assertEqual(can(last)["follow_up"], ["lost", self.python("__import__('follow_up').FORGOTTEN")])

    # Merging

    def test_one_of_two_prs_is_merged(self):
        self.branch("a", 41)
        self.branch("b", 44)
        self.did(0, made=[41, 44])
        self.listed({"name": "Mine"})
        self.adopt()
        said = self.about(41)
        self.assertEqual((said["can"], said["number"]), (True, 41))
        self.assertIn("isn't one of this session's", self.python(f"act('/merge', task='one-mine', pr={pr(45)!r}, head='x', failed=False)")[0])
        self.assertTrue(self.python(f"act('/merge', task='one-mine', pr={pr(41)!r}, head={'0' * 40!r}, failed=False, how={said['how']!r})")[0])
        self.assertEqual(self.numbers(), [(44, "open"), (41, "open")])
        self.assertEqual(self.python(f"act('/merge', task='one-mine', pr={pr(41)!r}, head={said['head']!r}, failed=False, how={said['how']!r})"), [None, ""])
        self.assertEqual(self.numbers(), [(44, "open"), (41, "merged")])
        self.assertTrue(self.about(44)["can"])
        self.assertEqual([(e["origin"], e["task"]) for e in self.lines() if e["type"] == "merge"], [("adopted", "one-mine")])
        self.assertTrue((self.root / "one/a.txt").exists())  # main was pulled

    def test_two_prs_with_the_same_number_in_two_repos(self):
        self.branch("a", 41)
        other = "https://github.com/o/two/pull/41"
        file = self.did(0, made=[41])
        with file.open("a") as f:
            f.write(json.dumps({"type": "pr-link", "prUrl": other}) + "\n")
        self.prs(json.loads((self.home / "prs.json").read_text()) | {other: ["a", "OPEN", "main"]})
        self.remote("two")
        self.git("two", "push", "-q", "origin", "main:a")
        self.listed({"name": "Mine"})
        self.adopt()
        self.assertEqual(len(self.numbers()), 2)
        head = self.about(41)["head"]
        self.assertEqual(self.about(41, link=other)["can"], False)
        self.assertTrue(self.python(f"act('/merge', task='one-mine', pr={other!r}, head={head!r}, failed=False, how='squash')")[0])
        self.assertEqual([state for _, state in self.numbers()], ["open", "open"])

    def test_conflicts_are_for_its_own_session(self):
        self.branch("a", 41)
        self.did(0, made=[41])
        self.listed({"name": "Mine"})
        self.adopt()
        (self.home / "github.json").write_text(json.dumps({"pr": {"mergeable": "CONFLICTING", "mergeStateStatus": "DIRTY"}}))
        said = self.about(41)
        self.assertEqual((said["can"], said.get("conflict"), said["text"]), (False, None, "It conflicts with main. Ask its session to resolve it, or queue a PR review that links it."))

    # When it is over

    def merged(self, state="MERGED", made=(41,)):
        self.branch("a", 41, state)
        self.did(0, 2, made=made)
        self.did(0, 1, agent="1")
        self.listed({"name": "Mine"})
        self.adopt()

    def test_over_once_it_was_closed_for_a_day(self):
        self.merged("OPEN")
        self.listed()
        self.assertEqual(self.page()["closed"], [id_of(0)])
        since = self.kept()["missing"][id_of(0)]
        self.listed()
        self.assertEqual(self.kept()["missing"][id_of(0)], since)
        self.closed_for(25)
        self.assertEqual(self.look_over(), [])  # its PR is open
        self.ends(pr(41))
        self.listed({"name": "Mine"})
        self.assertEqual((self.kept()["missing"], self.page()["closed"], self.look_over(), len(self.lines())), ({}, [], [], 1))
        self.closed_for(23)
        self.assertEqual(self.look_over(), [])
        self.closed_for(25)
        self.assertEqual(self.look_over(), [("one-mine", "merged")])
        end = self.lines()[-1]
        self.assertEqual((end["status"], end["prs"], end["cost"], end["agents"], end["repo"]), ("over", [pr(41)], 3, 1, "one"))
        self.assertEqual(self.look_over(), [("one-mine", "merged")])
        [night] = self.python("nights.nights()")
        self.assertEqual((night["headline"], night["tasks"]), ("Nothing ran", []))
        self.assertEqual([(t["name"], t["how"], t["cost"], t["agents"], t["prs"], t["lost"]) for t in night["adopted"]], [("Mine", "Merged", 3, 1, [pr(41)], "")])
        self.listed({"name": "Mine"})
        self.assertEqual((self.page()["sessions"][0]["adopted"], self.adopt()), (None, "one-mine"))

    def test_used_again_while_watch_was_off(self):
        self.merged()
        self.closed_for(25)
        self.did(0)
        self.assertEqual(self.look_over(), [])

    def test_closed_without_a_merge(self):
        self.merged("CLOSED")
        self.closed_for(25)
        self.assertEqual(self.look_over(), [("one-mine", "closed")])
        self.assertEqual(self.python("nights.nights()[0]['adopted'][0]['how']"), "Closed without a merge")

    def test_one_open_pr_keeps_it(self):
        self.branch("b", 44)
        self.merged(made=(41, 44))
        self.closed_for(25)
        self.assertEqual(self.look_over(), [])

    def test_the_open_pr_of_its_branch_keeps_it_but_a_merged_one_never_ends_it(self):
        self.merged()
        self.branch("b", 50)
        self.did(0, branch="b")
        self.branch("c", 51, "MERGED")
        self.did(1, branch="main")
        self.listed({"name": "Mine"}, {"name": "Quiet"})
        self.adopt(1)
        self.git("one", "checkout", "-q", "c")
        self.assertEqual(self.numbers("one-quiet"), [(51, "merged")])  # it is open, so the folder tells
        self.closed_for(25, 0, 1)
        self.assertEqual((self.look_over(), self.numbers("one-quiet")), ([], []))  # closed, its file tells
        self.ends(pr(50))
        self.assertEqual(self.look_over(), [("one-mine", "merged")])

    def test_what_is_not_sure_decides_nothing(self):
        self.merged()
        self.did(0, branch="b")
        day = {id_of(0): time.time() - 25 * HOUR}
        for changed in ({"at": time.time() - 180}, {"unread": 1}, {"failed": "no"}):
            with self.subTest(changed):
                self.listed(missing=day, **changed)
                self.assertEqual(self.look_over(), [])
        self.closed_for(25)
        self.assertEqual(self.python("[setattr(github, 'look_for_pr', lambda *a: (False, None)), adopted.look()][1]"), None)
        self.assertEqual(self.over(), [])
        for code in ("setattr(github, 'pr_view', lambda *a: None)", "setattr(store, 'load_config', lambda c=store.load_config(): c | {'repos': []})"):
            self.python(f"[{code}, adopted.look()][1]")
            self.assertEqual(self.over(), [])
        self.assertEqual(self.look_over(), [("one-mine", "merged")])

    def test_what_could_not_be_read_may_be_the_adopted_one(self):
        self.merged()
        self.prints(json.dumps([{"name": "odd"}]))
        self.opened({"name": "Other", "sessionId": id_of(5)}, {"name": "Odd", "cwd": None, "sessionId": None})
        self.python("sessions.look()")
        self.assertEqual((self.kept()["unread"], self.kept()["missing"], self.page()["closed"]), (1, {}, []))

    def test_one_whose_file_is_deleted_is_gone(self):
        self.merged()
        (self.dir / "transcripts/p" / f"{id_of(0)}.jsonl").unlink()
        shutil.rmtree(self.dir / "transcripts/p" / id_of(0))
        self.assertEqual(self.look_over(), [])  # it is still open
        self.listed()
        self.assertEqual(self.look_over(), [("one-mine", "gone")])
        self.assertNotIn("cost", self.lines()[-1])
        [ended] = self.python("nights.nights()[0]['adopted']")
        self.assertEqual((ended["how"], ended["lost"], ended["cost"], ended["prs"]), ("Gone", "Claude Code has no file of its session, so its cost and its PRs aren\u2019t known.", None, []))

    def test_a_night_counts_only_the_tasks(self):
        self.limit(unreviewed_per_repo=9)
        for t in ("t", "u"):
            self.add(t)
            self.work(run=f"{datetime.now():%Y-%m-%d}")
        self.merged()
        self.closed_for(25)
        self.look_over()
        [night] = self.python("nights.nights()")
        self.assertEqual((night["headline"], len(night["tasks"]), len(night["adopted"])), ("Two finished", 2, 1))

    def test_watch_ends_it_by_itself(self):
        self.merged()
        self.opened()
        self.env["AUTOPILOT_SESSIONS"] = "60"
        self.closed_for(25)
        self.watch(AUTOPILOT_SESSIONS="60")
        self.python("store.write_whole(sessions.KEPT, json.dumps(sessions.kept() | {'missing': {%r: 1}}))" % id_of(0))
        self.until(self.over, "its end")
        self.assertEqual(self.over(), [("one-mine", "merged")])
