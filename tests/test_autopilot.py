#!/usr/bin/env python3
"""Checks for the queue, the guard and the page's data: python3 tests/test_autopilot.py

Everything runs in temporary folders, with stand-ins for `claude` and `gh`.
"""
import ast
import json
import os
import plistlib
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CLAUDE = r'''#!/usr/bin/env python3
import json, os, signal, subprocess, sys, time
a, home, mode = sys.argv, os.environ["AUTOPILOT_HOME"], os.environ.get("FAKE", "done")
if os.path.exists(home + "/fake"):
    mode = open(home + "/fake").read()
if "/usage" in a:
    print(json.dumps({"result": open(home + "/usage").read()}))
    sys.exit()
said = sys.stdin.read()
open(home + "/calls", "a").write(json.dumps({"args": a, "said": said}) + "\n")

def step(tool, **who):
    """Asks the hook in the settings, as Claude does before each step. False if it is held back."""
    hook = json.loads(a[a.index("--settings") + 1])["hooks"]["PreToolUse"][0]
    if tool != hook.get("matcher", tool):
        return True
    p = subprocess.run(hook["hooks"][0]["command"], shell=True, input=json.dumps({"tool_name": tool, "tool_input": {}, **who}), capture_output=True, text=True, check=True)
    return '"defer"' not in p.stdout

def steps(name, branch):
    """Works in small steps, until it is told to finish or to pause."""
    while mode != "report" and not os.path.exists(home + "/finish"):
        time.sleep(0.05)
        open(home + "/working", "w").close()
        if not step("Read"):
            if step("Read", agent_id="a1"):  # Claude waits for these before it ends
                open(home + "/agent", "w").write("finished")
            print(json.dumps({"is_error": False, "stop_reason": "tool_deferred", "result": "", "modelUsage": {"n": {}}}))
            sys.exit()
    while mode == "report" and not os.path.exists(home + "/pause/" + session):
        open(home + "/working", "w").close()
        time.sleep(0.05)
    if not step("StructuredOutput"):
        sys.exit("the report was held back")

if "--resume" in a:
    session = a[a.index("--resume") + 1]
    open(home + "/pid", "w").write(str(os.getpid()))
    if not os.path.exists(home + "/session-" + session):
        sys.exit("No conversation found with session ID: " + session)
    name, branch, *cut = open(home + "/session-" + session).read().split()
    if cut and not said:
        sys.exit("Error: No deferred tool marker found in the resumed session.")
    if mode in ("steps", "report"):
        steps(name, branch)
        mode = "done"
    if mode == "wait":
        open(home + "/working", "w").close()
        time.sleep(60)
    if mode == "done":
        print(json.dumps({"modelUsage": {"m": {}}, "structured_output": {
            "status": mode, "branch": branch, "pr": os.environ.get("PR", ""), "built": "x", "changes": [], "checks": [], "decisions": [], "noticed": [],
            "left": [], "question": {"ask": "", "why": "", "recommend": ""}}}))
    else:
        print(json.dumps({"is_error": True, "result": mode}))
    sys.exit()
open(home + "/brief", "w").write(said)
open(home + "/args", "w").write(" ".join(a))
open(home + "/pid", "w").write(str(os.getpid()))
if mode == "deaf":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
name = a[a.index("--worktree") + 1]
tree, branch = ".claude/worktrees/" + name, os.environ.get("BRANCH", "worktree-" + name)
if os.path.exists(home + "/branch"):
    branch = open(home + "/branch").read()
if os.path.isdir(tree):  # Claude goes on in one that is there
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=tree, text=True).strip()
else:
    subprocess.run(["git", "worktree", "add", "-q", "-b", branch, tree], check=True)
if mode not in ("blocked", "empty"):
    for n in "12":
        open(f"{tree}/{name}-{n}.txt", "w").write("x\n")
        subprocess.run("git add . && git commit -qm w", shell=True, cwd=tree, check=True)
if mode in ("steps", "report"):
    session = a[a.index("--session-id") + 1]
    open(home + "/session-" + session, "w").write(name + " " + branch)
    steps(name, branch)
    mode = "done"
if mode in ("slow", "deaf"):
    open(home + "/working", "w").close()
    time.sleep(60)
if mode == "stubborn":  # with a command in a group of its own, as Claude Code's shells are
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    shell = subprocess.Popen(["sleep", "61"], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    open(home + "/shell", "w").write(str(shell.pid))
    open(home + "/working", "w").close()
    time.sleep(60)
if mode == "wait":
    open(home + "/session-" + a[a.index("--session-id") + 1], "w").write(name + " " + branch + " cut")
    open(home + "/working", "w").close()
    while not os.path.exists(home + "/finish"):
        time.sleep(0.05)
    mode = "done"
if mode.startswith("error:"):
    print(json.dumps({"is_error": True, "result": mode[6:]}))
elif mode == "empty":
    print(json.dumps({"result": "hi"}))
else:
    print(json.dumps({"modelUsage": {"m": {}}, "structured_output": {
        "status": mode, "branch": branch, "pr": os.environ.get("PR", ""), "built": "x", "changes": [], "checks": [], "decisions": [], "noticed": [],
        "left": list(filter(None, [os.environ.get("LEFT")])), "question": {"ask": "", "why": "", "recommend": ""}}}))
'''

GH = r'''#!/usr/bin/env python3
import json, os, sys
file = os.environ["AUTOPILOT_HOME"] + "/prs.json"
prs = json.load(open(file))  # url: [branch, state, the branch it goes into, its merge commit, when it was merged]
if sys.argv[2] == "edit":
    if os.path.exists(os.environ["AUTOPILOT_HOME"] + "/no-edit"):
        sys.exit(1)
    prs[sys.argv[3]][2] = sys.argv[sys.argv.index("--base") + 1]
    json.dump(prs, open(file, "w"))
elif sys.argv[2] == "view":
    if sys.argv[3] not in prs:
        sys.exit(1)
    if "-q" not in sys.argv:
        pr = prs[sys.argv[3]]
        branch, state, into, commit, at = pr + ["main", None, None][len(pr) - 2:]
        print(json.dumps({"state": state, "headRefName": branch, "baseRefName": into, "mergeCommit": commit and {"oid": commit},
                          "mergedAt": at, "isCrossRepository": False}))
        sys.exit()
    print(prs[sys.argv[3]][1])
else:
    print(next((u for u, (b, _) in prs.items() if b == sys.argv[sys.argv.index("--head") + 1]), ""))
'''


# In place of launchctl, osascript and caffeinate: the tests must never reach the real ones.
MAC = r'''#!/usr/bin/env python3
import json, os, sys
name = os.path.basename(sys.argv[0])
with open(os.environ["AUTOPILOT_HOME"] + "/" + name, "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
sys.exit(name == "launchctl" and sys.argv[1] == "print" or "refuse" in os.environ and sys.argv[1] == "bootstrap")
'''


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()
        self.home, self.root, bin = self.dir / "home", self.dir / "root", self.dir / "bin"
        for d in (self.home, self.root, bin):
            d.mkdir()
        for name, text in (("claude", CLAUDE), ("gh", GH), ("launchctl", MAC), ("osascript", MAC), ("caffeinate", MAC)):
            (bin / name).write_text(text)
            (bin / name).chmod(0o755)
        self.prs({})
        self.config = json.loads((ROOT / "config.example.json").read_text()) | {
            "root": str(self.root), "repos": [{"name": "one"}, {"name": "two", "not_as_orchestrator": ["fable"]}]}
        self.save_config()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE"))} | {
            "AUTOPILOT_HOME": str(self.home), "AUTOPILOT_AGENTS": str(self.dir / "agents"),
            "AUTOPILOT_SETTINGS": str(self.dir / "settings.json"), "AUTOPILOT_BRAKE": "0.2",
            "AUTOPILOT_TRANSCRIPTS": str(self.dir / "transcripts"), "PATH": f"{bin}:{os.environ['PATH']}", "PYTHONDONTWRITEBYTECODE": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null", **{f"GIT_{w}_{k}": "t@t" for w in ("AUTHOR", "COMMITTER") for k in ("NAME", "EMAIL")}}
        for name in ("one", "two"):
            self.repo(name)

    def repo(self, name):
        path = self.root / name
        (path / "docs").mkdir(parents=True)
        self.git(name, "init", "-q", "-b", "main")
        for spec in "abc":
            (path / f"docs/{spec}.md").write_text(f"# {name} {spec}\n")
        self.commit(name)

    def git(self, repo, *args):
        p = subprocess.run(["git", *args], cwd=self.root / repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def commit(self, repo):
        self.git(repo, "add", "docs")
        self.git(repo, "commit", "-qm", "docs")

    def remote(self, repo):
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.dir / f"{repo}.git"], check=True)
        self.git(repo, "remote", "add", "origin", str(self.dir / f"{repo}.git"))
        self.git(repo, "push", "-q", "origin", "main")

    def prs(self, prs):
        (self.home / "prs.json").write_text(json.dumps(prs))

    def save_config(self):
        (self.home / "config.json").write_text(json.dumps(self.config))

    def assertGone(self, pid):
        end = time.time() + 5
        while time.time() < end:
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
            if not state or state.startswith("Z"):
                return
            time.sleep(0.05)
        self.fail(f"process {pid} still runs")

    def feature(self, **features):
        self.config["features"] |= features
        self.save_config()

    def limit(self, **limits):
        self.config["limits"] |= limits
        self.save_config()

    def start(self, *args, grace=10, **env):
        code = f"import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot; autopilot.GRACE = {grace}; autopilot.main()"
        return subprocess.Popen([sys.executable, "-c", code, *args], env=self.env | env, cwd=self.root / "one",
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def call(self, *args, **options):
        p = self.start(*args, **options)
        out, err = p.communicate(timeout=50)
        return json.loads(out) if p.returncode == 0 else err.strip()

    def add(self, id, *args, repo="one", source="docs/a.md", task="Build it."):
        return self.call("add", "--repo", repo, "--id", id, "--task", task, *(["--source", source] if source else []), *args)

    def work(self, fake="done", run="n", skip=(), **options):
        return self.call("work", "--run", run, *skip, FAKE=fake, **options)

    def states(self):
        return {t["id"]: t["state"] for t in self.call("list")["tasks"]}

    def ledger(self, kind="result"):
        return [e for e in map(json.loads, (self.home / "ledger.jsonl").read_text().splitlines()) if e["type"] == kind]

    def wait_for(self, name):
        end = time.time() + 20
        while not (self.home / name).exists():
            self.assertLess(time.time(), end, f"{name} never appeared")
            time.sleep(0.05)

    def alive(self):
        try:
            os.kill(int((self.home / "pid").read_text()), 0)
            return True
        except ProcessLookupError:
            return False


class Queue(Base):
    def test_a_task_runs_with_its_model_and_moves_to_finished(self):
        self.add("t", "--model", "fable", "--effort", "max", task='Phase "2" only – ✓')
        result = self.work()
        self.assertEqual((result["task"], result["status"], result["attempt"]), ("t", "done", 1))
        args = (self.home / "args").read_text()
        self.assertIn("--model fable --effort max", args)
        guard = re.search(r"python3 '(.+?)'", args)[1]
        self.assertTrue(Path(guard).samefile(ROOT / "agents" / "guard.py"))
        brief = (self.home / "brief").read_text()
        self.assertIn('Phase "2" only – ✓', brief)
        self.assertIn("Its sources:\n- `docs/a.md`", brief)
        self.assertNotIn("Earlier attempts", brief)
        self.assertTrue((self.home / "queue/finished/t.toml").exists())
        self.assertEqual(self.states(), {})

    def test_add_refuses_what_could_never_run(self):
        self.assertIn("no known task", self.add("x", "--after", "nope"))
        self.assertIn("gpt", self.add("x", "--model", "gpt"))
        self.assertIn("fable", self.add("x", "--model", "fable", repo="two").lower())
        self.assertIn("no such file", self.add("x", source="docs/zzz.md"))
        for path in (str(self.root / "one/docs/a.md"), "../two/docs/a.md"):
            self.assertIn("from the repo's root", self.add("x", source=path))
        (self.root / "one/docs/a.md").write_text("edited")
        self.assertIn("differs", self.add("x"))
        self.assertFalse((self.home / "queue").exists())

    def test_add_accepts_a_dotted_path_and_a_taken_name(self):
        self.add("t", source="./docs/a.md")
        self.assertEqual(self.states(), {"t": "ready"})
        self.assertEqual(self.add("t")["queued"], "t-2")

    def test_a_task_needs_no_file(self):
        self.add("t", source=None, task="Look into saved searches.")
        self.assertEqual(self.work()["status"], "done")
        brief = (self.home / "brief").read_text()
        self.assertTrue(brief.endswith("Look into saved searches."), brief[-80:])
        self.assertIn("empty", self.add("x", task=" "))
        self.assertIn("letters a to z or digits", self.add("!"))

    def test_a_file_waits_until_it_is_on_main(self):
        self.git("one", "switch", "-qc", "feat")
        (self.root / "one/docs/n.md").write_text("new")
        self.commit("one")
        self.assertEqual(self.add("n", source="docs/n.md")["waits_for_main"], ["docs/n.md"])
        self.git("one", "switch", "-q", "main")
        self.assertIn("to reach main", self.states()["n"])
        self.git("one", "merge", "-q", "feat")
        self.assertEqual(self.states()["n"], "ready")

    def test_a_missing_config_says_what_to_do(self):
        (self.home / "config.json").unlink()
        self.assertIn("config.example.json", self.call("list"))

    def test_a_broken_task_file_does_not_stop_the_rest(self):
        self.add("t")
        (self.home / "queue/broken.toml").write_text("repo = ")
        self.assertIn("can't read", self.states()["broken"])
        for name, line, want in (("typo", 'task = "x"\nfiles = ["docs/a.md"]', "unknown field: files"), ("list", 'task = ["a"]', "task must be text"),
                                 ("none", "sources = []", "task must be text"), ("text", 'task = "x"\nsources = "a.md"', "sources must be a list"),
                                 ("number", 'task = "x"\nafter = 5', "after must be a list"), ("lead", 'task = "x"\norchestrator = "opus"', "orchestrator must")):
            (self.home / f"queue/{name}.toml").write_text(f'repo = "one"\n{line}\n')
            self.assertIn(want, self.states()[name])
        self.assertEqual(self.work()["task"], "t")

    def test_limits_per_repo_and_order(self):
        for id, repo in (("a1", "one"), ("b1", "two"), ("a2", "one"), ("a3", "one")):
            self.add(id, repo=repo)
            path = self.home / f"queue/{id}.toml"
            path.write_text(re.sub("queued = .*", f"queued = 2026-01-01T00:00:0{'a1 b1 a2 a3'.split().index(id)}", path.read_text()))
        self.assertEqual([self.work().get("task") for _ in range(4)], ["a1", "a2", "b1", None])
        self.assertIn("wait for your review", self.states()["a3"])

    def test_fable_can_be_skipped(self):
        self.add("t", "--model", "fable")
        self.assertIn("over its usage limit", self.work(skip=("--skip", "fable"))["held"][0])
        self.assertEqual(self.work()["task"], "t")


class ByTheOwner(Base):
    """Editing, ordering and running a task by hand."""

    def test_an_edit_changes_only_what_is_given_and_starts_afresh(self):
        self.add("t", task="Build it.\n\u2713")
        file = self.home / "queue/t.toml"
        before = file.read_text()
        self.assertIsNone(self.call("edit", "t", "--task", "Build it.\n\u2713", "--source", "docs/a.md", "--model", "opus")["edited"])
        self.assertEqual(file.read_text(), before)  # so it keeps its attempts
        self.work("blocked")
        self.assertIn("blocked", self.states()["t"])
        self.assertEqual(self.call("edit", "t", "--task", 'Say "hi".', "--effort", "low"), {"edited": "t"})
        self.assertEqual(self.states()["t"], "ready")
        queued = next(l for l in before.splitlines() if l.startswith("queued"))
        self.assertIn(queued, file.read_text())
        task, = self.call("list")["tasks"]
        self.assertEqual((task["instruction"], task["sources"], task["model"], task["effort"]), ('Say "hi".', ["docs/a.md"], "opus", "low"))
        self.call("edit", "t", "--source", "")
        self.assertEqual(self.call("list")["tasks"][0]["sources"], [])
        self.assertEqual([p.name for p in (self.home / "queue").iterdir()], ["t.toml"])

    def test_an_edit_leaves_the_default_model_to_the_config(self):
        self.add("x")
        (self.home / "queue/t.toml").write_text('repo = "one"\ntask = "x"\nqueued = 2026-01-01 00:00:00\n')
        self.call("edit", "t", "--task", "y")
        self.assertNotIn("orchestrator", (self.home / "queue/t.toml").read_text())
        self.assertEqual(self.states()["t"], "ready")

    def test_an_edit_refuses_what_could_never_run(self):
        self.add("t")
        self.add("u", "--after", "t")
        self.add("v", "--after", "u")
        for want, *args in (("wait for itself", "t", "--after", "v"), ("wait for itself", "t", "--after", "t"), ("no known task", "t", "--after", "nope"),
                            ("no such file", "t", "--source", "docs/zzz.md"), ("empty", "t", "--task", " "), ("gpt", "t", "--model", "gpt"),
                            ("no task called", "nope", "--task", "x")):
            self.assertIn(want, self.call("edit", *args))
        (self.root / "one/docs/a.md").write_text("edited")
        self.assertEqual(self.call("edit", "t", "--task", "An answer."), {"edited": "t"})  # its old source is left alone
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.assertIn("is running", self.call("edit", "t", "--task", "x"))
        p.terminate()
        p.communicate(timeout=20)

    def test_a_task_edited_while_it_is_being_picked_runs_as_edited(self):
        self.add("t")
        code = f"""import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot as ap
pick, file = ap.cmd_next, ap.QUEUE / "t.toml"
def slow(args):
    found = pick(args)
    file.write_text(file.read_text().replace("Build it.", "Build less."))
    return found
ap.cmd_next = slow
ap.main()"""
        subprocess.check_output([sys.executable, "-c", code, "work", "--run", "n"], env=self.env, cwd=self.root / "one", text=True)
        self.assertIn("Build less.", (self.home / "brief").read_text())
        self.assertEqual(len(self.ledger("claim")), 1)

    def test_the_owners_order_comes_first_and_is_no_fresh_start(self):
        self.limit(unreviewed_per_repo=9)
        for id, repo in (("a1", "one"), ("a2", "one"), ("a3", "one"), ("b1", "two")):
            self.add(id, repo=repo)
        self.assertIn("no task called nope", self.call("order", "nope"))
        self.call("order", "b1", "a3")
        self.assertEqual(self.call("order", "a3", "a1")["order"], ["a3", "a1", "b1"])
        self.work("empty")
        self.call("order", "a3")
        self.assertEqual(self.work("empty", run="m")["attempt"], 2)
        self.assertEqual([self.work(run="o").get("task") for _ in range(4)], ["a1", "b1", "a2", None])
        self.call("remove", "a3")
        self.assertNotIn("a3", (self.home / "queue/order.json").read_text())

    def test_run_ignores_the_limits_but_nothing_else(self):
        self.limit(unreviewed_per_repo=1, tasks_per_repo=1)
        for id in "tuv":
            self.add(id)
        self.add("w", "--after", "v")
        self.assertEqual(self.call("run", "u", FAKE="done")["task"], "u")
        self.assertTrue(self.ledger("claim")[0]["run"].endswith("-by-hand"))
        self.assertIn("wait for your review", self.states()["t"])
        self.assertEqual(self.call("run", "t", FAKE="blocked")["status"], "blocked")
        self.assertIn("can't run now: blocked", self.call("run", "t"))
        self.assertIn("can't run now: waits for v", self.call("run", "w"))
        self.assertIn("no task called", self.call("run", "nope"))

    def test_the_night_waits_for_a_task_run_by_hand(self):
        self.add("t")
        self.add("u", repo="two")
        by_hand = self.start("run", "t", FAKE="slow")
        self.wait_for("working")
        self.assertIn("another run is at work", self.call("run", "u"))
        night = self.start("work", "--run", "n")
        with self.assertRaises(subprocess.TimeoutExpired):
            night.wait(3)  # it is waiting by then, also on a busy Mac
        by_hand.terminate()
        by_hand.communicate(timeout=20)
        self.assertEqual(json.loads(night.communicate(timeout=20)[0]), {"waited_for": "t"})
        self.assertEqual(len(self.ledger("claim")), 1)


class Prerequisites(Base):
    def setUp(self):
        super().setUp()
        self.add("p")
        self.add("d", "--after", "p", source="docs/b.md")

    def test_a_blocked_or_failed_one_releases_nothing(self):
        for fake in ("blocked", "empty"):
            self.work(fake)
            self.assertIn("waits for p to be done", self.states()["d"])
            if fake == "blocked":
                self.call("retry", "p")

    def test_a_merged_one_releases_it(self):
        branch = self.work()["branch"]
        self.assertIn("waits for p to be merged", self.states()["d"])
        self.git("one", "merge", "-q", branch)
        self.assertEqual(self.states()["d"], "ready")

    def test_a_squash_merge_counts_even_once_the_branch_is_gone(self):
        result = self.work()
        self.git("one", "merge", "-q", "--squash", result["branch"])
        self.git("one", "commit", "-qm", "squashed")
        self.assertEqual(self.states()["d"], "ready")
        self.git("one", "worktree", "remove", "--force", f".claude/worktrees/{result['branch'].removeprefix('worktree-')}")
        self.git("one", "branch", "-qD", result["branch"])
        (self.root / "one/docs/c.md").write_text("later work")
        self.commit("one")
        self.assertEqual(self.states()["d"], "ready")

    def test_a_failed_fetch_holds_only_what_needs_it(self):
        self.work()
        self.add("other", "--after", "p", repo="two")
        self.add("free", repo="two")
        self.git("one", "remote", "add", "origin", str(self.dir / "gone.git"))
        states = self.states()
        self.assertIn("git fetch failed", states["other"])
        self.assertEqual((states["d"], states["free"]), ("git fetch failed", "ready"))
        self.assertEqual(self.work()["task"], "free")


class Attempts(Base):
    def setUp(self):
        super().setUp()
        self.add("t")

    def test_usage_limits_are_not_attempts(self):
        for text in ("usage limit reached", "You've hit your session limit · resets 3pm", "You've hit your Fable limit"):
            result = self.work("error:" + text, run=text)
            self.assertEqual((result["status"], result["attempt"]), ("limited", 1), text)

    def test_other_limits_are_failures_and_two_hold_the_task(self):
        for n, text in enumerate(("input exceed context limit", "output token limit exceeded"), 1):
            result = self.work("error:" + text)
            self.assertEqual((result["status"], result["attempt"]), ("failed", n))
        self.assertIn("failed 2 times", self.states()["t"])
        self.assertIsNone(self.work()["next"])

    def test_a_stuck_task_starts_afresh_only_when_the_owner_says_so(self):
        self.work("blocked")
        (self.root / "one/docs/a.md").write_text("another idea")
        self.commit("one")
        self.assertIn("blocked, waiting", self.states()["t"])
        self.assertEqual(self.call("retry", "t"), {"retried": "t"})
        self.assertEqual(self.work("partial")["attempt"], 1)
        file = self.home / "queue/t.toml"
        file.write_text(file.read_text().replace("Build it.", "Build the rest."))
        for n in (1, 2):
            self.assertEqual(self.work("empty", run=str(n))["attempt"], n)
        self.assertIn("failed 2 times", self.states()["t"])
        self.call("retry", "t")
        self.assertEqual(self.work(run="3")["attempt"], 1)

    def test_only_a_stuck_task_can_be_retried(self):
        self.assertIn("isn't stuck: ready", self.call("retry", "t"))
        self.assertIn("no task called", self.call("retry", "nope"))

    def test_a_retry_is_told_the_branches_that_hold_work(self):
        self.work("partial", BRANCH="feat/x")
        self.call("retry", "t")
        self.work("empty", run="two")
        self.work(run="three")
        line = next(l for l in (self.home / "brief").read_text().splitlines() if "Earlier attempts" in l)
        self.assertTrue(line.endswith(": `feat/x`"), line)


class Stopping(Base):
    def setUp(self):
        super().setUp()
        self.add("t")

    def test_the_time_limit_ends_a_worker_that_ignores_it(self):
        self.limit(worker_hours=3 / 3600)
        started = time.time()
        result = self.work("deaf", grace=1, BRANCH="feat/slow")
        self.assertLess(time.time() - started, 15)
        self.assertFalse(self.alive())
        self.assertEqual((result["status"], result["branch"]), ("failed", "feat/slow"))
        self.assertIn("stopped after", result["error"])

    def test_stopping_the_script_ends_the_worker_and_is_not_an_attempt(self):
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            (self.home / "working").unlink(missing_ok=True)
            p = self.start("work", "--run", sig.name, FAKE="slow")
            self.wait_for("working")
            p.send_signal(sig)
            _, err = p.communicate(timeout=20)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(sig.name, err)
            self.assertFalse(self.alive())
            self.assertEqual(self.ledger()[-1]["status"], "stopped")
        self.assertEqual(self.work(run="next")["attempt"], 1)

    def test_what_a_worker_started_ends_with_it(self):
        self.limit(worker_hours=3 / 3600)
        self.assertEqual(self.work("stubborn", grace=1)["status"], "failed")
        self.assertGone(int((self.home / "shell").read_text()))

    def test_a_long_sleep_does_not_make_a_running_task_look_crashed(self):
        self.limit(stale_claim_hours=0)
        p = self.start("work", "--run", "n", FAKE="slow")
        self.addCleanup(p.communicate)
        self.addCleanup(p.terminate)
        self.wait_for("working")
        self.assertEqual(self.call("list")["running"], "t")
        p.terminate()
        p.communicate()
        self.assertIsNone(self.call("list")["running"])

    def test_a_ledger_that_was_cut_short_is_read_on(self):
        self.work("empty")
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write('{"type": "cla')
        self.assertEqual(self.work()["attempt"], 2)
        lines = (self.home / "ledger.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(l)["type"] for l in lines if l != '{"type": "cla'], ["claim", "result"] * 2)

    def test_a_command_that_hangs_is_ended_with_what_it_started(self):
        code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot; autopilot.PATIENCE = 0.5; "
                f"print(autopilot.run('sh', '-c', 'sleep 62 & echo $! > {self.home}/shell; wait')[0])")
        self.assertEqual(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True, timeout=20).strip(), "124")
        self.assertGone(int((self.home / "shell").read_text()))

    def test_a_worker_that_cannot_start_does_not_stall_the_queue(self):
        result = self.work(AUTOPILOT_CLAUDE="/nowhere/claude")
        self.assertEqual(result["status"], "failed")  # not "stopped", which would be tried again for ever
        self.assertIn("nowhere", result["error"])
        self.assertIsNone(self.call("list")["running"])
        self.assertEqual(self.work()["attempt"], 2)

    def test_a_task_removed_while_it_is_being_picked_does_not_run(self):
        self.add("u", source="docs/b.md")
        code = f"""import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot as ap
pick = ap.cmd_next
def slow(args):
    found = pick(args)
    if found["next"]["id"] == "t":
        (ap.QUEUE / "t.toml").unlink()
    return found
ap.cmd_next = slow
ap.main()"""
        out = subprocess.check_output([sys.executable, "-c", code, "work", "--run", "n"], env=self.env, cwd=self.root / "one", text=True)
        self.assertEqual(json.loads(out)["task"], "u")
        self.assertEqual([c["task"] for c in self.ledger("claim")], ["u"])

    def test_a_running_task_cannot_be_retried(self):
        self.limit(attempts=1)
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.assertIn("isn't stuck: running", self.call("retry", "t"))
        p.terminate()
        p.communicate(timeout=20)

    def test_a_task_can_be_removed_unless_something_needs_it(self):
        self.add("after", "--after", "t")
        self.assertIn("first remove after", self.call("remove", "t"))
        self.assertIn("no task called", self.call("remove", "../t"))
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.call("remove", "after")
        self.assertIn("is running", self.call("remove", "t"))
        p.terminate()
        p.communicate(timeout=20)
        kept = Path(self.call("remove", "t")["kept_as"])
        self.assertEqual(self.states(), {})
        self.assertIn("Build it.", kept.read_text())

    def test_two_runs_cannot_overlap(self):
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        self.assertEqual(self.work()["reason"], "another run is at work")
        self.assertEqual(self.call("list")["running"], "t")
        p.terminate()
        p.communicate(timeout=20)
        self.assertEqual(len(self.ledger("claim")), 1)


class PullRequests(Base):
    URL = "https://github.com/o/r.x/pull/7"

    def setUp(self):
        super().setUp()
        self.remote("one")
        self.add("p")
        self.add("d", "--after", "p", source="docs/b.md")

    def test_the_link_is_found_in_any_wrapping(self):
        for n, text in enumerate((f"<{self.URL}>", f"{self.URL}.", f"[#7]({self.URL})", self.URL + "/files")):
            self.add(f"w{n}", repo="two")
            (self.home / "queue/p.toml").unlink(missing_ok=True)
            self.assertEqual(self.work(run=str(n), PR=text)["pr"], self.URL)
            self.prs({self.URL: ["any", "MERGED"]})

    def test_a_link_is_kept_as_it_is_and_never_waits(self):
        for name in "pd":
            (self.home / f"queue/{name}.toml").unlink()
        link = "https://example.com//a/../b.md?x=1#y"
        self.assertEqual(self.add("l", "--source", link, repo="two")["waits_for_main"], [])
        self.assertEqual(self.states()["l"], "ready")
        self.work("blocked")
        self.assertIn(f"Its sources:\n- `docs/a.md`\n- `{link}`", (self.home / "brief").read_text())
        self.assertIn("or a full link", self.add("x", source="example.com/b"))

    def test_a_pr_and_its_review_count_once(self):
        other = self.URL.replace("7", "8")
        self.prs({self.URL: ["feat/p", "OPEN"], other: ["feat/o", "OPEN"]})
        self.limit(tasks_per_repo=9)
        self.work(PR=self.URL, LEFT="two findings")
        (self.home / "queue/d.toml").unlink()
        self.add("review", "--source", self.URL + "/files")
        self.assertEqual(self.work(PR=self.URL)["task"], "review")
        self.add("o")
        self.assertEqual(self.states()["o"], "ready")  # two results, but one PR
        self.work(PR=other)
        self.add("new")
        self.add("again", "--source", other)
        self.assertIn("2 results", self.states()["new"])
        self.assertEqual(self.states()["again"], "ready")  # adds no PR to read
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; print(json.dumps(ui.queue()['needs']))"
        needs = json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))
        self.assertEqual([(n["task"], n["pr"]) for n in needs], [("p", self.URL), ("review", self.URL), ("o", other)])
        self.assertEqual((needs[0]["text"], needs[0]["left"]), ("x", ["two findings"]))

    def test_the_page_lists_what_was_merged_or_closed_lately(self):
        other = self.URL.replace("7", "8")
        self.limit(tasks_per_repo=9)
        self.prs({self.URL: ["feat/p", "OPEN"], other: ["feat/o", "OPEN"]})
        self.work(PR=self.URL)
        self.add("o")
        self.work(PR=other)
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; q = ui.queue(); print(json.dumps([q['recent'], q['needs']]))"

        def page():
            recent, needs = json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))
            return [(r["name"], r["how"], r["pr"]) for r in recent], [n["task"] for n in needs]
        self.assertEqual(page(), ([], ["p", "o"]))  # it still waits for the owner, so it is shown once, there
        self.prs({self.URL: ["feat/p", "MERGED"], other: ["feat/o", "OPEN"]})
        self.assertEqual(page(), ([("P", "merged", self.URL)], ["o"]))
        self.prs({self.URL: ["feat/p", "MERGED"], other: ["feat/o", "CLOSED"]})
        self.assertEqual(page(), ([("O", "closed without a merge", other), ("P", "merged", self.URL)], []))

    def test_a_pr_the_worker_did_not_report_is_looked_up(self):
        self.prs({self.URL: ["feat/p", "OPEN"]})
        self.limit(worker_hours=3 / 3600)
        result = self.work("slow", BRANCH="feat/p")
        self.assertEqual((result["status"], result["pr"]), ("failed", self.URL))

    def test_a_pr_opened_later_is_noticed_when_merged(self):
        self.assertIsNone(self.work(BRANCH="feat/p")["pr"])
        self.assertIn("to be merged", self.states()["d"])
        self.prs({self.URL: ["feat/p", "MERGED"]})
        self.assertEqual(self.states()["d"], "ready")


class Stacking(Base):
    """Tasks a, b, c and d in one repo with a remote, each on the open PR of the one before."""
    def setUp(self):
        super().setUp()
        self.remote("one")
        self.limit(tasks_per_repo=99)
        self.pr = {n: f"https://github.com/o/r/pull/{i}" for i, n in enumerate("abcd", 1)}
        self.add("a")
        for before, id in ("ab", "bc", "cd"):
            self.add(id, "--after", before, "--stack")
        self.open = {}

    def build(self, id, **env):
        """Lets the task run, and pushes what it made as the worker would."""
        ran = self.work(PR=self.pr[id], **env)
        self.assertEqual((ran["task"], ran["status"]), (id, "done"))
        self.git("one", "push", "-q", "origin", ran["branch"])
        self.open[id] = [ran["branch"], "OPEN", (ran.get("base") or {}).get("branch", "main")]
        self.sync()
        return ran

    def sync(self):
        self.prs({self.pr[i]: p for i, p in self.open.items()})

    def goes_into(self, id):
        return json.loads((self.home / "prs.json").read_text())[self.pr[id]][2]

    def hint(self, id):
        return next(n["hint"] for n in self.ui("ui.queue()['needs']") if n["task"] == id)

    def on_main(self, id):
        return f"-{id}-" in self.remote_git("ls-tree", "--name-only", "main")

    def commit_to(self, branch, file, text):
        """A commit on GitHub, made elsewhere."""
        other = self.dir / "other"
        if not other.exists():
            subprocess.run(["git", "clone", "-q", self.dir / "one.git", other], env=self.env, check=True)
        for args in (["fetch", "-q"], ["checkout", "-q", "-B", "x", f"origin/{branch}"]):
            subprocess.run(["git", *args], cwd=other, env=self.env, check=True)
        (other / file).write_text(text)
        for args in (["add", "."], ["commit", "-qm", "c"], ["push", "-q", "origin", f"HEAD:{branch}"]):
            subprocess.run(["git", *args], cwd=other, env=self.env, check=True)

    def squash(self, id, into="main", keep=False):
        """Merges the PR as GitHub does with "Squash and merge", and deletes its branch. GitHub keeps its last commit."""
        branch, other = self.open[id][0], self.dir / "other"
        self.commit_to("main", "elsewhere.txt", f"main went on before {id}\n")
        for args in (["fetch", "-q"], ["checkout", "-q", "-B", "x", f"origin/{into}"], ["merge", "-q", "--squash", f"origin/{branch}"],
                     ["commit", "-qm", "squashed"], ["push", "-q", "origin", f"HEAD:{into}"],
                     ["push", "-q", "origin", f"origin/{branch}:refs/pull/{self.pr[id][-1]}/head"], *([] if keep else [["push", "-q", "origin", f":{branch}"]])):
            subprocess.run(["git", *args], cwd=other, env=self.env, check=True, capture_output=True)
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=other, text=True).strip()
        self.merges = getattr(self, "merges", 0) + 1
        for i in self.open:
            self.open[i][2] = self.goes_into(i)
        self.open[id] = [branch, "MERGED", into, commit, f"2026-01-01T00:00:0{self.merges}Z"]
        self.sync()
        return commit

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def remote_git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir / "one.git", capture_output=True, text=True).stdout.strip()

    def catch_up(self, says=""):
        code = f"import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot, stacking; stacking.catch_up(autopilot.load_config())"
        p = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)
        self.assertIn(says, p.stderr)
        self.assertEqual(bool(p.stderr), bool(says), p.stderr)


class StackStarting(Stacking):
    def test_it_waits_unless_told_otherwise(self):
        self.call("edit", "b", "--stack", "no")
        self.assertNotIn("stack", (self.home / "queue/b.toml").read_text())
        self.build("a")
        self.assertEqual(self.states()["b"], "waits for a to be merged")
        self.call("edit", "b", "--stack", "yes")
        self.assertEqual(self.states()["b"], "ready")
        self.call("edit", "b", "--after", "")
        self.assertNotIn("stack", (self.home / "queue/b.toml").read_text())

    def test_it_starts_from_the_pr_below_and_a_stack_counts_once(self):
        self.limit(unreviewed_per_repo=1)
        self.assertEqual(self.states()["b"], "waits for a to be done")
        a = self.build("a")
        self.add("z")
        self.assertIn("1 results", self.states()["z"])
        b = self.build("b")
        self.assertEqual(self.git("one", "merge-base", a["head"], b["head"]), a["head"])
        self.assertEqual((b["base"]["branch"], b["base"]["head"]), (a["branch"], a["head"]))
        said = (self.home / "brief").read_text()
        self.assertIn(f"--base {a['branch']}", said)
        self.assertIn(self.pr["a"], said)
        self.build("c")
        self.assertEqual(self.states()["d"], "waits for a to be merged, because 3 PRs are stacked on each other")
        needs = {n["task"]: n["hint"] for n in self.ui("ui.queue()['needs']")}
        self.assertEqual((needs["a"], needs["b"]), ("", "Built on A, so merge that one first."))

    def test_only_an_open_pr_in_the_same_repo_can_be_built_on(self):
        self.build("a")
        self.add("other", "--after", "a", "--stack", repo="two")
        self.assertEqual(self.states()["other"], "waits for a to be merged")
        self.open["a"][1] = "CLOSED"
        self.prs({self.pr["a"]: self.open["a"]})
        self.assertEqual(self.states()["b"], "waits for a to be merged")

    def test_of_two_prs_it_needs_one_that_holds_both(self):
        self.build("a")
        self.build("b")
        self.add("both", "--after", "a", "--after", "b", "--stack")
        self.assertEqual(self.states()["both"], "ready")
        self.add("e")
        self.pr["e"] = "https://github.com/o/r/pull/9"
        self.call("order", "e")
        self.limit(unreviewed_per_repo=9)
        self.build("e")
        self.add("apart", "--after", "a", "--after", "e", "--stack")
        self.assertIn("can't start from its PR", self.states()["apart"])

    def test_a_review_of_a_stacked_pr_joins_its_stack(self):
        self.limit(unreviewed_per_repo=2)
        self.build("a")
        self.build("b")
        for id in "dc":
            self.call("remove", id)
        self.add("z")
        self.add("review", source=self.pr["b"])
        self.call("order", "review")
        self.assertEqual(self.work(PR=self.pr["b"])["task"], "review")
        self.assertEqual(self.states()["z"], "ready")
        self.limit(unreviewed_per_repo=1)
        self.add("fix", source=self.pr["b"])
        self.assertEqual(self.states()["fix"], "ready")

    def test_one_failing_call_to_github_does_not_break_the_look(self):
        self.build("a")
        self.open["a"][1] = "MERGED"
        self.sync()
        code = f"""import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot as ap
calls, gh = [], ap.gh
ap.gh = lambda *args: calls.append(1) or (gh(*args) if len(calls) == 1 else (1, ""))
ap.look(ap.load_config())"""
        p = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True)
        self.assertEqual(p.stderr, "")

    def test_a_source_may_be_in_the_pr_below(self):
        self.build("a")
        self.commit_to(self.open["a"][0], "docs/new.md", "spec\n")
        self.git("one", "fetch", "-q")
        self.add("s", "--after", "a", "--stack", source="docs/new.md")
        self.assertEqual(self.states()["s"], "ready")
        self.add("w", "--after", "a", source="docs/new.md")
        self.assertIn("to reach main", self.states()["w"])


class StackKeptUp(Stacking):
    def test_a_squashed_pr_below_leaves_only_its_own_changes(self):
        self.build("a")
        # b changes a line that a added, which a plain merge of main would call a conflict
        self.commit_to(self.open["a"][0], "shared.txt", "from a\n")
        b = self.build("b")
        self.commit_to(b["branch"], "shared.txt", "from b\n")
        self.commit_to(self.open["a"][0], "late.txt", "added to a while b was open\n")
        commit = self.squash("a")
        self.git("one", "fetch", "-q", "--prune")  # so only GitHub knows how far a went
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{b['branch']}:shared.txt"), "from b")
        self.assertEqual(self.remote_git("show", f"{b['branch']}:late.txt"), "added to a while b was open")
        self.assertEqual(self.remote_git("merge-base", commit, b["branch"]), commit)
        own = self.remote_git("diff", "--name-only", f"main...{b['branch']}").split()
        self.assertEqual([f for f in own if not f.startswith("autopilot-b-")], ["shared.txt"])
        self.assertEqual(json.loads((self.home / "prs.json").read_text())[self.pr["b"]][2], "main")
        self.git("one", "fetch", "-q", "--prune")
        after = self.remote_git("rev-parse", b["branch"])
        self.commit_to("main", "more.txt", "x\n")
        self.catch_up()
        self.assertEqual(self.remote_git("rev-parse", b["branch"]), after)  # once is enough
        self.assertEqual([e["how"] for e in self.ledger("stack")], ["updated"])
        self.assertIn("before that", next(n["hint"] for n in self.ui("ui.queue()['needs']") if n["task"] == "b"))

    def test_a_change_below_goes_all_the_way_up(self):
        for id in "abc":
            self.build(id)
        self.commit_to(self.open["a"][0], "fix.txt", "fixed\n")
        self.catch_up()
        for id in "bc":
            self.assertEqual(self.remote_git("show", f"{self.open[id][0]}:fix.txt"), "fixed")

    def test_a_conflict_is_left_for_the_owner(self):
        self.build("a")
        b = self.build("b")
        self.commit_to(b["branch"], "same.txt", "b\n")
        self.commit_to(self.open["a"][0], "same.txt", "a\n")
        before = self.remote_git("rev-parse", b["branch"])
        self.catch_up()
        self.catch_up()
        self.assertEqual(self.remote_git("rev-parse", b["branch"]), before)
        self.assertEqual([e["how"] for e in self.ledger("stack")], ["conflict"])
        self.assertIn("conflicts", next(n["hint"] for n in self.ui("ui.queue()['needs']") if n["task"] == "b"))

    def test_merged_into_the_pr_below_is_not_on_main_yet(self):
        self.build("a")
        self.build("b")
        self.open["b"][1] = "MERGED"
        self.prs({self.pr[i]: p for i, p in self.open.items()})
        self.call("edit", "c", "--stack", "no")
        self.assertEqual(self.states()["c"], "waits for b to be merged")
        self.assertIn("gets to main with that one", self.hint("b"))
        self.squash("a")
        self.assertEqual(self.states()["c"], "ready")

    def test_merged_too_late_into_the_pr_below_never_gets_to_main(self):
        self.build("a")
        self.build("b")
        self.call("edit", "c", "--stack", "no")
        self.squash("a", keep=True)
        self.assertIn("Don't merge it yet", self.hint("b"))
        self.squash("b", into=self.open["a"][0], keep=True)
        self.assertFalse(self.on_main("b"))
        self.assertEqual(self.states()["c"], "waits for b to be merged")
        self.assertIn("not on main", self.hint("b"))


class StackOddly(Stacking):
    def test_the_pr_below_is_closed(self):
        self.build("a")
        self.build("b")
        self.open["a"][1] = "CLOSED"
        self.sync()
        self.catch_up()
        self.assertIn("Point it at main on GitHub before", self.hint("b"))
        self.squash("b", into=self.open["a"][0], keep=True)
        self.assertIn("not on main", self.hint("b"))

    def test_a_partly_done_pr_that_is_merged_says_so(self):
        self.build("a")
        ran = self.work("partial", PR=self.pr["b"])
        self.open["b"] = [ran["branch"], "MERGED", "main", ran["head"], "2026-01-01T00:00:09Z"]
        self.sync()
        self.assertEqual(self.hint("b"), "It is merged.")

    def test_a_forced_push_below_is_no_conflict(self):
        a = self.build("a")
        b = self.build("b")
        self.commit_to(a["branch"], "line.txt", "one\n")
        self.catch_up()
        self.commit_to(b["branch"], "line.txt", "two\n")
        self.git("one", "checkout", "-q", "--detach", a["head"])
        self.git("one", "commit", "-q", "--amend", "-m", "reworded")
        self.git("one", "push", "-qf", "origin", f"HEAD:{a['branch']}")
        self.git("one", "checkout", "-q", "main")
        self.catch_up()
        self.assertNotIn("conflict", [e["how"] for e in self.ledger("stack")])

    def test_after_the_middle_one_it_follows_the_lowest(self):
        a = self.build("a")
        self.build("b")
        c = self.build("c")
        self.squash("b", into=a["branch"], keep=True)
        self.commit_to(a["branch"], "line.txt", "a\n")
        self.catch_up()
        self.commit_to(c["branch"], "line.txt", "c\n")
        self.squash("a")
        self.catch_up()
        self.assertEqual([e["how"] for e in self.ledger("stack")], ["updated", "updated"])
        self.assertEqual(self.remote_git("show", f"{c['branch']}:line.txt"), "c")

    def test_a_pr_a_running_task_works_on_is_left_alone(self):
        self.build("a")
        b = self.build("b")
        self.add("fix", source=self.pr["b"])
        self.call("order", "fix")
        self.commit_to(self.open["a"][0], "late.txt", "x\n")
        ran = self.start("work", "--run", "n", "--always", FAKE="wait", PR=self.pr["b"])
        self.wait_for("working")
        before = self.remote_git("rev-parse", b["branch"])
        self.catch_up()
        self.assertEqual(self.remote_git("rev-parse", b["branch"]), before)
        (self.home / "finish").write_text("")
        ran.communicate(timeout=20)
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{b['branch']}:late.txt"), "x")

    def test_a_conflict_still_points_it_at_main(self):
        self.build("a")
        b = self.build("b")
        self.commit_to(b["branch"], "elsewhere.txt", "b\n")
        self.squash("a", keep=True)
        (self.home / "no-edit").touch()
        self.catch_up(says="can't point it at main")
        self.catch_up(says="can't point it at main")
        self.assertIn("Don't merge it yet", self.hint("b"))
        (self.home / "no-edit").unlink()
        self.catch_up()
        self.assertEqual(self.goes_into("b"), "main")
        self.assertEqual([e["how"] for e in self.ledger("stack")], ["failed", "conflict"])

    def test_merged_from_the_top_down(self):
        a = self.build("a")
        b = self.build("b")
        c = self.build("c")
        self.commit_to(b["branch"], "line.txt", "b\n")
        self.catch_up()
        self.commit_to(c["branch"], "line.txt", "c\n")
        self.squash("b", into=a["branch"], keep=True)
        self.catch_up()
        self.assertEqual(self.goes_into("c"), a["branch"])
        self.squash("a", keep=True)
        self.catch_up()
        self.assertEqual(self.goes_into("c"), "main")
        self.assertEqual(self.remote_git("merge-base", "main", c["branch"]), self.remote_git("rev-parse", "main"))
        self.assertEqual(self.remote_git("show", f"{c['branch']}:line.txt"), "c")
        self.squash("c")
        self.assertTrue(self.on_main("c"))
        self.assertNotIn("conflict", [e["how"] for e in self.ledger("stack")])

    def test_it_pushes_only_to_the_branch_github_names(self):
        self.build("a")
        b = self.build("b")
        file = self.home / "ledger.jsonl"
        file.write_text(file.read_text().replace(f'"branch": "{b["branch"]}"', '"branch": "main"'))
        self.commit_to(self.open["a"][0], "fix.txt", "fixed\n")
        main = self.remote_git("rev-parse", "main")
        self.catch_up()
        self.assertEqual(self.remote_git("rev-parse", "main"), main)
        self.assertEqual(self.remote_git("show", f"{b['branch']}:fix.txt"), "fixed")
        self.open["b"][0] = "main"
        self.sync()
        self.commit_to(self.open["a"][0], "fix.txt", "again\n")
        self.catch_up(says="doesn't push to")
        self.assertEqual(self.remote_git("rev-parse", "main"), main)

    def test_the_repos_own_hooks_do_not_run(self):
        self.build("a")
        b = self.build("b")
        hook = self.root / "one/.git/hooks/pre-push"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.commit_to(self.open["a"][0], "fix.txt", "fixed\n")
        self.catch_up()
        self.assertEqual(self.remote_git("show", f"{b['branch']}:fix.txt"), "fixed")

    def test_git_failing_is_not_a_conflict(self):
        self.build("a")
        self.build("b")
        self.commit_to(self.open["a"][0], "fix.txt", "fixed\n")
        real, fake = shutil.which("git"), self.dir / "bin/git"
        fake.write_text(f'#!/bin/sh\n[ "$1" = merge-tree ] && exit 129\nexec {real} "$@"\n')
        fake.chmod(0o755)
        self.catch_up(says="git can't merge")
        self.assertEqual([e["how"] for e in self.ledger("stack")], ["failed"])

    def test_what_main_removed_stays_removed(self):
        self.build("a")
        b = self.build("b")
        self.commit_to("main", "bad.txt", "bad\n")
        other = self.dir / "other"
        for args in (["fetch", "-q"], ["checkout", "-q", "-B", "x", f"origin/{b['branch']}"], ["merge", "-q", "--no-edit", "origin/main"],
                     ["push", "-q", "origin", f"HEAD:{b['branch']}"], ["checkout", "-q", "-B", "x", "origin/main"], ["rm", "-q", "bad.txt"],
                     ["commit", "-qm", "revert"], ["push", "-q", "origin", "HEAD:main"]):
            subprocess.run(["git", *args], cwd=other, env=self.env, check=True, capture_output=True)
        self.squash("a")
        self.catch_up()
        self.assertNotIn("bad.txt", self.remote_git("ls-tree", "--name-only", b["branch"]))

    def test_a_worker_that_paused_keeps_what_it_was_built_on(self):
        self.build("a")
        ran = self.start("work", "--run", "n", FAKE="steps", PR=self.pr["b"])
        self.wait_for("working")
        (self.home / "pause").mkdir(exist_ok=True)
        (self.home / "pause" / f"{self.ledger('claim')[-1]['session']}.asked").touch()  # the page's Pause
        self.assertEqual(json.loads(ran.communicate(timeout=20)[0])["status"], "paused")
        (self.home / "finish").write_text("")
        done = self.call("run", "b", FAKE="steps", PR=self.pr["b"])
        self.assertEqual((done["task"], done["status"], done["base"]["task"]), ("b", "done", "a"))


class Page(Base):
    def test_its_data_survives_a_failed_fetch_and_a_stopped_run(self):
        self.add("t")
        self.work()
        self.add("s", repo="two")
        p = self.start("work", "--run", "n", FAKE="slow")
        self.wait_for("working")
        p.terminate()
        p.communicate()
        self.call("end", "--run", "n", "--why", "Done.", "--usage", "1", "2", "3")
        self.git("one", "remote", "add", "origin", str(self.dir / "gone.git"))
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; print(json.dumps([ui.nights(), ui.queue()]))"
        p = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        nights, queue = json.loads(p.stdout)
        self.assertEqual(nights[0]["headline"], "One finished, one stopped early")
        self.assertEqual([n["title"] for n in queue["needs"]], ["T"])
        self.assertEqual(len(queue["tonight"]), 1)

    def test_older_reports_have_the_same_sections(self):
        self.add("t")
        self.work()
        result, = self.ledger()
        result["report"] = {"status": "done", "branch": "b", "pr": "", "built": "x", "checks": "Tests passed.\n\nLint: not run.",
                            "decisions": [{"what": "w", "if_you_disagree": "i"}], "left": "Deploy it to app.example. Then look at it.", "question": result["report"]["question"]}
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps(result) + "\n")
        task = self.ui("ui.nights()")[0]["tasks"][0]
        self.assertEqual([c["what"] for c in task["checks"]], ["Tests passed.", "Lint: not run."])
        self.assertEqual((task["left"], task["changes"], task["noticed"]), (["Deploy it to app.example.", "Then look at it."], [], []))
        card = self.ui("ui.queue()")["needs"][0]
        self.assertEqual([card[k] for k in ("text", "left", "checks", "decisions")], ["x", *(task[k] for k in ("left", "checks", "decisions"))])

    def test_a_task_shows_its_cost_and_its_subagents(self):
        """A worker that was paused: each part shows what was spent and started in it."""
        parts = [{"type": "claim", "run": run, "branch": "b", "pid": 1, "task": "t", "repo": "one", "version": "v", "session": "s", "at": at}
                 for run, at in (("2026-01-01", "2026-01-01T10:00:00+00:00"), ("2026-01-02", "2026-01-02T10:00:00+00:00"))]
        (self.home / "ledger.jsonl").write_text("".join(json.dumps(p) + "\n" for p in parts))
        self.assertEqual([(n["tasks"][0]["cost"], n["tasks"][0]["agents"]) for n in self.ui("ui.nights()")], [("", None)] * 2)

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
        second, first = (n["tasks"][0] for n in self.ui("ui.nights()"))
        self.assertEqual((first["cost"], first["agents"]), ("$1.50 at API prices", [{"role": "Review it", "on": "Opus, high effort"}]))
        self.assertEqual((second["cost"], second["agents"]), ("At least $2.50 at API prices", [
            {"role": "Find it", "on": "Explore, Haiku 5.5"}, {"role": "Fix it", "on": ""}]))
        for odd in ({}, {"totalCostUSD": None}, {"totalCostUSD": "1.2"}):  # kept in another way than we know
            (folder / "s.jsonl").write_text(json.dumps(said("2026-01-02T10:01:00.000Z")) + "\n" + json.dumps({"type": "cost-state", **odd}) + "\n")
            self.assertEqual(self.ui("ui.nights()")[0]["tasks"][0]["cost"], "")

    def test_a_task_out_of_attempts_says_so_whatever_the_limit(self):
        self.limit(attempts=1)
        self.add("t")
        self.work("empty")
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; print(json.dumps(ui.queue()))"
        out = subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True)
        self.assertIn("no attempts left", json.loads(out)["needs"][0]["text"])

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def test_a_task_that_crashed_without_a_result_can_be_tried_again(self):
        self.limit(attempts=1, stale_claim_hours=0)
        self.add("t")
        self.work("empty")
        ledger = self.home / "ledger.jsonl"
        ledger.write_text(ledger.read_text().splitlines()[0] + "\n")
        card, = self.ui("ui.queue()['needs']")
        self.assertTrue(card["stuck"])
        self.assertIn("without leaving a result", card["text"])
        self.assertIsNone(self.ui("ui.try_again('t')"))
        self.assertIsNone(self.ui("ui.try_again('t')"))  # already ready: nothing to complain about
        self.assertEqual(len(self.ledger("retry")), 1)
        self.assertEqual(self.ui("ui.queue()['needs']"), [])

    def test_a_stuck_task_opens_with_its_notes(self):
        opened = self.dir / "opened"
        fake = self.dir / "bin/open"
        fake.write_text(f'#!/bin/sh\necho "$@" > "{opened}"\n')
        fake.chmod(0o755)
        self.add("t")
        self.work("blocked")
        self.assertTrue(self.ui("ui.queue()['needs']")[0]["stuck"])
        self.assertIsNone(self.ui("ui.open_task('t')"))
        self.assertEqual(opened.read_text().split(), ["-t", str(self.home / "queue/t.toml"), str(self.root / "one/docs/a.md")])
        (self.root / "one/docs/a.md").unlink()
        self.assertIn("a.md isn't in your checkout", self.ui("ui.open_task('t')"))
        self.assertIn("isn't in the queue", self.ui("ui.open_task('nope')"))

    def test_the_form_adds_what_the_command_would(self):
        def add(**fields):
            form = {"repo": "one", "name": "Saved searches", "task": " Say \"hi\"\nthen $5 ", "sources": "", "after": "", "model": "opus", "effort": "low"}
            return self.ui(f"ui.add_task({form | fields!r})")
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
        form = self.ui("ui.queue()['form']")
        self.assertEqual((form["repos"], {t["id"] for t in form["earlier"]}), (["one", "two"], {"one-saved-searches", "one-again"}))

    def test_the_page_edits_orders_and_runs(self):
        for id in ("one-a", "one-b", "one-c"):
            self.add(id)
        queue = self.ui("ui.queue()")
        self.assertEqual([t["id"] for t in queue["tonight"]], ["one-a", "one-b"])
        self.assertTrue(queue["waiting"][0]["ready"] and queue["waiting"][0]["able"])
        self.assertIsNone(self.ui("ui.set_order(['one-c', 'finished-meanwhile', 'one-a'])"))
        self.assertEqual([t["id"] for t in self.ui("ui.queue()['tonight']")], ["one-c", "one-a"])
        old = queue["edit"]["one-b"]
        form = {k: old[k] for k in ("sources", "after", "model", "effort", "stamp")} | {"id": "one-b", "task": "Answer: yes", "after": "one-a\none-c"}
        self.assertIsNone(self.ui(f"ui.edit_task({form!r})"))
        self.assertIn("has changed since", self.ui(f"ui.edit_task({form!r})"))
        new = self.ui("ui.queue()")
        self.assertEqual((new["edit"]["one-b"]["task"], new["edit"]["one-b"]["after"]), ("Answer: yes", "one-a\none-c"))
        self.assertFalse(new["waiting"][0]["able"])
        self.assertEqual((new["waiting"][0]["note"], new["waiting"][0]["after"]), ("Waits for A to be done", ["A", "C"]))
        self.assertIn("can't run now: waits for one-a", self.ui("ui.run_now('one-b')"))
        self.env["FAKE"] = "slow"
        self.assertIsNone(self.ui("ui.run_now('one-c')"))
        self.wait_for("working")  # it outlives the process that started it
        self.assertIn("C is still running", self.ui("ui.run_now('one-a')"))
        running = self.ui("[ui.nights()[0], ui.queue()]")
        self.assertIn("by hand", running[0]["label"])
        self.assertNotIn("one-c", running[1]["edit"])
        now = running[1]["running"]
        self.assertEqual((now["id"], now["name"], now["repo"], now["led"], now["task"], now["by_hand"]),
                         ("one-c", "C", "one", "Opus, high effort", "Build it.", True))
        os.kill(int((self.home / "pid").read_text()), signal.SIGTERM)
        end = time.time() + 20
        while not self.ledger():
            self.assertLess(time.time(), end)
            time.sleep(0.05)

    def usage(self, text=None, runs_at="01:11"):
        (self.home / "usage").write_text(text or "")
        self.config["runs_at"] = runs_at
        self.save_config()
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; print(json.dumps(ui.usage()))"
        found = json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))
        return found, {l["key"]: l for l in found["limits"]}

    @staticmethod
    def text(weekly, resets, fable=10, five=16):
        when = f"{resets:%b} {resets.day} at {resets.hour % 12 or 12}{resets:%p}".replace("AM", "am").replace("PM", "pm")
        return (f"You are using your subscription\n\nCurrent session: {five}% used \u00b7 2h 18m of 5h \u00b7 resets {when} (UTC)\n"
                f"Current week (all models): {weekly}% used \u00b7 day 5 of 7 \u00b7 resets {when} (UTC)\n"
                f"Current week (Fable): {fable}% used \u00b7 resets {when} (UTC)\n")

    def test_live_usage_warns_only_if_it_resets_after_the_next_run(self):
        now = datetime.now(timezone.utc)
        found, limits = self.usage(self.text(95, now + timedelta(days=3)))
        self.assertTrue(found["live"])
        self.assertEqual([l["used"] for l in found["limits"]], [16, 95, 10])
        self.assertIn("95% used. Nothing starts until it resets on", limits["weekly"]["warning"])
        self.assertIsNone(limits["fable"]["warning"])
        soon = (datetime.now() - timedelta(minutes=2)).strftime("%H:%M")  # the next run is almost a day away
        self.assertIsNone(self.usage(self.text(95, now + timedelta(hours=3)), soon)[1]["weekly"]["warning"])
        self.assertIn("Fable tasks", self.usage(self.text(5, now + timedelta(days=3), fable=80))[1]["fable"]["warning"])

    def test_usage_falls_back_to_the_last_run(self):
        self.assertEqual(self.usage()[0]["limits"], [])
        self.call("end", "--run", "n", "--why", "x", "--usage", "99", "95", "74")
        for text in (None, "Usage: plenty left"):
            found, limits = self.usage(text)
            self.assertFalse(found["live"])
            self.assertTrue(found["saved"])
            self.assertIn("95% used at the last reading", limits["weekly"]["warning"])
            self.assertIsNone(limits["five_hour"]["warning"])

    def test_reset_times_are_read(self):
        sys.path[:0] = [str(ROOT), str(ROOT / "page")]
        import usage
        now = datetime(2026, 12, 30, 22, 0, tzinfo=timezone.utc)
        for text, want in (("resets Dec 31 at 12am (UTC)", (2026, 12, 31, 0, 0)), ("resets Jan 2 at 8:30pm (UTC)", (2027, 1, 2, 20, 30)),
                           ("resets Dec 31 at 12pm (Europe/Berlin)", (2026, 12, 31, 11, 0)), ("resets 11pm (UTC)", (2026, 12, 30, 23, 0)),
                           ("resets 1am (UTC)", (2026, 12, 31, 1, 0))):
            self.assertEqual(usage.reset_time(text, now), datetime(*want, tzinfo=timezone.utc), text)
        for text in ("resets soon", "resets Dec 31 at 8pm (Nowhere/Land)", "resets Foo 31 at 8pm (UTC)"):
            self.assertIsNone(usage.reset_time(text, now), text)

    def test_it_starts_again_when_its_files_change(self):
        copy = self.dir / "copy"
        (copy / "page").mkdir(parents=True)
        for name in ("autopilot.py", "always.py", "brake.py", "pausing.py", "settings.py", "stacking.py", "page/ui.py", "page/spent.py", "page/usage.py", "page/page.html"):
            (copy / name).write_text((ROOT / name).read_text())
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([sys.executable, copy / "autopilot.py", "page", "--port", str(port)], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(p.communicate)
        self.addCleanup(p.terminate)
        self.assertIn("Autopilot is at", p.stdout.readline())

        def headline():
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/nights") as r:
                return json.loads(r.read())[0]["headline"]
        self.call("end", "--run", "n", "--why", "x")
        self.assertEqual(headline(), "Nothing ran")
        ui = (copy / "page/ui.py").read_text()
        (copy / "page/ui.py").write_text(ui + "\ndef half(")
        time.sleep(3.5)
        self.assertEqual(headline(), "Nothing ran")  # a broken edit is waited out
        (copy / "page/ui.py").write_text(ui.replace("nothing ran", "all quiet"))
        self.assertIn("starting again", p.stdout.readline())
        self.assertIn("Autopilot is at", p.stdout.readline())
        self.assertEqual(headline(), "All quiet")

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
        self.assertEqual(len(json.loads(get("/queue")[1])["tonight"]), 1)
        self.assertEqual(get("/nights", Host="evil.example")[0], 403)

        def retry(task, **headers):
            return post("/retry", {"task": task}, **headers)

        def post(path, body, **headers):
            request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode(),
                                             {"Content-Type": "application/json"} | headers)
            try:
                with urllib.request.urlopen(request) as r:
                    return r.status
            except urllib.error.HTTPError as err:
                return err.code
        self.assertEqual(retry("nope"), 409)
        self.work("blocked")
        self.assertEqual(retry("t", Origin="http://evil.example"), 403)
        self.assertIn("blocked", self.states()["t"])
        self.assertEqual(retry("t"), 200)
        self.assertEqual(self.states()["t"], "ready")
        self.assertEqual(json.loads(get("/queue")[1])["needs"], [])  # not the answer from before
        form = {"repo": "two", "name": "new", "task": "x", "sources": "", "after": "", "model": "opus", "effort": "low"}
        for path, body in (("/add", form), ("/settings", {"limits.worker_hours": 3}), ("/remove", {"task": "t"}), ("/run", {"task": "t"}), ("/order", {"tasks": ["t"]}), ("/edit", form)):
            self.assertEqual(post(path, body, Origin="http://evil.example"), 403)
            self.assertEqual(post(path, body, **{"Content-Type": "text/plain"}), 404)
        self.assertEqual(set(self.states()), {"t"})
        self.assertEqual((post("/settings", {"limits.worker_hours": 99}), post("/settings", {"limits.worker_hours": 3})), (409, 200))
        self.assertEqual({s["key"]: s["value"] for s in json.loads(get("/settings")[1])}["limits.worker_hours"], 3)
        self.assertEqual(post("/add", form), 200)
        self.assertEqual({t["id"] for t in json.loads(get("/queue")[1])["tonight"]}, {"t", "two-new"})
        self.assertEqual(post("/remove", {"task": "t"}), 200)
        self.assertEqual({t["id"] for t in json.loads(get("/queue")[1])["tonight"]}, {"two-new"})


class Settings(Base):
    def save(self, **changes):
        """What the page says when these are saved: limits__worker_hours=3."""
        changes = {k.replace("__", "."): v for k, v in changes.items()}
        return self.ui(f"ui.save_settings(json.loads({json.dumps(changes)!r}))")

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def kept(self):
        return json.loads((self.home / "config.json").read_text())

    def test_saving_changes_only_what_was_changed(self):
        before = self.kept() | {"mine": "stays"}
        (self.home / "config.json").write_text(json.dumps(before))
        self.assertIsNone(self.save(limits__worker_hours=2.5, limits__unreviewed_per_repo=3, features__stack_by_default=True, orchestrator__model="sonnet"))
        before["limits"] |= {"worker_hours": 2.5, "unreviewed_per_repo": 3}
        before["features"]["stack_by_default"], before["orchestrator"]["model"] = True, "sonnet"
        self.assertEqual(self.kept(), before)
        self.assertEqual(self.add("t")["model"], "sonnet")

    def test_a_value_that_makes_no_sense_is_refused_and_nothing_is_saved(self):
        before = self.kept()
        for changes, why in (({"limits__worker_hours": 0}, "from 0.5 to 24"), ({"limits__worker_hours": None}, "give a number"),
                             ({"limits__worker_hours": True}, "give a number"), ({"limits__worker_hours": float("nan")}, "give a number"),
                             ({"limits__owner_away_minutes": 7.5}, "whole number"), ({"limits__stop_at_dollars_per_10_minutes": 0}, "from 5"),
                             ({"features__wait_until_away": "no"}, "on or off"), ({"orchestrator__model": "gpt"}, "there is no 'gpt'"),
                             ({"root": "/"}, "no setting root"), ({"limits__attempts": 9}, "no setting limits.attempts"),
                             ({"limits__pause_at_weekly_percent": 79}, "Pause at the same mark or a higher one"),
                             ({"limits__stop_at_5_hour_percent": 86, "limits__worker_hours": 3}, "pause at 85% but start up to 86%")):
            self.assertIn(why, self.save(**changes) or "", changes)
        self.assertEqual(self.kept(), before)
        self.assertIsNone(self.save(limits__stop_at_5_hour_percent=90, limits__pause_at_5_hour_percent=90))

    def test_what_the_file_leaves_out_has_its_default(self):
        """And the example says the same, so that it doesn't matter who wrote the file."""
        example = {s["key"]: s["value"] for s in self.ui("ui.all_settings()")}
        for part in ("features", "limits", "orchestrator"):
            self.config.pop(part)
        self.config["limits"] = {k: v for k, v in json.loads((ROOT / "config.example.json").read_text())["limits"].items() if f"limits.{k}" not in example}
        self.save_config()
        now = self.ui("ui.all_settings()")
        self.assertEqual({s["key"]: s["value"] for s in now}, example)
        self.assertEqual({s["key"]: s["default"] for s in now}, example)
        self.assertEqual(self.add("t")["effort"], "high")

    def test_stacking_by_default_is_for_the_same_repo_and_can_be_left_out(self):
        self.add("a")
        self.assertFalse(self.add("b", "--after", "a")["stack"])
        self.assertIsNone(self.save(features__stack_by_default=True))
        self.assertTrue(self.add("c", "--after", "a")["stack"])
        self.assertFalse(self.add("d", "--after", "a", "--no-stack")["stack"])
        self.assertFalse(self.add("e", "--after", "a", repo="two")["stack"])
        self.assertFalse(self.add("f")["stack"])
        self.assertTrue(self.ui("ui.queue()['form']['stack']"))


class Watching(Base):
    """The program that starts tasks by itself. Its own kinds of checks are in the classes below."""

    def setUp(self):
        super().setUp()
        self.watchers = []
        self.addCleanup(self.stop_everything)
        self.transcript("old/before.jsonl", minutes=120)
        self.use(5)
        (self.home / "ledger.jsonl").write_text(json.dumps({"type": "on", "at": "2026-01-01T00:00:00+00:00"}) + "\n")

    def stop_everything(self):
        for p in self.watchers:
            p.kill()
            p.communicate()
        (self.home / "finish").touch()
        for line in subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True).stdout.splitlines():
            if str(self.dir) in line:
                try:
                    os.kill(int(line.split()[0]), signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def use(self, weekly, fable=10, five=16, hours=48):
        draft = self.home / "usage.next"  # in one step, or it could be read half written
        draft.write_text(Page.text(weekly, datetime.now(timezone.utc) + timedelta(hours=hours), fable, five))
        draft.replace(self.home / "usage")

    def fake(self, mode):
        (self.home / "fake").write_text(mode)

    def transcript(self, name, minutes=0, touched=None):
        """One with a last request so many minutes ago, in a file that was changed then, or later."""
        path = self.dir / "transcripts" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        path.write_text(json.dumps({"type": "user", "timestamp": at.isoformat()}) + '\n{"type":"title"}\n')
        changed = time.time() - (minutes if touched is None else touched) * 60
        os.utime(path, (changed, changed))

    def watch(self, **env):
        code = (f"import sys; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import autopilot, always; "
                "autopilot.GRACE = 2; always.FRESH = always.AGAIN = 0.3; autopilot.main()")
        p = subprocess.Popen([sys.executable, "-c", code, "watch"], env=self.env | {"AUTOPILOT_TICK": "0.1"} | env,
                             start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.watchers.append(p)
        return p

    def until(self, true, what):
        end = time.time() + 25
        while not true():
            self.assertLess(time.time(), end, f"never happened: {what}. It said {self.said()}, and the ledger holds "
                            f"{[(e['type'], e.get('task'), e.get('status')) for e in map(json.loads, (self.home / 'ledger.jsonl').read_text().splitlines())]}")
            time.sleep(0.05)

    def said(self):
        try:
            return json.loads((self.home / "watch.json").read_text())["text"]
        except FileNotFoundError:
            return ""

    def says(self, text):
        self.until(lambda: text in self.said(), f"says {text!r}")

    def ended(self, *statuses):
        self.until(lambda: len(self.ledger()) >= len(statuses), f"{len(statuses)} results")
        self.assertEqual([r["status"] for r in self.ledger()], list(statuses))

    def stays(self, claims):
        """Nothing more starts, over several looks."""
        time.sleep(1)
        self.assertEqual(len(self.ledger("claim")), claims)


class Starting(Watching):
    def setUp(self):
        super().setUp()
        self.add("t")

    def test_tasks_start_one_after_the_other_whatever_the_limit_per_repo(self):
        self.limit(tasks_per_repo=1, unreviewed_per_repo=9)
        self.watch()
        self.ended("done")
        self.add("u")
        self.add("v")
        self.ended("done", "done", "done")
        self.says("Nothing to do")
        claims = self.ledger("claim")
        self.assertEqual({c["run"] for c in claims}, {f"{datetime.now():%Y-%m-%d}"})
        told = [json.loads(line)[-2] for line in (self.home / "osascript").read_text().splitlines()]
        self.assertEqual(told, ["t is done", "u is done", "v is done"])
        self.assertIn("-s", json.loads((self.home / "caffeinate").read_text().splitlines()[0]))

    def test_nothing_starts_while_the_owner_works(self):
        self.transcript("mine/a.jsonl", minutes=10)
        self.watch()
        self.says("you're working")
        self.stays(0)
        self.transcript("mine/a.jsonl", minutes=45, touched=1)  # changed since, but not by a request
        self.ended("done")

    def test_the_owner_can_let_tasks_start_while_they_work(self):
        self.transcript("mine/a.jsonl")
        self.use(5, five=60, hours=3)
        hour = json.dumps({"usage": {}, "at": "2026-01-01T00:00:00+00:00", "hour": [[time.time() - 1800, 40]]})
        (self.home / "usage.json").write_text(hour)
        self.feature(wait_until_away=False)
        self.watch()
        self.says("at the last hour's rate")  # or it would start and pause in turns
        self.stays(0)
        self.feature(pause_when_back=False)
        self.ended("done")

    def test_a_shorter_time_away_is_enough(self):
        self.transcript("mine/a.jsonl", minutes=10)
        self.limit(owner_away_minutes=5)
        self.watch()
        self.ended("done")

    def test_a_workers_requests_are_not_the_owners(self):
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "claim", "task": "x", "repo": "one", "version": "1", "session": "s-1", "branch": "b", "run": "n",
                                "at": "2026-01-01T00:00:00+00:00"}) + "\n")
        for name in ("one/s-1.jsonl", "one/s-1/subagents/agent-2.jsonl", "-x-one--claude-worktrees-autopilot-t-1234/other.jsonl"):
            self.transcript(name)
        self.watch()
        self.ended("stopped", "done")

    def test_nothing_starts_when_activity_cannot_be_told(self):
        (self.dir / "transcripts").rename(self.dir / "moved")
        self.watch()
        self.says("can't tell whether you're working")
        self.stays(0)
        (self.dir / "transcripts").mkdir()
        self.stays(0)
        self.transcript("old/before.jsonl", minutes=120)
        self.ended("done")

    def test_usage_over_a_mark_or_unknown_holds_everything(self):
        self.use(95)
        self.watch()
        self.says("Waiting for the weekly limit, which resets on")
        self.assertEqual(json.loads((self.home / "usage.json").read_text())["usage"]["weekly"], 95)
        (self.home / "usage").write_text("Usage: plenty left")
        self.says("can't read your usage")
        self.stays(0)
        self.use(5)
        self.ended("done")

    def test_only_fable_tasks_wait_for_the_fable_limit(self):
        self.call("edit", "t", "--model", "fable")
        self.use(5, fable=85)
        self.watch()
        self.says("weekly Fable limit")
        self.add("u")
        self.ended("done")
        self.assertEqual(self.ledger("claim")[0]["task"], "u")
        self.says("weekly Fable limit")
        self.stays(1)


class Holding(Watching):
    def setUp(self):
        super().setUp()
        self.limit(unreviewed_per_repo=9, attempts=1)
        self.add("t")

    def press(self, code):
        subprocess.run([sys.executable, "-c", f"import sys; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; {code}"],
                       env=self.env, check=True)

    def auto(self):
        code = f"import sys; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import always; print(always.program()['auto'])"
        return subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).strip() == "True"

    def test_switched_off_by_the_owner_also_after_a_restart_and_for_the_night(self):
        self.press("ui.actions['/auto']({'on': False})")
        self.watch()
        self.says("Switched off by you")
        self.watchers[-1].kill()
        self.watch()
        self.stays(0)
        self.watchers[-1].kill()  # so that the night is not told that a run is at work
        self.assertIn("switched autopilot off", self.work()["reason"])
        self.assertEqual(self.call("run", "t")["status"], "done")
        self.add("u")
        self.watch()
        self.stays(1)
        self.press("ui.actions['/auto']({'on': True})")
        self.ended("done", "done")

    def test_a_mistake_in_the_script_is_a_failure_and_not_a_stop(self):
        code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot; "
                "autopilot.launch = lambda *a: b'\\xff'.decode(); autopilot.main()")
        subprocess.run([sys.executable, "-c", code, "work", "--run", "n"], env=self.env, capture_output=True)
        self.assertEqual([r["status"] for r in self.ledger()], ["failed"])

    def test_an_old_crash_does_not_hide_a_later_result(self):
        self.work()
        ledger = self.home / "ledger.jsonl"
        lines = ledger.read_text().splitlines()
        old = json.loads(next(l for l in lines if '"claim"' in l)) | {"session": "s-0", "at": "2026-01-01T00:00:00+00:00"}
        ledger.write_text("\n".join([lines[0], json.dumps(old), *lines[1:]]) + "\n")
        self.watch()
        self.says("Nothing to do")
        self.stays(2)
        self.assertEqual([r["status"] for r in self.ledger()], ["done"])

    def test_two_failures_stop_it_until_the_owner_says_so(self):
        self.fake("error:broken")
        self.add("u")
        self.add("v")
        self.watch()
        self.ended("failed", "failed")
        self.says("two tasks in a row failed")
        self.assertFalse(self.auto())
        self.assertIn("Autopilot stopped itself", (self.home / "osascript").read_text())
        self.watchers[-1].kill()
        self.watch()
        self.stays(2)
        self.assertIn("two tasks in a row", self.work()["reason"])
        self.fake("done")
        self.press("ui.actions['/auto']({'on': True})")
        self.ended("failed", "failed", "done")
        self.assertTrue(self.auto())

    def test_a_usage_limit_is_waited_out_and_three_stop_it(self):
        ledger = self.home / "ledger.jsonl"

        def an_hour_passes():
            old = (datetime.now(timezone.utc) - timedelta(minutes=61)).isoformat()
            ledger.write_text("".join(json.dumps(json.loads(line) | {"at": old}) + "\n" for line in ledger.read_text().splitlines()))
        self.fake("error:You've hit your session limit")
        for n in range(1, 4):
            self.watch()
            self.ended(*["limited"] * n)
            if n < 3:
                self.says("a task hit a usage limit")
                self.stays(n)
            self.watchers[-1].kill()
            self.watchers[-1].wait()
            an_hour_passes()
        self.watch()
        self.says("three tasks in a row hit a usage limit")
        self.stays(3)

    def test_after_a_usage_limit_it_waits_for_the_reset_that_usage_shows(self):
        code = (f"import sys; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import always; from datetime import *; "
                "always.ap.append({'type': 'result', 'status': 'limited', 'session': 's'}); w = always.Watch(); config = always.ap.load_config(); "
                "soon, late = (datetime.now(timezone.utc) + timedelta(hours=h) for h in (3, 50)); "
                "w.read_usage = lambda wait: {'five_hour': (99, soon), 'weekly': (95, late), 'fable': (1, None)}; "
                "assert w.after_a_limit(config) == late.timestamp()")
        subprocess.run([sys.executable, "-c", code], env=self.env, check=True)

    def test_the_page_says_what_it_does(self):
        def program():
            out = subprocess.run([sys.executable, "-c", f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; "
                                  "import ui; print(json.dumps([ui.always.program(), ui.queue()['runs_at'], ui.nights()]))"],
                                 env=self.env, capture_output=True, text=True, check=True).stdout
            return json.loads(out)
        found, runs_at, _ = program()
        self.assertEqual((found["on"], found["text"], runs_at), (False, "Not switched on", "01:11"))
        self.transcript("mine/a.jsonl")
        self.watch()
        self.says("you're working")
        found, runs_at, _ = program()
        self.assertEqual((found["on"], found["kind"], runs_at), (True, "waiting", None))
        self.assertIn("you're working", found["text"])
        self.press("ui.actions['/auto']({'on': False})")
        self.assertTrue(found["auto"])
        found, _, _ = program()
        self.assertEqual((found["on"], found["auto"], found["text"]), (True, False, "Switched off by you"))
        self.assertEqual(self.call("run", "t")["status"], "done")
        self.assertNotIn("closing note", json.dumps(program()[2]))


class Surviving(Watching):
    def setUp(self):
        super().setUp()
        self.add("t")
        self.fake("wait")

    def kill_work(self):
        """The script that runs the task, not its worker."""
        found = subprocess.run(["ps", "-axww", "-o", "pid=,ppid=,command="], capture_output=True, text=True).stdout
        rows = {int(r[0]): int(r[1]) for r in (line.split(None, 2) for line in found.splitlines())}
        os.kill(rows[int((self.home / "pid").read_text())], signal.SIGKILL)

    def test_a_task_goes_on_when_the_program_ends(self):
        for signal_, by_hand in ((signal.SIGKILL, False), (signal.SIGTERM, False), (signal.SIGKILL, True)):
            with self.subTest(signal_=signal_, by_hand=by_hand):
                for name in ("working", "finish"):
                    (self.home / name).unlink(missing_ok=True)
                before = len(self.ledger("claim"))
                if by_hand:
                    self.add("h")
                    ran = self.start("run", "h")
                    self.addCleanup(ran.communicate)
                elif before:
                    self.add("again")
                first = self.watch()
                self.wait_for("working")
                os.killpg(first.pid, signal_)  # launchd ends the whole group
                first.wait()
                self.watch()
                self.stays(before + 1)
                self.assertTrue(self.alive())
                (self.home / "finish").touch()
                self.until(lambda: len(self.ledger()) == before + 1, "its result")
                self.assertEqual(self.ledger()[-1]["status"], "done")
                self.watchers[-1].kill()
                self.watchers[-1].wait()

    def test_a_worker_left_behind_is_stopped_first(self):
        first = self.watch()
        self.wait_for("working")
        first.kill()
        self.kill_work()
        worker = int((self.home / "pid").read_text())
        self.assertTrue(self.alive())
        session = self.ledger("claim")[0]["session"]
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "--session-id", session])  # in our group
        self.addCleanup(other.communicate)
        self.addCleanup(other.kill)
        (self.home / "working").unlink()
        self.watch()
        self.wait_for("working")
        with self.assertRaises(ProcessLookupError):
            os.kill(worker, 0)
        self.assertIsNone(other.poll())  # it only mentions the session
        self.assertEqual([(r["status"], r["orphan"]) for r in self.ledger()], [("stopped", True)])
        self.assertIn(self.ledger()[0]["branch"], (self.home / "brief").read_text())  # its work is built on
        self.kill_work()
        self.until(lambda: len(self.ledger()) == 2, "the second one")
        self.stays(2)
        self.assertIn("failed to end twice", self.states()["t"])
        self.call("retry", "t")
        (self.home / "finish").touch()
        self.ended("stopped", "stopped", "done")

    def test_it_ends_itself_only_when_its_files_can_be_read(self):
        copy = self.dir / "copy"
        (copy / "page").mkdir(parents=True)
        for name in ("autopilot.py", "always.py", "brake.py", "pausing.py", "settings.py", "stacking.py", "page/usage.py"):
            (copy / name).write_text((ROOT / name).read_text())
        shutil.copytree(ROOT / "agents", copy / "agents")
        (self.home / "queue/t.toml").unlink()

        def watch():
            self.watchers.append(subprocess.Popen([sys.executable, copy / "autopilot.py", "watch"], env=self.env | {"AUTOPILOT_TICK": "0.1"}, stdout=subprocess.PIPE, text=True))
            return self.watchers[-1]
        p = watch()
        self.says("Nothing to do")
        good = (copy / "always.py").read_text()
        (copy / "always.py").write_text(good + "\ndef half(")
        time.sleep(1)
        self.assertIsNone(p.poll())
        (copy / "always.py").write_text(good)
        self.assertEqual(p.wait(10), 0)
        p = watch()
        self.add("t")
        self.wait_for("working")
        (copy / "always.py").write_text(good + "\n")
        time.sleep(1)
        self.assertIsNone(p.poll())  # not while a task runs
        (self.home / "finish").touch()
        self.assertEqual(p.wait(10), 0)

    def test_the_night_waits_for_a_worker_that_is_being_stopped(self):
        self.fake("stubborn")
        first = self.watch()
        self.wait_for("working")
        first.kill()
        self.kill_work()
        self.fake("done")
        self.limit(unreviewed_per_repo=9)
        self.press_pause()  # so that only the night starts something
        self.watch()
        time.sleep(1)  # into the two seconds it is given to end
        (self.home / "controls.json").unlink()
        self.assertNotEqual(self.work().get("reason"), "another run is at work")
        self.assertGone(int((self.home / "shell").read_text()))

    def press_pause(self):
        (self.home / "controls.json").write_text('{"held": true}')

    def test_off_leaves_the_running_task_alone(self):
        self.watch()
        self.wait_for("working")
        self.call("off")
        os.killpg(self.watchers[-1].pid, signal.SIGTERM)  # which is what launchd does
        self.watchers[-1].wait()
        (self.home / "finish").touch()
        self.ended("done")


class Pauses(Watching):
    """A worker pauses while the owner needs the plan, and the same session goes on later. The checks are
    in the classes below."""

    def setUp(self):
        super().setUp()
        self.env |= {"AUTOPILOT_TICK": "0.1", "AUTOPILOT_CHECK": "0.3"}
        self.limit(unreviewed_per_repo=9)
        self.add("t")
        self.fake("steps")

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import ui; print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def press_pause(self, on=True):
        self.assertIsNone(self.ui(f"ui.actions['/pause']({{'task': 't', 'on': {on}}})"))

    def pause(self):
        """Starts the task and pauses it with its button."""
        self.watch()
        self.wait_for("working")
        self.press_pause()
        self.ended("paused")

    def run_again(self):
        """What "Run now" does."""
        ran = self.start("run", "t")
        self.addCleanup(ran.communicate)
        return ran

    def calls(self):
        return [json.loads(line) for line in (self.home / "calls").read_text().splitlines()]

    def finish(self):
        (self.home / "finish").touch()


class Pausing(Pauses):
    def test_the_owner_pauses_it_and_the_same_session_goes_on(self):
        url = "https://github.com/o/r/pull/7"
        self.prs({url: ["feat/x", "OPEN"]})
        self.env |= {"PR": url, "BRANCH": "feat/x"}
        self.pause()
        self.assertFalse(self.alive())
        self.stays(1)
        self.assertEqual((self.ledger()[0]["error"], self.ledger()[0]["by_owner"]), ("you paused it", True))
        self.run_again()
        self.until(lambda: len(self.ledger("claim")) == 2, "it goes on")
        self.assertEqual(self.call("list")["running"], "t")  # though this session has a result
        self.finish()
        self.ended("paused", "done")
        ledger = (self.home / "ledger.jsonl").read_text()
        code = f"import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot as ap; print([r['status'] for c, r in ap.runs()], ap.left_behind())"
        self.assertEqual(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).strip(), "['paused', 'done'] []", ledger)
        first, again = self.ledger("claim")
        self.assertEqual((first["session"], first["branch"]), (again["session"], again["branch"]))
        self.assertNotIn(again["pid"], (None, first["pid"]))  # of the script that runs it now
        self.assertEqual({r["session"] for r in self.ledger()}, {first["session"]})
        before, after = self.calls()
        self.assertEqual(after["said"], "")
        args = after["args"]
        self.assertEqual(args[args.index("--resume") + 1], first["session"])
        self.assertNotIn("--worktree", args)
        for setting in ("--settings", "--model", "--effort", "--permission-mode", "--permission-prompts", "--json-schema", "--name"):
            self.assertEqual(args[args.index(setting) + 1], before["args"][before["args"].index(setting) + 1], setting)
        self.assertEqual([r["pr"] for r in self.ledger()], [None, url])
        self.assertEqual(self.ledger()[1]["models"], ["m", "n"])
        self.assertEqual(self.states(), {})
        self.wait_for("osascript")
        told = [json.loads(line)[-2] for line in (self.home / "osascript").read_text().splitlines()]
        self.assertEqual(told, ["t is done"])

    def test_a_mark_pauses_it_and_costs_no_attempt(self):
        for over, under in (({"weekly": 5, "five": 86}, {"weekly": 5, "five": 84}), ({"weekly": 91}, {"weekly": 89})):
            with self.subTest(over):
                for name in ("working", "finish"):
                    (self.home / name).unlink(missing_ok=True)
                before = len(self.ledger("claim"))
                if before:
                    self.add("again")
                self.use(5)
                self.watch()
                self.wait_for("working")
                self.use(**under)
                self.stays(before + 1)
                self.assertTrue(self.alive())  # over the marks for starting, which don't pause
                self.use(**over)
                self.until(lambda: len(self.ledger()) == before + 1, "the pause")
                self.assertEqual(self.ledger()[-1]["status"], "paused")
                self.assertIn("% used", self.ledger()[-1]["error"])
                self.says("Waiting for the")
                self.assertEqual(self.call("next", "--run", "x")["next"]["attempt"], 1)
                self.use(**under)
                self.stays(before + 1)  # until it is under the marks for starting
                self.use(5)
                self.until(lambda: len(self.ledger("claim")) == before + 2, "it goes on")
                self.finish()
                self.until(lambda: len(self.ledger()) == before + 2, "its result")
                self.assertEqual(self.ledger()[-1]["status"], "done")
                self.watchers[-1].kill()
                self.watchers[-1].wait()

    def test_usage_that_cannot_be_read_twice_pauses_it(self):
        self.watch()
        self.wait_for("working")
        (self.home / "usage").write_text("Usage: plenty left")
        self.ended("paused")
        self.assertIn("can't be read", self.ledger()[0]["error"])
        code = (f"import sys; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import pausing; "
                "p = pausing.Pause(pausing.ap.load_config(), 's', False); p.check(); print(p.reason()); p.check(); print(p.reason())")
        said = subprocess.check_output([sys.executable, "-c", code], env=self.env | {"AUTOPILOT_CHECK": "99"}, text=True)
        self.assertEqual(said.splitlines(), ["None", "your usage can't be read"])  # not at the first

    def test_the_last_hours_rate_pauses_it_only_when_the_owner_is_back(self):
        def an_hour_of_use():  # whether it stayed: the program may just be writing back what it read before
            draft, file = self.home / "usage.json.next", self.home / "usage.json"
            draft.write_text(json.dumps({"usage": {}, "at": "2026-01-01T00:00:00+00:00", "hour": [[time.time() - 1800, 40]]}))
            draft.replace(file)
            time.sleep(1)
            return 40 in [used for _, used in json.loads(file.read_text())["hour"]]
        self.watch()
        self.wait_for("working")
        self.use(5, five=60, hours=3)  # 20% in half an hour, and three hours to go
        self.until(an_hour_of_use, "the hour of use stays")
        self.stays(1)
        self.assertTrue(self.alive())
        self.transcript("mine/a.jsonl")
        self.ended("paused")
        self.assertIn("rate", self.ledger()[0]["error"])
        self.says("Waiting: you're working. Starts when you've been away")
        self.run_again()  # at the same rate, but the owner asked for it
        self.until(lambda: len(self.ledger("claim")) == 2, "it goes on")
        self.stays(2)
        self.finish()
        self.ended("paused", "done")

    def test_the_rate_never_pauses_it_when_that_is_switched_off(self):
        self.feature(pause_when_back=False)
        self.watch()
        self.wait_for("working")
        (self.home / "usage.json").write_text(json.dumps({"usage": {}, "at": "2026-01-01T00:00:00+00:00", "hour": [[time.time() - 1800, 40]]}))
        self.use(5, five=60, hours=3)
        self.transcript("mine/a.jsonl")
        self.stays(1)
        self.assertTrue(self.alive())
        self.finish()
        self.ended("done")

    def test_a_rate_needs_time_and_a_limit_that_was_not_reset(self):
        sys.path[:0] = [str(ROOT), str(ROOT / "page")]
        import usage
        now = datetime.now().astimezone()

        def out(*hour, hours=2):
            at = now.timestamp()
            return usage.runs_out({"five_hour": (hour[-1][1], now + timedelta(hours=hours))}, [[at - ago * 60, used] for ago, used in hour])
        self.assertTrue(out((60, 20), (0, 50)))
        self.assertFalse(out((60, 40), (0, 50)))
        self.assertFalse(out((5, 20), (0, 50)))
        self.assertFalse(out((60, 20), (0, 50), hours=1))
        kept, usage.ap.LOCAL = usage.ap.LOCAL, self.home
        self.addCleanup(setattr, usage.ap, "LOCAL", kept)
        for used, readings in ((70, 1), (75, 2), (4, 1), (6, 2)):  # a new window starts afresh
            self.assertEqual(len(usage.save({"five_hour": (used, None), "weekly": (5, None)})), readings)

    def test_subagents_finish_and_their_work_is_kept(self):
        self.pause()
        self.assertEqual((self.home / "agent").read_text(), "finished")

    def test_a_report_is_never_held_back(self):
        self.fake("report")
        self.watch()
        self.wait_for("working")
        self.press_pause()
        self.ended("done")
        self.assertEqual(list((self.home / "pause").iterdir()), [])

    def test_a_pause_is_taken_back_when_its_reason_is_gone(self):
        self.fake("wait")  # in a long step
        self.watch()
        self.wait_for("working")
        self.press_pause()
        self.until(lambda: [p for p in (self.home / "pause").glob("*") if p.suffix != ".asked"], "the pause is asked for")
        self.assertEqual(self.ui("[ui.queue()['running'][k] for k in ('pausing', 'asked')]"), [True, True])
        self.press_pause(False)
        self.until(lambda: not list((self.home / "pause").glob("*")), "it is taken back")
        self.finish()
        self.ended("done")


class PausingByHand(Pauses):
    def test_it_pauses_without_the_program_that_starts_tasks(self):
        by_hand = self.run_again()
        self.wait_for("working")
        self.press_pause()
        self.assertEqual(json.loads(by_hand.communicate(timeout=20)[0])["status"], "paused")
        self.assertEqual(self.work()["reason"], "nothing ready")  # the nightly run leaves it to the owner
        self.finish()
        self.assertEqual(self.call("run", "t")["status"], "done")

    def test_it_pauses_when_that_program_was_restarted(self):
        self.watch()
        self.wait_for("working")
        self.watchers[-1].kill()
        self.watchers[-1].wait()
        self.press_pause()
        self.ended("paused")
        self.watch()
        self.stays(1)

    def test_the_switch_leaves_the_running_task_alone_and_run_now_works_while_it_is_off(self):
        self.add("u")
        self.watch()
        self.wait_for("working")
        self.ui("ui.actions['/auto']({'on': False})")
        self.stays(1)
        self.assertTrue(self.alive())
        self.press_pause()
        self.ended("paused")
        self.stays(1)
        self.run_again()
        self.until(lambda: len(self.ledger("claim")) == 2, "it goes on")
        self.finish()
        self.ended("paused", "done")
        self.stays(2)  # nothing after it
        self.ui("ui.actions['/auto']({'on': True})")
        self.ended("paused", "done", "done")

    def test_run_now_is_refused_where_it_would_pause_at_once(self):
        self.use(5, five=86)
        self.assertIn("t can't run now: it would pause at once, because the 5-hour limit is 86% used", self.call("run", "t"))
        self.assertEqual(self.ledger("claim"), [])
        self.use(75)  # over the mark for starting only
        self.finish()
        self.assertEqual(self.call("run", "t")["status"], "done")

    def test_a_pause_that_was_asked_for_survives_a_stop(self):
        for ends, how in enumerate(("script", "all"), 1):
            with self.subTest(how):
                self.fake("wait")  # in a long step, so it never gets to pause
                (self.home / "working").unlink(missing_ok=True)
                ran = self.start("run", "t")
                self.wait_for("working")
                self.press_pause()
                if how == "script":
                    ran.terminate()
                else:
                    Surviving.kill_work(self)
                ran.communicate(timeout=20)
                self.watch()
                self.until(lambda: len(self.ledger()) == ends, "its result")
                self.says("Nothing is ready to start")
                self.stays(ends)
                self.assertEqual((self.ledger()[-1]["status"], self.ledger()[-1]["by_owner"]), ("paused", True))
                self.assertFalse(self.alive())
                self.watchers[-1].kill()
                self.watchers[-1].wait()
        self.fake("done")
        self.assertEqual(self.call("run", "t")["status"], "done")
        self.assertEqual(len({c["session"] for c in self.ledger("claim")}), 1)

    def test_pause_says_when_the_task_has_ended(self):
        self.assertIn("isn't running any more", self.ui("ui.actions['/pause']({'task': 't', 'on': True})"))

    def test_a_paused_task_goes_before_new_ones_and_counts_once(self):
        self.limit(tasks_per_repo=1)
        self.add("u")
        self.call("order", "t", "u")
        ran = self.start("work", "--run", "n")
        self.wait_for("working")
        self.use(5, five=86)
        ran.communicate(timeout=20)
        self.use(5)
        self.call("order", "u", "t")
        self.finish()
        found = self.call("next", "--run", "n")
        self.assertEqual((found["next"]["id"], len(found["held"])), ("t", 1))  # its repo has had its one task
        self.assertEqual(self.work()["task"], "t")
        self.assertIsNone(self.work()["next"])
        self.limit(tasks_per_repo=2)
        self.assertEqual(self.work()["task"], "u")
        night, = self.ui("ui.nights()")
        self.assertEqual((night["headline"], night["summary"]), ("Two finished", "Two tasks ran. "))
        self.assertEqual([t["status"] for t in night["tasks"]], ["Paused", "Done", "Done"])

    def test_it_can_be_removed_but_not_changed(self):
        self.pause()
        for args in (("edit", "t", "--task", "x"), ("retry", "t")):
            self.assertIn("paused", self.call(*args))
        queue = self.ui("ui.queue()")
        row, = queue["paused"]
        self.assertEqual((row["id"], row["able"], row["by_owner"], queue["tonight"], queue["waiting"], queue["edit"]), ("t", True, True, [], [], {}))
        self.assertEqual(row["note"], "Paused by you")
        self.call("remove", "t")
        self.add("u")
        self.finish()
        self.ended("paused", "done")
        self.assertEqual(self.ledger("claim")[-1]["task"], "u")


class GoingOn(Pauses):
    def test_a_file_changed_by_hand_is_a_fresh_start(self):
        self.pause()
        file = self.home / "queue/t.toml"
        file.write_text(file.read_text().replace("Build it.", "Build less."))
        self.finish()
        self.ended("paused", "done")
        self.assertNotEqual(*(c["session"] for c in self.ledger("claim")))
        self.assertIn("Build less.", (self.home / "brief").read_text())

    def test_a_session_that_cannot_be_resumed_starts_again_on_its_branch(self):
        self.pause()
        branch = self.ledger()[0]["branch"]
        for file in self.home.glob("session-*"):
            file.unlink()
        self.finish()
        self.run_again()
        self.ended("paused", "stopped", "done")
        self.assertIn("No conversation found", self.ledger()[1]["error"])
        self.assertIn(f"Earlier attempts left work on these branches, newest first: `{branch}`", (self.home / "brief").read_text())
        self.assertEqual([c["session"] == self.ledger("claim")[0]["session"] for c in self.ledger("claim")], [True, True, False])

    def test_a_worktree_that_is_gone_never_sends_it_to_the_owners_checkout(self):
        self.env["BRANCH"] = "feat/mine"
        self.pause()
        self.git("one", "worktree", "remove", "--force", f".claude/worktrees/{self.ledger('claim')[0]['branch'].removeprefix('worktree-')}")
        (self.home / "branch").write_text("feat/again")  # the next one can't have the same
        self.finish()
        self.run_again()
        self.ended("paused", "stopped", "done")
        self.assertIn("`feat/mine`", (self.home / "brief").read_text())  # the one it named itself
        self.assertNotIn("--resume", [a for c in self.calls() for a in c["args"]])

    def test_the_time_paused_is_not_counted(self):
        self.limit(worker_hours=8 / 3600)
        ran = self.start("work", "--run", "n")
        self.wait_for("working")
        time.sleep(3)
        self.press_pause()
        ran.communicate(timeout=20)
        time.sleep(6)  # with the time it worked, this is over the limit
        started = time.time()
        ran = self.run_again()
        self.until(lambda: len(self.ledger("claim")) == 2, "it goes on")
        time.sleep(0.7)
        self.assertTrue(self.alive())
        ran.communicate(timeout=20)
        self.assertLess(time.time() - started, 7.5)  # and the time before the pause is
        self.assertEqual([r["status"] for r in self.ledger()], ["paused", "failed"])
        self.assertIn("stopped after", self.ledger()[1]["error"])
        self.assertEqual(self.call("next", "--run", "x")["next"]["attempt"], 2)

    def test_a_resumed_worker_left_behind_is_stopped_and_nothing_else(self):
        self.pause()
        session = self.ledger()[0]["session"]
        looking = subprocess.Popen(["python3", "-c", "import time; time.sleep(60)", "--resume", session], start_new_session=True)
        self.addCleanup(looking.wait)
        self.addCleanup(looking.kill)
        (self.home / "working").unlink()
        self.run_again()
        self.wait_for("working")
        self.watchers[-1].kill()
        Surviving.kill_work(self)
        worker = int((self.home / "pid").read_text())
        self.assertTrue(self.alive())
        self.watch()
        self.until(lambda: len(self.ledger("claim")) == 3, "it starts again")
        with self.assertRaises(ProcessLookupError):
            os.kill(worker, 0)
        self.assertIsNone(looking.poll())  # the owner, looking into that session
        self.finish()
        self.ended("paused", "stopped", "done")
        self.assertTrue(self.ledger()[1]["orphan"])

    def test_it_neither_counts_as_a_failure_nor_clears_one(self):
        def stopped(*statuses):
            log = [{"type": "on", "at": "2026-01-01T00:00:00+00:00"}, *({"type": "result", "status": s, "session": s, "task": "t"} for s in statuses)]
            (self.home / "ledger.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log))
            return self.ui("ui.ap.stopped_itself()")
        self.assertIsNone(stopped("paused", "paused", "paused"))
        self.assertIsNone(stopped("failed", "paused"))
        self.assertIn("failed", stopped("failed", "paused", "failed"))
        self.assertIn("limit", stopped("limited", "limited", "paused", "limited"))

    def test_off_says_what_stays_paused(self):
        self.pause()
        self.assertIn("Still paused: t", self.call("off")["now"])


class Braking(Watching):
    """A session that uses the plan too fast is stopped, and waits for the owner."""

    def setUp(self):
        super().setUp()
        self.env["AUTOPILOT_TICK"] = "0.1"

    def spend(self, name, dollars, minutes=0, id=None, model="claude-fable-5-2", more=""):
        """Adds a request to a transcript. Fable 5.2 costs $40 per million tokens written."""
        path = self.dir / "transcripts" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        line = json.dumps({"type": "assistant", "timestamp": at.isoformat(), "message": {
            "id": id or os.urandom(4).hex(), "model": model, "usage": {"input_tokens": 0, "output_tokens": round(dollars * 25000)}}})
        with path.open("a") as f:
            f.write(more + line + "\n")

    def python(self, code):
        code = f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import always, brake, ui; {code}"
        return subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True).strip()

    def used(self, session):
        return json.loads(self.python("m = brake.Meter(); m.look(brake.TRANSCRIPTS.glob('**/*.jsonl')); "
                                      f"print(json.dumps(m.used({session!r})))"))

    def connect(self):
        self.python("brake.connect(True)")

    def stopped(self):
        return sorted(p.name for p in (self.home / "stopped").glob("[!.]*"))

    def hook(self, session, **who):
        """What the hook in the owner's settings says, run as Claude Code does."""
        command = json.loads((self.dir / "settings.json").read_text())["hooks"]["PreToolUse"][-1]["hooks"][0]["command"]
        p = subprocess.run(command, shell=True, input=json.dumps({"session_id": session, "tool_name": "Read", **who}),
                           env=self.env, capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return json.loads(p.stdout) if p.stdout else None

    def told(self):
        file = self.home / "osascript"
        return [json.loads(line)[-2] for line in file.read_text().splitlines()] if file.exists() else []

    def test_what_a_session_used_counts_its_subagents_once_each(self):
        self.spend("p/s.jsonl", 3, id="a")
        self.spend("p/s.jsonl", 3, id="a")  # another part of the same answer
        self.spend("p/s/subagents/agent-1.jsonl", 4)
        self.spend("p/s/subagents/workflows/w/agent-2.jsonl", 5)
        self.spend("p/s.jsonl", 90, minutes=11)
        self.spend("p/other.jsonl", 7, more='not json\n{"usage": "assistant"}\n')
        self.assertEqual(self.used("s"), [12, 2])
        self.assertEqual(self.used("other"), [7, 0])

    def test_a_long_transcript_is_read_from_its_end_and_then_only_what_is_new(self):
        self.spend("p/s.jsonl", 50, minutes=30)
        with (self.dir / "transcripts/p/s.jsonl").open("a") as f:
            f.write((json.dumps({"type": "user", "timestamp": "2026-01-01T00:00:00Z", "x": "y" * 1000}) + "\n") * 3000)
        self.spend("p/s.jsonl", 2)
        self.spend("p/s.jsonl", 1, more="{}\n" * 700_000)  # nothing in the last part says when it was
        said = self.python("p = brake.TRANSCRIPTS / 'p/s.jsonl'; m = brake.Meter(); m.look([p]); a = m.used('s'); n = m.read_to[p]; "
                           "f = p.open('a'); f.write('{\"type\": '); f.flush(); m.look([p]); print(a, m.used('s'), n == m.read_to[p])")
        self.assertEqual(said, "(3.0, 0) (3.0, 0) True")

    def test_models_differ_and_an_unknown_one_counts_as_the_dearest(self):
        said = self.python("print([round(brake.cost({'model': m, 'usage': {'output_tokens': 1000000, 'cache_creation_input_tokens': 1000000, "
                           "'cache_creation': {'ephemeral_1h_input_tokens': 1000000}}})) for m in ('claude-opus-5-6', 'claude-fable-5-2', 'claude-new-9')])")
        self.assertEqual(said, "[28, 56, 70]")

    def test_the_owners_session_is_stopped_until_they_let_it_go_on(self):
        self.connect()
        self.spend("p/fine.jsonl", 19)
        self.spend("p/s.jsonl", 5, more=json.dumps({"type": "custom-title", "customTitle": "Big idea"}) + "\n")
        self.watch()
        time.sleep(1)
        self.assertEqual(self.stopped(), [])
        self.assertIsNone(self.hook("s"))
        self.spend("p/s/subagents/agent-1.jsonl", 16)
        self.until(lambda: self.stopped() == ["s"], "the stop")
        for who in ({}, {"agent_id": "1"}):
            said = self.hook("s", **who)
            self.assertEqual((said["continue"], said["hookSpecificOutput"]["permissionDecision"]), (False, "deny"))
            self.assertIn("$21", said["stopReason"])
        self.assertIsNone(self.hook("fine"))
        self.until(lambda: self.told() == ["Stopped: Big idea"], "one notification")
        shown = json.loads(self.python("print(json.dumps(always.program()['stopped_sessions']))"))
        self.assertEqual([(s["title"], s["used"][-15:]) for s in shown], [("Big idea", "with 1 subagent")])
        self.python("ui.actions['/let-go']({'session': '../config.json'})")
        self.assertEqual(self.stopped(), ["s"])
        self.python("ui.actions['/let-go']({'session': 's'})")
        self.assertIsNone(self.hook("s"))
        self.assertFalse((self.home / "stopped").exists())
        time.sleep(1)
        self.assertEqual(self.stopped(), [])  # what it used before doesn't count again
        self.spend("p/s.jsonl", 21)
        self.until(lambda: self.stopped() == ["s"], "a second stop")
        self.assertEqual(self.call("let-go"), {"let_go": ["Big idea"]})

    def test_without_the_hook_it_only_warns_and_once(self):
        self.spend("p/s.jsonl", 21)
        self.watch()
        self.until(self.told, "a notification")
        time.sleep(1)
        self.assertEqual(self.told(), ["Using a lot: A session"])
        self.assertEqual(self.stopped(), [])

    def test_a_worker_is_ended_and_its_task_waits_for_the_owner(self):
        self.connect()
        self.limit(unreviewed_per_repo=9)
        self.add("t")
        self.fake("stubborn")
        self.watch()
        self.wait_for("shell")
        session = self.ledger("claim")[0]["session"]
        self.spend(f"p/{session}.jsonl", 1)
        self.spend(f"p/{session}/subagents/agent-1.jsonl", 20)
        self.ended("runaway")
        self.assertGone(int((self.home / "pid").read_text()))
        self.assertGone(int((self.home / "shell").read_text()))
        self.assertIn("$21", self.ledger()[0]["error"])
        self.stays(1)
        self.assertEqual(self.stopped(), [])  # it is over, so there is nothing left to stop
        self.assertIn("waiting for you to try again", self.states()["t"])
        needs = json.loads(self.python("print(json.dumps(ui.queue()['needs']))"))
        self.assertEqual([(n["kind"], n["stuck"]) for n in needs], [("Too fast", True)])
        self.until(lambda: self.told() == ["t was stopped"], "one notification")
        self.fake("done")
        self.call("retry", "t")
        self.ended("runaway", "done")

    def test_the_hook_leaves_the_owners_settings_as_they_were(self):
        file, real = self.dir / "settings.json", self.dir / "dotfiles.json"
        mine = {"env": {"A": "é"}, "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "true"}]}], "Stop": []}}
        real.write_text(json.dumps(mine))
        real.chmod(0o600)
        file.symlink_to(real)
        self.connect()
        self.connect()
        now = json.loads(real.read_text())
        self.assertEqual(len(now["hooks"]["PreToolUse"]), 2)
        self.assertEqual((now["env"], now["hooks"]["PreToolUse"][0], real.stat().st_mode & 0o777), (mine["env"], mine["hooks"]["PreToolUse"][0], 0o600))
        self.assertTrue(file.is_symlink())
        now["hooks"]["PreToolUse"][1]["hooks"].append({"type": "command", "command": "mine too"})  # in the same group
        real.write_text(json.dumps(now))
        self.python("brake.connect(False)")
        left = json.loads(real.read_text())
        self.assertEqual(left["hooks"]["PreToolUse"].pop()["hooks"], [{"type": "command", "command": "mine too"}])
        self.assertEqual(left, mine)
        real.write_text("{broken")
        self.assertIn("JSONDecodeError", self.python("\ntry: brake.connect(True)\nexcept ValueError as err: print(repr(err))"))
        self.assertEqual(real.read_text(), "{broken")

    def test_a_hook_that_looks_elsewhere_or_is_off_does_not_count(self):
        self.connect()
        file, on = self.dir / "settings.json", "print(brake.connected())"
        good = file.read_text()
        self.assertEqual(self.python(on), "True")
        for bad in (good.replace(str(self.home), "/old"), json.dumps(json.loads(good) | {"disableAllHooks": True})):
            file.write_text(bad)
            self.assertEqual(self.python(on), "False")

    def test_a_stopped_session_that_goes_on_is_told_and_an_old_one_is_forgotten(self):
        self.connect()
        said = self.python("brake.stop('s', 'S', 'x'); brake.stop('old', 'Old', 'x'); f = brake.STOPPED / 'old'; "
                           "f.write_text(json.dumps(json.loads(f.read_text()) | {'at': 1})); print('ok')")
        self.assertEqual(said, "ok")
        time.sleep(0.1)
        self.spend("p/s.jsonl", 21)
        said = self.python("told = []; o = brake.Others(lambda title, text: told.append(title)); o.look(); o.look(); print(told)")
        self.assertEqual((said, self.stopped()), ("['Still going: A session']", ["s"]))

    def test_a_fork_is_not_charged_for_what_it_copied(self):
        self.spend("p/z-first.jsonl", 21, id="a")
        time.sleep(1.1)
        self.spend("p/a-fork.jsonl", 21, id="a")
        self.assertEqual((self.used("z-first")[0], self.used("a-fork")[0]), (21, 0))

    def test_a_limit_that_is_no_amount_is_not_used(self):
        said = self.python("print([brake.limit({'limits': {'stop_at_dollars_per_10_minutes': v}}) for v in (None, '30', 0, -1, True, 35, 2.5)])")
        self.assertEqual(said, "[20, 20, 20, 20, 20, 35, 2.5]")

    def test_the_hook_blocks_nothing_when_something_is_missing(self):
        self.connect()
        (self.home / "stopped").mkdir()
        (self.home / "stopped/s").write_text("{cut")
        self.assertIsNone(self.hook("s"))
        file, whole = self.dir / "settings.json", (self.dir / "settings.json").read_text()
        locked = self.dir / "locked.py"
        locked.touch(mode=0)
        file.write_text(whole.replace(str(ROOT / "agents/stopped.py"), str(locked)))
        command = json.loads(file.read_text())["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(subprocess.run(command, shell=True, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode, 0)
        file.write_text(whole.replace("agents/stopped.py", "agents/stopped.py.gone"))
        self.assertIsNone(self.hook("s"))


class OnAndOff(Base):
    def switch(self, how, home=None, **env):
        """Runs it from a copy with a .git folder, because it refuses to run from a worktree."""
        copy = self.dir / "copy"
        if not copy.exists():
            (copy / "page").mkdir(parents=True)
            (copy / ".git").mkdir()
            for name in ("autopilot.py", "always.py", "brake.py", "pausing.py", "settings.py", "stacking.py", "page/usage.py"):
                (copy / name).write_text((ROOT / name).read_text())
        p = subprocess.run([sys.executable, copy / "autopilot.py", how], env=self.env | env, capture_output=True, text=True)
        return json.loads(p.stdout) if p.returncode == 0 else p.stderr.strip()

    def agents(self):
        folder = self.dir / "agents"
        return {p.name: plistlib.loads(p.read_bytes()) for p in folder.glob("*")} if folder.exists() else {}

    def test_on_and_off(self):
        self.assertIn("nightly", self.switch("on")["now"])
        jobs = self.agents()
        self.assertEqual(sorted(j["ProgramArguments"][-1] for j in jobs.values()), ["page", "watch"])
        for job in jobs.values():
            self.assertTrue(job["RunAtLoad"] and job["KeepAlive"])
            self.assertEqual(job["EnvironmentVariables"]["PATH"], self.env["PATH"])
        self.assertEqual(sum('"bootstrap"' in line for line in (self.home / "launchctl").read_text().splitlines()), 2)
        self.switch("on")
        self.assertEqual(len(self.ledger("on")), 1)  # a second time clears nothing
        (self.home / "controls.json").write_text('{"held": true}')
        self.assertFalse(self.switch("off")["on"])
        self.assertEqual(self.agents(), {})
        self.assertFalse(json.loads((self.home / "controls.json").read_text())["held"])
        self.assertEqual(len(self.ledger("off")), 1)
        self.call("go-on")  # which switches nothing on
        self.assertEqual(self.ui_program(), [False, True])

    def ui_program(self):
        code = (f"import sys, json; sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'page')!r}]; import always; "
                "print(json.dumps([always.program()['on'], always.ap.lately() is None]))")
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def test_on_leaves_nothing_behind_when_it_cannot_work(self):
        self.assertIn("refused", self.switch("on", refuse="1"))
        self.assertEqual(self.agents(), {})
        copy = self.dir / "copy"
        (copy / ".git").rmdir()
        (copy / ".git").write_text("gitdir: elsewhere")
        self.assertIn("worktree", self.switch("on"))
        self.assertEqual(self.agents(), {})


class Guard(Base):
    def verdicts(self, commands, cwd):
        def ask(command):
            call = json.dumps({"cwd": str(cwd), "tool_input": {"command": command}})
            p = subprocess.run([sys.executable, ROOT / "agents" / "guard.py"], input=call, env=self.env, capture_output=True, text=True)
            return command, p.returncode, p.stderr
        with ThreadPoolExecutor(4) as pool:
            return list(pool.map(ask, commands))

    def check(self, code, commands, cwd):
        for command, got, err in self.verdicts(commands, cwd):
            with self.subTest(command):
                self.assertEqual(got, code, err)

    def setUp(self):
        super().setUp()
        self.main, self.tree = self.root / "one", self.root / "tree"
        self.remote("one")
        self.git("one", "worktree", "add", "-q", "-b", "feat", str(self.tree))

    def test_refused_from_the_workers_branch(self):
        self.check(2, [
            "git push origin main", "git push origin HEAD:main", "git push origin +feat:refs/heads/main", "git push --all",
            "git push origin --mirror", "git push --tags", "git -c a=b push origin main", "git -C . push origin main",
            "git push origin 'refs/heads/*:refs/heads/*'", "git push origin :", "git push -o x origin main",
            "true && git push origin main", "x=$(git push origin main)", "GIT_X=1 git push origin main",
            "timeout 60 git push origin main", "bash -c 'git push origin main'", "eval git push origin main",
            "bash <<EOF\ngit push origin main\nEOF", "git push \\\n origin main", "echo don't; git push origin main",
            f"cd {self.main} && git push", f"git -C {self.main} push", f"git -C {self.main} push origin HEAD",
            "git checkout main && git push", "git switch main; git push origin HEAD", "gh pr merge 5", "gh pr merge --auto",
            "gh -R o/r pr merge 5 --squash", "gh api -X PUT repos/o/r/pulls/5/merge",
            "gh api graphql -f query='mutation { mergePullRequest(input: {}) { x } }'"], self.tree)

    def test_refused_from_main(self):
        self.check(2, [
            "git push", "git push origin", "git push origin HEAD", "git push -u origin HEAD", "git push origin @",
            "git push origin 2>&1", "git push 2>&1 | tail -3", "git push origin HEAD > out.txt",
            'git push origin "$(git branch --show-current)"', "git push origin $(git branch --show-current)",
            "git checkout docs/a.md && git push"], self.main)

    def test_refused_when_the_settings_send_a_branch_to_main(self):
        self.git("one", "config", "push.default", "upstream")
        self.git("one", "branch", "-q", "--set-upstream-to=origin/main", "feat")
        self.check(2, ["git push"], self.tree)

    def test_allowed(self):
        self.check(0, [
            "git push", "git push -u origin HEAD", "git push origin feat 2>&1 | tail -5", "git push origin HEAD:feat",
            "git push --force-with-lease origin feat", 'git push origin "$(git branch --show-current)"',
            "git fetch origin main && git rebase origin/main && git push", "git push origin feat/main",
            f"(cd {self.main} && git log -1); git push", f"cd {self.main} && git status",
            'gh pr create --title "Fix merge conflict handling" --body "Run the migration before merge"',
            'git commit -m "docs: explain git push to main"', "git commit -m 'git push origin main is refused'",
            "gh pr create --body \"$(cat <<'EOF'\nDon't run\ngit push origin main\nor gh pr merge 5\nEOF\n)\"",
            "cat > notes.md <<EOF\ngit push origin main\nEOF", "git stash push -m main", "grep -rn 'gh pr merge' .",
            "gh pr view 5 --json mergeable", "gh pr checks 5", "echo done # don't push"], self.tree)

    def test_allowed_after_leaving_main(self):
        self.check(0, ["git switch -c new && git push -u origin HEAD", "git checkout -b new; git push origin new"], self.main)


class GuardPauses(Base):
    def test_only_the_main_sessions_next_step_is_deferred(self):
        file = self.home / "it's asked"

        def ask(tool, **who):
            call = json.dumps({"cwd": str(self.root), "tool_name": tool, "tool_input": {"command": "git push origin main"} if tool == "Bash" else {}, **who})
            p = subprocess.run([sys.executable, ROOT / "agents" / "guard.py", file], input=call, env=self.env, capture_output=True, text=True)
            return p.returncode, json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] if p.stdout else None
        self.assertEqual((ask("Read"), ask("Bash")), ((0, None), (2, None)))
        file.touch()
        for tool in ("Read", "Bash", "Agent", "Edit", "Skill"):
            self.assertEqual(ask(tool), (0, "defer"), tool)
        self.assertEqual(ask("StructuredOutput"), (0, None))
        self.assertEqual((ask("Read", agent_id="a"), ask("Bash", agent_id="a")), ((0, None), (2, None)))


class Sizes(Base):
    def test_docs_over_their_limit_fail(self):
        repo = self.dir / "docs-repo"
        (repo / "pkg").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", repo], check=True)

        def check():
            r = subprocess.run([sys.executable, ROOT / "skills/docs-guardrails/check_sizes.py"], cwd=repo / "pkg",
                               capture_output=True, text=True)
            return r.returncode, r.stdout
        code, out = check()
        self.assertEqual(code, 1)
        self.assertIn("nothing was checked", out)
        (repo / "AGENTS.md").write_text("x" * 8000)
        self.assertEqual(check()[0], 0)
        (repo / "pkg/AGENTS.md").write_text("x" * 8001)
        (repo / ".gitignore").write_text("skip/\n")
        (repo / "skip").mkdir()
        (repo / "skip/AGENTS.md").write_text("x" * 9000)
        code, out = check()
        self.assertEqual(code, 1)
        self.assertIn("pkg/AGENTS.md: 8,001 bytes", out)
        self.assertIn("2 files checked, 1 over", out)


class Rules(unittest.TestCase):
    """Rules about the repo's own files."""

    def files(self, *patterns):
        names = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", *patterns], cwd=ROOT, text=True)
        return {n: (ROOT / n).read_text(errors="ignore") for n in names.splitlines() if (ROOT / n).is_file()}

    def test_nothing_private_is_in_the_files(self):
        private = [r"(?<![\w.])/(?:Users|home)/\w+"]
        # Only the owner's own checkout knows the names. This finds it from a worktree too.
        shared = subprocess.check_output(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, text=True)
        config = Path(shared.strip()).parent / "local" / "config.json"
        if config.exists():
            examples = {r["name"] for r in json.loads((ROOT / "config.example.json").read_text())["repos"]}
            own = config.parent.parent.name  # autopilot may work on itself, and its own name is no secret
            names = {r["name"] for r in json.loads(config.read_text())["repos"]} - examples - {own}
            private += [rf"(?i:\b{re.escape(n)}\b)" for n in names]
        for name, text in self.files().items():
            self.assertIsNone(re.search("|".join(private), text), name)

    def test_only_the_standard_library_is_imported(self):
        files = self.files("*.py")
        self.assertIn("autopilot.py", files)
        allowed = sys.stdlib_module_names | {Path(n).stem for n in files}
        for name, text in files.items():
            for node in ast.walk(ast.parse(text)):
                found = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module] if isinstance(node, ast.ImportFrom) else []
                self.assertLessEqual({m.partition(".")[0] for m in found}, allowed, name)

    def test_the_page_knows_every_status(self):
        sys.path[:0] = [str(ROOT), str(ROOT / "page")]
        import autopilot
        import ui
        lines = re.findall(r"^\s+status = (.*)$", (ROOT / "autopilot.py").read_text(), re.M)
        given = {s for line in lines for s in re.findall(r'(?<!\[)"(\w+)"', line)}
        self.assertIn("limited", given)
        given |= set(autopilot.REPORT["properties"]["status"]["enum"])
        self.assertLessEqual(given, set(ui.STATUS))
        self.assertEqual(set(ui.STATUS), set(ui.SAY))
        colours = re.search(r"const COLOUR = \{(.*?)\}", (ROOT / "page" / "page.html").read_text())[1]
        self.assertLessEqual(set(ui.STATUS.values()), {a or b for a, b in re.findall(r"(?:'([^']+)'|(\w+)): '--", colours)})


if __name__ == "__main__":
    if len(sys.argv) > 1:
        unittest.main()
    # Every group at the same time: they share nothing.
    def leaves(kind):
        return [leaf for c in kind.__subclasses__() for leaf in leaves(c)] or [kind]
    groups = [subprocess.Popen([sys.executable, __file__, c.__name__], stderr=subprocess.PIPE, text=True)
              for c in (*leaves(Base), Rules)]
    for group in groups:
        print(group.args[-1], group.communicate()[1], sep="\n")
    sys.exit(any(g.returncode for g in groups))
