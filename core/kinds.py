"""The kinds of run: a new task, a paused one that goes on, and the changes the owner sent to a finished one. What differs
between them is here, and worker.py treats them all the same.
"""
import time
import uuid
from datetime import datetime
from pathlib import Path

import decisions
import follow_up
import history
import shell
import store

CUT_OFF = "You were stopped in the middle of a step, and can go on now. Look at what is there, then finish your task and report."


class Lost(str):
    """Why a paused session can't go on."""


def brief(task):
    agents = store.ROOT / "agents"
    # One without a type gets the rules of "custom", which are those all tasks had.
    rules = (agents / "types" / f"{task.get('type') or 'custom'}.md").read_text().strip()
    lines = [(agents / "worker.md").read_text().replace("{type}", rules), "# This task", "", task["instruction"]]
    if task["sources"]:
        lines += ["", "Its sources:", *(f"- `{s}`" for s in task["sources"])]
    if task["earlier"]:
        lines += ["", "Earlier attempts left work on these branches, newest first: "
                  + ", ".join(f"`{b}`" for b in task["earlier"])]
    if base := task["base"]:
        lines += ["", f"This task is stacked on another PR that is not merged yet: {base['pr']}. Your worktree already "
                  f"starts from its branch, `{base['branch']}`, and not from `main`. So:",
                  f"- Compare with `origin/{base['branch']}` wherever you would compare with `main`.",
                  f"- Open your PR with `--base {base['branch']}`, and say in its first line which PR has to be merged first.",
                  "- Push nothing to that branch. A problem in it goes in your report.",
                  "- If that branch is gone from GitHub by then, its PR was merged: merge `origin/main` into yours, and open "
                  "your PR against `main`."]
    return "\n".join(lines)


def kind_of(config, task):
    """What this run of the task is, as tasks.pick() gave it."""
    kind = FollowUp if task["round"] else GoesOn if task["paused"] else New
    return kind(Path(config["root"]) / task["repo"], task)


class New:
    """A task that begins, in a session and a worktree of its own."""
    resumes = False  # whether Claude goes on in a session that is there
    starts_over = True  # whether the task begins again if its session is lost
    round = None  # which follow-up it is
    since = 0  # from when its brake counts what the session uses: 0 is all of it

    def __init__(self, repo, task):
        self.repo, self.task = repo, task
        self.held = task["paused"]  # the result it was paused with. A follow-up may have one too
        self.session = self.its_session()
        self.tree = follow_up.tree_of(repo, task["id"], self.session)
        self.branch = f"worktree-{self.tree.name}"
        self.left_on = self.held["branch"] if self.held else self.branch  # where the work is, as far as is known
        self.seconds, self.models = (self.held["seconds"], self.held["models"]) if self.held else (0, [])  # from before the pause

    def its_session(self):
        return str(uuid.uuid4())

    def begin(self, claim):
        """Writes down that it runs."""
        store.append(claim)

    def get_ready(self):
        """Its worktree, where Claude can't make that itself. Returns why it can't run, or None."""
        base = self.task["base"]  # Claude would start it from main
        if base and shell.git(self.repo, "worktree", "add", "--quiet", "--no-track", "-b", self.branch, str(self.tree), base["head"])[0]:
            return f"can't make a worktree from {base['branch']}"
        return None

    def message(self):
        """What the session is told."""
        return brief(self.task)

    def lands(self, branch, pr):
        """Where its work is, from what this run said of it."""
        return branch, pr


class GoesOn(New):
    """A paused task, in the session it has."""
    resumes = True

    def its_session(self):
        return self.held["session"]

    def get_ready(self):
        # Without its worktree, Claude would work in the owner's checkout.
        return None if self.tree.is_dir() else Lost("its worktree is gone")

    def message(self):
        # Claude goes on with the step it paused at. One that was cut off has no such step, so it needs a word.
        return CUT_OFF if self.held.get("cut") else ""


class FollowUp(New):
    """The changes the owner sent to a finished task, in the session that did it. It may have been paused too."""
    resumes = True
    starts_over = False  # only its session can make the changes

    def __init__(self, repo, task):
        self.sent = task["round"]
        super().__init__(repo, task)
        self.round = self.sent["round"]
        # Its brake must not count what the session used just before the follow-up.
        self.since = datetime.fromisoformat(self.sent["began"]).timestamp() if self.sent["began"] else time.time()

    def its_session(self):
        return self.sent["session"]

    def begin(self, claim):
        with decisions.locked():
            if (now := history.sent().get(self.task["id"])) is None or now["round"] != self.round:
                raise store.Refused("the changes were taken back just now")
            super().begin(claim)

    def get_ready(self):
        if self.tree.is_dir():
            return None
        why = follow_up.bring_back(self.repo, self.task["id"], self.session, self.sent["branch"])
        return Lost(why) if why else None

    def message(self):
        if self.held and not self.held.get("cut"):
            return ""  # it goes on with the step it paused at
        return follow_up.message(self.sent, self.sent["pr"], self.sent["began"])

    def lands(self, branch, pr):
        return self.sent["branch"], self.sent["pr"] or pr  # it stays where the first run left it, whatever this one says
