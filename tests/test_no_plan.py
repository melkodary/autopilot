"""An owner without a Claude plan: its limits are switched off, and nothing asks for them."""
import json
import time

from test_asking import Asking
from test_pausing import Pauses


class NoPlan(Pauses):
    def setUp(self):
        super().setUp()
        self.feature(follow_plan=False)

    def old_reading(self):
        (self.home / "usage.json").write_text(json.dumps({"usage": {"five_hour": 99, "weekly": 99, "fable": 99}, "at": "2026-01-01T00:00:00+00:00", "hour": []}))

    def asked(self):
        return (self.home / "usage-args").exists()

    def test_a_task_starts_and_ends_over_every_mark_and_usage_is_never_asked_for(self):
        self.use(95, fable=95, five=95)
        self.old_reading()
        self.watch()
        self.wait_for("working")
        time.sleep(0.8)  # several looks at whether to pause
        self.assertTrue(self.alive())
        self.finish()
        self.ended("done")
        self.assertFalse(self.asked())
        self.assertFalse((self.home / "usage.log").exists())  # that it isn't read is no failed reading

    def test_with_the_setting_on_an_answer_without_percentages_starts_nothing(self):
        self.feature(follow_plan=True)
        (self.home / "usage").write_text("Estimated cost: $0.0000")
        self.watch()
        self.says("can't read your usage")
        self.stays(0)

    def test_the_page_says_so_and_reads_it_at_once_when_it_is_switched_on(self):
        self.old_reading()
        self.use(41)
        off, on = self.ui("[data.answers['/usage'].get(), actions.save_settings({'features.follow_plan': True}), data.answers['/usage'].get()][::2]")
        self.assertEqual(off, {"live": False, "limits": [], "saved": None, "plan": False})
        self.assertEqual((on["live"], on["plan"], [l["used"] for l in on["limits"]]), (True, True, [16, 41, 10]))


class AskingWithoutAPlan(Asking):
    def test_a_question_is_answered_without_a_look_at_the_usage(self):
        self.feature(follow_plan=False)
        self.use(99, five=99)
        for file in ("usage-args", "usage.json"):
            (self.home / file).unlink(missing_ok=True)
        (self.home / "usage.json").write_text(json.dumps({"usage": {"five_hour": 99, "weekly": 99}, "at": "2026-01-01T00:00:00+00:00"}))
        self.assertIsNone(self.ask(1, "Why?"))
        self.answered(1)
        self.no_process()
        self.mode("error:You've hit your session limit")
        self.assertIsNone(self.ask(1, "Sure?"))
        self.until_kept(lambda asked: "failed" in asked[1], "the limit")
        self.assertEqual(self.thread(1)[1]["failed"], "You hit a usage limit before it could answer.")
        self.assertFalse((self.home / "usage-args").exists())
