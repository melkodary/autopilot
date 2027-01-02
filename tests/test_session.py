"""What the page says a running worker does, from made-up sessions."""
import base64
import hashlib
import json
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from base import Base, PATHS, PATIENCE, ROOT
from shots import Browser, find_browser

SECRET = "s3cr3tValue99"
# Each kind that is hidden. All have SECRET in the part that must not show.
SECRETS = [f"ghp_{SECRET}", f"github_pat_{SECRET}", f"sk-ant-api03-{SECRET}", f"sk-proj-{SECRET}", f"glpat-{SECRET}", f"xoxb-{SECRET}", f"AIza{SECRET}", f"ya29.{SECRET}",
           f"-----BEGIN RSA PRIVATE KEY-----\n{SECRET}\n-----END RSA PRIVATE KEY-----", f"eyJhbGciOi.{SECRET}.sig", f"Authorization: Bearer {SECRET}", f"authorization: Basic {SECRET}==",
           f"https://me:{SECRET}@example.com/x", f"curl -u me:{SECRET} https://example.com", f"curl -su 'me:a {SECRET}' https://example.com", f"API_TOKEN={SECRET}", f"DB_PASSWORD='a {SECRET}'",
           f"PASSWORD='it'\"'\"'s {SECRET}'", f"SIGNING_KEY=\"{SECRET} b\"", f'{{"client_secret": "{SECRET}", "n": 1}}', f'"{{\\"apiKey\\": \\"a {SECRET}\\"}}"', f"x --token {SECRET} -v",
           f"token: str = '{SECRET}'", f"os.environ['API_KEY'] = '{SECRET}'", f"curl -H 'X-Api-Key: {SECRET}' https://example.com", f"ghp_ab\x1b[0mcdefgh{SECRET}", f"aws configure set aws_secret_access_key {SECRET}",
           # A key right after something else, and the ways to give curl a password.
           "AKIAS3CR3TVALUE99", f"printf 'a\\nghp_{SECRET}'", f"x%3Dghp_{SECRET}", f"-Hghp_{SECRET}", f"a\\nsk-{SECRET}", f"curl -u 'admin':{SECRET}", f'curl -u "$U":{SECRET}', f'curl -u "$U:"{SECRET}',
           f"curl -u $'admin:{SECRET}'", f'curl -u admin:"a {SECRET}"', f"curl -u \\\n admin:{SECRET}", f"curl -4u me:{SECRET}", f'X="-u admin:{SECRET}"', f"args=(-u admin:{SECRET})", f'["curl","-u","admin:{SECRET}"]',
           # A value that isn't the first word after the name, or has something else between the two.
           f'const token = process.env.API_TOKEN || "{SECRET}"', f'token = os.environ.get("API_TOKEN", "{SECRET}")', f'token = os.environ.get("X") or "{SECRET}"', f'const token: string | null = "{SECRET}"',
           f'"tokens": ["a", "{SECRET}"]', f'"secret": {{"value": "{SECRET}"}}', f'API_KEY = [\n"{SECRET}"]', f"password: |\n  {SECRET}", f'password = """\n{SECRET}"""', f"TOKEN=$(echo $(date) {SECRET})",
           f'token += "{SECRET}"', f'token ||= "{SECRET}"', f'token ??= "{SECRET}"', f'os.environ.setdefault("API_TOKEN", "{SECRET}")', f'headers.set("X-Api-Key", "{SECRET}")', f'headers.set("Authorization", "{SECRET}")',
           f"['--token', '{SECRET}']", f'{{"name":"API_TOKEN","value":"{SECRET}"}}', f"<password>{SECRET}</password>", f"password%3D{SECRET}", f"ALTER USER x PASSWORD '{SECRET}'", f"gh secret set FOO --body {SECRET}",
           f"fly secrets set FOO={SECRET}", f"git config x.token {SECRET}", f"setenv API_TOKEN {SECRET}", f"set -gx API_TOKEN {SECRET}", f"curl -H 'Authorization: Digest a=\"{SECRET}\"'", f"curl -H 'Cookie: a=b; sid=\"{SECRET}\"'",
           f"pass\u00adword={SECRET}", f"DB_PASSWORD=p]{SECRET}", f"cat > .env <<E\nDB_PASSWORD=p){SECRET}\nE", f"curl -u me:p}}{SECRET} x", f'#define API_TOKEN "{SECRET}"', f"ENV API_TOKEN {SECRET}",
           f"(x --token {SECRET})", f"gh secret set FOO --repo=a/b --body {SECRET}", f'{{"name": "API_TOKEN", "value": "{SECRET}"}}', f'- name: API_TOKEN\n  value: "{SECRET}"', f'"name": "API_TOKEN",\n  "value": "a {SECRET}"', f"cookie={SECRET}", f"sort -u a; curl -u me:{SECRET} x"]


class Made(Base):
    """A worker with the session `s`, and what is needed to write down what it did."""

    def setUp(self):
        super().setUp()
        self.folder, self.now = self.dir / "transcripts" / "p", time.time()
        self.folder.mkdir(parents=True)
        self.tree = self.root / "one/.claude/worktrees/autopilot-t-s"
        self.claim(3600)

    def claim(self, ago, session="s"):
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "claim", "run": "n", "branch": "worktree-autopilot-t-s", "pid": 1, "task": "t", "repo": "one", "version": "v", "session": session,
                                "at": self.at(ago)}) + "\n")

    def at(self, ago):
        return datetime.fromtimestamp(self.now - ago, timezone.utc).isoformat()

    def write(self, *lines, file="s.jsonl"):
        path = self.folder / file
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write("".join(json.dumps(line) + "\n" for line in lines))

    def said(self, ago, text, kind="assistant"):
        return {"type": kind, "timestamp": self.at(ago), "message": {"content": [{"type": "text", "text": text}]}}

    def step(self, ago, id, tool="Bash", **asked):
        return {"type": "assistant", "timestamp": self.at(ago), "message": {"id": f"m{ago}", "content": [{"type": "tool_use", "id": id, "name": tool, "input": asked}]}}

    def result(self, ago, id, text="", failed=False, **more):
        return {"type": "user", "timestamp": self.at(ago), "message": {"content": [{"type": "tool_result", "tool_use_id": id, "content": text, "is_error": failed}]}, "toolUseResult": more}

    def over(self, ago, task, how="completed"):
        return {"type": "queue-operation", "operation": "enqueue", "timestamp": self.at(ago), "content": f"<task-notification>\n<task-id>{task}</task-id>\n<status>{how}</status>\n</task-notification>"}

    def agent(self, id, role, *lines):
        meta = self.folder / f"s/subagents/agent-{id}.meta.json"
        self.write(*lines, file=f"s/subagents/agent-{id}.jsonl")
        meta.write_text(json.dumps({"description": role, "model": "sonnet", "toolUseId": f"t-{id}"}))

    def python(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import session, hide, inside, data, store\n{code}"
        return subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True, cwd=self.dir)

    def live(self, session="s"):
        return json.loads(self.python(f"print(json.dumps(session.live({session!r})))"))

    def ago(self, ms):
        return round(self.now - ms / 1000)

    def serve(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        page = self.start("page", "--port", str(port))
        self.addCleanup(page.communicate)
        self.addCleanup(page.terminate)
        self.assertIn("Autopilot is at", page.stdout.readline())
        self.page = page
        return f"http://localhost:{port}"

    def get(self, url, path, **headers):
        try:
            with urllib.request.urlopen(urllib.request.Request(url + path, headers={"Sec-Fetch-Site": "same-origin"} | headers)) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as err:
            with err:
                return err.code, err.read().decode()


class Session(Made):
    def test_a_step_runs_and_ends(self):
        self.write(self.said(200, "go", "user"), self.step(72, "1", command="cd /x/y && npm test -- --run a"))
        now = self.live()
        self.assertEqual((now["line"], now["code"], self.ago(now["from"])), ("Running the tests", "npm test -- --run a", 72))
        self.assertEqual([s["how"] for s in now["steps"]], ["running"])
        self.write(self.result(12, "1", failed=True))
        now = self.live()
        self.assertEqual((now["line"], self.ago(now["from"]), self.ago(now["ended"])), ("Thinking, or writing its next step", 12, 12))
        self.assertEqual([(s["line"], s["how"], s["took"]) for s in now["steps"]][-1], ("Running the tests", "failed", 60000))

    def test_what_is_known_of_the_run(self):
        now = self.live()
        self.assertEqual((now["state"], now["cost"], now["notes"], now["stopping"], now["can_tell"]), ("starting", "", [], False, False))
        self.assertAlmostEqual(now["worked"] / 1000, 3600, delta=60)
        self.assertAlmostEqual((now["worked"] + now["left"]) / 1000, 4 * 3600, delta=1)
        ledger = self.home / "ledger.jsonl"
        ledger.write_text(ledger.read_text() + json.dumps(json.loads(ledger.read_text()) | {"at": self.at(600), "seconds": 1200, "notes": True}) + "\n")
        (self.home / "pause").mkdir()
        (self.home / "pause/s.now").touch()
        now = self.live()
        self.assertEqual((now["stopping"], now["can_tell"]), (True, True))
        slept = [json.loads(line) for line in ledger.read_text().splitlines()]
        slept[-1]["clock"] = time.monotonic() - 60  # the Mac slept for the rest of the ten minutes
        ledger.write_text("".join(json.dumps(e) + "\n" for e in slept))
        self.assertAlmostEqual(self.live()["worked"] / 1000, 1260, delta=60)
        self.assertAlmostEqual(now["worked"] / 1000, 1800, delta=60)

    def test_notes_and_the_cost_can_be_switched_off(self):
        self.write({"type": "assistant", "timestamp": self.at(3000), "message": {"id": "a", "model": "claude-opus-5-6", "content": [], "usage": {"output_tokens": 100000}}})
        ledger = self.home / "ledger.jsonl"
        ledger.write_text(ledger.read_text() + json.dumps(json.loads(ledger.read_text()) | {"notes": True}) + "\n")
        self.config["features"] = {"notes": False, "cost_so_far": False}
        self.save_config()
        now = self.live()
        self.assertEqual((now["can_tell"], now["cost"]), (False, ""))
        said = self.python("import actions; print(actions.tell({'task': 't', 'words': 'Stop there'}))")
        self.assertEqual(said.strip(), "Notes are switched off.")
        self.assertFalse((self.home / "notes").exists())
        self.config["features"] = {"notes": True, "cost_so_far": True}
        self.save_config()
        now = self.live()
        self.assertEqual((now["can_tell"], now["cost"]), (True, "about $2.00"))

    def test_what_it_cost_so_far(self):
        def used(ago, dollars, id):  # Opus 5.6 costs $20 per million tokens written
            return {"type": "assistant", "timestamp": self.at(ago), "message": {"id": id, "model": "claude-opus-5-6", "content": [], "usage": {"output_tokens": round(dollars * 50000)}}}
        self.write(used(3000, 1, "a"), used(2900, .5, "b"))
        self.agent("1", "Builder", used(2800, .3, "c"))
        self.assertEqual(self.live()["cost"], "about $1.80")
        # It was paused, and Claude Code said what it cost until then. What it used since is on top.
        self.write({"type": "cost-state", "totalCostUSD": 2.0})
        self.claim(600)
        self.write(used(300, .25, "d"))
        self.assertEqual(self.live()["cost"], "about $2.25")
        said = self.python("first = session.live('s')['cost']\nwith open(session.transcript.of('s'), 'a') as f: f.write('x\\n')\n"
                           "session.sessions['s'].cost = 'kept'; print(first, session.live('s')['cost'])")
        self.assertEqual(said.strip(), "about $2.25 kept")  # for some seconds
        self.write({"type": "assistant", "timestamp": self.at(200), "message": {"id": "e", "content": []}})
        self.assertEqual(self.live()["cost"], "")  # without its tokens

    def test_when_an_agent_had_something_new(self):
        self.write(self.step(700, "1", "Agent", description="Reviewer"), self.result(700, "1", isAsync=True))
        self.agent("1", "Reviewer", self.step(540, "a", "Read", file_path="a.ts"))
        self.write(self.step(5, "2", "Read", file_path="b.ts"))
        now = self.live()
        self.assertEqual(([self.ago(a["newest"]) for a in now["agents"]], self.ago(now["newest"])), ([540], 5))

    def test_the_last_five_notes_come_with_when_each_was_read(self):
        folder = self.home / "notes"
        folder.mkdir()
        for n in range(6):
            (folder / f"s.{n}5").write_text(json.dumps({"at": n * 10, "words": f"{n}"}))
        (folder / "s").write_text(json.dumps({"at": 99, "words": "waits"}))
        for name in ("s2", "s.x", "s.7"):  # of another session, and what can't be read
            (folder / name).write_text("{" if name == "s.7" else json.dumps({"at": 100, "words": "no"}))
        self.assertEqual([(n["words"], n["read"]) for n in self.live()["notes"]], [("2", 25), ("3", 35), ("4", 45), ("5", 55), ("waits", None)])

    def test_only_the_last_five_steps_show_and_several_at_once_are_counted(self):
        for n in range(7):
            self.write(self.step(90 - n, str(n), "Read", file_path=f"{self.tree}/src/{n}.ts"), self.result(80, str(n)))
        self.write(self.step(20, "a", command="make"), self.step(20, "b", command="ls"), self.step(20, "c", "Read", file_path="x"))
        now = self.live()
        self.assertEqual((now["line"], now["more"]), ("Running make", 2))
        self.assertEqual([s["line"] for s in now["steps"]], ["Reading src/5.ts", "Reading src/6.ts", "Running make", "Reading files", "Reading x"])

    def test_how_a_step_is_called(self):
        calls = [({"command": "x", "description": "Checking the links"}, "Checking the links"), ({"command": "A=1 npx vitest run"}, "Running the tests"),
                 ({"command": "git add . && git commit -m 'x'"}, "Committing its work"), ({"command": "git push -q origin HEAD"}, "Pushing its work"),
                 ({"command": "gh pr create --fill"}, "Opening a PR"), ({"command": "npx tsc --noEmit"}, "Running the type check"), ({"command": "rg -n x"}, "Searching the files"),
                 ({"command": "cat > a.sh <<'E'\nnpm test\nE"}, "Running cat > a.sh <<'E' npm test E"), ({"command": "echo npm test"}, "Running echo npm test"), ({}, "Running "),
                 ({"command": 'grep -rnE "vitest|jest" package.json'}, "Searching the files"), ({"command": "cat a | pytest"}, "Running the tests"), ({"command": "false || npm test"}, "Running the tests")]
        said = json.loads(self.python(f"print(json.dumps([session.called('Bash', asked, '/tree')[0] for asked in {[c[0] for c in calls]!r}]))"))
        self.assertEqual([s.strip() for s in said], [c[1].strip() for c in calls])
        long = self.python("print(session.called('Bash', {'command': 'x' * 300}, '/tree')[0])").strip()
        self.assertEqual((len(long), long[-1]), (100, "\u2026"))

    def test_subagents_and_commands_at_work(self):
        for id in "abcd":
            self.write(self.step(300, f"t-{id}", "Agent", description=id), self.result(299, f"t-{id}", isAsync=True))
        self.agent("a", "Builder", self.step(8, "1", "Edit", file_path="a.ts"))
        self.agent("b", "Tester", self.step(50, "1", "Read", file_path="b.ts"), self.result(40, "1"))
        self.agent("c", "Ended", self.step(60, "1", "SubagentHandback", report="x"), self.result(60, "1"))
        self.agent("d", "Stopped", self.step(60, "1", command="sleep 9"))
        self.write(self.step(30, "s", "TaskStop", task_id="d"), self.result(30, "s"))
        now = self.live()
        self.assertEqual(now["line"], "Waiting for 2 subagents")
        self.assertEqual([(a["role"], a["on"], a["line"], self.ago(a["from"])) for a in now["agents"]],
                         [("Tester", "Sonnet", "Thinking, or writing its next step", 40), ("Builder", "Sonnet", "Editing a.ts", 8)])
        self.write(self.step(20, "w", command="npm run dev", run_in_background=True), self.result(20, "w", backgroundTaskId="bg"), self.over(7, "a"), self.over(5, "b"))
        now = self.live()
        self.assertEqual((now["line"], now["unsure"], now["agents"], [c["line"] for c in now["commands"]]), ("Waiting for npm run dev", True, [], ["Running npm run dev"]))
        self.write(self.over(3, "bg", "failed"))
        self.assertEqual((self.live()["line"], self.live()["commands"]), ("Thinking, or writing its next step", []))
        self.agent("a", "Builder", self.step(1, "2", "Read", file_path="c.ts"))  # it was sent another message
        self.assertEqual([a["line"] for a in self.live()["agents"]], ["Reading c.ts"])

    def test_a_subagent_it_waits_for(self):
        self.write(self.step(50, "t-a", "Agent", description="Review it"))
        self.agent("a", "Review it", self.step(5, "1", "Read", file_path="a"))
        now = self.live()
        self.assertEqual((now["line"], self.ago(now["from"]), now["unsure"]), ("Waiting for 1 subagent", 50, False))
        self.write(self.result(2, "t-a", status="completed"))
        self.assertEqual(self.live()["agents"], [])

    def test_the_newest_line_counts_also_of_a_subagent(self):
        self.write(self.step(480, "1", command="make"))
        self.assertEqual(self.ago(self.live()["newest"]), 480)
        self.agent("a", "x", self.step(10, "1", "Read", file_path="a"))
        self.assertEqual(self.ago(self.live()["newest"]), 10)

    def test_a_line_that_is_half_written_waits(self):
        self.write(self.step(30, "1", command="make"))
        half = json.dumps(self.result(5, "1"))
        said = self.python(f"""lines = []
for more in ({half[:40]!r}, {half[40:]!r}, "\\n"):
    open({str(self.folder / 's.jsonl')!r}, "a").write(more)
    lines.append(session.live("s")["line"])
print(json.dumps(lines))""")
        self.assertEqual(json.loads(said), ["Running make"] * 2 + ["Thinking, or writing its next step"])

    def test_after_a_pause_the_times_count_from_when_it_went_on(self):
        self.write(self.step(3000, "1", command="npm test"), self.step(3000, "2", command="ls"), {"type": "attachment", "timestamp": self.at(2999), "attachment": {"type": "hook_deferred_tool", "toolUseID": "1"}},
                   self.result(2998, "2", "A PreToolUse hook deferred this call, but", True))
        self.agent("a", "Cut off", self.step(3000, "1", command="make"))
        self.claim(60)
        now = self.live()
        self.assertEqual((now["line"], self.ago(now["from"]), self.ago(now["newest"]), now["agents"], now["again"]), ("Running the tests", 60, 60, [], True))
        self.assertEqual([s["how"] for s in now["steps"]], ["running", "cut"])
        self.write(self.result(20, "1"))
        self.assertEqual(self.live()["steps"][0]["took"], 40000)

    def test_a_step_that_was_cut_off_does_not_run(self):
        self.write(self.step(3000, "1", command="npm test"), self.step(2990, "w", command="make", run_in_background=True), self.result(2990, "w", backgroundTaskId="bg"))
        self.claim(60)
        self.write(self.said(59, "You were stopped", "user"))
        now = self.live()
        self.assertEqual((now["line"], now["commands"], [s["how"] for s in now["steps"]]), ("Thinking, or writing its next step", [], ["cut", "passed"]))

    def test_a_held_step_is_over_once_it_went_on_with_another(self):
        self.write(self.step(90, "1", command="npm test"), {"type": "attachment", "timestamp": self.at(80), "attachment": {"type": "hook_deferred_tool", "toolUseID": "1"}},
                   self.step(50, "2", command="make"), self.result(40, "2"))
        now = self.live()
        self.assertEqual((now["line"], [s["how"] for s in now["steps"]]), ("Thinking, or writing its next step", ["cut", "passed"]))

    def test_the_rest_of_an_answer_can_come_after_the_pause(self):
        later = self.step(88, "2", command="make")
        later["message"]["id"] = "m90"
        self.write(self.step(90, "1", command="npm test"), {"type": "attachment", "timestamp": self.at(89), "attachment": {"type": "hook_deferred_tool", "toolUseID": "1"}},
                   later, self.result(87, "2", "A PreToolUse hook deferred this call, but", True))
        self.claim(60)
        now = self.live()
        self.assertEqual((now["line"], [s["how"] for s in now["steps"]]), ("Running the tests", ["running", "cut"]))

    def test_a_subagent_that_is_sent_a_message_is_at_work_at_once(self):
        self.write(self.step(300, "t-a", "Agent", description="a"), self.result(299, "t-a", "Fork started", isAsync=False), self.over(50, "a"))
        self.agent("a", "Builder", self.step(60, "1", "SubagentHandback", report="x"), self.result(59, "1"))
        self.assertEqual(self.live()["agents"], [])
        self.write({"type": "user", "isMeta": True, "timestamp": self.at(20), "message": {"content": "The coordinator sent a message"}}, file="s/subagents/agent-a.jsonl")
        self.assertEqual([a["role"] for a in self.live()["agents"]], ["Builder"])

    def test_odd_commands_are_read_at_once(self):
        for text in ("x" + "\n" * 20000, "token=" + "\\" * 30000, "://" * 20000, "basic " * 10000, "<<E\n" * 3000, "-u (" * 5000, "-u (" * 5000 + ")" * 5000, "cookie " * 5000):
            took = self.python(f"import time; session.called('Bash', {{'command': {text!r}}}, '/t'); print(time.process_time())")  # not by the clock, as other tests run beside it
            self.assertLess(float(took), 5, text[:9])

    def test_its_report_is_the_end(self):
        self.write(self.step(5, "1", "StructuredOutput", status="done"))
        self.assertEqual(self.live()["line"], "Finishing")
        self.write(self.result(4, "1", "it does not fit", True))
        self.assertEqual(self.live()["line"], "Thinking, or writing its next step")

    def test_what_cannot_be_read(self):
        self.assertEqual(self.live()["state"], "starting")
        (self.folder / "s.jsonl").write_text('{"kind": "new"}\n[]\n"x"\n')
        self.assertEqual(self.live()["state"], "unread")
        self.write({"type": "assistant", "timestamp": "x"}, {"type": "user", "timestamp": self.at(9), "message": None}, self.step(5, "1", command=["odd"]))
        self.assertEqual(self.live()["steps"][0]["how"], "running")

    def test_it_is_forgotten_after_a_while(self):
        self.write(self.step(5, "1", command="make"))
        self.assertEqual(self.python("import time; session.FORGET = .1; session.live('s'); n = len(session.sessions); time.sleep(.5); print(n, len(session.sessions))").strip(), "1 0")

    def test_no_secret_gets_to_the_page_or_the_log(self):
        texts = [before + s for s in SECRETS for before in ("", "x" * 85 + " ", "echo a; ")]
        found = json.loads(self.python(f"print(json.dumps([[hide.hide(t), *session.called('Bash', {{'command': t}}, '/t'), *session.called('Bash', {{'command': 'x', 'description': t}}, '/t'), *session.called(t, {{}}, '/t')] for t in {texts!r}]))"))
        for text, hidden in zip(texts, found, strict=True):
            self.assertNotIn(SECRET[:6], "".join(hidden).replace("S3CR3T", "s3cr3t"), text)
        for n, secret in enumerate(SECRETS):
            self.write(self.said(50, secret), self.step(40, str(n), command=secret), self.result(30, str(n), secret))
            self.agent(f"a{n}", secret, self.step(5, "1", command=secret))
        url = self.serve()
        said = self.get(url, "/api/live?session=s")[1]
        self.assertIn("[hidden]", said)
        self.assertNotIn(SECRET[:6], said)

    def test_plain_words_stay(self):
        for text in ("git push -u origin feat", "python3 tests/test_autopilot.py Rules", "cat docs/the-task-description-of-it.md", "curl http://localhost:8787/a", "Add basic auth to the page", "cat docs/glossary-terms.md", "cd gltf-loader-main",
                     "ls sk-learn-examples hf_model_config.json", "npm_config_cache=x npm ci", "date -u +%H:%M:%S", "docker run -u 1000:1000 x", "x --max-tokens 4096",
                     "npx jest src/highlight_changes.test.js tests/test_weight_scaling2.py", "cat linuxapp-config.json task-ant-build", "diff -u <(git show HEAD:a.py) a.py", 'rg -n token "src/app"',
                     "cat src/token.py 'src/b.py'"):
            self.assertEqual(self.python(f"print(hide.hide({text!r}))").strip(), text)

    def test_only_the_page_gets_it_and_only_of_workers(self):
        self.write(self.step(5, "1", command="make"))
        self.write(self.step(5, "1", command="make"), file="mine.jsonl")
        url = self.serve()
        self.assertEqual(self.get(url, "/api/live?session=s")[0], 200)
        for id in ("mine", "", "*", "../p/s", "s/../s", "S"):
            self.assertEqual(self.get(url, f"/api/live?session={urllib.parse.quote(id)}")[0], 404, id)
        for site in ("cross-site", "same-site", "none", ""):
            self.assertEqual(self.get(url, "/api/live?session=s", **{"Sec-Fetch-Site": site})[0], 403, site)

    def test_an_error_says_nothing(self):
        copy = self.copy()
        file = copy / "page/session.py"
        file.write_text(file.read_text().replace("    claims = [c for", f"    raise ValueError('{SECRET}')\n    claims = [c for"))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([sys.executable, copy / "autopilot.py", "page", "--port", str(port)], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertIn("Autopilot is at", p.stdout.readline())
            code, said = self.get(f"http://localhost:{port}", "/api/live?session=s")
        finally:
            p.terminate()
            log = p.communicate()[1]
        self.assertEqual((code, said), (500, "This session can\u2019t be read now"))
        self.assertIn("ValueError", log)
        self.assertNotIn(SECRET, log)

    def test_the_command_opens_a_copy(self):
        self.write(self.step(5, "1", command="make"))
        run = json.loads(self.python("print(json.dumps(data.nights()[0]['tasks'][0]))"))
        self.assertEqual(run["command"], f"cd {self.root / 'one'} && claude --resume s --fork-session --permission-mode plan")
        self.tree.mkdir(parents=True)
        (self.dir / "settings.json").write_text('{"cleanupPeriodDays": 2}')
        run = json.loads(self.python("print(json.dumps(data.nights()[0]['tasks'][0]))"))
        self.assertTrue(run["command"].startswith(f"cd {self.tree} && "))
        self.assertAlmostEqual(run["kept"] / 1000, time.time() + 2 * 24 * 3600, delta=60)
        (self.folder / "s.jsonl").unlink()
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "result", "task": "t", "repo": "one", "session": "s", "status": "failed", "error": "x", "at": self.at(0)}) + "\n")
        run = json.loads(self.python("print(json.dumps(data.nights()[0]['tasks'][0]))"))
        self.assertEqual((run["session"], run["command"], run["kept"]), ("s", "", None))

    def test_the_policy_knows_the_pages_own_scripts(self):
        text = (ROOT / "page/index.html").read_text()
        own = [*re.findall(r"<script>(.*?)</script>", text, re.S), *re.findall(r'\son\w+="(.*?)"', text, re.S)]
        rule = re.search(r'Content-Security-Policy" content="(.*?)"', text)[1]
        hashes = {base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in own}
        self.assertEqual(set(re.findall(r"'sha256-(.*?)'", rule)), hashes)
        self.assertNotIn("'unsafe-inline'", re.search(r"script-src ([^;]*)", rule)[1])


class WholeSession(Made):
    """Everything that a worker wrote and ran."""

    def whole(self, agent="", after=0, session="s"):
        return json.loads(self.python(f"print(json.dumps(session.whole({session!r}, {agent!r}, {after})))"))

    def inside(self, n, whole=False, agent=""):
        return json.loads(self.python(f"print(json.dumps(session.step('s', {agent!r}, {n}, {whole})))"))

    def ends(self, ago, status, error=None, session="s", **more):
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "result", "task": "t", "repo": "one", "session": session, "status": status, "error": error, "at": self.at(ago), "branch": "b"} | more) + "\n")

    def test_what_shows_and_what_does_not(self):
        self.write(self.said(100, "<system-reminder>own</system-reminder>\nBuild it", "user"), self.said(99, "I build it."), {**self.said(98, "own", "user"), "isMeta": True},
                   {**self.said(97, "a summary", "user"), "isCompactSummary": True}, {"type": "a-new-kind", "timestamp": self.at(97)}, self.over(96, "x"),
                   {"type": "assistant", "timestamp": self.at(40), "thinkingDurationMs": 46000, "message": {"content": [{"type": "thinking", "thinking": ""}]}},
                   {"type": "assistant", "timestamp": self.at(39), "thinkingDurationMs": 29000, "message": {"content": [{"type": "thinking", "thinking": ""}]}},
                   self.step(30, "1", command="npm test"), self.result(20, "1", "bad", True), self.said(10, "More", "user"))
        said = self.whole()
        self.assertEqual([(i["n"], i["kind"], i.get("line") or i.get("text") or i.get("took")) for i in said["items"]],
                         [(0, "task", None), (1, "text", "I build it."), (2, "thought", 46000), (3, "step", "Running the tests"), (4, "task", None)])
        self.assertEqual((said["items"][3]["how"], said["items"][3]["took"], self.ago(said["items"][2]["at"])), ("failed", 10000, 86))
        self.assertEqual(self.inside(0)["parts"][0]["text"], "Build it")
        self.assertEqual([(p["name"], p["text"]) for p in self.inside(3)["parts"]], [("What was asked", "npm test"), ("What came back", "bad")])
        self.assertIsNone(self.inside(1))
        self.assertIsNone(self.inside(9))

    def test_only_what_is_new_is_given_and_what_ended_since(self):
        self.write(self.step(50, "0", command="ls"), self.result(49, "0"), self.step(30, "1", command="npm test"))
        first = self.whole()
        self.assertEqual([i["how"] for i in first["items"]], ["passed", "running"])
        self.write(self.result(5, "1"), self.step(4, "2", command="make"))
        then = self.whole(after=first["at"])
        self.assertEqual(([(i["n"], i["how"]) for i in then["changed"]], [(i["n"], i["how"]) for i in then["items"]], then["anew"]), ([(1, "passed")], [(2, "running")], False))
        last = self.whole(after=then["at"])
        self.assertEqual(([i["n"] for i in last["changed"]], last["items"]), ([2], []))
        self.assertTrue(self.whole(after=10**9)["anew"])

    def test_a_step_that_was_stopped_and_one_that_it_paused_at(self):
        self.write(self.step(50, "1", command="npm test"), {"type": "attachment", "timestamp": self.at(49), "attachment": {"type": "hook_deferred_tool", "toolUseID": "1"}})
        self.ends(48, "stopped")
        self.assertEqual(self.whole()["items"][0]["how"], "cut")
        self.ends(48, "paused", "the 5-hour limit is 86% used")
        said = self.whole()
        self.assertEqual((said["items"][0]["how"], said["breaks"][0]["on"], said["breaks"][0]["before"]), ("held", None, 1))
        self.claim(30)
        self.write(self.result(20, "1"), self.step(10, "2", command="make"))
        said = self.whole()
        self.assertEqual([(i["how"], i["took"]) for i in said["items"]], [("passed", 10000), ("running", None)])
        stood = said["breaks"]
        self.assertEqual((len(stood), stood[0]["how"], stood[0]["why"], self.ago(stood[0]["at"]), self.ago(stood[0]["on"]), stood[0]["before"]), (1, "paused", "the 5-hour limit is 86% used", 48, 30, 1))

    def test_a_paused_session_that_was_given_up_does_not_go_on(self):
        self.write(self.step(50, "1", command="npm test"), {"type": "attachment", "timestamp": self.at(49), "attachment": {"type": "hook_deferred_tool", "toolUseID": "1"}})
        self.ends(48, "paused", f"a ghp_{SECRET}")
        said = self.whole()
        self.assertEqual((said["items"][0]["how"], said["breaks"][0]["waits"], said["breaks"][0]["why"]), ("held", True, "a [hidden]"))
        self.claim(30, "r")
        said = self.whole()
        self.assertEqual((said["items"][0]["how"], said["breaks"][0]["waits"]), ("cut", False))

    def test_blank_space_is_read_at_once(self):
        took = self.python("import time; inside.back(' ' * 100_000 + chr(10) * 100_000, store.LOCAL / 'none', False); print(time.process_time())")
        self.assertLess(float(took), 3)

    def test_a_subagent_has_its_own_view(self):
        self.write(self.step(90, "t-a", "Agent", description="Builder", prompt="Build the sync"), self.result(89, "t-a", isAsync=True))
        self.agent("a", "Builder", self.said(80, "Build the sync", "user"), self.step(70, "1", "Edit", file_path="a.ts", old_string="x = 1", new_string="x = 2"), self.result(69, "1", "ok"))
        row = self.whole()["items"][0]["agent"]
        self.assertEqual((row["id"], row["role"], row["on"], row["steps"], row["how"]), ("a", "Builder", "Sonnet", 1, "working"))
        said = self.whole("a")
        self.assertEqual(([i["kind"] for i in said["items"]], said["steps"], said["all"], said["breaks"]), (["task", "step"], 1, 1, []))
        self.assertEqual([(p["name"], p["text"]) for p in self.inside(1, agent="a")["parts"]], [("Changed from", "x = 1"), ("To", "x = 2"), ("What came back", "ok")])
        self.write(self.over(5, "a"))
        self.assertEqual(self.whole()["items"][0]["agent"]["how"], "ended")
        self.assertEqual(self.python("print(session.whole('s', '../a', 0), session.step('s', 'b', 0, False))").strip(), "None None")

    def test_long_results(self):
        lines = "\n".join(f"line {n}" for n in range(252))
        folder = self.folder / "s/tool-results"
        folder.mkdir(parents=True)
        (folder / "b1.txt").write_text("whole\n" * 50_000)
        (self.dir / "private.txt").write_text("not yours")
        (folder / "b2.txt").symlink_to(self.dir / "private.txt")

        def kept(name, end="end"):
            return f"<persisted-output>\nOutput too large (1MB). Full output saved to: {folder}/{name}\n\nPreview (first 2KB):\n{'p' * 300}{end}\n...\n</persisted-output>"
        image = self.result(1, "5")
        image["message"]["content"][0]["content"] = [{"type": "text", "text": "a"}, {"type": "image", "source": {}}]
        results = [lines, kept("b1.txt"), kept("b2.txt"), kept("gone.txt", "ghp_abc"), "x" * 300_000]
        for n, text in enumerate(results):
            self.write(self.step(9, str(n), command="x"), self.result(8, str(n), text))
        self.write(self.step(9, "5", command="x"), image)
        part = self.inside(0)["parts"][1]
        self.assertEqual((part["text"].count("\n"), part["lines"], part["more"]), (39, 212, True))
        part = self.inside(0, True)["parts"][1]
        self.assertEqual((part["text"], part["more"], part["cut"]), (lines, False, False))
        part = self.inside(1, True)["parts"][1]
        self.assertEqual((part["text"][:6], len(part["text"]) <= 200_000, len(part["text"]) > 190_000, part["cut"]), ("whole\n", True, True, True))
        for n in (2, 3):  # a link, and one that is gone: what Claude Code showed of it, without its end
            self.assertEqual(self.inside(n, True)["parts"][1]["text"], "p" * (103 if n == 2 else 107))
        part = self.inside(4)["parts"][1]
        self.assertEqual((len(part["text"]), part["lines"], part["more"]), (8000, 0, True))
        said = json.loads(self.python("print(json.dumps(inside.part('', ('x' * 300 + chr(10)) * 50, False)))"))
        self.assertEqual((said["lines"], said["more"]), (0, True))
        self.assertIn("[An image", self.inside(5)["parts"][1]["text"])

    def test_no_secret_is_in_a_step_or_a_text(self):
        texts = [before + s for s in SECRETS for before in ("", "echo a; ")]
        cut = [f"{'a' * 300} sk-ant-api03-{SECRET}"[:-4] + f"\n\n... [999 characters truncated] ...\n\n{SECRET}{'b' * 300} c", f"a{' b' * 300}\n... [9 characters truncated] ...\n{'c' * 400}{SECRET}\n-----END RSA PRIVATE KEY-----\nd",
               f"a\n... [9 characters truncated] ...\nlast\n-----BEGIN RSA PRIVATE KEY-----\n{(SECRET * 5 + chr(10)) * 25}-----END RSA PRIVATE KEY-----\nd",
               f"a\n... [9 characters truncated] ...\n{'c' * 90}\n-----END RSA PRIVATE KEY-----\n-----BEGIN RSA PRIVATE KEY-----\n{(SECRET * 5 + chr(10)) * 25}-----END RSA PRIVATE KEY-----\nd",
               f"a\n... [9 characters truncated] ...\nDB_PASSWORD='{'long words ' * 30}{SECRET}'\nd", f"a\n... [9 characters truncated] ...\n{'b ' * 300}https://me:{SECRET}\n... [9 characters truncated] ...\nc",
               "a\n" * 39 + f"token = '{SECRET}'", "a" * 7990 + f" ghp_{SECRET}", "a " * 99_996 + f"ghp_{SECRET}", "a " * 129_990 + f"ghp_{SECRET}{'1' * 50}"]
        (self.dir / "texts.json").write_text(json.dumps(texts + cut))  # too long for a command on Linux
        found = self.python(f"""for t in json.load(open({str(self.dir / 'texts.json')!r})):
    for whole in (False, True):
        print(json.dumps([inside.back(t, store.LOCAL / 'none', whole)] + [inside.part(n, x, whole) for tool, given in (('Bash', {{'command': t}}), ('Write', {{'content': t}}), ('Other', {{'a': t, 'b': [t]}})) for n, x in inside.asked(tool, given) if 'characters truncated' not in t]))""")
        for line in found.replace("S3CR3T", "s3cr3t").splitlines():
            self.assertFalse(SECRET[:6] in line and line[max(0, line.index(SECRET[:6]) - 90):][:200])
        self.write(self.said(9, f"The key is ghp_{SECRET}"), self.step(8, "1", command="x"), self.result(7, "1", f"ghp_{SECRET}"))
        url = self.serve()
        said = self.get(url, "/api/session?id=s")[1] + self.get(url, "/api/step?id=s&n=1&all=1")[1]
        self.assertEqual(said.count("[hidden]"), 2)
        self.assertNotIn(SECRET[:6], said)

    def test_only_the_page_gets_it_and_only_of_workers(self):
        self.write(self.step(5, "1", command="make"))
        self.write(self.step(5, "1", command="make"), file="mine.jsonl")
        self.agent("a", "x", self.step(5, "1", command="make"))
        url = self.serve()
        for path in ("/api/session?", "/api/step?n=0&"):
            self.assertEqual(self.get(url, f"{path}id=s")[0], 200)
            self.assertEqual(self.get(url, f"{path}id=s&agent=a")[0], 200)
            for asked in ("id=mine", "id=", "id=*", "id=../p/s", "id=s&agent=../agent-a", "id=s&agent=*", "id=s/subagents/agent-a"):
                self.assertEqual(self.get(url, path + asked), (404, "No worker has this session or subagent"), asked)
            for site in ("cross-site", "same-site", "none", ""):
                self.assertEqual(self.get(url, f"{path}id=s", **{"Sec-Fetch-Site": site})[0], 403, site)
        for n in ("", "-1", "x", "99", "\u0663"):
            self.assertEqual(self.get(url, f"/api/step?id=s&n={urllib.parse.quote(n)}")[0], 404, n)

    def test_what_cannot_be_read(self):
        self.ends(1, "failed")
        self.assertEqual(self.whole()["state"], "gone")
        (self.folder / "s.jsonl").write_text("")
        self.assertEqual(self.whole()["state"], "unread")
        (self.folder / "s.jsonl").write_text('{"kind": "new"}\n[]\n')
        self.assertEqual(self.whole()["state"], "unread")
        (self.folder / "s.jsonl").unlink()
        self.claim(0)
        self.assertEqual(self.whole()["state"], "starting")
        (self.folder / "s.jsonl").write_text("")
        self.assertEqual(self.whole()["state"], "starting")

    def test_a_large_session_opens_within_a_second(self):
        for n in range(2000):
            self.write(self.step(3000 - n, str(n), command=f"make part-{n}"), self.result(2999 - n, str(n), "some words " * 2300))
        file = self.folder / "s.jsonl"
        self.assertGreater(file.stat().st_size, 50_000_000)
        more = json.dumps(self.step(1, "new", command="ls")) + "\n"
        took, again, read, steps = json.loads(self.python(f"""import time, transcript
begin = time.process_time(); first = session.whole('s', '', 0); took = time.process_time() - begin
open({str(file)!r}, 'a').write({more!r})
lines, new = [], transcript.Reader.new
def count(self, path, *more):
    found = new(self, path, *more); lines.append(len(found[0])); return found
transcript.Reader.new = count
begin = time.process_time(); then = session.whole('s', '', first['at']); again = time.process_time() - begin
print(json.dumps([took, again, sum(lines), [len(first['items']), len(then['items'])]]))"""))
        self.assertEqual((read, steps), (1, [2000, 1]))
        self.assertLess(took, 1)
        self.assertLess(again, 0.2)


@unittest.skipUnless(find_browser(), "needs a browser")
class SessionPage(Made):
    """The same in a browser. Its worker really runs, as a stand-in."""

    def setUp(self):
        super().setUp()
        (self.home / "ledger.jsonl").unlink()
        self.add("one-t")
        worker = self.start("run", "one-t", FAKE="wait")
        self.addCleanup(worker.communicate)
        self.addCleanup((self.home / "finish").touch)
        self.wait_for("working")
        self.session = self.ledger("claim")[0]["session"]
        self.now = time.time() + 1

    def open(self):
        url = self.serve()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        browser = Browser(find_browser(), folder.name)
        self.addCleanup(browser.close)
        tab = browser.ask("Target.attachToTarget", targetId=browser.ask("Target.createTarget", patience=60, url="about:blank")["targetId"], flatten=True)["sessionId"]
        browser.ask("Page.enable", tab)
        browser.ask("Emulation.setFocusEmulationEnabled", tab, enabled=True)
        browser.ask("Page.navigate", tab, url=f"{url}/queue/one-t")

        def run(code):
            return browser.ask("Runtime.evaluate", tab, expression=code, returnByValue=True, awaitPromise=True)["result"].get("value")

        def wait(code):
            end = time.time() + PATIENCE
            while not (said := run(code)):
                self.assertLess(time.time(), end, f"{code} never came: {run('document.body.innerText')}")
                time.sleep(0.1)
            return said
        return run, wait

    def test_the_panel_follows_and_keeps_what_is_selected(self):
        file = f"{self.session}.jsonl"
        self.write(self.step(0, "1", command="npm test"), file=file)
        run, wait = self.open()
        wait("document.querySelector('.now-panel .big')?.textContent === 'Running the tests'")
        run("window.panel = document.querySelector('.now-panel'); getSelection().selectAllChildren(panel.querySelector('.step .under')); window.row = panel.querySelector('.step'); 0")
        self.now = time.time()
        self.write(self.result(0, "1"), self.step(0, "2", "Read", file_path="a.ts"), file=file)
        wait("document.querySelector('.now-panel .big').textContent === 'Reading a.ts'")
        run("document.dispatchEvent(new Event('visibilitychange', {bubbles: true}))")
        wait("panel.querySelectorAll('.step').length === 2")
        self.assertEqual(run("[panel === document.querySelector('.now-panel'), row === panel.querySelector('.step'), getSelection().toString(), panel.querySelectorAll('.step').length]"), [True, True, "npm test", 2])
        self.assertTrue(run("document.querySelector('#side').textContent.includes('--fork-session')"))
        self.assertEqual(run("Object.values({...localStorage, ...sessionStorage}).some(v => v.includes('npm test'))"), False)

    def test_what_it_used_and_where_the_time_went(self):
        file = f"{self.session}.jsonl"
        self.write(self.step(120, "1", command="npm test"), self.result(30, "1", failed=True), self.step(20, "2", "Read", file_path="a.ts"), file=file)
        measured, until = self.home / f"samples/{self.session}.jsonl", time.time() + PATIENCE
        while not measured.is_file():
            self.assertLess(time.time(), until, "the worker never measured itself")
            time.sleep(0.05)
        ledger = self.home / "ledger.jsonl"  # as if its worker had worked for 5 minutes
        ledger.write_text("".join(json.dumps(e | {"at": self.at(300)} if e["type"] == "claim" else e) + "\n" for e in map(json.loads, ledger.read_text().splitlines())))
        claim = {"type": "claim", "run": "2026-12-30", "branch": "b", "pid": 1, "task": "t", "repo": "one", "version": "v", "session": "s", "at": self.at(9000)}
        end = {"type": "result", "task": "t", "repo": "one", "session": "s", "status": "done", "at": self.at(8000), "branch": "b"}
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write("".join(json.dumps(e) + "\n" for e in (claim, end)))
        self.write(self.step(8900, "1", command="make"), self.result(8800, "1"), file="s.jsonl")
        run, wait = self.open()
        wait("!!document.querySelector('.so-far .split i')")
        self.assertRegex(run("document.querySelector('.so-far').textContent"), "Where the time went.*Tests and builds.*CPU · now .*Memory · now .*Most of it: ")
        run("document.querySelector('#now-used').click()")
        wait("!!document.querySelector('[data-row=CPU]')")
        self.assertEqual(run("[...document.querySelectorAll('#main dt')].map(e => e.textContent)"), ["Worked", "Cost", "Tokens", "Peak memory", "Longest quiet"])
        self.assertIn("npm test", run("document.querySelector('#commands tbody').textContent"))
        run("const lane = document.querySelector('[data-row=Worker]'); lane.focus(); lane.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true, cancelable: true}))")
        wait("/Worker: [A-Z].* for .*, from /.test(document.querySelector('#over-time [aria-live]').textContent)")
        run("history.pushState({}, '', '/used/s'); dispatchEvent(new PopStateEvent('popstate'))")
        wait("document.querySelector('#over-time')?.textContent.includes('CPU and memory were not measured for this run.')")
        self.assertEqual(run("[...document.querySelectorAll('[data-row]')].map(e => e.dataset.row)"), ["Worker"])

    def test_nothing_in_it_can_run(self):
        bad = "<script>window.ran=1</script><img src=x onerror=window.ran=1>"
        file = f"{self.session}.jsonl"
        self.write(self.step(0, "1", bad, command="x"), self.result(0, "1", bad), self.step(0, "2", command=f"echo \x1b[31mred {bad} \u202egpj.exe"), file=file)
        self.write(self.step(0, "1", command=bad), file=f"{self.session}/subagents/agent-a.jsonl")
        (self.folder / f"{self.session}/subagents/agent-a.meta.json").write_text(json.dumps({"description": bad, "model": bad}))
        run, wait = self.open()
        text = wait("document.querySelector('.now-panel .step') && document.querySelector('.now-panel').textContent")
        self.assertIn("echo red <script>window.ran=1</script>", text)
        self.assertIn("[U+202E]gpj", text)
        self.assertNotIn("\x1b", text)
        self.assertEqual(run("document.querySelectorAll('.now-panel script, .now-panel img').length"), 0)
        run("const s = document.createElement('script'); s.textContent = 'window.ran = 2'; document.body.append(s); document.body.insertAdjacentHTML('beforeend', '<img src=x onerror=\"window.ran=3\">')")
        time.sleep(0.5)
        self.assertIsNone(run("window.ran ?? null"))
        run("document.body.insertAdjacentHTML('beforeend', '<div class=meter><i id=m style=\"width:40%\"></i></div>')")
        self.assertEqual(run("[$m = document.getElementById('m'), $m.style.width, getComputedStyle($m).backgroundColor !== 'rgba(0, 0, 0, 0)'].slice(1)"), ["40%", True])

    def whole(self):
        """Opens the full view of the running worker."""
        run, wait = self.open()
        wait("!!document.querySelector('#now-whole')")
        run("document.querySelector('#now-whole').click()")
        wait("!!document.querySelector('#log .entry')")
        return run, wait

    def test_the_whole_session_follows_and_keeps_what_is_unfolded(self):
        file = f"{self.session}.jsonl"
        self.write(*(part for n in range(30) for part in (self.step(0, f"r{n}", "Read", file_path=f"{n}.ts"), self.result(0, f"r{n}", "x"))), self.step(0, "t", command="npm test"), file=file)
        run, wait = self.whole()
        wait("document.querySelector('#log').getBoundingClientRect().bottom <= innerHeight")  # a running one opens at its end
        run("window.row = [...document.querySelectorAll('#log details')].at(-1); row.firstChild.click()")
        wait("row.querySelector('pre')?.textContent === 'npm test' && row.textContent.includes('shows when it ends')")
        run("scrollTo(0, 0); getSelection().selectAllChildren(document.querySelector('#main .stack .soft')); window.meta = getSelection().toString()")
        run("document.dispatchEvent(new Event('visibilitychange', {bubbles: true}))")
        self.assertTrue(run("meta.includes('31 steps') && getSelection().toString() === meta"))
        run("getSelection().selectAllChildren(row.querySelector('pre')); window.was = scrollY")
        self.now = time.time()
        self.write(self.result(0, "t", "all fine"), self.step(0, "u", command="make"), file=file)
        wait("row.textContent.includes('all fine')")
        self.assertEqual(run("[row.isConnected, row.open, row.querySelector('.chip').hidden, getSelection().toString(), scrollY === was, document.querySelector('#news').textContent]"), [True, True, True, "npm test", True, "1 new step"])
        run("document.querySelector('#news').click()")
        wait("document.querySelector('#news').hidden")
        self.assertEqual(run("[document.querySelector('#news').hidden, document.querySelector('#log').getBoundingClientRect().bottom <= innerHeight]"), [True, True])
        self.write(self.step(0, "v", command="make"), self.step(0, "w", command="make"), file=file)
        wait("document.querySelectorAll('#log .entry').length === 34")
        self.assertEqual(run("[document.querySelector('#news').hidden, document.querySelector('#log').getBoundingClientRect().bottom <= innerHeight + 1]"), [True, True])  # at the end, so it follows
        self.assertEqual(run("Object.values({...localStorage, ...sessionStorage}).some(v => v.includes('npm test') || v.includes('all fine'))"), False)

    def test_by_keyboard_through_the_session_and_back(self):
        self.write(self.said(0, "Build it", "user"), self.said(0, "I **build** it, see https://example.com"), self.step(0, "t-a", "Agent", description="Builder", prompt="x"), self.result(0, "t-a", isAsync=True),
                   self.step(0, "1", "<img src=x onerror=window.ran=1>", command="<script>window.ran=1</script>"), self.result(0, "1", "\n".join(f"<b>{n}</b>" for n in range(50))), file=f"{self.session}.jsonl")
        self.write(self.step(0, "1", "Read", file_path="a.ts"), file=f"{self.session}/subagents/agent-a.jsonl")
        (self.folder / f"{self.session}/subagents/agent-a.meta.json").write_text(json.dumps({"description": "Builder", "model": "sonnet", "toolUseId": "t-a"}))
        run, wait = self.whole()
        self.assertEqual(run("[document.querySelectorAll('#log .wrote a').length, document.querySelector('#log .wrote .text').textContent]"), [0, "I **build** it, see https://example.com"])
        run("window.key = k => document.body.dispatchEvent(new KeyboardEvent('keydown', {key: k, bubbles: true, cancelable: true})); window.row = [...document.querySelectorAll('#log details')].at(-1); row.firstChild.click()")
        wait("row.querySelector('button')?.textContent === 'Show the other 10 lines'")
        run("row.querySelector('button').click()")
        wait("row.querySelectorAll('pre')[1].textContent.endsWith('<b>49</b>')")
        self.assertEqual(run("[row.querySelectorAll('pre b, pre script, img').length, window.ran ?? null, document.activeElement === row.querySelectorAll('pre')[1]]"), [0, None, True])
        run("document.querySelector('#only').click()")
        wait("document.querySelector('#only').getAttribute('aria-pressed') === 'true'")
        self.assertEqual(run("[...document.querySelectorAll('#log [data-log] > *')].filter(e => e.getClientRects().length).map(e => e.className)"), ["entry wrote"])
        run("document.querySelector('#every').click(); key('ArrowRight')")
        wait("location.pathname.endsWith('/a') && document.querySelector('#title').textContent === 'Builder' && !!document.querySelector('#log .entry')")
        run("key('Escape')")
        wait("location.pathname.split('/').length === 3 && document.activeElement.id === 'agent-a'")
        self.assertTrue(run("document.querySelectorAll('#log details')[1].open"))  # as it was left
        run("key('Escape')")
        wait("location.pathname === '/queue/one-t'")

    def test_from_a_night_and_back_with_a_pause_and_a_retry(self):
        old = [{"type": "claim", "run": "2026-12-30", "branch": "b", "pid": 1, "task": "t", "repo": "one", "version": "v", "session": s, "at": self.at(ago)} for s, ago in (("s", 9000), ("s", 7000), ("r", 5000), ("gone", 4000), ("odd", 3000))]
        ends = [{"type": "result", "task": "t", "repo": "one", "session": c["session"], "status": "paused" if n == 0 else "failed", "error": "the 5-hour limit is 86% used", "at": self.at(ago), "branch": "b"} for n, (c, ago) in enumerate(zip(old, (8000, 6000, 4500, 3500, 2500), strict=True))]
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write("".join(json.dumps(e) + "\n" for pair in zip(old, ends, strict=True) for e in pair))
        self.write(*(part for n in range(210) for part in (self.step(8900 - n, f"r{n}", "Read", file_path=f"{n}.ts"), self.result(8900 - n, f"r{n}", "x"))), self.step(6900, "2", command="make"))
        self.write(self.step(4900, "1", command="make"), file="r.jsonl")
        (self.folder / "odd.jsonl").write_text('{"type": "new"}\n')
        run, wait = self.open()
        wait("!!document.querySelector('#side-queue')")
        run("history.pushState({}, '', '/nights/2026-12-30/2'); dispatchEvent(new PopStateEvent('popstate'))")
        wait("!!document.querySelector('#whole-s')")
        run("document.querySelector('#whole-s').click()")
        wait("!!document.querySelector('#log .entry')")
        self.assertEqual(run("[scrollY, document.querySelectorAll('#log .entry').length, document.querySelector('#earlier').textContent]"), [0, 200, "Show the 11 steps before these"])
        self.assertRegex(run("document.querySelector('#log .still').textContent"), r"^Paused at .*, because the 5-hour limit is 86% used\. It went on at [^.]*\.$")
        self.assertEqual(run("[document.querySelector('#log .still').nextSibling.textContent.includes('didn\u2019t finish'), document.querySelectorAll('#side [id^=other-]').length, document.querySelector('#menu [aria-current=page]').id]"), [True, 3, "menu-nights"])
        run("window.first = document.querySelector('#log .entry'); window.top0 = first.getBoundingClientRect().top; document.querySelector('#earlier').click()")
        wait("document.querySelector('#earlier').hidden")
        self.assertEqual(run("[document.querySelectorAll('#log .entry').length, document.querySelector('#earlier').hidden, Math.abs(first.getBoundingClientRect().top - top0) < 60]"), [211, True, True])
        for other, words in (("gone", "This session is gone"), ("odd", "This session can\u2019t be read")):
            run(f"document.querySelector('#other-{other}').click()")
            wait(f"document.querySelector('#title').textContent === {words!r}")
            self.assertTrue(run("!!document.querySelector('#menu').children.length"))
            run("history.back()")
            wait("!!document.querySelector('#log .entry')")
        run("document.querySelector('#close').click()")
        wait("location.pathname === '/nights/2026-12-30/2' && document.querySelector('#title').textContent !== ''")
