"""Whether a finished task gave what its type says, looked at once, when its run ends.

A result that doesn't fit is still done: `misfit` is what the page says of it beside "Merge". A custom task that
changed nothing has only its report, which `only_report` marks.
"""
import os

import github
import groups
import shell

RESEARCH = "docs/research"
MOST = 3  # files named in one line


def look(repo, task, result):
    """What to add to the result: `only_report`, `misfit` or nothing. Nothing either if that can't be told."""
    if task.get("group"):
        return look_group(repo, task, result)
    kind = task.get("type")
    try:
        if kind == "custom":
            return {"only_report": True} if not result["pr"] and not has_commits(repo, result) else {}
        said = kind and misfit(repo, kind, task["sources"], result)
    except (RuntimeError, OSError):
        return {}
    return {"misfit": said} if said else {}


def look_group(repo, task, result):
    """The same for a group, where each task is judged by its own commits, not by the whole PR."""
    sections = result["report"]["tasks"]
    ran = [m for m in task["group"] if (sections.get(m["id"]) or {}).get("status") in ("done", "partial")]
    try:
        # A task that was left out asks its own question, so only what ran counts here.
        if ran and all(m.get("type") == "custom" for m in ran) and not result["pr"] and not has_commits(repo, result):
            return {"only_report": True}
        judged = [m for m in ran if sections[m["id"]]["status"] == "done" and m.get("type") in ("build", "spec", "research")]
        if judged and not result["pr"] and not shell.git(repo, "remote", "get-url", "origin")[0]:
            return {"misfit": "These tasks should end in a PR. When the group finished, it had none."}
        of_task, found = groups.changed(repo, start_of(repo, result), result["branch"]), []
        for m in judged:
            # One with no commits at all is marked as that already.
            if m["id"] in of_task:  # also when its commits leave nothing changed, such as a file added and then deleted
                if said := judge(m["type"], sections[m["id"]].get("file"), of_task[m["id"]], True):
                    found.append(f"In {m['id']}: {said}")
    except (RuntimeError, OSError):
        return {}
    return {"misfit": " ".join(found)} if found else {}


def start_of(repo, result):
    """What its branch started from: main, or the PR it is stacked on."""
    if result.get("base"):
        return result["base"]["head"]
    try:
        return github.main_ref(repo)
    except RuntimeError:
        return "origin/main"  # as last fetched, which the branch started from


def has_commits(repo, result):
    """Whether its branch has commits of its own, beyond main or the PR it is stacked on."""
    branch = result["branch"]
    if shell.git(repo, "rev-parse", "--verify", "--quiet", branch)[0]:
        return False  # no such branch
    code, count = shell.git(repo, "rev-list", "--count", f"{start_of(repo, result)}..{branch}")
    return bool(code) or count != "0"


def misfit(repo, kind, sources, result):
    """What is off about this result, in words for the owner, or nothing."""
    report = result["report"] or {}
    if kind == "review":
        wanted = next(m[0] for s in sources if (m := github.PR_URL.match(s)))
        said = github.PR_URL.search(report.get("pr") or "")
        if said and said[0].lower() == wanted.lower():
            return ""
        return f"A review works on the PR in its sources. When it finished, this one reported {said[0] if said else 'no PR'}."
    changes = changed(repo, result)
    return "" if changes is None else judge(kind, report.get("file"), changes)


def judge(kind, file, changes, has_pr=None):
    """The same for a build, a spec or research, from the file it names and what it changed. Without `has_pr`, there is
    a PR if something changed."""
    has_pr, file = bool(changes) if has_pr is None else has_pr, file and os.path.normpath(file) or ""
    if kind == "build":
        return "" if has_pr else "A build should end in a PR. When it finished, this one had none."
    if kind == "spec":
        start = "A spec task should add or change its spec file. When it finished, this one "
        if not has_pr:
            return start + "had no PR."
        if not file:
            return start + "named no such file."
        return "" if any(path == file and how != "removed" for how, path in changes) else start + f"had not changed {file}."
    start = f"A research task should add one file in {RESEARCH}/. When it finished, this one "
    if not has_pr:
        return start + "had no PR."
    if ("added", file) not in changes or os.path.dirname(file) != RESEARCH:
        added = [path for how, path in changes if how == "added" and os.path.dirname(path) == RESEARCH]
        return start + (f"named {file or 'no file'} as it, which it did not add there." if added else "had added none there.")
    others = [path for _, path in changes if path != file]
    if not others:
        return ""
    return start + f"also changed {', '.join(others[:MOST])}{' and more' if len(others) > MOST else ''}."


def changed(repo, result):
    """[(added, modified, removed or renamed, path)] of what the PR changes, as GitHub lists it. In a repo with no
    remote the branch stands in for the PR. Empty if there is no PR, and None if that can't be told."""
    if shell.git(repo, "remote", "get-url", "origin")[0]:
        code, out = shell.git(repo, "-c", "core.quotePath=false", "diff", "--name-status", "--no-renames", f"main...{result['branch']}")
        words = {"A": "added", "D": "removed"}
        return None if code else [(words.get(how, "modified"), path) for how, path in (line.split("\t", 1) for line in out.splitlines())]
    if not result["pr"]:
        return []
    _, _, _, owner, name, _, number = result["pr"].split("/")
    code, out = shell.gh(repo, "api", f"repos/{owner}/{name}/pulls/{number}/files", "--paginate", "--jq", ".[] | [.status, .filename] | @tsv")
    if code:
        return None
    changes = [tuple(line.split("\t", 1)) for line in out.splitlines()]
    if not result.get("base"):
        return changes
    # A stacked PR also lists what it took in from a newer main than the PR below it has. That is not its change.
    main = github.main_ref(repo)

    def at(commit, path):
        return shell.git(repo, "rev-parse", "--verify", "--quiet", f"{commit}:{path}")[1]
    return [(how, path) for how, path in changes if at(result["head"], path) != at(main, path)]
