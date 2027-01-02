"""The page's data, and its server."""
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from base import Base, PATHS, PATIENCE, ROOT


class Page(Base):
    def old_night(self, run, why):
        """What a nightly run wrote when it closed, before autopilot ran all the time. The page still shows it."""
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "end", "run": run, "why": why, "usage": None, "at": "2026-01-01T00:00:00+00:00"}) + "\n")

    def test_its_data_survives_a_failed_fetch_and_a_stopped_run(self):
        self.add("t")
        self.work()
        self.add("s", repo="two")
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        p.terminate()
        p.communicate()
        self.old_night("n", "Done.")
        self.git("one", "remote", "add", "origin", str(self.dir / "gone.git"))
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps([data.nights(), data.queue()]))"
        p = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        nights, queue = json.loads(p.stdout)
        self.assertEqual((nights[0]["headline"], nights[0]["summary"]), ("One finished, one stopped early", "Two tasks ran. Done."))
        self.assertEqual(nights[0]["id"], "n")
        self.assertEqual([(n["name"], n["title"]) for n in queue["needs"]], [("T", "T")])
        self.assertEqual(len(queue["tonight"]), 1)

    def test_those_that_wait_for_a_slow_answer_share_the_next_one(self):
        code = f"""import sys, threading, time; sys.path[:0] = {PATHS}; import data
made, gate, got = [], threading.Event(), []
def make():
    made.append(1)
    gate.wait(20)
    if len(made) == 2:
        raise ValueError("once")
    return len(made)
def get():
    try:
        got.append(slow.get())
    except ValueError:
        got.append("failed")
slow = data.Cached(make, 0)
threads = [threading.Thread(target=get) for _ in range(6)]
threads[0].start()
while not made:
    time.sleep(.01)
for t in threads[1:]:
    t.start()
time.sleep(1)
gate.set()
for t in threads:
    t.join()
slow.forget()
print(got, len(made), slow.get())"""
        said = subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True)
        self.assertEqual(said.strip(), "[1, 'failed', 3, 3, 3, 3] 3 4")  # the one after the failure is for all that still wait

    def test_what_ran_by_hand_shares_its_day(self):
        for id, run in (("a", "2026-01-02"), ("b", "2026-01-02-by-hand")):
            self.add(id)
            self.work(run=run)
        night, = self.ui("data.nights()")
        self.assertEqual((night["id"], night["label"]), ("2026-01-02", "Fri 2 Jan"))
        self.assertEqual([(t["task"], t["by_hand"]) for t in night["tasks"]], [("a", False), ("b", True)])

    def test_older_reports_have_the_same_sections(self):
        self.add("t")
        self.work()
        result, = self.ledger()
        result["report"] = {"status": "done", "branch": "b", "pr": "", "built": "x", "checks": "Tests passed.\n\nLint: not run.",
                            "decisions": [{"what": "w", "if_you_disagree": "i"}], "left": "Deploy it to app.example. Then look at it.", "question": result["report"]["question"]}
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps(result) + "\n")
        task = self.ui("data.nights()")[0]["tasks"][0]
        self.assertEqual([c["what"] for c in task["checks"]], ["Tests passed.", "Lint: not run."])
        self.assertEqual((task["left"], task["changes"], task["noticed"], task["split"]), (["Deploy it to app.example.", "Then look at it."], [], [], None))
        card = self.ui("data.queue()")["needs"][0]
        self.assertEqual([card[k] for k in ("text", "left", "checks", "decisions")], ["x", *(task[k] for k in ("left", "checks", "decisions"))])

    def test_a_question_comes_with_the_name_of_its_task(self):
        self.add("one-t")
        self.work("blocked")
        result, = self.ledger()
        result["report"]["question"] = {"ask": "Which one?", "why": "y", "recommend": "r"}
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps(result) + "\n")
        card, = self.ui("data.queue()['needs']")
        self.assertEqual((card["name"], card["title"]), ("T", "Which one?"))
        # Since when it needs the owner: when it ended.
        self.assertEqual(card["at"], int(datetime.fromisoformat(result["at"]).timestamp() * 1000))

    def test_a_task_shows_its_cost_and_its_subagents(self):
        """A worker that was paused: each part shows what was spent and started in it."""
        parts = [{"type": "claim", "run": run, "branch": "b", "pid": 1, "task": "t", "repo": "one", "version": "v", "session": "s", "at": at}
                 for run, at in (("2026-01-01", "2026-01-01T10:00:00+00:00"), ("2026-01-02", "2026-01-02T10:00:00+00:00"))]
        (self.home / "ledger.jsonl").write_text("".join(json.dumps(p) + "\n" for p in parts))
        self.assertEqual([(n["tasks"][0]["cost"], n["tasks"][0]["agents"]) for n in self.ui("data.nights()")], [("", None)] * 2)

        def said(at):
            return {"type": "assistant", "timestamp": at}

        def cost(dollars, **more):
            return {"type": "cost-state", "totalCostUSD": dollars, **more}
        folder = self.dir / "transcripts/a-project"
        (folder / "s/subagents/deeper").mkdir(parents=True)
        lines = [said("2026-01-01T10:01:00.000Z"), cost(1.5), said("2026-01-02T10:01:00.000Z"), cost(4, hasUnknownModelCost=True)]
        (folder / "s.jsonl").write_text("\n".join(map(json.dumps, lines)) + '\n{"timestamp": "cut o')
        for file, at, about in (
                ("agent-1", "2026-01-01T10:05:00.000Z", {"agentType": "general-purpose", "description": "Review it", "model": "opus", "effort": "high"}),
                ("deeper/agent-2", "2026-01-02T10:09:00.000Z", {"agentType": "general-purpose", "description": "Fix it"}),
                ("agent-3", "2026-01-02T10:05:00.000Z", {"agentType": "Explore", "description": "Find it", "model": "claude-haiku-5-5"}),
                ("agent-4", "2026-01-02T10:06:00.000Z", {"stoppedForCopy": True})):
            (folder / f"s/subagents/{file}.meta.json").write_text(json.dumps(about))
            (folder / f"s/subagents/{file}.jsonl").write_text(json.dumps(said(at)) + "\n")
        second, first = (n["tasks"][0] for n in self.ui("data.nights()"))
        self.assertEqual((first["cost"], first["agents"]), ("$1.50 at API prices", [{"role": "Review it", "on": "Opus, high effort"}]))
        self.assertEqual({first["task"], second["task"]}, {"t"})  # how the task's own page finds its runs
        self.assertEqual((second["cost"], second["agents"]), ("At least $2.50 at API prices", [
            {"role": "Find it", "on": "Explore, Haiku 5.5"}, {"role": "Fix it", "on": ""}]))
        for odd in ({}, {"totalCostUSD": None}, {"totalCostUSD": "1.2"}):  # kept in another way than we know
            (folder / "s.jsonl").write_text(json.dumps(said("2026-01-02T10:01:00.000Z")) + "\n" + json.dumps({"type": "cost-state", **odd}) + "\n")
            self.assertEqual(self.ui("data.nights()")[0]["tasks"][0]["cost"], "")

    def test_a_task_shows_why_the_work_was_split_that_way(self):
        self.add("t")
        self.work("done")
        self.assertEqual(self.ui("data.nights()")[0]["tasks"][0]["split"], "Alone: small")

    def test_a_run_that_went_on_after_a_pause_is_marked_except_for_its_last_part(self):
        parts = [{"type": "claim", "run": f"2026-01-0{day}", "branch": "b", "pid": 1, "task": "t", "repo": "one", "version": "v", "session": "s",
                  "at": f"2026-01-0{day}T10:00:00+00:00"} for day in (1, 2, 3)]
        (self.home / "ledger.jsonl").write_text("".join(json.dumps(p) + "\n" for p in parts))
        self.assertEqual([n["tasks"][0]["resumed"] for n in self.ui("data.nights()")], [True, True, False])

    def test_a_task_out_of_attempts_says_so_whatever_the_limit(self):
        self.limit(attempts=1)
        self.add("t")
        self.work("empty")
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps(data.queue()))"
        out = subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True)
        self.assertIn("no attempts left", json.loads(out)["needs"][0]["text"])

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def test_a_task_that_crashed_without_a_result_can_be_tried_again(self):
        self.limit(attempts=1, stale_claim_hours=0)
        self.add("t")
        self.work("empty")
        ledger = self.home / "ledger.jsonl"
        ledger.write_text(ledger.read_text().splitlines()[0] + "\n")
        card, = self.ui("data.queue()['needs']")
        self.assertTrue(card["stuck"])
        self.assertIn("without leaving a result", card["text"])
        self.assertIsNone(self.ui("actions.try_again('t')"))
        self.assertIsNone(self.ui("actions.try_again('t')"))  # already ready: nothing to complain about
        self.assertEqual(len(self.ledger("retry")), 1)
        self.assertEqual(self.ui("data.queue()['needs']"), [])

    def test_a_stuck_task_opens_with_its_notes(self):
        opened = self.dir / "opened"
        fake = self.dir / "bin/open"
        fake.write_text(f'#!/bin/sh\necho "$@" > "{opened}"\n')
        fake.chmod(0o755)
        self.add("t")
        self.work("blocked")
        self.assertTrue(self.ui("data.queue()['needs']")[0]["stuck"])
        self.assertIsNone(self.ui("actions.open_task('t')"))
        self.assertEqual(opened.read_text().split(), ["-t", str(self.home / "queue/t.toml"), str(self.root / "one/docs/a.md")])
        (self.root / "one/docs/a.md").unlink()
        self.assertIn("a.md isn't in your checkout", self.ui("actions.open_task('t')"))
        self.assertIn("isn't in the queue", self.ui("actions.open_task('nope')"))

    def test_the_form_adds_what_the_command_would(self):
        def add(**fields):
            form = {"repo": "one", "name": "Saved searches", "task": " Say \"hi\"\nthen $5 ", "sources": "", "after": "", "model": "opus", "effort": "low"}
            return self.ui(f"actions.add_task({form | fields!r})")
        self.assertIsNone(add(sources="docs/a.md\n\n  https://example.com/x \n"))
        self.assertIsNone(add(name="One: again", after="one-saved-searches"))
        tasks = {t["id"]: t for t in self.call("list")["tasks"]}
        first = tasks["one-saved-searches"]
        self.assertEqual((first["instruction"], first["sources"]), ('Say "hi"\nthen $5', ["docs/a.md", "https://example.com/x"]))
        self.assertEqual((first["model"], first["effort"], first["state"]), ("opus", "low", "ready"))
        self.assertIn("waits for one-saved-searches", tasks["one-again"]["state"])
        for problem, fields in (("No such file in one: docs/no.md", {"sources": "docs/no.md"}), ("letters a to z or digits", {"name": "?!"}),
                                ("The task is empty", {"task": " "}), ("does not let fable", {"repo": "two", "model": "fable"}),
                                ("Nope is not in config", {"repo": "nope"})):
            self.assertIn(problem, add(**fields))
        self.assertIn("letters a to z", add(name="\u0628\u062d\u062b"))
        self.assertIsNone(add(name="Caf\u00e9 r\u00e9sum\u00e9", task="\u0628\u062d\u062b \x7f"))
        self.assertEqual({t["id"]: t["instruction"] for t in self.call("list")["tasks"]}["one-cafe-resume"], "\u0628\u062d\u062b \x7f")
        self.call("remove", "one-cafe-resume")
        self.assertEqual(len(self.states()), 2)
        form = self.ui("data.queue()['form']")
        self.assertEqual((form["repos"], {t["id"] for t in form["earlier"]}), (["one", "two"], {"one-saved-searches", "one-again"}))

    def test_the_page_edits_orders_and_runs(self):
        for id in ("one-a", "one-b", "one-c"):
            self.add(id)
        queue = self.ui("data.queue()")
        self.assertEqual([t["id"] for t in queue["tonight"]], ["one-a", "one-b", "one-c"])
        self.assertTrue(all(t["ready"] and t["able"] for t in queue["tonight"]))
        self.assertIsNone(self.ui("actions.set_order(['one-c', 'finished-meanwhile', 'one-a'])"))
        self.assertEqual([t["id"] for t in self.ui("data.queue()['tonight']")], ["one-c", "one-a", "one-b"])
        old = queue["edit"]["one-b"]
        form = {k: old[k] for k in ("sources", "after", "model", "effort", "stamp")} | {"id": "one-b", "task": "Answer: yes", "after": "one-a\none-c"}
        problem, sent = self.ui(f"(lambda f: [actions.edit_task(f), f])({form!r})")
        self.assertIsNone(problem)
        self.assertIn("has changed since", self.ui(f"actions.edit_task({form!r})"))
        new = self.ui("data.queue()")
        self.assertEqual((new["edit"]["one-b"]["task"], new["edit"]["one-b"]["after"]), ("Answer: yes", "one-a\none-c"))
        said = json.loads(sent["answer"])  # what the page shows until it has read the queue again
        self.assertEqual(said["edit"], new["edit"]["one-b"])
        self.assertEqual(said["about"], {k: new["waiting"][0][k] for k in said["about"]})
        self.assertEqual((said["about"]["task"], said["about"]["after"]), ("Answer: yes", ["A", "C"]))
        self.assertFalse(new["waiting"][0]["able"])
        self.assertEqual((new["waiting"][0]["note"], new["waiting"][0]["after"]), ("Waits for A to be done", ["A", "C"]))
        self.assertIn("can't run now: waits for one-a", self.ui("actions.run_now('one-b')"))
        self.env["FAKE"] = "slow"
        self.assertIsNone(self.ui("actions.run_now('one-c')"))
        self.wait_for("working")  # it outlives the process that started it
        running = self.ui("[data.nights()[0], data.queue()]")
        self.assertNotIn("by hand", running[0]["label"])
        self.assertTrue(running[0]["tasks"][-1]["by_hand"])
        self.assertNotIn("one-c", running[1]["edit"])
        self.assertTrue(running[1]["tonight"][0]["able"])  # next to it
        self.assertEqual([r["id"] for r in running[1]["runs"]], ["one-c"])
        now = running[1]["running"]
        self.assertEqual((now["id"], now["name"], now["repo"], now["led"], now["task"]),
                         ("one-c", "C", "one", "Opus, high effort", "Build it."))
        self.assertEqual((running[1]["runs"], now["session"]), ([now], self.ledger("claim")[-1]["session"]))
        os.kill(int((self.home / "pid").read_text()), signal.SIGTERM)
        end = time.time() + PATIENCE
        while not self.ledger():
            self.assertLess(time.time(), end)
            time.sleep(0.05)

    AGENTS = "## The agents\n\n| Phase | Work | Model | Effort | Why |\n|-|-|-|-|-|\n| 1: {} | Build | sonnet | low | x |\n| All of it | Review | fable | low | x |\n"

    def plans(self, asked="data.queue()"):
        """{task: its panel "Phases"}, of all that are next or waiting."""
        return {t["id"]: t.get("plan") for kind in ("tonight", "waiting") for t in self.ui(asked)[kind]}

    def test_a_build_shows_the_phases_of_the_spec_on_main(self):
        self.remote("two")
        self.git("two", "checkout", "-qb", "draft")
        (self.root / "two/docs/s.md").write_text(self.AGENTS.format("first"))
        self.commit("two")
        self.assertIsNone(self.add("b", type="build", repo="two", source="docs/s.md").get("error"))
        self.assertEqual(self.plans()["b"], {"phases": [], "says": "Its spec isn\u2019t on main yet, so its phases can\u2019t be read."})
        self.git("two", "checkout", "-q", "main")
        self.write("two", {"docs/s.md": self.AGENTS.format("first")})
        found = self.plans()["b"]
        self.assertEqual(([p["name"] for p in found["phases"]], found["says"]), (["first", "All of it"], ""))  # also with fable to review, which this repo does not let implement
        self.assertEqual(self.plans("data.saved_queue()")["b"], found)
        self.write("two", {"docs/s.md": self.AGENTS.format("changed")})
        self.assertEqual(self.plans()["b"]["phases"][0]["name"], "changed")
        self.write("two", {"docs/s.md": self.AGENTS.replace("sonnet", "gpt").format("x")})
        self.assertEqual(self.plans()["b"], {"phases": [], "says": 'The table of agents in its spec can\u2019t be read: row 1 has the model "gpt".'})

    def test_the_spec_is_the_first_source_with_the_table_and_only_a_build_has_phases(self):
        self.write("one", {"docs/s.md": self.AGENTS.format("first"), "docs/t.md": self.AGENTS.format("second")})
        self.add("first", "--source", "docs/s.md", "--source", "docs/t.md", type="build")  # docs/a.md has no heading
        self.add("none", type="build")
        self.add("link", type="build", source="https://example.com/s.md")
        self.add("research", type="research", source="docs/s.md")
        for id in ("g1", "g2"):
            self.add(id, type="build", source="docs/s.md")
        group = self.call("group", "g1", "g2")["grouped"]
        found = self.plans()
        self.assertEqual(found["first"]["phases"][0]["name"], "first")
        self.assertEqual(found["none"], {"phases": [], "says": "No phases found in its spec. The worker decides who does what."})
        self.assertEqual((found["link"], found["research"], found[group]), (None, None, None))
        self.assertEqual([m["plan"] for t in self.ui("data.queue()['tonight']") if t["id"] == group for m in t["group"]], [None, None])

    def test_a_spec_that_git_cannot_read_has_no_panel(self):
        self.write("one", {"docs/s.md": self.AGENTS.format("first")})
        self.add("b", type="build", source="docs/s.md")
        self.add("other", type="build")
        blob = self.git("one", "rev-parse", "main:docs/s.md")
        (self.root / "one/.git/objects" / blob[:2] / blob[2:]).unlink()
        found = self.plans()
        self.assertIsNone(found["b"])
        self.assertEqual(found["other"]["phases"], [])
        (self.root / "one/.git").rename(self.root / "gone")  # a folder that is no repo
        self.assertEqual(self.plans(), {"b": None, "other": None})

    def test_editing_a_build_needs_no_connection(self):
        self.write("one", {"docs/s.md": self.AGENTS.format("first")})
        self.remote("one")
        self.add("b", type="build", source="docs/s.md")
        old = self.ui("data.queue()")["edit"]["b"]
        (self.dir / "one.git").rename(self.dir / "gone.git")
        kept = (self.home / "git.json").read_text()
        form = {k: old[k] for k in ("type", "sources", "after", "model", "effort", "stamp")} | {"id": "b", "task": "Only this"}
        problem, sent = self.ui(f"(lambda f: [actions.edit_task(f), f])({form!r})")
        self.assertIsNone(problem)
        self.assertEqual(json.loads(sent["answer"])["about"]["plan"]["phases"][0]["name"], "first")
        self.assertEqual((self.home / "git.json").read_text(), kept)  # what is kept of the other tasks

    def usage(self, text=None):
        (self.home / "usage").write_text(text or "")
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps(data.usage()))"
        found = json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))
        return found, {l["key"]: l for l in found["limits"]}

    @staticmethod
    def text(weekly, resets, fable=10, five=16):
        when = f"{resets:%b} {resets.day} at {resets.hour % 12 or 12}{resets:%p}".replace("AM", "am").replace("PM", "pm")
        return (f"You are using your subscription\n\nCurrent session: {five}% used \u00b7 2h 18m of 5h \u00b7 resets {when} (UTC)\n"
                f"Current week (all models): {weekly}% used \u00b7 day 5 of 7 \u00b7 resets {when} (UTC)\n"
                f"Current week (Fable): {fable}% used \u00b7 resets {when} (UTC)\n")

    def test_live_usage_warns_when_a_limit_is_over_its_mark(self):
        now = datetime.now(timezone.utc)
        found, limits = self.usage(self.text(95, now + timedelta(days=3)))
        self.assertTrue(found["live"])
        self.assertEqual([l["used"] for l in found["limits"]], [16, 95, 10])
        self.assertIn("95% used. Nothing starts until it resets on", limits["weekly"]["warning"])
        self.assertIsNone(limits["fable"]["warning"])
        self.assertIsNone(self.usage(self.text(79, now + timedelta(days=3)))[1]["weekly"]["warning"])
        self.assertIn("Fable tasks", self.usage(self.text(5, now + timedelta(days=3), fable=80))[1]["fable"]["warning"])

    def test_usage_falls_back_to_the_last_reading(self):
        self.assertEqual(self.usage()[0]["limits"], [])
        (self.home / "usage.json").write_text(json.dumps({"usage": {"five_hour": 99, "weekly": 95, "fable": 74}, "at": "2026-01-01T00:00:00+00:00"}))
        for text in (None, "Usage: plenty left"):
            found, limits = self.usage(text)
            self.assertFalse(found["live"])
            self.assertTrue(found["saved"])
            self.assertIn("95% used at the last reading", limits["weekly"]["warning"])
            self.assertIsNone(limits["five_hour"]["warning"])

    def test_reset_times_are_read(self):
        sys.path[:0] = PATHS
        import claude
        now = datetime(2026, 12, 30, 22, 0, tzinfo=timezone.utc)
        for text, want in (("resets Dec 31 at 12am (UTC)", (2026, 12, 31, 0, 0)), ("resets Jan 2 at 8:30pm (UTC)", (2027, 1, 2, 20, 30)),
                           ("resets Dec 31 at 12pm (Europe/Berlin)", (2026, 12, 31, 11, 0)), ("resets 11pm (UTC)", (2026, 12, 30, 23, 0)),
                           ("resets 1am (UTC)", (2026, 12, 31, 1, 0))):
            self.assertEqual(claude.reset_time(text, now), datetime(*want, tzinfo=timezone.utc), text)
        for text in ("resets soon", "resets Dec 31 at 8pm (Nowhere/Land)", "resets Foo 31 at 8pm (UTC)"):
            self.assertIsNone(claude.reset_time(text, now), text)

    def test_it_starts_again_when_its_files_change(self):
        copy = self.copy()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([sys.executable, copy / "autopilot.py", "page", "--port", str(port)], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(p.communicate)
        self.addCleanup(p.terminate)
        self.assertIn("Autopilot is at", p.stdout.readline())

        def headline():
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/nights") as r:
                return json.loads(r.read())[0]["headline"]
        self.old_night("n", "x")
        self.assertEqual(headline(), "Nothing ran")
        nights = (copy / "page/nights.py").read_text()
        (copy / "page/nights.py").write_text(nights + "\ndef half(")
        time.sleep(3.5)
        self.assertEqual(headline(), "Nothing ran")  # a broken edit is waited out
        (copy / "page/nights.py").write_text(nights.replace("nothing ran", "all quiet"))
        self.assertIn("starting again", p.stdout.readline())
        self.assertIn("Autopilot is at", p.stdout.readline())
        self.assertEqual(headline(), "All quiet")

    def test_an_update_cuts_nothing_off(self):
        copy = self.copy()
        ui = copy / "page/ui.py"
        ui.write_text(ui.read_text().replace("def serve(", "class Slow:\n    def get(self):\n        time.sleep(4)\n        return 'done'\n\n\n"
                                             "answers['/slow'] = Slow()\n\n\ndef serve("))
        css = copy / "page/src/styles/whole.css"
        was, newer = css.read_text(), "/* new */"
        css.write_text(newer)  # its build is there before it's wanted, so this needs no Vite
        key = subprocess.check_output([sys.executable, "-c", f"import sys; sys.path[:0] = {[str(copy / 'core'), str(copy / 'page')]}; import building; print(building.key())"], env=self.env, text=True).strip()
        (copy / "page/built" / key).mkdir()
        (copy / "page/built" / key / "index.html").write_text("a new page")
        css.write_text(was)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([sys.executable, copy / "autopilot.py", "page", "--port", str(port)], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(p.communicate)
        self.addCleanup(p.terminate)
        self.assertIn("Autopilot is at", p.stdout.readline())

        def get(path):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=60) as r:
                return r.read().decode(), r.headers["X-Version"]
        first = get("/api/program")[1]
        css.write_text(newer)
        while (second := get("/api/program")[1]) == first:
            time.sleep(0.05)
        self.assertEqual(get("/")[0], "a new page")  # without starting again
        with ThreadPoolExecutor() as pool:
            slow = pool.submit(get, "/api/slow")
            time.sleep(0.5)
            (copy / "page/data.py").write_text((copy / "page/data.py").read_text() + "\n")
            self.assertEqual(get("/api/program")[1], second)  # the old program still answers
            versions = set()
            while not slow.done():  # some of these arrive while it starts again, and wait
                versions.add(get("/api/program")[1])
                time.sleep(0.05)
            self.assertEqual(slow.result()[0], '"done"')
        while (now := get("/api/program")[1]) == second:
            time.sleep(0.05)
        self.assertLessEqual(versions, {second, now})
        self.assertIn("starting again", p.stdout.readline())  # only now, so not for the new build

    def test_a_broken_page_stops_no_other_command(self):
        copy = self.copy()
        for name in ("page/ui.py", "core/always.py"):
            (copy / name).write_text("def half(")
        for command in (["list"], ["let-go"], ["next", "--run", "n"]):
            p = subprocess.run([sys.executable, copy / "autopilot.py", *command], env=self.env, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)

    def test_what_can_be_started_again(self):
        copy = self.copy()

        def python(code):
            code = f"import sys; sys.path[:0] = {[str(copy / f) for f in ('', 'core', 'page')]}; import restart; {code}"
            return subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).split()
        (copy / "core/.#look.py").symlink_to("nowhere")  # an editor's lock
        self.assertEqual(python("print(bool(restart.stamp()), restart.loads())"), ["True", "True"])
        # One that failed is tried again later, though nothing changed: the Mac may just have been busy.
        self.assertEqual(python("c = restart.Changes(); c.started = 'old'; restart.loads = lambda: False; print(c.ready()); restart.loads = lambda: True; "
                                "print(c.ready()); restart.AGAIN = -1; print(c.ready())"), ["False", "False", "True"])
        other = self.dir / "other"  # the page may be started from any folder, which may hold anything
        other.mkdir()
        (other / "argparse.py").write_text(f"open({str(self.dir / 'ran')!r}, 'w')")
        self.assertEqual(python(f"import os; os.chdir({str(other)!r}); print(restart.loads())"), ["True"])
        self.assertFalse((self.dir / "ran").exists())
        (copy / "page/ui.py").write_text("def half(")
        self.assertEqual(python("print(restart.loads())"), ["False"])

    def test_it_serves_this_mac_only(self):
        self.add("t")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = self.start("page", "--port", str(port))
        self.addCleanup(p.communicate)
        self.addCleanup(p.terminate)
        self.assertIn(str(port), p.stdout.readline())
        second = self.call("page", "--port", str(port))
        self.assertIn("already running", second)
        self.assertNotIn("Traceback", second)

        def get(path, **headers):
            try:
                with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers)) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as err:
                return err.code, ""
        self.assertIn("<title>Autopilot</title>", get("/")[1])
        built = ROOT / "page/built" / (ROOT / "page/built/current").read_text()
        loaded = re.findall(r'"/(assets/[^"]+)"', get("/")[1])
        self.assertEqual({path.rpartition(".")[2] for path in loaded}, {"css", "js"})
        for path in loaded:
            self.assertEqual(get(f"/{path}"), (200, (built / path).read_text()))
        self.assertEqual(get("/icon.svg"), (200, (ROOT / "page/public/icon.svg").read_text()))
        whole = (200, (built / "index.html").read_text())
        # What isn't there gets the page, which says so. It never gets a file's own text.
        for path in ("/queue/one-dark", "/nope", "/ui.py", "/building.py", "/src/main.tsx", "/package.json", "/../core/store.py", "/%2e%2e/core/store.py"):
            self.assertEqual(get(path), whole, path)
        for path in ("/assets/nope.js", "/assets/../index.html", "/assets/../../../ui.py", "/assets/..%2f..%2fcurrent", "/assets/", "/api/nope", "/api/"):
            self.assertEqual(get(path)[0], 404, path)
        self.assertEqual(len(json.loads(get("/api/queue")[1])["tonight"]), 1)
        self.assertEqual(get("/api/nights", Host="evil.example")[0], 403)
        self.assertEqual(get("/", Host="evil.example")[0], 403)
        for site, path, code in (("cross-site", "/api/queue", 403), ("same-site", "/api/check?task=t", 403), ("same-origin", "/api/queue", 200), ("cross-site", "/", 200),
                                 ("cross-site", "/queue/one-dark", 200)):
            self.assertEqual(get(path, **{"Sec-Fetch-Site": site})[0], code, (site, path))
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as r:
            self.assertEqual((r.headers["X-Frame-Options"], r.headers["Content-Security-Policy"]), ("DENY", "frame-ancestors 'none'"))

        def retry(task, **headers):
            return post("/retry", {"task": task}, **headers)

        def post(path, body, **headers):
            request = urllib.request.Request(f"http://127.0.0.1:{port}/api{path}", json.dumps(body).encode(),
                                             {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"} | headers)
            try:
                with urllib.request.urlopen(request) as r:
                    said.append(r.read().decode())
                    return r.status
            except urllib.error.HTTPError as err:
                return err.code
        said = []
        self.assertEqual(retry("nope"), 409)
        self.work("blocked")
        self.assertEqual(retry("t", Origin="http://evil.example"), 403)
        self.assertIn("blocked", self.states()["t"])
        self.assertEqual(retry("t"), 200)
        self.assertEqual(self.states()["t"], "ready")
        self.assertEqual(json.loads(get("/api/queue")[1])["needs"], [])  # not the answer from before
        form = {"repo": "two", "name": "new", "task": "x", "sources": "", "after": "", "model": "opus", "effort": "low"}
        for path, body in (("/add", form), ("/settings", {"limits.worker_hours": 3}), ("/remove", {"task": "t"}), ("/run", {"task": "t"}), ("/order", {"tasks": ["t"]}), ("/restore", {"file": "x"}), ("/edit", form), ("/ready-made", {"do": "remove", "id": "doc-survey"})):
            for other in ("http://evil.example", "null", f"http://localhost:{port}", f"https://127.0.0.1:{port}", ""):  # "" is a worker's `curl`
                self.assertEqual(post(path, body, Origin=other), 403)
            self.assertEqual(post(path, body, **{"Content-Type": "text/plain"}), 404)
        self.assertFalse((self.home / "ready-made").exists())
        sent = {"task": "t", "head": "x", "failed": False}
        self.assertEqual([post("/merge", sent, Origin=""), post("/merge", sent, Origin="http://evil.example"), post("/merge", sent)], [403, 403, 409])
        self.assertFalse(json.loads(get("/api/pr?task=t")[1])["can"])
        self.assertEqual(set(self.states()), {"t"})
        self.assertEqual((post("/settings", {"limits.worker_hours": 99}), post("/settings", {"limits.worker_hours": 3})), (409, 200))
        self.assertEqual({s["key"]: s["value"] for s in json.loads(get("/api/settings")[1])}["limits.worker_hours"], 3)
        self.assertEqual(post("/add", form), 200)
        self.assertEqual(said[-1], "two-new")  # for the page to open it
        self.assertEqual({t["id"] for t in json.loads(get("/api/queue")[1])["tonight"]}, {"t", "two-new"})
        self.assertEqual(post("/remove", {"task": "t"}), 200)
        self.assertEqual({t["id"] for t in json.loads(get("/api/queue")[1])["tonight"]}, {"two-new"})
        kept = said[-1]  # the name by which it can be put back
        self.assertTrue((self.home / "queue/removed" / kept).is_file(), kept)
        self.assertEqual([post("/restore", {"file": name}) for name in (f"removed/{kept}", "no-such.toml", kept, kept)], [409, 409, 200, 409])
        self.assertEqual(set(self.states()), {"t", "two-new"})
        self.assertEqual(post("/remove", {"task": "t"}), 200)
        kept = (self.home / "config.json").read_text()
        self.home.chmod(0o500)  # a switch that can't be saved
        self.addCleanup(self.home.chmod, 0o700)
        self.assertEqual(post("/settings", {"features.wait_until_away": False}), 500)
        self.assertEqual((self.home / "config.json").read_text(), kept)
        self.home.chmod(0o700)

    def test_other_users_of_this_mac_are_refused(self):
        code = f"""import os, sys; sys.path[:0] = {PATHS}; import socket, peer
with socket.create_server(("127.0.0.1", 0)) as s, socket.create_connection(s.getsockname()) as c:
    ours, theirs = s.getsockname()[1], c.getsockname()[1]
    print(peer.is_mine(theirs, ours), peer.is_mine(theirs, ours, os.getuid() + 1), peer.is_mine(theirs, ours + 1))
    peer.HERE = socket.inet_aton("127.0.0.2")  # the same ports, but not on this address
    print(peer.is_mine(theirs, ours))"""
        self.assertEqual(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).split(), ["True", "False", "False", "False"])
        code = f"""import sys; sys.path[:0] = {PATHS}; import io, peer, ui
class Asked(ui.Page):
    def __init__(self):
        self.path, self.client_address, self.headers = "/", ("127.0.0.1", 1), {{"Host": "localhost:8787"}}
        self.server = type("Server", (), {{"server_port": 8787}})
    def log_error(self, *said):
        pass
def unknown(*args):
    raise OSError
for peer.is_mine in (lambda *a: True, lambda *a: False, unknown):
    print(Asked().local())
peer.is_mine, asked = lambda *a: True, Asked()
asked.client_address = ("192.0.2.1", 1)
print(asked.local())"""
        self.assertEqual(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).split(), ["True", "False", "False", "False"])

    def test_other_users_of_this_mac_cannot_read_its_files(self):
        self.home.chmod(0o755)
        self.add("t")
        self.assertEqual(self.home.stat().st_mode & 0o777, 0o700)
