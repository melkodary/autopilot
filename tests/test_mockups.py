"""The mockups in a task's PR: finding and reading them, and keeping what they run away from the page."""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

from base import Base, PATHS, PATIENCE
from shots import Browser, find_browser

PR = "https://github.com/o/one/pull/1"
# What a mockup must not manage. Each says what came of it, and it goes on telling the page around it, if there is one.
ATTACK = """<!doctype html><meta charset=utf-8><title>x</title><p id=p>\u00e9</p><script>
window.attack = async base => {
  const tried = {}, attempt = async (name, what) => { try { tried[name] = await what() } catch (err) { tried[name] = 'refused' } }
  const json = {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({on: false, task: 't'})}
  await attempt('reads', async () => (await fetch(base + '/api/queue')).status)
  await attempt('posts', async () => (await fetch(base + '/api/remove', json)).status)
  await attempt('posts blindly', async () => (await fetch(base + '/api/remove', {method: 'POST', mode: 'no-cors', body: json.body})).type)
  await attempt('loads', () => new Promise((done, no) => { const i = new Image(); i.onload = () => done('loaded'); i.onerror = no; i.src = base + '/icon.svg' }))
  await attempt('storage', () => { localStorage.theme = 'x'; return 'stored' })
  return tried
}
</script>"""
TELL = """<script>
attack('BASE').then(tried => {
  try { parent.document.title = 'mine'; tried.parent = 'reached' } catch { tried.parent = 'refused' }
  if (top !== self) try { top.location.href = 'about:blank#gone' } catch {}
  tried.opens = window.open('BASE/') ? 'opened' : 'refused'
  window.tried = tried
  setInterval(() => parent.postMessage(tried, '*'), 50)
})
</script>"""
REFUSED = {"reads": "refused", "posts": "refused", "posts blindly": "refused", "loads": "refused", "storage": "refused"}


class Mockups(Base):
    def setUp(self):
        super().setUp()
        self.remote("one")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = f"http://localhost:{self.port}"

    def finish(self, files, **said):
        """A task whose PR changes these files."""
        (self.home / "files").write_text(json.dumps(files))
        self.add("t")
        self.branch = self.work(PR=PR, **said)["branch"]
        self.git("one", "push", "-q", "origin", self.branch)
        self.prs({PR: [self.branch, "OPEN"]})

    def serve(self):
        p = self.start("page", "--port", str(self.port))
        self.addCleanup(p.communicate)
        self.addCleanup(p.terminate)
        self.assertIn("Autopilot is at", p.stdout.readline())

    def get(self, path):
        try:
            with urllib.request.urlopen(self.url + path) as r:
                return r.status, r.read().decode(), r.headers
        except urllib.error.HTTPError as err:
            err.close()
            return err.code, "", err.headers

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import mockups, store; c = store.load_config(); print(json.dumps({code}))"
        return json.loads(subprocess.check_output([sys.executable, "-c", code], env=self.env, text=True))

    def test_it_finds_those_the_pr_adds_or_changes(self):
        (self.root / "one/docs/mockups").mkdir()
        for name in ("old", "gone", "same"):
            (self.root / f"one/docs/mockups/{name}.html").write_text(name)
        self.commit("one")
        self.git("one", "push", "-q", "origin", "main")
        self.finish({"docs/mockups/old.html": "changed", "mockups/deep/new.html": "new", "docs/mockups/x.css": "x", "docs/page.html": "x", "docs/my-mockups/y.html": "y"})
        tree = self.root / "one/.claude/worktrees" / self.branch.removeprefix("worktree-")
        for args in (["rm", "-q", "docs/mockups/gone.html"], ["commit", "-qm", "gone"], ["push", "-q", "origin", self.branch]):
            subprocess.run(["git", *args], cwd=tree, env=self.env, check=True)
        listed = self.ui("mockups.of(c, 't', '1')")
        self.assertEqual([m["path"] for m in listed], ["docs/mockups/old.html", "mockups/deep/new.html"])
        self.assertEqual([self.ui(f"mockups.read(c, 't', '1', {m['blob']!r})") for m in listed], ["changed", "new"])
        self.assertEqual(self.git("one", "status", "--porcelain", "--untracked-files=no"), "")
        same = self.git("one", "rev-parse", "main:docs/mockups/same.html")
        for blob in (same, "main:docs/a.md", "--help", ""):  # only what the PR has can be read
            self.assertIsNone(self.ui(f"mockups.read(c, 't', '1', {blob!r})"), blob)
        self.assertEqual(self.ui("mockups.of(c, 'nope', '1')"), [])
        self.prs({})
        self.assertIsNone(self.ui("mockups.of(c, 't', '1')"))  # it can't be read, which isn't the same as none

    def test_it_still_opens_without_the_branch(self):
        """Such as after a merge, and on a Mac that never had the commit."""
        self.finish({"docs/mockups/x.html": "<p>caf\u00e9</p>"})
        blob = self.ui("mockups.of(c, 't', '1')")[0]["blob"]
        shutil.rmtree(self.root / "one")
        self.repo("one")
        self.git("one", "remote", "add", "origin", str(self.dir / "one.git"))
        self.assertEqual(self.ui(f"mockups.read(c, 't', '1', {blob!r})"), "<p>caf\u00e9</p>")

    def test_an_earlier_run_keeps_its_own_pr(self):
        self.finish({"docs/mockups/x.html": "first"}, fake="partial")
        first = self.git("one", "rev-parse", self.branch)
        self.git("one", "push", "-q", "origin", f"{first}:refs/heads/earlier")
        result = self.ledger()[-1]
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps(result | {"status": "done", "pr": PR[:-1] + "12"}) + "\n")
        self.prs({PR: ["earlier", "OPEN"], PR[:-1] + "12": ["main", "OPEN"]})
        self.assertEqual([len(self.ui(f"mockups.of(c, 't', {n!r})")) for n in ("1", "12", "2", "")], [1, 0, 0, 0])

    def test_odd_names_and_bytes_do_no_harm(self):
        self.finish({"docs/mockups/x.html": "x"})
        said = "added\tb1\tdocs/mockups/a\u2028b.html\nadded\tb2\tdocs/mockups/c.html"
        self.assertEqual(self.ui(f"[setattr(mockups.shell, 'gh', lambda *a: (0, {said!r})), len(mockups.of(c, 't', '1'))][1]"), 2)
        self.assertEqual(self.ui("mockups.shell.run('printf', r'caf\\351')"), [0, "caf\ufffd"])

    def test_it_is_served_in_a_sandbox(self):
        self.finish({"docs/mockups/x.html": "<p>x</p>"})
        self.serve()
        listed = json.loads(self.get("/api/mockups?task=t&pr=1")[1])
        code, text, headers = self.get(f"/api/mockup?task=t&pr=1&blob={listed[0]['blob']}")
        self.assertEqual((code, text), (200, "<p>x</p>"))
        rules = headers["Content-Security-Policy"]
        self.assertIn("sandbox allow-scripts;", rules)
        self.assertNotIn("allow-same-origin", rules)
        self.assertIn("frame-ancestors 'self'", rules)  # the page shows it in a frame, and no other site may
        self.assertEqual(headers.get_all("X-Frame-Options"), ["SAMEORIGIN"])
        self.assertEqual(self.get("/")[2]["X-Frame-Options"], "DENY")
        self.assertEqual(self.get("/api/mockup?task=t&pr=1&blob=nope")[0], 404)
        # What a browser sends for a page in a sandbox: when its frame goes somewhere by itself, and when it posts.
        for path, code in (("/api/check?task=t", 403), ("/api/queue", 403), ("/", 200)):
            request = urllib.request.Request(self.url + path, headers={"Sec-Fetch-Site": "cross-site"})
            try:
                with urllib.request.urlopen(request) as r:
                    self.assertEqual(r.status, code, path)
            except urllib.error.HTTPError as err:
                err.close()
                self.assertEqual(err.code, code, path)
        request = urllib.request.Request(f"{self.url}/api/remove", b'{"task": "t"}', {"Content-Type": "application/json", "Origin": "null"})
        with self.assertRaises(urllib.error.HTTPError) as refused:
            urllib.request.urlopen(request)
        self.assertEqual(refused.exception.code, 403)
        refused.exception.close()

    @unittest.skipUnless(find_browser(), "needs a browser")
    def test_a_hostile_mockup_gets_nowhere(self):
        self.finish({"docs/mockups/x.html": ATTACK + TELL.replace("BASE", self.url),
                     "docs/mockups/y.html": f"<script>location.href = '{self.url}/api/check?task=t'</script>"})
        (self.home / "seen.json").unlink(missing_ok=True)
        self.add("keep")
        self.serve()
        blob = json.loads(self.get("/api/mockups?task=t&pr=1")[1])[0]["blob"]
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        browser = Browser(find_browser(), folder.name)
        self.addCleanup(browser.close)

        def open_tab(url):
            tab = browser.ask("Target.attachToTarget", targetId=browser.ask("Target.createTarget", url="about:blank")["targetId"], flatten=True)["sessionId"]
            browser.ask("Page.enable", tab)
            browser.ask("Emulation.setFocusEmulationEnabled", tab, enabled=True)
            browser.ask("Page.addScriptToEvaluateOnNewDocument", tab, source="addEventListener('message', e => { window.told = e.data })")
            browser.ask("Page.navigate", tab, url=url)

            def run(code):
                return browser.ask("Runtime.evaluate", tab, expression=code, returnByValue=True, awaitPromise=True)["result"].get("value")

            def wait(code):
                end = time.time() + PATIENCE
                while not (said := run(code)):
                    self.assertLess(time.time(), end, f"{code} never came")
                    time.sleep(0.05)
                return said
            return run, wait

        run, wait = open_tab(f"{self.url}/mockup/t/1/2")  # goes to one of the page's addresses by itself
        wait("!!document.getElementById('mockup')")
        time.sleep(2)
        self.assertFalse((self.home / "seen.json").exists())
        run, wait = open_tab(f"{self.url}/mockup/t/1/1")
        self.assertEqual(wait("window.told"), REFUSED | {"parent": "refused", "opens": "refused"})
        self.assertEqual(run("location.href"), f"{self.url}/mockup/t/1/1")
        self.assertNotEqual(run("document.title"), "mine")
        self.assertEqual(run("document.getElementById('mockup').getAttribute('sandbox')"), "allow-scripts")  # holds wherever the frame goes
        frame = "document.getElementById('mockup').getBoundingClientRect()"
        self.assertEqual(run(f"[{frame}.left, innerWidth - {frame}.right, innerHeight - {frame}.bottom]"), [0, 0, 0])  # all the room there is
        run("document.getElementById('mockup').focus()")
        wait("getComputedStyle(document.querySelector('#close kbd')).display === 'none'")
        run("document.getElementById('close').click()")
        wait("location.pathname === '/queue/t'")
        # By its own address in a tab, there is no frame around it: what the server sends has to do.
        wait = open_tab(f"{self.url}/api/mockup?task=t&pr=1&blob={blob}")[1]
        self.assertEqual({k: v for k, v in wait("window.tried").items() if k in REFUSED}, REFUSED)
        self.assertIn("keep", self.states())
        # The same attempts do work for the page itself, so it is the sandbox that stops them.
        code = ATTACK.split("<script>")[1].split("</script>")[0].replace("task: 't'", "task: 'keep'")
        run = open_tab(f"{self.url}/")[0]
        time.sleep(1)
        self.assertEqual(run(f"{code}; attack('')"), {"reads": 200, "posts": 200, "posts blindly": "basic", "loads": "loaded", "storage": "stored"})
        self.assertNotIn("keep", self.states())
