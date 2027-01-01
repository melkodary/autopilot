"""Merges a finished task's PR when the owner presses "Merge" on the page, and then pulls main in their checkout.

Only the page calls this. There is no command for it, because a worker could run that.
"""
import json
import threading
import time
from pathlib import Path

import github
import shell
import stacking
import history
import store

SEEN = "number,url,state,isDraft,baseRefName,headRefOid,mergeable,mergeStateStatus,statusCheckRollup,isCrossRepository"
PASSED = ("SUCCESS", "NEUTRAL", "SKIPPED")
ORIGIN = "refs/remotes/origin/main"
SAME = "Nothing in your checkout changed."
one_at_a_time = threading.Lock()  # two in the same checkout would get in each other's way


def ask(repo, *args):
    code, out = shell.gh(repo, *args)
    try:
        return json.loads(out) if code == 0 else None
    except ValueError:
        return None


def checks(rollup):
    """(passed, running or failed, what to say about them)"""
    latest = {}  # a check that ran again is listed twice
    for c in sorted(rollup or [], key=lambda c: c.get("startedAt") or ""):
        latest[c.get("workflowName"), c.get("name") or c.get("context")] = c
    ended = {}
    for (_, name), c in latest.items():
        ended.setdefault(name, []).append(c.get("state") or (c.get("conclusion") if c.get("status") == "COMPLETED" else "PENDING"))
    all = [(name, how) for name, hows in ended.items() for how in hows]
    running = [name for name, how in all if how in ("PENDING", "EXPECTED")]
    failed = [name for name, how in all if how not in ("PENDING", "EXPECTED", *PASSED)]
    of = f"of {len(all)} check{'s' if len(all) > 1 else ''}"
    if failed:
        return "failed", f"{len(failed)} {of} failed: {', '.join(failed)}." + (f" {len(running)} still running." if running else "")
    if running:
        return "running", f"{len(running)} {of} {'is' if len(running) == 1 else 'are'} still running."
    if not all:
        return "none", "No checks ran on it."
    return "passed", "Its one check passed." if len(all) == 1 else f"All {len(all)} checks passed."


def about(config, task):
    """What the page shows of this task's PR: {can, text, tone}, and `again` if it may be different in a moment.
    If it can be merged, also its number and head, how it is merged, and whether a check failed. `conflict` is there if it
    has conflicts that its session can be asked to solve."""
    def no(text, tone="amber", **more):
        return {"can": False, "text": text, "tone": tone, **more}
    result = history.last_results().get(task)
    if not result or result["status"] != "done" or not github.PR_URL.fullmatch(result.get("pr") or ""):
        return no("This task has no finished PR to merge.")
    if now := next((c for c, prs in stacking.at_work(config) if c["task"] == task or result["pr"].lower() in prs), None):
        return no(f"The task {now['task']} is working on this PR now. Wait until it has ended.")
    last = history.last_results()
    for other, sent in history.sent().items():
        if (last.get(other, {}).get("pr") or "").lower() == result["pr"].lower():
            what = f"The session of {other} was asked to resolve the conflicts of this PR" if sent.get("conflict") else \
                f"What you want changed was sent to the session of {other}, and goes into this PR"
            return no(f"{what}. Wait until that is done, or take it back first.")
    repo = Path(config["root"]) / result["repo"]
    home = ask(repo, "repo", "view", "--json", "nameWithOwner,viewerDefaultMergeMethod")
    for wait in (1, 1, 2, 0):
        pr = home and ask(repo, "pr", "view", result["pr"], "--json", SEEN)
        if not pr or pr["state"] != "OPEN" or "UNKNOWN" not in (pr["mergeable"], pr["mergeStateStatus"]):
            break
        time.sleep(wait)  # GitHub works it out only once somebody asks
    if not pr:
        return no("GitHub can\u2019t be read now.", again=True)
    if not pr["url"].lower().startswith(f"https://github.com/{home['nameWithOwner']}/pull/".lower()):
        return no("This PR isn\u2019t in the GitHub repo of your checkout, so it can\u2019t be merged here.")
    if pr["state"] != "OPEN":
        github.pr_view(repo, result["pr"])  # for the queue, which shows it as it was last seen
        return no(f"It is {pr['state'].lower()} already.", "soft")
    solvable = {} if pr["isCrossRepository"] else {"conflict": True}  # nothing is pushed to a fork
    conflicts = pr["mergeable"] == "CONFLICTING" or pr["mergeStateStatus"] == "DIRTY"
    stacked = bool(stacking.built_on(result))
    if pr["baseRefName"] != "main":  # of a stacked one, the page already says which to merge first
        told = stacked and (stacking.latest(result) or {}).get("how") == "conflict"  # and whether it conflicts with that
        found = stacked and (conflicts or told) and clash(repo, result)
        if found:
            return no("" if told else "It conflicts with the PR it is built on.", **solvable)
        if found is None:
            return no("It can\u2019t be told now whether it conflicts with the PR it is built on.", again=True)
        return no("" if result.get("base") else f"It goes into {pr['baseRefName']}, not into main.", "soft")
    if conflicts:  # also of a draft
        if stacked and clash(repo, result) is False:
            return no("GitHub sees a conflict with main, but autopilot can merge this by itself. It does so within minutes, unless it is off.", again=True)
        return no("It conflicts with main." + (" It comes from a fork, so resolve that there." if not solvable else ""), **solvable)
    how, text = checks(pr["statusCheckRollup"])
    state = pr["mergeStateStatus"]
    if pr["isDraft"] or state == "DRAFT":
        return no("It is still a draft. Mark it as ready on GitHub first.")
    if "UNKNOWN" in (pr["mergeable"], state):
        return no("GitHub is still working out whether it can be merged.", again=True)
    if state == "BEHIND":
        return no("A rule of the repo wants it brought up to date with main first. Do that on GitHub.")
    if state == "BLOCKED":
        return no(f"A rule of the repo on GitHub blocks it. {text}", again=True)
    if state == "UNSTABLE" and how in ("none", "passed"):  # two runs with one name look like one that ran again
        how, text = "failed", "GitHub says that a check failed or is still running."
    if pr["isCrossRepository"]:  # the worker only said that this is its PR
        text += " It comes from a fork, so somebody else wrote it. Read it before you merge."
        how = "running" if how in ("none", "passed") else how  # not in green
    if "group" in result and home["viewerDefaultMergeMethod"] == "SQUASH":
        text += " Its tasks become one commit on main, so you can\u2019t take one of them back on its own after that."
    return {"can": True, "text": text, "tone": {"none": "soft", "passed": "green", "running": "amber", "failed": "red"}[how], "failed": how == "failed",
            "number": pr["number"], "head": pr["headRefOid"], "how": home["viewerDefaultMergeMethod"].lower(), "repo": home["nameWithOwner"]}


def clash(repo, result):
    """Whether git finds a conflict in this stacked PR, or None if that can't be told. GitHub alone doesn't know: once the PR
    below was squashed, it sees every change of that one twice."""
    try:
        return stacking.sides(repo, result).clash
    except RuntimeError:
        return None


def merge(config, task, head, failed):
    """Merges the commit that the page showed. `failed` is whether it showed a failed check too.
    Returns why main could not be pulled after it, or "". Raises Refused if it wasn't merged."""
    with one_at_a_time:
        pr = about(config, task)
        if not pr["can"]:
            raise store.Refused(f"Not merged. {pr['text'] or 'It goes into another PR, so merge that one first.'}")
        if pr["head"] != head:
            raise store.Refused("Not merged: something was pushed to it since this page read it. Look at it again first.")
        if pr["failed"] and not failed:
            raise store.Refused(f"Not merged, because of what changed since this page read it: {pr['text']}")
        result = history.last_results()[task]
        repo = Path(config["root"]) / result["repo"]
        _, out = shell.gh(repo, "api", "-X", "PUT", f"repos/{pr['repo']}/pulls/{pr['number']}/merge", "-f", f"merge_method={pr['how']}", "-f", f"sha={head}")
        try:
            said = json.loads(out)
        except ValueError:
            said = {}
        commit = said.get("sha") if said.get("merged") else None
        if not commit:  # the answer may have been lost on the way
            refused = str(said.get("status", "")).startswith("4")
            for wait in (0,) if refused else (0, 2, 3):
                time.sleep(wait)
                now = github.pr_view(repo, result["pr"])
                if now and now["state"] == "merged":
                    break
            else:
                raise store.Refused(f"Not merged. GitHub says: {said['message']}" if refused and said.get("message") else
                                    "GitHub didn\u2019t answer clearly, so it may be merged or not. Open the PR to see.")
            commit = now["commit"]
        store.append({"type": "merge", "task": task, "repo": result["repo"], "session": result["session"], "pr": result["pr"]})
        # So that it is known to be merged at once, also by what is shown without asking.
        if (github.pr_view(repo, result["pr"]) or {}).get("state") != "merged":  # GitHub can't be read now, or is behind
            github.remember(result["pr"], {"state": "merged", "branch": result["branch"], "into": "main", "commit": commit,
                                           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "fork": False})
        try:
            return pull(repo, commit)
        except Exception as err:  # it is merged, whatever goes wrong here
            return f"{type(err).__name__}: {err}."


def pull(repo, commit):
    """Moves the checkout's main forward to GitHub's, which has this commit by now. Returns why it could not, or "".
    It never stashes, resets, switches branches or makes a commit."""
    def git(*args):
        return shell.git(repo, *args)

    def within(one, other):
        return git("merge-base", "--is-ancestor", one, other)[0] == 0
    for wait in (1, 2, 0):
        fetched = git("fetch", "--quiet", "origin", f"+refs/heads/main:{ORIGIN}")[0] == 0
        if fetched and (not commit or within(commit, ORIGIN)):
            break
        time.sleep(wait)
    else:
        return f"your origin doesn\u2019t have the merge on its main. {SAME}" if fetched else f"it can\u2019t be fetched from GitHub now. {SAME}"
    there = git("rev-parse", "--verify", "--quiet", "refs/heads/main")[0] == 0
    if there and within(ORIGIN, "refs/heads/main"):
        return ""
    if there and not within("refs/heads/main", ORIGIN):
        return f"your main has commits that aren\u2019t on GitHub. {SAME}"
    if git("symbolic-ref", "--quiet", "HEAD")[1] != "refs/heads/main":
        if "branch refs/heads/main" in git("worktree", "list", "--porcelain")[1].splitlines():
            return f"main is open in another worktree. {SAME}"
        return "" if git("fetch", "--quiet", ".", f"{ORIGIN}:refs/heads/main")[0] == 0 else "git refused to move it."
    # What the owner set for their own merges must not stash their edits, or write over a file that git ignores.
    git("merge", "--quiet", "--ff-only", "--no-squash", "--no-autostash", "--no-overwrite-ignore", ORIGIN)
    if within(ORIGIN, "refs/heads/main"):
        return ""
    files = in_the_way(repo)
    return f"your own changes in {', '.join(files[:3])}{' and more' if len(files) > 3 else ''} are in the way. {SAME}" if files else "git refused to move it."


def in_the_way(repo):
    """The files that main changes and the owner has changed too, or has where main adds one."""
    def names(*args):
        return {n for n in shell.git(repo, "diff", "--name-only", "--no-renames", "-z", *args)[1].split("\0") if n}
    return sorted(names("HEAD") & names("HEAD", ORIGIN) | {n for n in names("--diff-filter=A", "HEAD", ORIGIN) if (repo / n).exists()})
