"""The interface to the agent: how Claude Code is started, and that an agent without a brake or a guard can't be made."""
import json
import subprocess
import sys
import unittest

from base import PATHS, ROOT
from test_asking import Asking
from test_pausing import Pauses
from test_stacking import Stacking

OTHER = "https://github.com/o/other/pull/7"


class Required(unittest.TestCase):
    def test_an_agent_without_a_guard_or_a_reader_cannot_be_made(self):
        sys.path[:0] = PATHS
        import agent
        needs = {name: lambda self, *args: None for name in agent.Agent.__abstractmethods__}
        self.assertLessEqual({"guard", "reader"}, needs.keys())
        type("Whole", (agent.Agent,), needs)("x")
        for name in needs:
            with self.subTest(name), self.assertRaisesRegex(TypeError, name):
                type("Part", (agent.Agent,), {n: f for n, f in needs.items() if n != name})("x")


class Started:
    """Each list is written out as it was before the interface was there, so that none of it is lost."""

    def form(self, name):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import asking, worker; print(json.dumps({name}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def settings(self, session):
        """The guard, with its real place and those of the session's pause file and the owner's note to it."""
        return {"disableAllHooks": False, "permissions": {"deny": ["Bash(gh pr merge *)", "Bash(gh workflow run *)", "Bash(gh release *)"]},
                "hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": f"python3 '{ROOT}/agents/guard.py' '{self.home}/pause/{session}' '{self.home}/notes/{session}'"}]}]}}

    def started(self):
        """The arguments of each start after the program's name. Its form and its settings are read, as only what they say counts."""
        lists = [json.loads(line)["args"][1:] for line in (self.home / "calls").read_text().splitlines()]
        return [[json.loads(a) if before in ("--json-schema", "--settings") else a for before, a in zip([None, *args], args, strict=False)] for args in lists]

    def assertWorker(self, args, claim, *which, more=()):
        self.assertEqual(args, ["-p", "--output-format", "json", "--json-schema", self.form("worker.REPORT"), "--model", "opus", "--effort", "high", *which,
                                "--permission-mode", "auto", "--permission-prompts", "none", "--settings", self.settings(claim["session"]), "--strict-mcp-config", *more])


class StartedNew(Started, Stacking):
    def test_a_new_task_and_a_stacked_one(self):
        self.build("a")
        self.build("b")
        for args, claim, name in zip(self.started(), self.ledger("claim"), "ab", strict=True):
            self.assertWorker(args, claim, "--session-id", claim["session"], "--name", f"autopilot: {name}", "--worktree", claim["branch"].removeprefix("worktree-"))
        self.assertEqual({json.loads(line)["waits"] for line in (self.home / "calls").read_text().splitlines()}, {"3600000"})

    def test_one_about_the_pr_of_a_fork(self):
        self.prs({OTHER: ["y", "OPEN"]})
        (self.home / "github.json").write_text(json.dumps({"forks": [OTHER]}))
        for name in "dcba":
            self.call("remove", name)
        self.add("fork", source=OTHER)
        self.work()
        (args,), (claim,) = self.started(), self.ledger("claim")
        self.assertWorker(args, claim, "--session-id", claim["session"], "--name", "autopilot: fork", "--worktree", claim["branch"].removeprefix("worktree-"), more=["--setting-sources", "user"])


class StartedAgain(Started, Pauses):
    def test_one_that_goes_on(self):
        self.pause()
        self.finish()
        self.run_again().communicate(timeout=50)
        args, claim = self.started()[-1], self.ledger("claim")[-1]
        self.assertWorker(args, claim, "--resume", claim["session"], "--name", "autopilot: t")


class StartedAsking(Started, Asking):
    def test_a_question_and_the_next_one(self):
        self.assertIsNone(self.ask(1, "Why?"))
        self.answered(1)
        self.no_process()
        self.assertIsNone(self.ask(1, "Sure?"))
        self.answered(2)
        copy, = self.copies()
        begin = ["-p", "--output-format", "json", "--json-schema", self.form("asking.ANSWER"), "--model", "opus", "--effort", "low"]
        end = ["--name", "autopilot: a question", "--tools", "Read,Grep,Glob", "--permission-prompts", "none", "--strict-mcp-config"]
        self.assertEqual(self.started()[-2:], [[*begin, "--resume", self.session, "--fork-session", "--session-id", copy, *end], [*begin, "--resume", copy, *end]])
