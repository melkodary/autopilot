"""The table of agents in a spec: how it is read."""
import sys
import unittest

from base import PATHS

sys.path.extend(p for p in PATHS if p not in sys.path)
import plan  # noqa: E402

HEAD = "| Phase | Work | Model | Effort | Why |\n|---|---|---|---|---|\n"


def spec(*rows, head=HEAD):
    return "# A spec\n\n## The agents\n\n" + head + "".join(f"| {r} |\n" for r in rows) + "\n## What it does\n"


def row(work="Build", model="sonnet", effort="medium", phase="All of it", why="x"):
    return " | ".join((phase, work, model, effort, why))


class Plan(unittest.TestCase):
    def test_phases_keep_their_order_with_all_of_it_last(self):
        found = plan.read(spec(row("Review"), row("Lead and build", "opus", phase="2: later"), row(phase="1: first"), row("Build: more", phase="2: later")))
        self.assertEqual([(p["number"], p["name"], [a["work"] for a in p["agents"]]) for p in found],
                         [(2, "later", ["Lead and build", "Build: more"]), (1, "first", ["Build"]), (None, "All of it", ["Review"])])
        self.assertEqual(found[0]["agents"][0], {"work": "Lead and build", "on": "Opus, medium", "wrong": False})

    def test_only_fable_as_a_builder_is_wrong(self):
        for work, wrong in (("Build", True), ("Lead and build", True), ("Lead and build: the page", True), ("build", True),
                            ("Lead", False), ("Lead: divides the work", False), ("Review: forks", False)):
            for model in ("fable", "claude-fable-5-2"):
                self.assertEqual(plan.read(spec(row(work, model)))[0]["agents"][0]["wrong"], wrong, work)
        self.assertFalse(plan.read(spec(row(model="opus")))[0]["agents"][0]["wrong"])

    def test_no_heading_or_no_table(self):
        self.assertIsNone(plan.read("# A spec\n\n" + HEAD))
        self.assertIsNone(plan.read(f"```\n{spec(row())}```\n"))
        self.assertIsNone(plan.read(f"````md\n```\n{spec(row())}````\n"))
        self.assertIsNone(plan.read(f"~~~\n{spec(row())}~~~\n"))
        self.assertEqual(plan.read("## The agents\n\nSee below.\n\n## Other\n\n" + HEAD), [])
        self.assertEqual(plan.read(f"## The agents\n\n```\n{HEAD}```\n"), [])

    def test_what_it_lets_pass(self):
        text = "##  THE AGENTS\n\nWho:\n\n" + HEAD.upper() + "|[1: live](#live)|`BUILD`: a \\| b|`Sonnet`| MEDIUM ||\n"
        self.assertEqual(plan.read(text), [{"number": 1, "name": "live", "agents": [{"work": "BUILD: a | b", "on": "Sonnet, medium", "wrong": False}]}])
        self.assertEqual(plan.read(spec(row(model="claude-opus-5-6")))[0]["agents"][0]["on"], "Claude-opus-5-6, medium")

    def test_what_is_wrong_is_said_with_its_row(self):
        for bad, said in (
                (row(model="gpt"), 'row 2 has the model "gpt"'), (row(effort="huge"), 'row 2 has the effort "huge"'),
                ("All of it | Build | opus | low", "row 2 doesn't have 5 cells"), (row() + " | more", "row 2 doesn't have 5 cells"),
                (row(effort=""), "row 2 has an empty cell"), (row(phase="Phase 1"), 'row 2 has the phase "Phase 1"'),
                (row(phase="1:"), 'row 2 has the phase "1:"'), (row("Review and fix"), 'row 2 has the work "Review and fix"'),
                (row("Lead the rest"), 'row 2 has the work "Lead the rest"'), (row("Builder"), 'row 2 has the work "Builder"'),
                (row("Test"), 'row 2 has the work "Test"')):
            self.assertEqual(plan.read(spec(row(), bad, row(model="no"))), said, bad)
        columns = "it needs the columns Phase, Work, Model, Effort and Why, in that order"
        self.assertEqual(plan.read(spec(row(), head="| Work | Phase | Model | Effort | Why |\n|-|-|-|-|-|\n")), columns)
        self.assertEqual(plan.read(spec(row(), head="| Phase | Work | Model | Effort |\n|-|-|-|-|\n")), columns)
        self.assertEqual(plan.read(spec()), "it has no rows")
        self.assertEqual(plan.read(spec(row(), head="| Phase | Work | Model | Effort | Why |\n")), "there is no line of dashes under its header")

    def test_a_table_is_not_cut_short_without_a_word(self):
        table = HEAD + f"| {row()} |\n"
        found = plan.read("## The agents\n\n" + table + f"{row('Review')} |\n")
        self.assertEqual(len(found[0]["agents"]), 2)
        self.assertEqual(plan.read("## The agents\n\n" + table + f"\n| {row()} |\n"), "there is an empty line between its rows")
        self.assertEqual(len(plan.read("## The agents\n\n" + table + "\n| Other | table |\n|-|-|\n")), 1)
        bare = "Phase | Work | Model | Effort | Why\n-|-|-|-|-\n" + row() + "\n"
        self.assertEqual(len(plan.read("## The agents\n\n" + bare)), 1)

    def test_only_the_real_heading_counts(self):
        example = spec(row(phase="1: example"))
        for before in ("Example:\n\n" + "".join(f"    {line}\n" for line in example.splitlines()) + "\n",
                       f"<!--\n{example}-->\n", "```x``` is a flag\n"):
            self.assertEqual(plan.read(before + spec(row()))[0]["name"], "All of it", before)
        self.assertEqual(plan.read("\ufeff## The agents\n" + HEAD + f"| {row()} |\n")[0]["name"], "All of it")
        self.assertEqual(plan.read(spec(row(phase="1" * 5000 + ": x"))), f'row 1 has the phase "{"1" * 5000}: x"')
