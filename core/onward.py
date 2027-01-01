"""What comes after research or a spec that was merged: its spec, or its build. Whether that is offered, and queueing it.

Nothing of this is written down, but for "Leave it". Whether the next task is queued is worked out from the task files.
"""
import os
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import decisions
import github
import history
import say
import shell
import stacking
import store
import tasks

NEXT = {"research": "spec", "spec": "build"}


def has_document(result):
    """Whether this result, or one of the tasks in its group, is research or a spec."""
    return any(kind in NEXT for kind in (result.get("task_type"), *(result.get("types") or {}).values()))


def outcome(root, refs, result):
    """merged | open | closed, for a finished result."""
    repo = result["repo"]
    if (not result.get("pr") or result.get("base")) and repo not in refs:
        try:
            refs[repo] = github.main_ref(root / repo)
        except (RuntimeError, OSError):
            return "open"  # can't tell now, so keep showing it
    return github.review_state(root / repo, refs.get(repo), result)


def came_to_nothing(result):
    """With no PR and no changes of its own there was nothing to merge, though its branch is on main."""
    return not result.get("pr") and (result.get("report") or {}).get("changes") == []


def task_files():
    """[(name, what is in its file, when it was queued or None)] of all that wait, run or are finished."""
    found = []
    for path in (*store.QUEUE.glob("*.toml"), *store.FINISHED.glob("*.toml")):
        try:
            data = tomllib.loads(path.read_text())
        except (OSError, ValueError):
            continue
        queued = data.get("queued")  # in local time, unless it says another one. The ledger has UTC
        if not isinstance(data.get("sources", []), list):
            continue  # edited by hand, and the queue says what is wrong with it
        found.append((path.stem, data, queued.astimezone(UTC) if isinstance(queued, datetime) else None))
    return sorted(found, key=lambda f: (str(f[2]), f[0]))


class Steps:
    """One look at what comes next. It keeps what it found, so make a new one for the next look."""

    def __init__(self, config):
        self.root, self.refs, self.found, self.files_on = Path(config["root"]), {}, {}, {}
        self.last, self.sent, self.files = history.last_results(), history.sent(), task_files()
        self.left = {}  # {a result, or a file of a repo: (when that was last left or brought back, whether it is left)}
        for n, e in enumerate(store.events()):
            if e["type"] == "leave":
                self.left[e["task"], e["session"]] = n, "", True
            elif e["type"] == "idea":  # said of the file, on the screen with the ideas
                self.left[e["repo"], e["file"]] = n, e["at"], not e["until"]

    def documents(self, result):
        """The results of the research and specs in this one that name their file: of a group, of each task in it."""
        all = [result] if "group" not in result else [r for name in result["group"] if (r := self.last.get(name)) and r.get("of") == result["task"]]
        return [r for r in all if r.get("task_type") in NEXT and r["status"] == "done" and self.file(r)]

    def after(self, result):
        """The step after each of them."""
        return [step for r in self.documents(result) if (step := self.step(r))]

    def offers(self, result):
        """Whether one of them still waits for the owner. What was left is not looked at, as that takes a call of git."""
        return any(self.step(r)["state"] == "offered" for r in self.documents(result) if not self.is_left(r) and self.step(r))

    def moved(self, result):
        """When the next step was last queued, or None."""
        return max((at for r in self.documents(result) for _, _, at in self.queued(r) if at), default=None)

    @staticmethod
    def file(result):
        named = ((result.get("report") or {}).get("file") or "").strip()
        return os.path.normpath(named) if named else ""

    def is_left(self, result):
        """What was said of its file before this result is not about it."""
        of_file = self.left.get((result["repo"], self.file(result)), (-1, "", False))
        return max(self.left.get((result["task"], result["session"]), (-1, "", False)), of_file if of_file[1] >= result["at"] else (-1, "", False))[2]

    def step(self, result):
        """What the page shows of the step after this research or spec, or None if there can't be one."""
        if result["task"] not in self.found:
            self.found[result["task"]] = self.look(result)
        return self.found[result["task"]]

    def look(self, r):
        queued, state = self.queued(r), self.state(r)
        if not state:
            return None
        stem, later = self.stem(r), self.reviewed_later(r)
        step = {"task": r["task"], "session": r["session"], "name": say.title(r["task"], r["repo"]), "stem": say.title(stem, r["repo"]),
                "from": r["task_type"], "type": NEXT[r["task_type"]], "file": self.file(r), "phases": self.phases(r), "numbers": self.numbers(r),
                "state": state, "left": self.is_left(r), "unread": decisions.broken(r["session"]), "queued": [self.named(name, r) | {"over": (store.FINISHED / f"{name}.toml").exists()} for name, _, _ in queued], "waits": [],
                "later": later and self.named(later["task"], r)}
        if state == "offered":
            step["waits"] = [self.named(name, r) | {"n": n} for name, (n, became) in self.holders(r).items() if became == "open"]
        return step

    @staticmethod
    def named(name, r):
        return {"id": name, "name": say.title(name, r["repo"])}

    def state(self, r):
        """queued | sent | open | reading | offered | gone. None if it was closed, or there is nothing to approve."""
        if self.queued(r):
            return "queued"
        if (r.get("of") or r["task"]) in self.sent:
            return "sent"
        became = outcome(self.root, self.refs, r)
        if became != "merged" or came_to_nothing(r):
            return "open" if became == "open" else None
        there, file = self.on_main(r["repo"]), self.file(r)
        if there is None:
            return "reading"
        if file in there:
            return "offered"
        if any(f.startswith(f"{file}/") for f in there):
            return None  # a folder is no document
        return "gone" if has_merge(self.root / r["repo"], self.refs[r["repo"]], r) else "reading"

    def on_main(self, name):
        """All files on the main of this repo, or None if that can't be read. In one go, as many results may ask."""
        if name not in self.files_on:
            repo, found = self.root / name, None
            try:
                ref = self.refs.get(name) or github.main_ref(repo)
                self.refs[name] = ref
                code, out = shell.git(repo, "ls-tree", "-r", "-z", "--name-only", ref)
                found = None if code else set(out.split("\0"))
            except (RuntimeError, OSError):
                self.refs.pop(name, None)
            self.files_on[name] = found
        return self.files_on[name]

    def queued(self, r):
        """The tasks that take this step, also those queued with the skill or the form."""
        since = datetime.fromisoformat(r.get("first") or r["at"])  # also one that was queued before changes were made to it
        return [f for f in self.files if f[1].get("type") == NEXT[r["task_type"]] and f[1].get("repo") == r["repo"]
                and self.file(r) in [os.path.normpath(s) for s in f[1].get("sources") or [] if isinstance(s, str)] and (not f[2] or f[2] >= since)]

    def numbers(self, r):
        """Which decisions are its own. Those of a group are numbered through, and one that came later belongs to no task in it."""
        if not r.get("of"):
            return list(range(1, len(decisions.decided(r)) + 1))
        before = 0
        for name, section in ((self.last[r["of"]].get("report") or {}).get("tasks") or {}).items():
            n = 0 if section.get("back") else len(section.get("decisions") or [])
            if name == r["task"]:
                return list(range(before + 1, before + n + 1))
            before += n
        return []

    @staticmethod
    def phases(r):
        return [p.strip() for p in r["report"].get("phases") or [] if p.strip()] if r["task_type"] == "spec" else []

    @staticmethod
    def stem(r):
        return r["task"].removesuffix(f"-{r['task_type']}")

    def holders(self, r):
        """{the task of its own that holds changes to this: (how many, what became of it)}"""
        kept, found = decisions.read(r["session"]), {}
        for n in map(str, self.numbers(r)):
            if name := kept.get(n, {}).get("task"):
                found[name] = found.get(name, 0) + 1
        return {name: (n, outcome(self.root, self.refs, done) if (done := self.last.get(name)) and done["status"] == "done" else "open")
                for name, n in found.items()}

    def reviewed_later(self, r):
        """A review that changed its PR after it was done, or None."""
        return next((o for o in self.last.values() if o.get("task_type") == "review" and r.get("pr") and (o.get("pr") or "").lower() == r["pr"].lower()
                     and o["at"] > r["at"] and (o.get("report") or {}).get("changes")), None)


def has_merge(repo, ref, r):
    """Whether main was fetched since this was merged. Before that it can't be told that a file isn't there."""
    pr = ref == "origin/main" and (r.get("pr") or r.get("branch") and github.unnamed_pr(repo, r["branch"]))
    if not pr:
        return True
    view = (github.ground(repo, r) or (None, None))[1] if r.get("base") and r.get("pr") else github.pr_view(repo, pr)
    # A stranded one only counts as merged because main has what is on its branch.
    return not view or not view["commit"] or view["state"] == "stranded" or stacking.within(repo, view["commit"], ref)


def let_go_of_unmade(config):
    """A change in a task of its own whose PR was closed is still to be made. Else the next task would wait for it forever.
    So is one that its session made after the PR was merged. Else nobody would notice that it isn't on main."""
    with github.reading(shown=True, part=True):
        steps = Steps(config)
        for r in steps.last.values():
            if r.get("task_type") in NEXT and r["status"] == "done" and any(d.get("task") or d.get("round") for d in decisions.read(r["session"]).values()) \
                    and steps.file(r) and (steps.step(r) or {}).get("state") == "offered":
                for name, (_, became) in steps.holders(r).items():
                    if became == "closed":
                        decisions.let_go(name)
                for number in late_rounds(steps.root / r["repo"], r["session"]):
                    decisions.let_go_of_round(r["session"], number)


def late_rounds(repo, session):
    """The follow-ups of this session whose commits came after its PR was merged."""
    return [e["round"] for e in store.events("result") if e["session"] == session and e.get("round") and e.get("pr") and e.get("head")
            and (view := github.pr_view(repo, e["pr"])) and view["state"] == "merged" and view.get("head") not in (None, e["head"])
            and stacking.within(repo, view["head"], e["head"])]


REFUSED = {"sent": "changes were sent to its session. Wait until they are made, or take them back first",
           "reading": "main wasn't fetched since this was merged. Open this task again first"}


def queue(config, task, session, asked, parts):
    """Queues the step after this one: a task for each of `parts`, [{"phase": its number, or 0 if there are none, "text": ...}].
    `asked` is {number: the owner's words} as the page showed them, and goes along. Returns the name of the first task.
    It holds the lock of the decisions meanwhile, so that two tabs can't queue it twice."""
    let_go_of_unmade(config)
    result = history.last_results().get(task)
    if not result or result["session"] != session or result.get("task_type") not in NEXT:
        raise store.Refused("this task has another report by now. Reload the page")
    with decisions.changing(session) as kept:
        with github.reading(shown=True, part=True):
            steps = Steps(config)
            step = steps.step(result) if steps.documents(result) else None
        if not step or step["state"] != "offered":
            state = step["state"] if step else ""
            raise store.Refused(f"it is queued already, as {step['queued'][0]['id']}" if state == "queued" else
                                f"{step['file']} isn't on main any more" if state == "gone" else REFUSED.get(state, "this isn't merged"))
        whole = result.get("of") or task
        decisions.being_made(whole)
        ended = decisions.outcomes()
        mine = {n: kept[n] for n in map(str, step["numbers"]) if decisions.mark_of(session, n, kept, ended) == "change"}
        if {n: d["want"] for n, d in mine.items()} != asked:
            raise store.Refused("what you want changed is different by now. Look at it again first")
        numbers = [p["phase"] for p in parts]
        if not numbers or numbers != sorted(set(numbers)) or not set(numbers) <= set(range(1, len(step["phases"]) + 1) if step["phases"] else [0]):
            raise store.Refused("its phases are different by now. Look at it again first")
        names = []
        with github.reading():  # main is read once, so what is refused is refused before the first is written
            there = Steps(config).on_main(result["repo"])
            if there is not None and step["file"] not in there:  # `add` takes one that was there once, and it would wait forever
                raise store.Refused(f"{step['file']} isn't on main any more")
            for part in parts:
                suffix = f"-phase-{part['phase']}" if part["phase"] else f"-{step['type']}"
                # After a task with one of the changes it always waits for the merge: it has to read the file as that left it.
                follows = {"after": names[-1:]} if names else {"after": [w["id"] for w in step["waits"]], "stack": False}
                names.append(tasks.add(result["repo"], steps.stem(result)[:60 - len(suffix)] + suffix, step["type"], part["text"], [step["file"]], **follows)["queued"])
        for d in mine.values():
            d["task"] = names[0]
        if mine:
            decisions.take_back_failed(whole)
    return names[0]
