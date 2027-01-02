"""What is measured of a worker: its CPU and memory, and that this never costs it its work."""
import json
import os
import subprocess
import sys
import time

from base import Base, PATHS

# A worker that starts a child with 300 MB of its own, which uses all it gets of a core and writes down how much that is, and
# ends after this many seconds. With UNTIL it goes on for up to 40 more, until the samples show both: on a crowded machine that takes longer.
BUSY = r'''#!/usr/bin/env python3
import glob, json, os, subprocess, sys, time
if "/usage" in sys.argv:  # asked before it starts
    sys.exit()
sys.stdin.read()
child = subprocess.Popen([sys.executable, "-c", """
import os, sys, time
held, began, n = bytearray(b"x") * (300 << 20), time.time(), 0
while True:
    n += 1
    if n % 1_000_000 == 0:
        if os.getppid() != int(sys.argv[1]):  # the worker was killed, and can't end this one any more
            break
        with open(os.environ["AUTOPILOT_HOME"] + "/got", "a") as f:
            f.write(f"{100 * time.process_time() / (time.time() - began + .1)}\\n")
""", str(os.getpid())])
def shows():
    home = os.environ["AUTOPILOT_HOME"]
    if not os.path.exists(home + "/got") or not (got := open(home + "/got").read().split()):
        return False
    lines = [json.loads(line) for file in glob.glob(home + "/samples/*") for line in open(file) if line.endswith("\n")]
    return any(line["mb"] > 300 for line in lines) and any(line["cpu"] > min(55, .6 * float(got[-1])) for line in lines)
time.sleep(SECONDS)
end = time.time() + 40
while UNTIL and not shows() and time.time() < end:
    time.sleep(.1)
child.kill()
child.wait()
print(json.dumps({"modelUsage": {"m": {}}, "structured_output": {"status": "done", "branch": "b", "pr": "", "built": "x", "split": "", "changes": [], "checks": [],
                                                                 "decisions": [], "noticed": [], "left": [], "question": {"ask": "", "why": "", "recommend": ""}}}))
'''


class Sampling(Base):
    def setUp(self):
        super().setUp()
        self.env |= {"AUTOPILOT_SAMPLE": "1", "AUTOPILOT_TICK": "0.2"}
        self.samples = self.home / "samples"
        self.add("t")

    def busy(self, seconds, until=False):
        worker = self.dir / "busy"
        worker.write_text(BUSY.replace("SECONDS", str(seconds)).replace("UNTIL", str(until)))
        worker.chmod(0o755)
        self.env["AUTOPILOT_CLAUDE"] = str(worker)
        return self.call("run", "t")

    def lines(self):
        return [json.loads(line) for file in self.samples.glob("*.jsonl") for line in file.read_text().splitlines()]

    def python(self, code):
        return subprocess.check_output([sys.executable, "-c", f"import sys, json; sys.path[:0] = {PATHS}; import sampling\n{code}"], env=self.env, text=True)

    def test_a_busy_child_is_measured(self):
        ran = self.busy(5, until=True)
        lines = self.lines()
        self.assertEqual(ran["status"], "done")
        self.assertGreaterEqual(len(lines), 2)
        got = float((self.home / "got").read_text().split()[-1])  # CI runs so many tests at once that it is a tenth of a core there
        self.assertGreater(ran["peak"]["cpu"], min(50, got / 2))  # the last sample may be from after the child ended
        self.assertGreater(ran["peak"]["mb"], 300)
        self.assertGreater(lines[-1]["free_mb"], 0)
        self.assertEqual((ran["peak"]["cpu"], ran["peak"]["mb"]), (max(s["cpu"] for s in lines), max(s["mb"] for s in lines)))
        self.assertEqual(self.ledger()[-1]["peak"], ran["peak"])
        self.assertEqual([f.stem for f in self.samples.iterdir()], [ran["session"]])

    def test_nothing_is_measured_if_it_is_switched_off(self):
        self.feature(measure=False)
        self.assertNotIn("peak", self.busy(2))
        self.assertFalse(self.samples.exists())

    def test_what_cannot_be_measured_costs_the_worker_nothing(self):
        ps = self.dir / "bin/ps"
        ps.write_text("#!/bin/sh\nexit 1\n")
        ps.chmod(0o755)
        ran = self.busy(2)
        self.assertEqual((ran["status"], "peak" in ran, self.samples.exists()), ("done", False, False))

    def test_a_folder_that_cannot_be_written_costs_it_nothing_either(self):
        self.samples.write_text("in the way")
        ran = self.busy(2)
        self.assertEqual(ran["status"], "done")
        self.assertGreater(ran["peak"]["mb"], 0)  # that is known all the same

    def test_a_log_that_cannot_be_written_costs_it_nothing_either(self):
        """As on a full disk, where nothing can be written at all."""
        said = self.python("import types\ndef full(*a): raise OSError('No space left')\nsys.stderr = types.SimpleNamespace(write=full, flush=full)\nsampling.Sampler.safely(lambda: 1 / 0)\nsys.stderr = sys.__stderr__\nprint('went on')")
        self.assertEqual(said.strip(), "went on")

    def test_old_samples_are_deleted_as_a_worker_starts(self):
        self.samples.mkdir()
        for name, days in (("old", 31), ("young", 29)):
            (self.samples / f"{name}.jsonl").touch()
            os.utime(self.samples / f"{name}.jsonl", (time.time() - days * 86400,) * 2)
        self.work()
        self.assertEqual([f.stem for f in self.samples.iterdir() if f.stem in ("old", "young")], ["young"])

    def test_a_run_that_was_stopped_has_its_peak(self):
        ran = self.start("work", "--run", "n", FAKE="slow")
        end = time.time() + 30
        while not self.lines():
            self.assertLess(time.time(), end)
            time.sleep(.05)
        ran.terminate()
        ran.communicate(timeout=50)
        self.assertEqual(self.ledger()[-1]["status"], "stopped")
        self.assertGreater(self.ledger()[-1]["peak"]["mb"], 0)

    def test_everything_under_it_counts_and_nothing_else(self):
        out = "1 0 9.0 1024 /sbin/launchd\n10 1 1,5 2048 claude -p\n11 10 100.0 1024 node --no-warnings /x/vitest --run\n12 11 50.0 1024 node /x/vitest\n13 1 99.0 1024 other\n14 12 0.0 0 \n"
        found = json.loads(self.python(f"print(json.dumps(sampling.sums(sampling.under(10, {out!r}))))"))
        self.assertEqual(found, {"cpu": 151.5, "mb": 4, "top": ["vitest", 2, 150.0, 2]})
        self.assertEqual(self.python(f"print(sampling.under(99, {out!r}))").strip(), "[]")

    def test_what_a_program_is_called(self):
        calls = {"/usr/bin/python3 -I tests/x.py a": "x.py", "/bin/zsh -c ls": "zsh", "node": "node", "/opt/Python -m": "Python", "": "", "python3 -m pytest x": "pytest", "node --token hunter2 x.js": "x.js", "node --token hunter2": "node",
                 "node -e fetch('https://h/p?token=hunter2')": "node", "python3 -c import os": "python3", "node hunter2": "node", "node /a/node_modules/.bin/vitest run": "vitest"}
        self.assertEqual(json.loads(self.python(f"print(json.dumps([sampling.program(c) for c in {list(calls)!r}]))")), list(calls.values()))
