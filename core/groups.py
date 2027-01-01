"""What is particular to a group of tasks, once it runs: what autopilot works out from its report, and what it warns of."""
import re

import shell
import taskfile

TRAILER = re.compile(r"^Autopilot-Task: (\S+)[ \t]*$", re.M)  # the line that ends the message of each commit of a task
MANY = 4  # tasks, above which a run may not have time for them all


def settle(report, after):
    """Adds to a group's report what the worker doesn't say: the group's status, and what every report has.
    `after` is {task: what it waits for}. A task that is blocked, and waits for one that is blocked too, goes `back`
    in line as if it had not run: it could not be done either, but has no question of its own."""
    sections = report["tasks"]
    for name, s in sections.items():
        if s["status"] == "blocked" and any(sections.get(a, {}).get("status") == "blocked" for a in after.get(name, [])):
            s["back"] = True
    ran = {name: s for name, s in sections.items() if not s.get("back")}

    def every(part):
        return [item for s in ran.values() for item in s.get(part) or []]
    return report | {"status": "done" if any(s["status"] in ("done", "partial") for s in ran.values()) else "blocked",
                     "built": tally(sections), "changes": every("changes"), "decisions": every("decisions"), "left": every("left"),
                     "question": {"ask": "", "why": "", "recommend": ""}}


def tally(sections):
    """"2 done, 1 question"."""
    counts = [(sum(s["status"] == status and not s.get("back") for s in sections.values()), status) for status in ("done", "partial", "blocked")]
    said = {"done": ("done", "done"), "partial": ("partly done", "partly done"), "blocked": ("question", "questions")}
    parts = [f"{n} {said[status][n > 1]}" for n, status in counts if n]
    if back := sum(bool(s.get("back")) for s in sections.values()):
        parts.append(f"{back} back in line")
    return ", ".join(parts)


def marked(repo, ref, branch):
    """The tasks that have a commit on the branch which ref doesn't have."""
    code, out = shell.git(repo, "log", "--format=%B", f"{ref}..{branch}")
    return set() if code else set(TRAILER.findall(out))


def changed(repo, ref, branch):
    """{task: [(added, modified or removed, path)]} of what its own commits on the branch changed."""
    code, out = shell.git(repo, "-c", "core.quotePath=false", "log", "--reverse", "--name-status", "--no-renames",
                          "--format=%x01%B%x02", f"{ref}..{branch}")
    if code:
        raise RuntimeError("can't read its commits")
    found, words = {}, {"A": "added", "D": "removed"}
    for commit in out.split("\x01")[1:]:
        message, _, files = commit.partition("\x02")
        for name in TRAILER.findall(message):
            paths = found.setdefault(name, {})
            for how, path in (line.split("\t", 1) for line in files.splitlines() if "\t" in line):
                if paths.get(path) == "added" and how == "D":  # its own draft, which is not in the PR
                    del paths[path]
                elif not (paths.get(path) == "added" and how == "M"):  # a later fix of a new file leaves it new
                    paths[path] = words.get(how, "modified")
    return {name: [(how, path) for path, how in paths.items()] for name, paths in found.items()}


def check_commits(repo, ref, branch, report, types):
    """A task that is done has a commit of its own. If not, its section says so, and the status stays. A custom task
    that lists no commit only had an answer to give. `types` is {task: its type}."""
    there = marked(repo, ref, branch)
    for name, s in report["tasks"].items():
        answer = types.get(name) in ("", "custom") and not s.get("commits")
        if s["status"] == "done" and name not in there and not answer:
            s["unmarked"] = True


def warnings(group, call):
    """What the owner should know before a group runs, in words. `group` is the task with its `members`, and `held_by`
    the (task, what it waits for) that are outside it and not merged. `call` names a task."""
    members, found = group["members"], []
    if held := group.get("held_by"):
        found.append(f"\u201c{call(held[0][0])}\u201d waits for {call(held[0][1])} to be merged. The whole group waits with it.")
    fable = [m for m in members if "fable" in m["model"]]
    if fable and len(fable) < len(members):
        found.append(f"\u201c{call(fable[0]['id'])}\u201d is set to Fable, so the whole group waits when the weekly Fable limit is over its mark.")
    builds = [m for m in members if m.get("type") == "build"]
    documents = [m for m in members if m.get("type") in ("spec", "research")]
    if builds and documents:
        found.append(f"\u201c{call(documents[0]['id'])}\u201d writes documents and \u201c{call(builds[0]['id'])}\u201d builds. Merging approves the one and ships the other.")
    if len(members) > MANY:
        found.append(f"{len(members)} tasks may take longer than the hours that one run gets.")
    return found


def uses_fable(task):
    return any("fable" in model for model in taskfile.uses(task))
