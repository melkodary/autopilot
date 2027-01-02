#!/usr/bin/env python3
"""Screenshots of the page with made-up tasks, in a browser that is already on this computer:

  python3 tests/shots.py                                  the main screens
  python3 tests/shots.py /queue /queue/one-dark           these screens
  python3 tests/shots.py /session/two-search/2            the session of this task, or its subagent
  python3 tests/shots.py /queue --js "$('theme').click()" after this ran on the page. It may use `await`, and
                                                          the page's own questions are answered with yes. What a press
                                                          changes is there a moment later
  python3 tests/shots.py --file docs/specs/mockups/x.html a file instead of the page, such as a mockup
  python3 tests/shots.py --merged /queue                  on other tasks: research and specs that were merged, and one to review
  python3 tests/shots.py --stacked /queue                 on three PRs that are built on each other, and one on its own
  python3 tests/shots.py --stuck /queue/one-stuck         with a task that failed and can go on in its session
  python3 tests/shots.py --adopted /sessions /queue       with sessions of the owner's that they adopted: two open, one closed and one over
  python3 tests/shots.py --brake stopped / /brake         with sessions that used something: none close to the brake (quiet), one close, one
                                                          stopped, one over it with the hook off, or while autopilot isn't running
  python3 tests/shots.py --stay                           no screenshots: only serve the page, to click around in it
  python3 tests/shots.py --dev                            the same through Vite's own server, where a saved file of the page
                                                          shows at once

Each screen is taken whole, in dark and light, and as on a tablet and a phone. --look takes only some of these. It also says what went
wrong on the page and what sticks out of the screen, and then ends with 1.

The page is built first, if its files have no build yet. Everything else is in a temporary folder, with the stand-ins of the tests, so nothing reaches the real queue or Claude.
"""
import argparse
import base64
import contextlib
import fcntl
import itertools
import json
import os
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from base import Base, PATHS, ROOT

SCREENS = ("/", "/queue", "/queue/one-dark", "/queue/one-keys", "/queue/two-search", "/queue/two-group-blog", "/queue/two-empty", "/edit/two-group-blog", "/mockup/one-dark/1/1", "/session/one-dark", "/session/two-search", "/session/two-search/2", "/used/two-search", "/decisions/one-dark/1", "/ideas", "/nights", "/sessions", "/room", "/brake", "/stats", "/features", "/settings", "/add", "/ready", "/ready/new", "/ready/doc-survey")
LOOKS = {"dark": (1280, 900, "dark"), "light": (1280, 900, "light"), "tablet": (800, 900, "light"), "phone": (375, 812, "dark")}
# For each state of the brake, what sessions used: {who: [(minutes ago, dollars, by how many subagents)]}. The task is two-search.
BRAKES = {"quiet": {"task": [(22, 1, 0), (4, 2, 0), (2, 1.1, 2)], "Checkout ideas": [(47, 2, 0), (6, 1.4, 0)]},
          "close": {"task": [(19, 3, 0), (14, 1.2, 1), (9, 2.3, 0), (8, 1.1, 0), (6, 5.5, 4), (2, 7.5, 9)], "Checkout ideas": [(50, 6, 2), (33, 2, 0), (3, 4.2, 0)], "": [(25, .8, 0), (4, 1.1, 0)],
                    **{name: [(5 + n, .6 + n / 9, 0)] for n, name in enumerate(("Fix the footer", "A name that is far too long to fit beside anything else on a phone <img src=x onerror=alert(1)>", "Rename the fields",
                                                                                "Look into the slow tests", "Sort the imports"))}}}
BRAKES["stopped"] = {"task": BRAKES["quiet"]["task"], "Checkout ideas": [(58, 2, 0), (44, 3.4, 0), (22, 4, 1), (18, 7, 6), (14, 6, 8), (13, 4.3, 14)]}
BRAKES["hook-off"] = {"task": BRAKES["quiet"]["task"], "Checkout ideas": [(40, 4, 0), (9, 3.2, 0), (6, 6, 8), (3, 8, 11)]}
BRAKES["not-running"] = {"task": BRAKES["close"]["task"], "Checkout ideas": [(3, 15, 2)]}
QUIET, PATIENCE = 0.4, 60  # seconds without a request until a screen counts as loaded, and until it is given up
# Chrome gets its commands through 3 and sends its answers through 4.
PIPED = "import os, sys; os.dup2(int(sys.argv[1]), 3); os.dup2(int(sys.argv[2]), 4); os.execv(sys.argv[3], sys.argv[3:])"
STICKS_OUT = """[...document.querySelectorAll('body *')].filter(e => {
  const r = e.getBoundingClientRect()
  return r.width && r.right > document.documentElement.clientWidth + 1 && document.documentElement.scrollWidth > document.documentElement.clientWidth
}).slice(0, 3).map(e => e.tagName.toLowerCase() + (e.id && '#' + e.id) + [...e.classList].map(c => '.' + c).join(''))"""

MOCKUP = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><title>NAME</title>
<style>:root{color-scheme:light dark}body{margin:0;font:16px/1.5 system-ui}header{padding:20px;background:#245;color:#fff}p{padding:0 20px}</style>
<header>NAME</header><p id=p></p><script>document.getElementById('p').textContent = 'It is ' + innerWidth + ' pixels wide.'</script>"""


KEYS = """# Shortcut keys

**Status:** built.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| 1: keys for search | Lead and build | `sonnet` | `medium` | It follows a pattern |
| 2: a list of the keys | Build: the panel that lists them | `fable` | `high` | To show the warning |
| All of it | Review: a key pressed while typing in a field | `opus` | `medium` | Easy to miss |
"""


class Demo(Base):
    """A queue with a task in most of the states there are."""
    stuck = False
    brake = None  # one of BRAKES, or sessions used nothing

    def runTest(self):
        pass

    def setUp(self):
        super().setUp()
        opener = self.dir / "bin" / "open"  # the page opens a worker's session with it
        opener.write_text("#!/bin/sh\n")
        opener.chmod(0o755)
        resets = datetime.now(timezone.utc) + timedelta(hours=3)
        at = f"resets {resets:%b} {resets.day} at {resets:%I%p} (UTC)".replace("AM", "am").replace("PM", "pm")
        (self.home / "usage").write_text(f"Current session: 24% used · {at}\nCurrent week (all models): 41% used · {at}\nCurrent week (Fable): 12% used · {at}\n")
        self.write("one", {"docs/specs/keys.md": KEYS}, 0)
        self.remote("one")
        for days, (path, title, text) in {
                12: ("specs/2026-12-01-lists-design.md", "Reading list", "**Status:** approved, not built. Save an article to a list from any page,\nand see the list on the profile."),
                5: ("specs/filters.md", "Saved searches", "**Status:** Phase 1 was built. Phase 2 is not built: sharing a saved search with a link."),
                1: ("specs/tags.md", "Tags", "**Status:** draft by a worker, with 2 answers it assumed for you to check. Not built."),
                30: ("specs/links.md", "Share links", "**Status:** built on 1 December.")}.items():
            self.write("one", {f"docs/{path}": f"# {title}\n\n{text}\n"}, days)
        self.write("two", {"docs/specs/comments.md": "# Comments on posts\n\nStatus: draft, not approved and not built.\n"}, 9)
        self.write("two", {"docs/research/engines.md": "# Which search engine for the blog\n\nIt compared three, and recommends the one that needs no server. More follows.\n"}, 3)
        (self.home / "files").write_text(json.dumps({f"docs/mockups/{name}.html": MOCKUP.replace("NAME", name) for name in ("dark-list", "dark-menu")}))
        self.add("one-dark", task="Add a dark mode that follows the system.", type="build")
        self.by_itself("one-dark")
        self.finish("one-dark", 1, built="Every screen has a dark mode, and a button to switch it.",
                    changes=["The colours follow the system's setting.", "A button in the header switches them."],
                    checks=[{"what": "Unit tests", "result": "passed", "note": ""}, {"what": "On a real phone", "result": "not run", "note": "There is none here."},
                            {"what": "Contrast of the charts", "result": "failed", "note": "One line is too light."}],
                    decisions=[{"what": "Follow the system until the button is used.", "why": "It is what people expect.", "other_way": "Always start light",
                                "size": "small", "if_you_disagree": "One line in the header."},
                               {"what": "Keep the charts as they are.", "why": "Their colours work on both.", "other_way": "Give the charts colours of their own",
                                "size": "medium", "if_you_disagree": "The colours of four charts."}],
                    left=["Look at it on your phone."], noticed=["The print styles are out of date."])
        (self.home / "files").unlink()
        self.ready_made_ran()
        self.add("one-export", task="Export the list as a CSV file.")
        self.report(question={"ask": "May the export hold e-mail addresses?", "why": "A wrong guess would leak them.", "recommend": "Leave them out."})
        self.call("run", "one-export", FAKE="blocked")
        self.limit(attempts=1)
        self.add("two-flaky", repo="two", task="Find out why the tests fail now and then.", type="research")
        self.call("run", "two-flaky", FAKE="empty")
        if self.stuck:
            self.add("one-stuck", task="Sort the list by any of its columns.", type="build")
            self.call("run", "one-stuck", FAKE="error:stopped after 4 hours")
        self.add("one-keys", "--model", "sonnet", "--effort", "medium", task="Add shortcut keys for search and for going back.", type="build", source="docs/specs/keys.md")
        self.by_itself("one-keys")
        self.add("two-offline", "--after", "one-dark", repo="two", task="Show the last data without a connection.", type="spec")
        for id, task in (("two-blog", "Write a page for the blog."), ("two-empty", "Say something useful on empty screens.")):
            self.add(id, repo="two", task=task)
        self.call("group", "two-blog", "two-empty", "--task", "They share a layout.")
        self.add("two-search", repo="two", task="Search in the titles too.", type="build")
        self.call("add", "--repo", "one", "--ready-made", "dependency-check", "--after", "one-dark")
        self.report()
        worker = self.start("run", "two-search", FAKE="wait", AUTOPILOT_SAMPLE="100000")  # it measures itself once, and the samples below take its place
        self.addCleanup(worker.communicate)
        self.addCleanup((self.home / "finish").touch)
        self.wait_for("working")
        self.remember()
        self.measured()
        self.open_sessions()
        if self.brake:
            self.spend()
        self.talked(self.ledger("claim"))
        (self.home / "bell.json").write_text(json.dumps({"seen": self.lines_until("one-dark")}))  # so that the bell has something new, and something from before

    def lines_until(self, task):
        """How many lines the ledger has up to the result of this task."""
        lines = list(map(json.loads, (self.home / "ledger.jsonl").read_text().splitlines()))
        return max(n for n, e in enumerate(lines, 1) if e["type"] == "result" and e["task"] == task)

    def address(self, screen):
        """A session is asked for by its task, as its ID is another one each time."""
        place, task, *more = [*screen.strip("/").split("/"), ""]
        more = [m for m in more if m]
        found = [c["session"] for c in self.ledger("claim") if c["task"] == task]
        return "/".join(["", place, found[-1], *more]) if place in ("session", "used") and found else screen

    def measured(self):
        """CPU and memory of the running task over its 14 minutes, every 10 seconds, the same each time."""
        file, now = self.home / f"samples/{self.ledger('claim')[-1]['session']}.jsonl", round(time.time())
        until = time.time() + PATIENCE
        while not (file.is_file() and file.read_text().endswith("\n")):  # the worker's own line, which comes once
            assert time.time() < until, "the worker never measured itself"
            time.sleep(0.05)
        lines = []
        for ago in range(830, -1, -10):
            busy = ago <= 170  # the type check, and the tests
            cpu = 150 + ago * 7 % 90 if busy else 8 + ago * 3 % 34
            lines.append({"t": now - ago, "cpu": cpu if ago else 182, "mb": 2150 if not ago else 700 + (830 - ago) + (500 if busy else 0),
                          "top": ["vitest", 4, 160.0, 1400] if busy else ["claude", 1, float(cpu), 400], "load": 7.8 if busy else 2.4, "free_mb": 1100 + ago})
        file.write_text("".join(json.dumps(line) + "\n" for line in lines))

    def open_sessions(self):
        """One in each state, as `watch` reads them. They count as read in an hour, so that they don't get old while this runs."""
        now, one, two = time.time() * 1000, str(self.root / "one"), str(self.root / "two")
        claims = {c["task"]: c["session"] for c in self.ledger("claim")}

        def session(n, cwd, hours, **more):
            return {"sessionId": f"{n}c3a75c8-d9cd-43fe-a95a-57d2037a2510", "cwd": cwd, "startedAt": now - hours * 36e5, **more}
        (self.home / "agents.json").write_text(json.dumps([
            session(1, one, 5, name="Export the orders as CSV", status="idle"), session(2, one, 2, name="Fix the rounding of prices", status="waiting"),
            session(3, f"{one}/.claude/worktrees/x", 1, name="Look at the dark mode <img src=x onerror=alert(1)>", state="blocked", status="idle"), session(4, two, 50, status="idle"),
            session(5, two, 49, name="blog-3f", status="napping"), {"sessionId": claims["two-search"], "cwd": two, "startedAt": now - 15e5, "name": "autopilot: two-search", "status": "busy"},
            {"sessionId": claims["one-dark"], "cwd": one, "startedAt": now - 12e5, "name": "autopilot: one-dark", "state": "done"},
            *(session(n, str(self.dir), n, name=f"Elsewhere {n}", status="busy") for n in (6, 7, 8, 9))]))
        self.list_sessions()

    def list_sessions(self, **changed):
        code = (f"import sys; sys.path[:0] = {PATHS}; import json, sessions, store; sessions.look(); "
                f"store.write_whole(sessions.KEPT, json.dumps(sessions.kept() | {{'at': {time.time() + 3600}}} | {changed!r}))")
        self.run_code(code)

    def talked(self, claims):
        """What was said about the first decision of the dark mode: a question, and a request that was taken as a choice."""
        session, want = next(c["session"] for c in claims if c["task"] == "one-dark"), "Follow the system, and remember the button\u2019s choice on each device."
        (self.home / "decisions").mkdir(exist_ok=True)
        (self.home / f"decisions/{session}.json").write_text(json.dumps({"decisions": {"1": {"mark": "change", "want": want}}, "asked": [
            {"number": 1, "at": at, "began": at, "answered": at + 1, "seen": True, "q": q, "a": a, "change": change, **more} for at, q, a, change, more in (
                (1, "What does it change for phones?", "Nothing they would notice. A phone set to dark opens the page dark.", "", {}),
                (3, "ok, but remember the choice for each device", "You want the button\u2019s choice kept on each device.", want, {"took": True}))]}))

    def remember(self):
        """What Claude Code keeps of the sessions. The running one waits for its tests, with two subagents at work."""
        folder, now, numbers = self.dir / "transcripts" / "a-project", time.time(), itertools.count()
        folder.mkdir(parents=True)

        def write(file, *lines):
            (folder / file).parent.mkdir(parents=True, exist_ok=True)
            (folder / file).write_text("".join(json.dumps(line) + "\n" for line in lines))

        def line(ago, kind, *content, **more):
            said = {"id": f"m{next(numbers)}", "model": "claude-opus-5-6", "usage": {}} if kind == "assistant" and not self.brake else {}  # what the brake counts is said in `spend`
            return {"type": kind, "timestamp": datetime.fromtimestamp(now - ago, timezone.utc).isoformat(), "message": {**said, "content": list(content)}, **more}

        def step(ago, id, tool, **asked):
            return line(ago, "assistant", {"type": "tool_use", "id": id, "name": tool, "input": asked})

        def result(ago, id, text="x", failed=False, **more):
            return line(ago, "user", {"type": "tool_result", "tool_use_id": id, "content": text, "is_error": failed}, toolUseResult=more)
        claims = {c["task"]: c["session"] for c in self.ledger("claim")}
        write(f"{claims['one-dark']}.jsonl", *self.long_session(line, step, result))
        write(f"{claims['one-dark']}/subagents/agent-r.meta.json", {"description": "Review the dark mode", "model": "opus", "toolUseId": "9"})
        write(f"{claims['one-dark']}/subagents/agent-r.jsonl", line(1100, "user", {"type": "text", "text": "Review the change on this branch."}), step(1090, "a", "Bash", command="git diff origin/main...HEAD"),
              result(1089, "a"), line(1000, "assistant", {"type": "text", "text": "One chart is hard to read by night."}), step(990, "b", "SubagentHandback", report="One chart."), result(990, "b"))
        write(f"{claims['one-export']}.jsonl", {"type": "a-new-kind"})
        if self.stuck:  # its reviewer was cut off, and its branch has commits
            stuck = claims["one-stuck"]
            write(f"{stuck}.jsonl", line(0, "user", {"type": "text", "text": "# Worker brief\n\nSort the list."}), step(0, "1", "Agent", description="Reviewer"), result(0, "1", isAsync=True),
                  line(0, "assistant", {"type": "text", "text": "It is built. I wait for the review."}) | {"message": {"id": "m1", "model": "claude-opus-5-6", "content": [{"type": "text", "text": "It is built. I wait for the review."}],
                                                                                                                 "usage": {"input_tokens": 4, "cache_read_input_tokens": 64000, "output_tokens": 30}}})
            write(f"{stuck}/subagents/agent-v.meta.json", {"description": "Reviewer", "model": "opus", "toolUseId": "1"})
            write(f"{stuck}/subagents/agent-v.jsonl", step(0, "a", "Bash", command="git diff origin/main...HEAD"))
        running = claims["two-search"]  # that of two-flaky is gone
        self.began_earlier(running, 14)
        write(f"{running}.jsonl", line(830, "user", {"type": "text", "text": "# Worker brief\n\nSearch in the titles too."}), line(822, "assistant", {"type": "text", "text": "A builder takes the sync while I do the menu. A tester checks the cache alone."}),
              step(815, "1", "Read", file_path="src/search/store.ts"), result(810, "1"),
              *(part for n, role in ((2, "Builder"), (3, "Tester")) for part in (step(800 - n, str(n), "Agent", description=role), result(799 - n, str(n), isAsync=True))),
              step(640, "4", "Edit", file_path="src/search/menu.ts", old_string="const all = []", new_string="const all = new Map()"), result(560, "4"), step(170, "5", "Bash", command="npx tsc --noEmit"),
              result(0, "5", "\n".join(f"src/search/sync.ts({n},7): error TS2322: Type 'null' is not assignable to type 'Title'." for n in range(1, 55)), failed=True),
              line(0, "assistant", {"type": "thinking", "thinking": ""}, thinkingDurationMs=46000), step(0, "6", "Bash", command="cd /tmp && SEARCH_TOKEN=made-up npm test -- --run src/search"))
        for n, (role, model, tool, path) in enumerate((("Builder", "sonnet", "Edit", "src/search/sync.ts"), ("Tester", "haiku", "Read", "src/search/cache.test.ts")), 2):
            write(f"{running}/subagents/agent-{n}.meta.json", {"description": role, "model": model, "toolUseId": str(n)})
            earlier = [step(760, "r", "Read", file_path="src/search/store.ts"), result(755, "r")] if role == "Builder" else []
            write(f"{running}/subagents/agent-{n}.jsonl", *earlier, step(540 if role == "Tester" else 0, "a", tool, file_path=path))
        if not self.brake:  # what it cost so far, from before the ten minutes that the brake counts
            with (folder / f"{running}.jsonl").open("a") as f:
                f.write(json.dumps(line(800, "assistant") | {"message": {"id": "spent", "model": "claude-opus-5-6", "content": [], "usage": {"output_tokens": 90000}}}) + "\n")

    def began_earlier(self, session, minutes):
        """As if the task with this session had run for so long, and the owner had told it something since. All that was before it moves
        along, or another repo would be next."""
        file, now = self.home / "ledger.jsonl", datetime.now(timezone.utc)
        lines = [json.loads(line) for line in file.read_text().splitlines()]
        for e in lines:
            for name in {"at", "since"} & e.keys():
                e[name] = (datetime.fromisoformat(e[name]) - timedelta(minutes=minutes)).isoformat(timespec="seconds")
            e.pop("clock", None)
        file.write_text("".join(json.dumps(e) + "\n" for e in lines))
        sent = round(now.timestamp() * 1000) - 300_000
        (self.home / "notes").mkdir(exist_ok=True)
        (self.home / f"notes/{session}.{sent + 9000}").write_text(json.dumps({"at": sent, "words": "Search the titles in lower case too."}))

    def spend(self):
        """Has sessions use what this state of the brake says."""
        folder, running = self.dir / "transcripts" / "a-project", self.ledger("claim")[-1]["session"]

        def write(file, line):
            (folder / file).parent.mkdir(parents=True, exist_ok=True)
            with (folder / file).open("a") as f:
                f.write(json.dumps(line) + "\n")

        def request(file, ago, dollars):  # Fable 5.2 costs $40 per million tokens written
            at = datetime.now(timezone.utc) - timedelta(minutes=ago)
            write(file, {"type": "assistant", "timestamp": at.isoformat(), "message": {"id": os.urandom(4).hex(), "model": "claude-fable-5-2", "content": [], "usage": {"output_tokens": round(dollars * 25000)}}})
        for n, (who, used) in enumerate(BRAKES[self.brake].items()):
            session = running if who == "task" else f"{n}d3a75c8-d9cd-43fe-a95a-57d2037a2510"
            if who != "task":
                write(f"{session}.jsonl", {"type": "user", "cwd": "/a/blog"})
                if who:
                    write(f"{session}.jsonl", {"type": "custom-title", "customTitle": who})
            for ago, dollars, agents in used:
                for a in range(agents):
                    request(f"{session}/subagents/agent-u{a}.jsonl", ago, dollars * .8 / agents)
                request(f"{session}.jsonl", ago, dollars * (.2 if agents else 1))
        # Sessions from earlier days, for the statistics.
        for n, (days, dollars) in enumerate([(2 + k * .9, .5 + k * k % 11 * .8) for k in range(30)] + [(11, 23.5), (6, 15), (19, 17)]):
            session = f"{n:02}e3a75c8-d9cd-43fe-a95a-57d2037a2510"
            write(f"{session}.jsonl", {"type": "user", "cwd": "/a/shop"})
            request(f"{session}.jsonl", days * 24 * 60, dollars)
        code = f"import sys; sys.path[:0] = {PATHS}; import time, agent, brake; "
        if self.brake != "hook-off":
            code += "agent.of().connect(True); "
        if self.brake == "stopped":
            code += ("s = '1d3a75c8-d9cd-43fe-a95a-57d2037a2510'; kept = {'dollars': 21.3, 'agents': 14, 'helped': 17.04}; time.time = lambda now=time.time(): now - 12.9 * 60; "
                     "at = brake.stop(s, 'Checkout ideas', brake.spending(21.3, 14), **kept); brake.note('brake', s, 'Checkout ideas', what='stopped', moment=at, **kept)")
        # One from last week that was stopped and let go on.
        code += ("\nold = '00e3a75c8-d9cd-43fe-a95a-57d2037a2510'; then = time.time() - 9 * 86400; brake.note('brake', old, 'Docs cleanup', what='stopped', moment=then, dollars=31.0, agents=24, helped=28.0)"
                 "; brake.note('let_go', old, 'Docs cleanup', forgotten=False, moment=then + 600)")
        self.run_code(code)
        if self.brake != "not-running":  # as `watch` does while it runs
            lock = (self.home / "watch.lock").open("a")
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.addCleanup(lock.close)

    def long_session(self, line, step, result):
        """More steps than are drawn at first."""
        yield line(2000, "user", {"type": "text", "text": "# Worker brief\n\nAdd a dark mode that follows the system."})
        for n in range(230):
            yield from (step(1900 - 3 * n, f"s{n}", "Read", file_path=f"src/screens/{n}.css"), result(1899 - 3 * n, f"s{n}"))
        yield from (step(1110, "9", "Agent", description="Review the dark mode"), result(980, "9", "One chart."), line(900, "assistant", {"type": "text", "text": "The review found one chart. Its colours work on both, so it stays."}),
                    step(800, "r", "StructuredOutput", status="done"), result(800, "r"))

    def report(self, **said):
        (self.home / "report.json").write_text(json.dumps(said))

    def ready_made_ran(self):
        """One that gave only a report, which was read."""
        (self.home / "files").write_text("{}")
        self.report(built="The docs are right. It compared 4 of them with the code.")
        done = self.call("run", self.call("add", "--repo", "one", "--ready-made", "doc-survey")["queued"])
        (self.home / "files").unlink()
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "leave", "task": done["task"], "session": done["session"], "at": datetime.now(timezone.utc).isoformat()}) + "\n")

    def by_itself(self, task):
        """Switches on that it merges by itself, which only the page can."""
        code = f"import sys; sys.path[:0] = {PATHS}; import tasks; tasks.edit({task!r}, by_itself=True)"
        self.run_code(code)

    def finish(self, task, number, **said):
        """Has it done, with an open PR."""
        self.report(**said)
        url = f"https://github.com/o/one/pull/{number}"
        done = self.call("run", task, PR=url)
        self.git("one", "push", "-q", "origin", done["branch"])
        self.prs({url: [done["branch"], "OPEN", "main"]})

    def serve(self):
        port = free_port()
        page = self.start("page", "--port", str(port), FAKE="wait")  # what is started there goes on running
        self.addCleanup(page.communicate)
        self.addCleanup(page.terminate)
        if not page.stdout.readline():
            sys.exit(page.stderr.read())
        return f"http://localhost:{port}/"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def build():
    """The page is a real one, so its files need a build before anything opens it."""
    made = subprocess.run([sys.executable, str(ROOT / "page/building.py")], env=os.environ | {"PYTHONPATH": str(ROOT / "core")}, capture_output=True, text=True)
    if made.returncode:
        sys.exit(f"The page couldn\u2019t be built. {made.stderr}")


def develop(url):
    """Vite's own server, which hands what it doesn't know on to this page. Returns its address and the process."""
    port = free_port()
    vite = subprocess.Popen([str(ROOT / "page/node_modules/.bin/vite"), "--host", "localhost", "--port", str(port)], cwd=ROOT / "page", env=os.environ | {"AUTOPILOT_PAGE": url.rstrip("/")})
    while vite.poll() is None:
        with contextlib.suppress(OSError), socket.create_connection(("localhost", port)):
            return f"http://localhost:{port}/", vite
        time.sleep(0.1)
    sys.exit("Vite\u2019s own server ended.")


def decided(*all):
    return [{"what": what, "why": why, "other_way": other, "size": "small", "if_you_disagree": "The menu."} for what, why, other in all]


class Stuck(Demo):
    """With a task that failed and can go on in its session."""
    stuck = True


class Adopted(Demo):
    """With sessions of the owner's that they adopted: one with a PR, one with three, a closed one without any, and one that is over."""
    EXPORT, ROUNDING, MAPS, PRINT = (f"{n}c3a75c8-d9cd-43fe-a95a-57d2037a2510" for n in "12ab")

    def open_sessions(self):
        super().open_sessions()
        file, prs, now = self.home / "agents.json", json.loads((self.home / "prs.json").read_text()), time.time()
        for number, branch, state in ((41, "orders-csv", "OPEN"), (36, "round-prices", "MERGED"), (37, "round-totals", "OPEN"), (38, "round-tax", "OPEN"), (29, "print-styles", "MERGED")):
            self.git("one", "worktree", "add", "-q", "-b", branch, f".claude/worktrees/{branch}", "main")
            (self.root / f"one/.claude/worktrees/{branch}/docs/{branch}.md").write_text("x\n")
            self.git(f"one/.claude/worktrees/{branch}", "add", "docs")
            self.git(f"one/.claude/worktrees/{branch}", "commit", "-qm", branch)
            self.git("one", "push", "-q", "origin", branch)
            prs[self.pr(number)] = [branch, state, "main"]
        self.prs(prs)
        for session, made, used in ((self.EXPORT, [41], [(9.2, ""), (3, "1"), (2, "2")]), (self.ROUNDING, [36, 37, 38], [(31.4, "")]), (self.MAPS, [], [(1.1, ""), (.4, "1")]), (self.PRINT, [29], [(6.3, "")])):
            self.did(session, made, used)
        trees, listed = self.root / "one/.claude/worktrees", json.loads(file.read_text())
        listed[0]["cwd"], listed[1]["cwd"] = str(trees / "orders-csv"), str(trees / "round-tax")
        listed += [{"sessionId": "cc3a75c8-d9cd-43fe-a95a-57d2037a2510", "cwd": str(next(trees.glob("autopilot-*"))), "startedAt": now * 1000 - 9e5, "name": "Try the dark mode", "status": "idle"}]
        gone = [{"sessionId": s, "cwd": str(self.root / "one"), "startedAt": now * 1000 - 2e7, "name": name, "status": "idle"} for s, name in ((self.MAPS, "Try a map of the shops"), (self.PRINT, "Tidy the print styles"))]
        file.write_text(json.dumps(listed + gone))
        self.list_sessions()
        self.inside(f"[adopted.adopt(s) for s in {[self.PRINT, self.MAPS, self.ROUNDING, self.EXPORT]}]")
        file.write_text(json.dumps(listed))
        self.list_sessions(missing={self.PRINT: now - 25 * 3600, self.MAPS: now - 3600})
        self.inside("adopted.look(); [adopted.check(store.load_config(), t) for t in history.adopted()]")

    def inside(self, code):
        subprocess.run([sys.executable, "-c", f"import sys; sys.path[:0] = {PATHS}; import adopted, history, store; {code}"], env=self.env, check=True)

    def pr(self, number):
        return f"https://github.com/o/one/pull/{number}"

    def did(self, session, made, used):
        """What Claude Code keeps of it: what its requests and its subagents' cost, and the PRs it made. Fable 5.2 costs $40 per million tokens written."""
        folder = self.dir / "transcripts/a-project"
        for dollars, agent in used:
            file = folder / (f"{session}/subagents/agent-{agent}.jsonl" if agent else f"{session}.jsonl")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps({"type": "assistant", "timestamp": "2026-01-01T00:00:00Z", "gitBranch": "main", "message": {
                "id": os.urandom(4).hex(), "model": "claude-fable-5-2", "content": [], "usage": {"output_tokens": round(dollars * 25000)}}}) + "\n")
        with (folder / f"{session}.jsonl").open("a") as f:
            f.writelines(json.dumps({"type": "pr-link", "prNumber": n, "prUrl": self.pr(n), "sessionId": session}) + "\n" for n in made)
        long_ago = time.time() - 30 * 3600
        os.utime(folder / f"{session}.jsonl", (long_ago, long_ago))


class Merged(Demo):
    """A queue with research and specs that were merged, so that what comes next is offered, and a spec to review."""

    def setUp(self):
        Base.setUp(self)
        (self.home / "usage").write_text("")
        self.remote("one")
        (self.home / "push").touch()
        self.limit(unreviewed_per_repo=99)
        self.pulls = 0
        limits = decided(("At most 20 searches are saved.", "The menu gets hard to scan past that.", "Save as many as they like."),
                         ("A search keeps its filters, not its order.", "Others do it that way.", "Save the order too."), ("Deleting can't be undone.", "Saving it again is quick.", "Show \u201cUndo\u201d."))
        self.land("one-searches-spec", "spec", "docs/specs/searches.md", decisions=limits, phases=["Phase 1 only: save a search and open it.", "Phase 2 only: rename and delete.", "Phase 3 only: the shortcut keys."])
        menu = self.land("one-menu", "spec", "docs/specs/menu.md", text="# A menu\n\n**Status:** draft, not built.\n", decisions=limits[:2])
        (self.home / "decisions").mkdir(exist_ok=True)
        (self.home / f"decisions/{menu['session']}.json").write_text(json.dumps({"asked": [{"number": n, "q": q, "at": 1, "began": 1, "a": a, "change": "", "answered": 2, "seen": True}
            for n, q, a in ((1, "Does it get slow?", "No, it loads them when it opens."), (2, "Who does it?", "Every mail app."))]}))
        self.land("one-sharing-research", "research", "docs/research/sharing.md")
        for id, kind in (("one-tags", "spec"), ("one-fix", "build"), ("one-links", "research")):
            self.add(id, type=kind)
        group = self.call("group", "one-tags", "one-fix", "one-links")["grouped"]
        parts = {"one-tags": ("docs/specs/tags.md", limits[:1]), "one-fix": ("fix.txt", limits[1:2]), "one-links": ("docs/research/links.md", limits[2:])}
        self.land(group, None, "", tasks={id: {"status": "done", "built": "It is there.", "changes": ["One file."], "commits": [], "left": [], "branch": "", "phases": [], "decisions": made,
                                               "file": file if "docs" in file else "", "question": {"ask": "", "why": "", "recommend": ""}, "files": {file: "x\n"}} for id, (file, made) in parts.items()})
        self.land("one-maps-spec", "spec", "docs/specs/maps.md", merged=False, decisions=limits[:2])
        self.add("one-export", task="Export the list.")

    def land(self, id, kind, file, merged=True, text="x\n", **said):
        if kind:
            self.add(id, type=kind)
        self.pulls += 1
        (self.home / "files").write_text(json.dumps({file or "x.txt": text}))
        self.report(**{"built": f"What {id} says.", "changes": ["One file was added."], "file": file} | said)
        url = f"https://github.com/o/one/pull/{self.pulls}"
        done = self.call("run", id, PR=url)
        self.prs(json.loads((self.home / "prs.json").read_text()) | {url: [done["branch"], "OPEN", "main"]})
        if merged:
            self.ends(url)
            code = f"import sys; sys.path[:0] = {PATHS}; import data; data.check({id!r})"  # as when its screen was opened
            self.run_code(code)
        return done


class Stacked(Demo):
    """A queue with three PRs that are built on each other, and one on its own."""

    def setUp(self):
        Base.setUp(self)
        (self.home / "usage").write_text("")
        self.remote("one")
        self.limit(unreviewed_per_repo=99)
        made, chosen = {}, decided(("Keep a cart for 90 days.", "Others do.", "Keep it until it is deleted."))
        for n, (id, below, task) in enumerate((("one-carts", None, "Save a cart for later."), ("one-share", "one-carts", "Share a saved cart with a link."),
                                               ("one-remind", "one-share", "Remind people of a saved cart."), ("one-footer", None, "Tidy the footer.")), 61):
            self.add(id, *(["--after", below, "--stack"] if below else []), task=task, type="build")
            self.report(built=f"What {id} says.", changes=["One file was added."], decisions=chosen)
            url = f"https://github.com/o/one/pull/{n}"
            done = self.call("run", id, PR=url)
            self.git("one", "push", "-q", "origin", done["branch"])
            made[url] = [done["branch"], "OPEN", (done.get("base") or {}).get("branch", "main")]
            self.prs(made)


def find_browser():
    """One that can be told what to do, or None. The smallest first: the one that Playwright keeps for screenshots."""
    def version(path):
        return [int(n) for n in re.findall(r"\d+", str(path))]
    if own := os.environ.get("AUTOPILOT_BROWSER"):
        return own
    for cache in (Path.home() / "Library/Caches/ms-playwright", Path.home() / ".cache/ms-playwright"):
        if found := [p for p in cache.glob("chromium_headless_shell-*/*/*") if p.name in ("chrome-headless-shell", "headless_shell")]:
            return str(max(found, key=version))
    for name in ("Google Chrome", "Chromium", "Brave Browser", "Microsoft Edge"):
        if (app := Path(f"/Applications/{name}.app/Contents/MacOS/{name}")).exists():
            return str(app)
    return next(filter(None, map(shutil.which, ("google-chrome", "chromium", "chromium-browser"))), None)


class Browser:
    """Chrome without a window, and with nothing of the owner's in it. It is told what to do through a pipe, as Python has no web sockets."""

    context = None  # the profile that new tabs are in, if not the browser's own

    def __init__(self, program, folder):
        def high(fd):  # out of the way of 3 and 4
            moved = fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10)
            os.close(fd)
            return moved
        theirs, self.out = map(high, os.pipe())
        self.into, answers = map(high, os.pipe())
        self.process = subprocess.Popen(
            [sys.executable, "-c", PIPED, str(theirs), str(answers), program, "--headless", "--remote-debugging-pipe", f"--user-data-dir={folder}",
             "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "--use-mock-keychain", "about:blank"],
            pass_fds=(theirs, answers), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(theirs)
        os.close(answers)
        self.rest, self.count, self.events = b"", 0, []

    def read(self, seconds):
        """The next thing it says, or None if it says nothing for so long."""
        end = time.monotonic() + seconds
        while b"\0" not in self.rest:
            if not select.select([self.into], [], [], max(0, end - time.monotonic()))[0]:
                return None
            if not (more := os.read(self.into, 1 << 20)):
                raise RuntimeError("the browser ended by itself")
            self.rest += more
        said, self.rest = self.rest.split(b"\0", 1)
        said = json.loads(said)
        if said.get("method") == "Page.javascriptDialogOpening":  # the page's own question holds everything up until it is answered
            self.send("Page.handleJavaScriptDialog", said["sessionId"], accept=True)
        return said

    def send(self, method, session=None, **params):
        self.count += 1
        os.write(self.out, json.dumps({"id": self.count, "method": method, "params": params} | ({"sessionId": session} if session else {})).encode() + b"\0")
        return self.count

    def ask(self, method, session=None, patience=PATIENCE, **params):
        sent = self.send(method, session, **params)
        end = time.monotonic() + patience
        while said := self.read(end - time.monotonic()):
            if said.get("id") == sent:
                if "error" in said:
                    raise RuntimeError(f"{method}: {said['error']['message']}")
                return said["result"]
            self.events.append(said)
        raise RuntimeError(f"{method}: no answer")

    def settle(self, loading, first=""):
        """Waits until nothing is loading any more, and not before the `first` request, as the page's script may take a moment to start."""
        end, quiet, urls = time.monotonic() + PATIENCE, time.monotonic(), {}
        while time.monotonic() < end:
            if not first and not loading and time.monotonic() - quiet > QUIET:
                return
            said = self.events.pop(0) if self.events else self.read(0.1)
            if not said:
                continue
            method, params = said.get("method", ""), said.get("params", {})
            if method == "Network.requestWillBeSent":
                loading[params["requestId"]] = params.get("frameId")
                urls[params["requestId"]] = params["request"]["url"]
                if first and params["request"]["url"].endswith(first):
                    first = ""
                quiet = time.monotonic()
            elif method in ("Network.loadingFinished", "Network.loadingFailed"):
                loading.pop(params["requestId"], None)
                quiet = time.monotonic()
            elif method == "Page.frameDetached" and params.get("reason") == "swap":
                # A frame in a sandbox goes on in a process of its own, which doesn't say here that it has loaded.
                for request in [r for r, frame in loading.items() if frame == params["frameId"]]:
                    del loading[request]
                quiet = time.monotonic()
            elif method == "Runtime.exceptionThrown":
                found = params["exceptionDetails"]
                self.wrong.append(found.get("exception", {}).get("description") or found["text"])
            elif method == "Runtime.consoleAPICalled" and params["type"] == "error":
                self.wrong.append(" ".join(str(a.get("value", a.get("description", ""))) for a in params["args"]))
        self.wrong.append(f"still loading after {PATIENCE} seconds: {', '.join(urls.get(r, r) for r in loading) or first}")

    def shoot(self, url, look, js, file):
        """Saves what the page looks like. Returns what is wrong with it."""
        width, height, scheme = LOOKS[look]
        self.wrong, self.events, loading = [], [], {}  # nothing that is left of the tab before
        target = self.ask("Target.createTarget", url="about:blank", **({"browserContextId": self.context} if self.context else {}))["targetId"]
        tab = self.ask("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]

        def run(code):
            said = self.ask("Runtime.evaluate", tab, expression=code, returnByValue=True, awaitPromise=True, patience=180)
            if found := said.get("exceptionDetails"):
                self.wrong.append(found.get("exception", {}).get("description") or found["text"])
            return said["result"].get("value")
        for domain in ("Page", "Runtime", "Network"):
            self.ask(f"{domain}.enable", tab)
        self.ask("Emulation.setDeviceMetricsOverride", tab, width=width, height=height, deviceScaleFactor=1, mobile=look == "phone")
        self.ask("Emulation.setEmulatedMedia", tab, features=[{"name": "prefers-color-scheme", "value": scheme}])
        if problem := self.ask("Page.navigate", tab, url=url).get("errorText"):
            self.wrong.append(problem)
        self.settle(loading, "/api/queue" if url.startswith("http") else "")
        if js:
            run(f"const $ = id => document.getElementById(id); (async () => {{ {js}\n }})()")
            self.settle(loading)
        if out := run(STICKS_OUT):
            self.wrong.append(f"sticks out of the screen: {', '.join(out)}")
        file.write_bytes(base64.b64decode(self.ask("Page.captureScreenshot", tab, captureBeyondViewport=True)["data"]))
        self.ask("Target.closeTarget", targetId=target)
        return self.wrong

    def close(self):
        os.close(self.out)  # it ends by itself then
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        os.close(self.into)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("screens", nargs="*", help="what the address ends with, such as /queue")
    p.add_argument("--js", help="what to run on each screen before its screenshot. `$` finds by id")
    p.add_argument("--file", type=Path, help="a file to show instead of the page")
    p.add_argument("--look", action="append", choices=LOOKS, help="only this one. Can be given more than once")
    p.add_argument("--to", type=Path, help="the folder for the screenshots. Left out, a new temporary one")
    p.add_argument("--merged", action="store_true", help="on a queue with merged research and specs")
    p.add_argument("--stacked", action="store_true", help="on a queue with PRs that are built on each other")
    p.add_argument("--stuck", action="store_true", help="with a task that failed and can go on in its session")
    p.add_argument("--adopted", action="store_true", help="with sessions of the owner's that they adopted")
    p.add_argument("--brake", choices=BRAKES, help="how close sessions are to the brake")
    p.add_argument("--stay", action="store_true", help="only serve the page, until this is stopped")
    p.add_argument("--dev", action="store_true", help="only serve the page with Vite's own server, until this is stopped")
    a = p.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # so that it cleans up
    program = find_browser()
    if not program and not (a.stay or a.dev):
        sys.exit("No browser found. Set AUTOPILOT_BROWSER to the program of Chrome or one like it.")
    demo, bad = (Merged if a.merged else Stacked if a.stacked else Adopted if a.adopted else Stuck if a.stuck else Demo)(), False
    demo.brake = a.brake
    try:
        if a.file:
            url = a.file.resolve(strict=True).as_uri()
        else:
            build()
            demo.setUp()
            url = demo.serve()
        if a.dev:
            url, vite = develop(url)
            demo.addCleanup(vite.wait)
            demo.addCleanup(vite.terminate)
        if a.stay or a.dev:
            print(f"The page is at {url} until this is stopped.", flush=True)
            while True:
                time.sleep(60)
        to = a.to or Path(tempfile.mkdtemp(prefix="shots-"))
        to.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            browser = Browser(program, folder)
            try:
                for screen in a.screens or ([""] if a.file else SCREENS):
                    for look in a.look or LOOKS:
                        file = to / f"{re.sub(r'\W+', '-', screen).strip('-') or 'home'}-{look}.png"
                        wrong = browser.shoot(url + screen if a.file else url.rstrip("/") + demo.address(screen), look, a.js, file)
                        bad |= bool(wrong)
                        print(file, *(f"  WRONG: {w}" for w in wrong), sep="\n", flush=True)
            finally:
                browser.close()
    except KeyboardInterrupt:
        pass
    finally:
        demo.doCleanups()
    sys.exit(bad)


if __name__ == "__main__":
    main()
