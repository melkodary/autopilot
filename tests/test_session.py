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

from base import Base, PATHS, ROOT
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
           f"(x --token {SECRET})", f"gh secret set FOO --repo=a/b --body {SECRET}", f"cookie={SECRET}", f"sort -u a; curl -u me:{SECRET} x"]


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
        code = f"import sys, json; sys.path[:0] = {PATHS}; import session, hide, data, store\n{code}"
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
        said = self.get(url, "/live?session=s")[1]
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
        self.assertEqual(self.get(url, "/live?session=s")[0], 200)
        for id in ("mine", "", "*", "../p/s", "s/../s", "S"):
            self.assertEqual(self.get(url, f"/live?session={urllib.parse.quote(id)}")[0], 404, id)
        for site in ("cross-site", "same-site", "none", ""):
            self.assertEqual(self.get(url, "/live?session=s", **{"Sec-Fetch-Site": site})[0], 403, site)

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
            code, said = self.get(f"http://localhost:{port}", "/live?session=s")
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
        text = (ROOT / "page/page.html").read_text()
        own = [*re.findall(r"<script>(.*?)</script>", text, re.S), *re.findall(r'\son\w+="(.*?)"', text, re.S)]
        rule = re.search(r'Content-Security-Policy" content="(.*?)"', text)[1]
        hashes = {base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in own}
        self.assertEqual(set(re.findall(r"'sha256-(.*?)'", rule)), hashes)
        self.assertNotIn("'unsafe-inline'", re.search(r"script-src ([^;]*)", rule)[1])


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
        tab = browser.ask("Target.attachToTarget", targetId=browser.ask("Target.createTarget", url="about:blank")["targetId"], flatten=True)["sessionId"]
        browser.ask("Page.enable", tab)
        browser.ask("Emulation.setFocusEmulationEnabled", tab, enabled=True)
        browser.ask("Page.navigate", tab, url=f"{url}/#queue/one-t")

        def run(code):
            return browser.ask("Runtime.evaluate", tab, expression=code, returnByValue=True, awaitPromise=True)["result"].get("value")

        def wait(code):
            end = time.time() + 20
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
        run("window.panel = document.querySelector('.now-panel'); getSelection().selectAllChildren(panel.querySelector('.step .under')); window.row = panel.querySelector('.step')")
        self.now = time.time()
        self.write(self.result(0, "1"), self.step(0, "2", "Read", file_path="a.ts"), file=file)
        wait("document.querySelector('.now-panel .big').textContent === 'Reading a.ts'")
        run("import('/data.js').then(d => d.load())")
        self.assertEqual(run("[panel === document.querySelector('.now-panel'), row === panel.querySelector('.step'), getSelection().toString(), panel.querySelectorAll('.step').length]"), [True, True, "npm test", 2])
        self.assertTrue(run("document.querySelector('#side').textContent.includes('--fork-session')"))
        self.assertEqual(run("Object.values({...localStorage, ...sessionStorage}).some(v => v.includes('npm test'))"), False)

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

