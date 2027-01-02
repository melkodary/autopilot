"""The kinds of run: a new task, a paused one that goes on, one that failed and goes on, and the changes the owner sent to a finished one. What differs
between them is here, and worker.py treats them all the same.
"""
import time
import uuid
from datetime import datetime
from functools import cached_property
from pathlib import Path

import again
import decisions
import follow_up
import github
import history
import shell
import stacking
import store

CUT_OFF = "You were stopped in the middle of a step, and can go on now. Look at what is there, then finish your task and report."


FOREIGN = """

A PR that the task names is from a fork or another repo, or can't be read on GitHub. So the settings, hooks and guide of this repo were not loaded for
you: with them, Claude Code would also run the hooks of a branch that you check out. Read the repo's guide (`CLAUDE.md` or
`AGENTS.md`) on `main` first. Read the fork's code with `gh pr diff`, and don't check it out."""


class Lost(str):
    """Why a session can't go on."""


class Gone(Lost):
    """The same, and it never can: it isn't there any more, or what it worked on."""


class Killed(str):
    """Something ended the worker from outside, and only the worker. Its session is there."""


def what_to_do(task):
    lines = [task["instruction"]] if task["instruction"] else []
    if task["sources"]:
        lines += ["", "Its sources:", *(f"- `{s}`" for s in task["sources"])]
    return lines


def rules_of(types):
    """What the brief says of these types, each one once. One without a type gets the rules of "custom", which are
    those all tasks had."""
    names = dict.fromkeys(t or "custom" for t in types)
    return "\n\n".join((store.ROOT / "agents" / "types" / f"{name}.md").read_text().strip() for name in names)


def brief(task):
    group = task.get("group")
    rules = rules_of(m.get("type") for m in group) if group else rules_of([task.get("type")])
    lines = [(store.ROOT / "agents" / "worker.md").read_text().replace("{type}", rules)]
    if group:
        lines += [(store.ROOT / "agents" / "group.md").read_text(), "# This group", ""]
        if task["instruction"]:
            lines += ["For all of them:", "", task["instruction"]]
        for n, member in enumerate(group, 1):
            lines += ["", f"## {n}. `{member['id']}` (model: {member['model']}, effort: {member['effort']})", "",
                      f"Its type: {member.get('type') or 'custom'}.", "", *what_to_do(member)]
    else:
        lines += ["# This task", "", *what_to_do(task)]
    if task["earlier"]:
        lines += ["", "Earlier attempts left work on these branches, newest first: "
                  + ", ".join(f"`{b}`" for b in task["earlier"])]
    if last := history.last_end(task["id"]):
        lines += ["", again.ending(last)]
    asked = history.retried().get(task["id"], {})
    if asked.get("words") and not (asked.get("session") and last and (last["session"], last.get("version")) == (asked["session"], asked.get("version"))):  # that run was told
        lines += ["", "The owner says:", "", asked["words"]]
    for branch, names in (task.get("own") or {}).items():
        lines += ["", f"`{branch}` holds earlier work of {', '.join(f'`{n}`' for n in names)}."]
    for branch, names in (task.get("committed") or {}).items():
        if names:
            lines += ["", f"`{branch}` has commits of {', '.join(f'`{n}`' for n in names)}. Check them, and go on with the rest."]
    for branch in task.get("shared") or []:
        lines += ["", f"`{branch}` is of a group of tasks. Only its commits that end with the line `Autopilot-Task: {task['id']}` are this task's."]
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
    kind = FollowUp if task["round"] else GoesOn if task["paused"] else Again if task.get("again") else New
    return kind(Path(config["root"]) / task["repo"], task)


class New:
    """A task that begins, in a session and a worktree of its own."""
    resumes = False  # whether Claude goes on in a session that is there
    starts_over = True  # whether the task begins again if its session is lost
    round = None  # which follow-up it is
    conflict = False  # whether that is to solve the conflicts of its PR
    since = 0  # from when its brake counts what the session uses: 0 is all of it

    def __init__(self, repo, task):
        self.repo, self.task = repo, task
        self.held = task["paused"]  # the result it was paused with. A follow-up may have one too
        self.session = self.its_session()
        self.tree = follow_up.tree_of(repo, task["id"], self.session)
        self.branch = f"worktree-{self.tree.name}"
        self.left_on = self.held["branch"] if self.held else self.branch  # where the work is, as far as is known
        self.keeps = bool(self.held)  # whether it goes on in this session after a usage limit
        self.seconds, self.models = (self.held["seconds"], self.held["models"]) if self.held else (0, [])  # from before the pause

    def its_session(self):
        return str(uuid.uuid4())

    @property
    def marks(self):
        """What its claim and result say for the switch to merge by itself: which text it runs, as auto_merge.sign() has it."""
        return {"sig": self.task["sig"]} if self.task["sig"] else {}

    def begin(self, claim):
        """Writes down that it runs."""
        store.append(claim)

    def get_ready(self):
        """Its worktree, where Claude can't make that itself. Returns why it can't run, or None."""
        base = self.task["base"]  # Claude would start it from main
        if base and shell.git(self.repo, "worktree", "add", "--quiet", "--no-track", "-b", self.branch, str(self.tree), base["head"])[0]:
            return f"can't make a worktree from {base['branch']}"
        return None

    @cached_property
    def foreign(self):
        """Whether it is about a PR that somebody else may have written. One that can't be read counts too."""
        said = [self.task["instruction"], *self.task["sources"], *(m["instruction"] for m in self.task.get("group") or [])]
        links = {f"https://github.com/{name}/pull/{number}" for text in said for name, number in github.ANY_PR.findall(text)}
        return any((github.pr_view(self.repo, link) or {"fork": True})["fork"] or not github.is_ours(self.repo, link) for link in links)

    def message(self):
        """What the session is told."""
        return brief(self.task) + FOREIGN * self.foreign

    def lands(self, branch, pr):
        """Where its work is, from what this run said of it."""
        return branch, pr


class GoesOn(New):
    """A paused task, in the session it has."""
    resumes = True

    def __init__(self, repo, task):
        super().__init__(repo, task)
        self.since = history.began(self.session, task["version"]) or 0  # what was used until it failed doesn't count

    def its_session(self):
        return self.held["session"]

    @property
    def marks(self):
        old = {k: self.held[k] for k in ("sig", "auto_merge") if k in self.held}  # `auto_merge` from an earlier version
        return super().marks | old

    def get_ready(self):
        # Without its worktree, Claude would work in the owner's checkout.
        return None if self.tree.is_dir() else Gone("its worktree is gone")

    def message(self):
        # Claude goes on with the step it paused at. One that was cut off has no such step, so it needs a word.
        return CUT_OFF if self.held.get("cut") else ""


class Again(New):
    """A task that failed, was partly done or asked something, in the session that it had. The owner says what that is told."""
    resumes = True

    def __init__(self, repo, task):
        self.asked = task["again"]
        super().__init__(repo, task)
        self.left_on, self.keeps = self.asked["branch"], True
        # Its brake must not count what the session used before this. That may be why it was stopped.
        self.since = history.began(self.session, task["version"]) or time.time()

    def its_session(self):
        return self.asked["session"]

    def get_ready(self):
        why = follow_up.bring_back(self.repo, self.task["id"], self.session, self.asked["branch"])
        return Gone(why) if why and why.endswith(" gone") else why  # a branch that is open elsewhere is there

    def message(self):
        return self.asked["words"]


class FollowUp(New):
    """The changes the owner sent to a finished task, or the conflicts of its PR, in the session that did it. It may have been
    paused too."""
    resumes = True
    starts_over = False  # only its session can make the changes

    def __init__(self, repo, task):
        self.sent = task["round"]
        super().__init__(repo, task)
        self.round, self.conflict = self.sent["round"], bool(self.sent.get("conflict"))
        # Its brake must not count what the session used just before the follow-up.
        self.since = datetime.fromisoformat(self.sent["began"]).timestamp() if self.sent["began"] else time.time()

    def its_session(self):
        return self.sent["session"]

    @property
    def marks(self):
        last = history.last_results()[self.task["id"]]
        return {k: last[k] for k in ("sig", "auto_merge") if k in last}

    def begin(self, claim):
        with decisions.locked():
            if (now := history.sent().get(self.task["id"])) is None or now["round"] != self.round:
                raise store.Refused("the changes were taken back just now")
            super().begin(claim)

    def get_ready(self):
        if why := follow_up.bring_back(self.repo, self.task["id"], self.session, self.sent["branch"]):
            return Lost(why)
        if not self.at_a_step() and (why := follow_up.move_up(self.repo, self.tree, self.sent["branch"], self.sent.get("head"))):
            return why
        if self.conflict and not self.at_a_step():
            try:  # only now: the other side may have changed since the owner pressed the button
                self.sides = stacking.sides(self.repo, {"pr": self.sent["pr"], "base": self.task["base"]})
            except RuntimeError as err:
                return str(err)
        return None

    def at_a_step(self):
        """Whether it goes on with the step it paused at, and needs no word."""
        return bool(self.held) and not self.held.get("cut")

    def message(self):
        if self.at_a_step():
            return ""
        if self.conflict:
            said = follow_up.solve(self.sent, self.sent["pr"], self.sides, self.sent["began"])
        else:
            said = follow_up.message(self.sent, self.sent["pr"], self.sent["began"])
        return follow_up.half_merged(self.tree) + said

    def lands(self, branch, pr):
        return self.sent["branch"], self.sent["pr"] or pr  # it stays where the first run left it, whatever this one says
