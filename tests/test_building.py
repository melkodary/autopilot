"""Building the page where autopilot runs, with stand-ins for npm and Vite, on a copy of autopilot's own files."""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from base import PATIENCE
from test_always import OnAndOff, Watching

# In place of npm and Vite. It takes as many seconds as the file with its name says, and `steps` tells what ran.
# "clash" means that another was still at work: a lock ends with its program, however that ended.
STEP = r'''#!/usr/bin/env python3
import fcntl, os, sys, time
from pathlib import Path
home, name = Path(os.environ["AUTOPILOT_HOME"]), Path(sys.argv[0]).name
def says(what):
    with (home / "steps").open("a") as f:
        f.write(f"{name} {what}\n")
alone = (home / "step.lock").open("w")
try:
    fcntl.flock(alone, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    says("clash")
says("begins")
made = Path("node_modules/.bin/vite") if name == "npm" else Path(sys.argv[sys.argv.index("--outDir") + 1]) / "index.html"
made.parent.mkdir(parents=True, exist_ok=True)
mark = Path("src/mark.ts").read_text()
made.write_text("<title>half</title>")
time.sleep(float((home / name).read_text()) if (home / name).exists() else 0)
if name == "npm":
    made.write_text(Path(sys.argv[0]).read_text())
    made.chmod(0o755)
elif "wrong" in mark:
    print("\033[31msrc/mark.ts: this is wrong\033[0m")
    sys.exit(1)
else:
    made.write_text(f"<title>Autopilot</title>{mark}")
says("ends")
'''


class Building(Watching):
    def setUp(self):
        super().setUp()
        self.copied = self.copy("built")
        self.mark("one")
        for name, text in (("npm", STEP), ("node", "#!/bin/sh\necho v24.1.0\n")):
            (self.dir / "bin" / name).write_text(text)
            (self.dir / "bin" / name).chmod(0o755)

    def mark(self, text):
        (self.copied / "page/src/mark.ts").write_text(text)

    def takes(self, **seconds):
        for name, n in seconds.items():
            (self.home / name).write_text(str(n))

    def steps(self):
        file = self.home / "steps"
        return file.read_text().splitlines() if file.exists() else []

    def page(self, **env):
        """Starts one, and gives the program and what asks it."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([sys.executable, self.copied / "autopilot.py", "page", "--port", str(port)], env=self.env | env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.watchers.append(p)
        self.assertIn("Autopilot is at", p.stdout.readline())

        def get(path="/"):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=30) as r:
                return r.read().decode(), r.headers["X-Version"]
        return p, get

    def comes(self, get, text, meanwhile=lambda said: None):
        """Waits until the page has this text. Until then, `meanwhile` checks each answer."""
        end = time.time() + PATIENCE
        while text not in (said := get())[0]:
            meanwhile(said)
            self.assertLess(time.time(), end, f"{text!r} never came: {said[0]}, after {self.steps()}")
            time.sleep(0.05)
        return said

    def test_the_first_one_is_waited_for(self):
        self.takes(npm=2, vite=1)
        p, get = self.page()
        self.assertIn("Building the page", get()[0])
        self.until(lambda: json.loads(get("/api/program")[0])["page"] == {"building": True, "failed": ""}, "it is being built")
        self.assertIn("needs", json.loads(get("/api/queue")[0]))
        self.comes(get, "<title>Autopilot</title>", lambda said: self.assertIn("Building the page", said[0]))
        self.assertEqual(self.steps(), ["npm begins", "npm ends", "vite begins", "vite ends"])
        self.until(lambda: json.loads(get("/api/program")[0])["page"] == {"building": False, "failed": ""}, "done building")

    def test_a_change_shows_once_it_is_built(self):
        p, get = self.page()
        first = self.comes(get, "one")[1]
        self.takes(vite=1.5)
        self.mark("two")
        self.comes(get, "two", lambda said: self.assertEqual(said[1], first))
        self.assertNotEqual(get()[1], first)
        self.assertEqual(self.steps().count("npm begins"), 1)  # the packages are still the same
        self.takes(vite=0)
        self.mark("three")
        self.comes(get, "three")
        self.mark("one")
        self.comes(get, "one")
        self.until(lambda: len([d for d in (self.copied / "page/built").iterdir() if d.is_dir()]) == 2, "only this one and the one before are kept")
        p.terminate()
        self.assertNotIn("starting again", p.stdout.read())

    def test_one_that_fails_leaves_the_one_before(self):
        p, get = self.page()
        first = self.comes(get, "one")[1]
        self.mark("wrong")

        def failed():
            return json.loads(get("/api/program")[0])["page"]["failed"]
        self.until(failed, "it failed")
        self.assertEqual(failed(), "src/mark.ts: this is wrong")
        text, version = get()
        self.assertIn("one", text)
        self.assertEqual(version, first)
        self.mark("two")
        self.comes(get, "two")
        self.assertNotEqual(get()[1], first)
        self.until(lambda: not failed(), "the reason is gone")

    def test_a_first_one_that_fails_says_why(self):
        self.mark("wrong <b>")
        get = self.page()[1]
        self.assertIn("It is tried again", self.comes(get, "src/mark.ts: this is wrong")[0])
        self.assertIn("needs", json.loads(get("/api/queue")[0]))

    def test_half_a_build_is_never_shown(self):
        self.takes(vite=600)
        p, get = self.page()
        self.until(lambda: "vite begins" in self.steps(), "Vite is at work")
        p.kill()  # Vite goes on without it
        p.wait()
        self.takes(vite=0)
        get = self.page()[1]
        self.comes(get, "one", lambda said: self.assertNotIn("half", said[0]))
        self.assertNotIn("vite clash", self.steps())

    def test_two_pages_build_it_once(self):
        self.takes(npm=1, vite=1)
        pages = [self.page()[1] for _ in range(2)]
        for get in pages:
            self.comes(get, "one")
        self.assertEqual(self.steps(), ["npm begins", "npm ends", "vite begins", "vite ends"])

    def test_an_update_of_both_builds_one_at_a_time(self):
        p, get = self.page()
        self.comes(get, "one")
        self.takes(vite=5)
        self.mark("two")
        nights = self.copied / "page/nights.py"
        nights.write_text(nights.read_text() + "\n")
        self.comes(get, "two", lambda said: self.assertIn("one", said[0]))
        self.assertIn("starting again", p.stdout.readline())  # so the program that answered is the new one
        self.assertIn("Autopilot is at", p.stdout.readline())
        self.assertGreaterEqual(self.steps().count("vite begins"), 2)
        self.assertNotIn("vite clash", self.steps())

    def builder(self, code):
        """Runs this with a builder `b` of its own, which tries what failed again at once."""
        code = f"import building, json, os, subprocess\nbuilding.AGAIN = -1\nb = building.Builder()\n{code}"
        p = subprocess.run([sys.executable, "-c", code], env=self.env | {"PYTHONPATH": f"{self.copied / 'core'}:{self.copied / 'page'}"}, capture_output=True, text=True, timeout=PATIENCE)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_broken_packages_are_installed_again(self):
        self.builder("b.look(building.key())")
        (self.copied / "page/node_modules/.bin/vite").write_text("#!/bin/sh\necho broken\nexit 1\n")
        self.mark("two")
        said = self.builder("for _ in range(2):\n    b.look(building.key())\n    print([b.failed, building.current() == building.key()])")
        self.assertEqual(said.splitlines()[1:], ["['broken', False]", "['', True]"])
        self.assertEqual(self.steps().count("npm begins"), 2)

    def test_a_mistake_in_a_file_installs_them_only_once_more(self):
        self.mark("wrong")
        self.builder("for _ in range(5):\n    b.look(building.key())")
        self.assertEqual((self.steps().count("npm begins"), self.steps().count("vite begins")), (2, 5))

    def test_what_a_killed_build_left_ends_no_other_program(self):
        """Its number may be that of another program by now. It is forgotten once the lock is free."""
        self.builder("""building.BUILT.mkdir(exist_ok=True)
building.BUILDER.write_text(json.dumps({"page": 99999999, "group": 99999999}))
with b.alone():
    assert not building.BUILDER.exists()""")

    def test_the_reason_begins_with_the_error(self):
        said = self.builder(r"""print(building.tidy("vite v8\n\x1b[31merror during build:\x1b[0m\nsrc/a.ts: no b\n    at one (x.js:1:2)\n" + "}\n" * 20 + "Node.js v25"))""")
        self.assertEqual(said.splitlines()[:3], ["error during build:", "src/a.ts: no b", "}"])

    def test_it_ends_with_the_page(self):
        """`off` stops the page with this signal, maybe while it builds."""
        self.takes(vite=600)
        p = self.page()[0]
        self.until(lambda: "vite begins" in self.steps(), "Vite is at work")
        p.send_signal(signal.SIGTERM)
        p.wait(PATIENCE)
        left = subprocess.run(["ps", "-axww", "-o", "command="], capture_output=True, text=True).stdout
        self.assertNotIn(str(self.copied / "page/node_modules/.bin/vite"), left)


class WithoutNode(Watching):
    def setUp(self):
        super().setUp()
        tools = self.dir / "tools"  # everything that is on the PATH here, without Node
        tools.mkdir()
        for folder in self.env["PATH"].split(os.pathsep)[1:]:
            for program in Path(folder).iterdir() if Path(folder).is_dir() else ():
                if program.name not in ("node", "npm", "npx") and not (tools / program.name).exists() and program.exists():
                    (tools / program.name).symlink_to(program)
        self.env["PATH"] = f"{self.dir / 'bin'}:{tools}"

    page, comes, steps = Building.page, Building.comes, Building.steps

    def test_the_page_says_what_it_needs(self):
        self.copied = self.copy("built")
        get = self.page()[1]
        self.assertIn("Install it", self.comes(get, "The page needs Node 22.22 or later")[0])
        self.assertIn("needs", json.loads(get("/api/queue")[0]))

    def test_tasks_run_all_the_same(self):
        self.add("t")
        self.watch()
        self.ended("done")

    def test_on_works_and_says_what_the_page_needs(self):
        self.assertIn("Node 22.22", OnAndOff.switch(self, "on")["needs"])
        self.assertEqual(len(OnAndOff.agents(self)), 2)
