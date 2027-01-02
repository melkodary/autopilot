"""The settings on the page."""
import json
import subprocess
import sys

from base import Base, PATHS, ROOT


class Settings(Base):
    def save(self, **changes):
        """What the page says when these are saved: limits__worker_hours=3."""
        changes = {k.replace("__", "."): v for k, v in changes.items()}
        return self.ui(f"actions.save_settings(json.loads({json.dumps(changes)!r}))")

    def ui(self, code):
        code = f"import sys, json; sys.path[:0] = {PATHS}; import actions, data; print(json.dumps({code}))"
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
        example = {s["key"]: s["value"] for s in self.ui("data.all_settings()")}
        for part in ("features", "limits", "orchestrator"):
            self.config.pop(part)
        self.config["limits"] = {k: v for k, v in json.loads((ROOT / "config.example.json").read_text())["limits"].items() if f"limits.{k}" not in example}
        self.save_config()
        now = self.ui("data.all_settings()")
        self.assertEqual({s["key"]: s["value"] for s in now}, example)
        self.assertEqual({s["key"]: s["default"] for s in now}, example)
        self.assertEqual(self.add("t")["effort"], "high")

    def test_every_switch_says_from_when_it_counts(self):
        switches = self.ui("[s for s in data.all_settings() if s['kind'] == 'tick']")
        self.assertTrue(switches)
        for s in switches:
            self.assertIn(s.get("when"), ("next start", "new tasks", "next task", "now"), s["key"])

    def test_stacking_by_default_is_for_the_same_repo_and_can_be_left_out(self):
        self.add("a")
        self.assertFalse(self.add("b", "--after", "a")["stack"])
        self.assertIsNone(self.save(features__stack_by_default=True))
        self.assertTrue(self.add("c", "--after", "a")["stack"])
        self.assertFalse(self.add("d", "--after", "a", "--no-stack")["stack"])
        self.assertFalse(self.add("e", "--after", "a", repo="two")["stack"])
        self.assertFalse(self.add("f")["stack"])
        self.assertTrue(self.ui("data.queue()['form']['stack']"))
