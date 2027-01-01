"""Merges a finished task's PR, and then pulls main in the owner's checkout. together.py calls this for one PR, and does the same
for a stack of them.

That is for the page when the owner presses "Merge", and for auto_merge.py with a task that merges by itself. There is no command for
it, because a worker could run that.
"""
import fcntl
import json
import time
from contextlib import contextmanager
from pathlib import Path

import github
import shell
import stacking
import history
import store

SEEN = "number,url,state,isDraft,headRefName,baseRefName,headRefOid,mergeable,mergeStateStatus,statusCheckRollup,isCrossRepository"
PASSED = ("SUCCESS", "NEUTRAL", "SKIPPED")
ORIGIN = "refs/remotes/origin/main"
SAME = "Nothing in your checkout changed."
WAYS = {"merge": "mergeCommitAllowed", "rebase": "rebaseMergeAllowed", "squash": "squashMergeAllowed"}  # the first two keep the commits


@contextmanager
def one_at_a_time(wait=True):
    """Two in the same checkout would get in each other's way, also when one is of the page and the other of `watch`. Without `wait`
    it gives whether nobody is at it."""
    with (store.LOCAL / "merge.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            free = False
        else:
            free = True
        yield free


def ask(repo, *args):
    code, out = shell.gh(repo, *args)
    try:
        return json.loads(out) if code == 0 else None
    except ValueError:
        return None


def checks(rollup):
    """(passed, running, failed or none, what to say about them)"""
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


def allowed(repo, home):
    """Which of WAYS GitHub lets into main: by the repo's settings, and by the rules for main as far as they can be read."""
    name, ways = home["nameWithOwner"], {way for way, key in WAYS.items() if home.get(key)}
    rules = ask(repo, "api", f"repos/{name}/rules/branches/main")
    for rule in rules if isinstance(rules, list) else []:
        if rule.get("type") == "required_linear_history":
            ways.discard("merge")
        elif rule.get("type") == "pull_request" and (only := (rule.get("parameters") or {}).get("allowed_merge_methods")):
            ways &= set(only)
    older = ask(repo, "api", f"repos/{name}/branches/main/protection") if "merge" in ways else None  # nothing, unless the owner may see it
    if isinstance(older, dict) and (older.get("required_linear_history") or {}).get("enabled"):
        ways.discard("merge")
    return ways


def way_of_group(repo, home, number):
    """How a group's PR is merged, so that each task's commits reach main where GitHub allows that: (how, what to say of it,
    its colour). How is None if it can't be merged now."""
    ways, later = allowed(repo, home), "Taking one task back can still conflict with a later one."
    if "merge" in ways:
        return "merge", f"A merge commit keeps the commits of each task on main. {later}", "soft"
    can = None
    if "rebase" in ways:
        for wait in (1, 2, 0):
            can = (ask(repo, "api", f"repos/{home['nameWithOwner']}/pulls/{number}") or {}).get("rebaseable")
            if can is not None:
                break
            time.sleep(wait)  # GitHub works this out only once somebody asks, too
        if can:
            return "rebase", f"Its commits go to main one by one. {later}", "soft"
        if can is None:
            return None, "GitHub is still working out whether its commits can go to main one by one.", "amber"
    if "squash" in ways:
        why = "GitHub can\u2019t rebase this PR" if "rebase" in ways else "This repo only allows squashing"
        return "squash", f"{why}, so the tasks become one commit on main. You can\u2019t take one of them back on its own after that.", "amber"
    return None, "GitHub can\u2019t rebase this PR, and the repo allows no other way to merge it." if "rebase" in ways else "The repo\u2019s rules on GitHub allow no way to merge it.", "amber"


def no(text, tone="amber", **more):
    return {"can": False, "text": text, "tone": tone, **more}


def worked_on(config, result):
    """Why this PR has to wait for a worker, or for GitHub, or None."""
    link = result["pr"].lower()
    if link in history.being_merged():
        return "GitHub is still merging this PR."
    if now := next((c for c, prs in stacking.at_work(config) if c["task"] == result["task"] or link in prs), None):
        return f"The task {now['task']} is working on this PR now. Wait until it has ended."
    last = history.last_results()
    for other, sent in history.sent().items():
        if (last.get(other, {}).get("pr") or "").lower() == link:
            what = f"The session of {other} was asked to resolve the conflicts of this PR" if sent.get("conflict") else \
                f"What you want changed was sent to the session of {other}, and goes into this PR"
            return f"{what}. Wait until that is done, or take it back first."
    return None


def read_home(repo):
    return ask(repo, "repo", "view", "--json", ",".join(("nameWithOwner", "viewerDefaultMergeMethod", *WAYS.values())))


def read_pr(repo, link):
    """What GitHub says of this PR, or None."""
    for wait in (1, 1, 2, 0):
        pr = ask(repo, "pr", "view", link, "--json", SEEN)
        if not pr or pr["state"] != "OPEN" or "UNKNOWN" not in (pr["mergeable"], pr["mergeStateStatus"]):
            break
        time.sleep(wait)  # GitHub works it out only once somebody asks
    return pr


def elsewhere(home, pr):
    return not pr["url"].lower().startswith(f"https://github.com/{home['nameWithOwner']}/pull/".lower())


def conflicting(pr):
    return pr["mergeable"] == "CONFLICTING" or pr["mergeStateStatus"] == "DIRTY"


def fit(pr):
    """What its checks and the repo's rules say of merging a PR without a conflict: {can, text, tone}, and if it can be, whether a check failed."""
    how, text = checks(pr["statusCheckRollup"])
    state = pr["mergeStateStatus"]
    if pr["isDraft"] or state == "DRAFT":
        return no("It is still a draft. Mark it as ready on GitHub first.")
    if "UNKNOWN" in (pr["mergeable"], state):
        return no("GitHub is still working out whether it can be merged.", again=True)
    if state == "BEHIND":
        return no("A rule of the repo wants it brought up to date with main first. Do that on GitHub.")
    if state == "BLOCKED":
        return no(f"A rule of the repo on GitHub blocks it. {text}", again=True, checks=how)
    if state == "UNSTABLE" and how in ("none", "passed"):  # two runs with one name look like one that ran again
        how, text = "failed", "GitHub says that a check failed or is still running."
    ended = how
    if pr["isCrossRepository"]:  # the worker only said that this is its PR
        text += " It comes from a fork, so somebody else wrote it. Read it before you merge."
        how = "running" if how in ("none", "passed") else how  # not in green
    return {"can": True, "text": text, "tone": {"none": "soft", "passed": "green", "running": "amber", "failed": "red"}[how], "failed": how == "failed", "checks": ended}


def about(config, task, given=None):
    """What the page shows of this task's PR: {can, text, tone}, and `again` if it may be different in a moment.
    If it can be merged, also its number and head, how it is merged, and whether a check failed. Of a group, `way` says what
    that does to its commits. `conflict` is there if it
    has conflicts that its session can be asked to solve. `checks` is how those on GitHub ended, as checks() says, if it got that far.
    together.py has the same for a stack.

    `given` stands in for the task's result here and below, for a PR of a session that the owner adopted. adopted.as_result() makes it. Nobody
    can be sent its conflicts, so `conflict` is never there."""
    result = given or history.last_results().get(task)
    if not result or result["status"] != "done" or not github.PR_URL.fullmatch(result.get("pr") or ""):
        return no("This task has no finished PR to merge.")
    if why := worked_on(config, result):
        return no(why, again=result["pr"].lower() in history.being_merged())
    repo = Path(config["root"]) / result["repo"]
    home = read_home(repo)
    pr = home and read_pr(repo, result["pr"])
    if not pr:
        return no("GitHub can\u2019t be read now.", again=True)
    if elsewhere(home, pr):
        return no("This PR isn\u2019t in the GitHub repo of your checkout, so it can\u2019t be merged here.")
    if pr["state"] != "OPEN":
        github.pr_view(repo, result["pr"])  # for the queue, which shows it as it was last seen
        return no(f"It is {pr['state'].lower()} already.", "soft")
    solvable = {} if pr["isCrossRepository"] or given else {"conflict": True}  # nothing is pushed to a fork
    stacked = bool(stacking.built_on(result))
    if pr["baseRefName"] != "main":  # of a stacked one, the page already says which to merge first
        told = stacked and (stacking.latest(result) or {}).get("how") == "conflict"  # and whether it conflicts with that
        found = stacked and (conflicting(pr) or told) and clash(repo, result)
        if found:
            return no("" if told else "It conflicts with the PR it is built on.", **solvable)
        if found is None:
            return no("It can\u2019t be told now whether it conflicts with the PR it is built on.", again=True)
        return no("" if result.get("base") else f"It goes into {pr['baseRefName']}, not into main.", "soft")
    if conflicting(pr):  # also of a draft
        if stacked and clash(repo, result) is False:
            return no("GitHub sees a conflict with main, but autopilot can merge this by itself. It does so within minutes, unless it is off.", again=True)
        how = " It comes from a fork, so resolve that there." if pr["isCrossRepository"] else " Ask its session to resolve it, or queue a PR review that links it." if given else ""
        return no(f"It conflicts with main.{how}", **solvable)
    found = fit(pr)
    if not found["can"]:
        return found
    merged_by, way = home["viewerDefaultMergeMethod"].lower(), {}
    if "group" in result:
        merged_by, said, colour = way_of_group(repo, home, pr["number"])
        if not merged_by:
            return no(said, again=True)
        way = {"way": {"text": said, "tone": colour}}
    return {**found, "number": pr["number"], "head": pr["headRefOid"], "how": merged_by, "repo": home["nameWithOwner"], **way}


def clash(repo, result):
    """Whether git finds a conflict in this stacked PR, or None if that can't be told. GitHub alone doesn't know: once the PR
    below was squashed, it sees every change of that one twice."""
    try:
        return stacking.sides(repo, result).clash
    except RuntimeError:
        return None


def check(config, task, head, failed, how=None, against=None, given=None):
    """What about() says, if it can be merged as the page showed it: this commit, `failed` whether it showed a failed check
    too, and `how` the way it named. `against` is given if it merges by itself: it gets what about() says now, and returns why
    not, or None. Else it raises Refused."""
    pr = about(config, task, given)
    if not pr["can"]:
        raise store.Refused(f"Not merged. {pr['text'] or 'It goes into another PR, so merge that one first.'}")
    if pr["head"] != head:
        raise store.Refused("Not merged: something was pushed to it since this page read it. Look at it again first.")
    if pr["failed"] and not failed:
        raise store.Refused(f"Not merged, because of what changed since this page read it: {pr['text']}")
    if not how and "way" in pr:  # a tab from before the page said how a group is merged
        raise store.Refused("Not merged: reload the page first. It now says how the tasks\u2019 commits get to main.")
    if how and pr["how"] != how:
        raise store.Refused("Not merged: GitHub would now merge it in another way than this page said. Look at it again first.")
    if against and (why := against(pr)):
        raise store.Refused(f"Not merged. {why}")
    return pr


def land(config, task, pr, auto=False, given=None):
    """Merges the PR that check() gave. `auto` is whether it merges by itself. Returns why main could not be pulled after it, or "". Raises Refused if it wasn't merged."""
    result = given or history.last_results()[task]
    repo = Path(config["root"]) / result["repo"]
    _, out = shell.gh(repo, "api", "-X", "PUT", f"repos/{pr['repo']}/pulls/{pr['number']}/merge", "-f", f"merge_method={pr['how']}", "-f", f"sha={pr['head']}")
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
    # So that it is known to be merged at once, also by what is shown without asking.
    view = github.pr_view(repo, result["pr"]) or {}
    if view.get("state") != "merged":  # GitHub can't be read now, or is behind
        view = {"state": "merged", "branch": result["branch"], "commit": commit, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "fork": False}
    if auto:  # nobody waits for the answer, so the line says whether main was pulled
        github.remember(result["pr"], view | {"into": "main"})
        left = pulled(repo, commit)
        write_down(result, view, auto=True, **({"not_pulled": left} if left else {}))
        return left
    write_down(result, view)
    return pulled(repo, commit)


def write_down(result, view, **more):
    """That this PR is merged into main, with what GitHub says of it."""
    store.append({"type": "merge", "origin": result.get("origin", "worker"), **{k: result[k] for k in ("task", "repo", "session", "pr")}, **more})
    github.remember(result["pr"], view | {"into": "main"})


def pulled(repo, commit):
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
