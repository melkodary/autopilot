"""What is kept of where each session's time went."""
import json

from base import PATHS
from test_session import SECRET, Made


class Worked(Made):
    """The claim of the session `s` is from an hour ago."""

    def save(self, code=""):
        """As the page's server does, with no worker at work but those that `code` says."""
        return self.run_code(f"import sys, json; sys.path[:0] = {PATHS}; import history, worked, used\nhistory.running = lambda config: []\n{code}\nworked.save()", cwd=self.dir)

    def kept(self):
        return json.loads((self.home / "worked.json").read_text())

    def ends(self, ago, session="s"):
        with (self.home / "ledger.jsonl").open("a") as f:
            f.write(json.dumps({"type": "result", "task": "t", "repo": "one", "version": "v", "session": session, "status": "done", "at": self.at(ago)}) + "\n")

    def test_an_ended_session_is_kept(self):
        self.write(self.step(3000, "1", command=f"npm test -- --token {SECRET}"), self.result(2400, "1", failed=True),
                   self.step(2400, "2", "Agent", description=f"Review ghp_{SECRET}"), self.result(1200, "2", status="completed"))
        self.agent("2", f"Review ghp_{SECRET}", self.step(2300, "a", "Read", file_path="a"), self.result(1300, "a"))
        self.ends(600)
        self.save()
        entry = self.kept()["s"]
        said = json.loads(self.run_code(f"import sys, json; sys.path[:0] = {PATHS}; import history, used\nhistory.running = lambda config: []\nprint(json.dumps(used.used('s')))", cwd=self.dir))
        self.assertEqual((entry["runs"], entry["repo"], entry["time"], entry["worked"]), (1, "one", said["time"], said["worked"]))
        self.assertEqual([(a["id"], a["time"], [p["kind"] for p in a["parts"]]) for a in entry["agents"]], [("2", said["who"][1]["time"], ["reading", "thinking"])])
        self.assertEqual([(c["name"], c["ran"], c["failed"]) for c in entry["commands"]], [("npm test", 1, 1)])
        self.assertNotIn(SECRET, json.dumps(entry))
        before = (self.home / "worked.json").stat().st_ino
        self.save()
        self.assertEqual((self.home / "worked.json").stat().st_ino, before)  # not written again
        (self.folder / "s.jsonl").rename(self.folder / "gone")
        self.claim(500)
        self.ends(100)
        self.save()
        self.assertEqual(self.kept()["s"], entry)  # the one it had stays
        (self.folder / "gone").rename(self.folder / "s.jsonl")
        self.write(self.step(400, "3", "Edit", file_path="a"), self.result(200, "3"))
        self.save()
        self.assertEqual(self.kept()["s"]["runs"], 2)
        self.assertGreater(self.kept()["s"]["worked"], entry["worked"])
        entry = self.kept()["s"]
        (self.folder / "s/subagents/agent-2.meta.json").unlink()  # deleted before the session's own file
        self.claim(50)
        self.ends(10)
        self.save()
        self.assertEqual(self.kept()["s"], entry)

    def test_what_gets_no_entry(self):
        for session in ("running", "gone", "unknown", "broken", "s"):
            if session != "s":
                self.claim(3600, session)
            if session != "gone":
                self.write({"type": "a-new-kind"} if session == "unknown" else self.said(3000, "x"), file=f"{session}.jsonl")
            self.ends(600, session)
        breaks = "read = used.Read\ndef broken(its, *args):\n    if its.path.stem == 'broken': raise ValueError('what was read')\n    return read(its, *args)\nused.Read = broken\n"
        self.save(breaks + "history.running = lambda config: [{'session': 'running'}]")
        self.assertEqual(list(self.kept()), ["s"])
        (self.home / "worked.json").write_text("{cut")
        tried = self.run_code(f"import sys; sys.path[:0] = {PATHS}; import worked\ntry: worked.save()\nexcept ValueError: print('left alone')", cwd=self.dir)
        self.assertEqual(tried, "left alone\n")
        self.assertEqual((self.home / "worked.json").read_text(), "{cut")
