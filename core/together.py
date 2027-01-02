"""Merges PRs that are built on each other, through one stack on GitHub: what the page shows of them, and what its button does.

The stack is made only for the merge, with just the PRs that are merged then, because GitHub rewrites the branches of those that
stay in one. The ledger has a `stack_merge` line for each step. So whoever comes next, also in another program, knows a merge that
isn't over, and a stack that was left behind. For one PR it is what merging.py does, unless that is in a stack on GitHub.
"""
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path

import decisions
import github
import history
import merging
import say
import shell
import stacking
import stacks
import store

LOOKS, BETWEEN = 60, 2  # how often to ask whether GitHub is done, and the seconds between: 2 minutes, also if its answers are slow
HOLDS = 3600  # seconds that a refusal counts, if nothing changes
LOST = 300  # seconds until a merge that GitHub never confirmed can be taken as not begun
FORGOTTEN = 86400  # seconds that GitHub knows a merge
LATE = 5  # seconds until PRs that are still open are looked up again
PATIENCE = 40  # seconds to wait for catch_up()
LOCK = store.LOCAL / "stack.lock"  # has whoever pushes to stacked PRs, or merges them
refusals = []  # [{prs: {link: commit}, main, text, at}]: the stacks that GitHub didn't take
WORDS = {"ready": ("Ready", "green"), "conflict": ("Conflict", "amber"), "updating": ("Updating", "amber"), "elsewhere": ("Goes elsewhere", "amber"),
         "busy": ("Being worked on", "amber"), "partly": ("Partly done", "soft"), "draft": ("Draft", "soft"), "held": ("Not ready", "amber"),
         "unread": ("Can\u2019t be read", "amber"), "waits": ("Waits", "soft"), "merging": ("Merging", "soft"), "stopped": ("Not merged", "red"), "merged": ("Merged", "purple")}
UNCLEAR = "It may be merged or not. Open the PR to see."
STILL = "GitHub is still merging these."


def name(result):
    return say.group_title(result["group"], result["repo"]) if "group" in result else say.title(result["task"], result["repo"])


def quote(words):
    return f"It says: \u201c{words}\u201d"


# What the page shows.

def members(config, task, results):
    """The results of the stack that this task's PR is in, the lowest first, as GitHub has them now. Or []."""
    related = stacking.family(results, task)
    root = Path(config["root"])
    if sum(map(stacking.own_pr, related.values())) < 2:
        return []
    with github.reading():
        github.ask_ahead([], [(root / r["repo"], r) for r in related.values()])
        line = stacking.stacks(related, lambda r: stacking.standing(root / r["repo"], r)).get(task, [])
    return [results[name] for name in line]


def about_stack(config, task, seen=None, fresh=False):
    """What the page shows of the stack that this task's PR is in, or None if it is in none. `prs` has each of them, the lowest first, and
    `can` the tasks up to where they can be merged now. `says` is the line about all of them. `finished` is there if a merge that
    went on without the page was over just now. What GitHub said of each open PR goes into `seen`, by its link.
    `fresh` is for a merge, as for github.read_home()."""
    finished = go_on(config, task)
    results = history.last_results()
    found = members(config, results.get(task, {}).get("of") or task, results)
    if not found:
        return {"prs": [], "can": [], "says": None, "finished": finished} if finished else None
    repo = Path(config["root"]) / found[0]["repo"]
    home, merged = github.read_home(repo, fresh), github.known()

    def read(link):
        if link in merged:  # it stays as it is
            return {"state": "MERGED", "headRefOid": merged[link].get("head")}
        return merging.read_pr(repo, link)
    with ThreadPoolExecutor(len(found)) as pool:
        raw = list(pool.map(lambda r: home and read(r["pr"]), found))
    if seen is not None:
        seen |= {r["pr"]: pr for r, pr in zip(found, raw, strict=True) if pr and pr["state"] == "OPEN"}
    prs, below = [], None
    for result, pr in zip(found, raw, strict=True):
        state, text, more = ("merged", "", {}) if pr and pr["state"] == "MERGED" else judge(config, repo, home, result, pr, below)
        prs.append({"task": result["task"], "name": name(result), "pr": result["pr"], "number": int(result["pr"].rsplit("/", 1)[1]), "state": state, "text": text,
                    "tone": "soft", "failed": False, "head": pr["headRefOid"] if pr else None, **more})
        if state != "merged":
            below = (result, pr)
    left = [p for p in prs if p["state"] != "merged"]
    can = []
    for p in left:
        if p["state"] != "ready":
            break
        can.append(p["task"])
    grouped = any("group" in results[p["task"]] for p in left)
    merged_by, way = home["viewerDefaultMergeMethod"].lower() if home else "squash", None
    if grouped and can:
        can = can[:1]
        if "group" in results[can[0]]:  # only it is merged now, in its own way
            merged_by, said, tone = merging.way_of_group(repo, home, left[0]["number"])
            way = {"text": said, "tone": tone}
            if not merged_by:
                left[0] |= {"state": "held", "text": said, "tone": tone}
                can = []
    refused = refusal(repo, left) if len(left) > 1 else None
    if refused:
        can = can[:1]
    pending = next((m for p in left if (m := history.being_merged().get(p["pr"].lower()))), None)
    last = None if pending else stopped(left)
    for at, p in enumerate(left):
        if pending:
            p["state"], can = "merging" if p["pr"].lower() in history.being_merged() else "waits", []
        elif p["state"] == "ready" and any(b["state"] not in ("ready", "stopped") for b in left[:at]):
            p |= {"state": "waits", "text": f"{left[at - 1]['name']} has to be merged first."}
        elif last and p["task"] == last["at"] and p["state"] == "ready":
            p["state"] = "stopped"
    for p in prs:
        p["word"], p["colour"] = WORDS[p["state"]]
    if pending:
        says = {"text": STILL, "tone": "soft"} if pending.get("uuid") else {"text": f"GitHub didn\u2019t answer clearly. {UNCLEAR}", "tone": "amber"}
    elif last:
        says = {"text": last["text"], "tone": "red"}
    elif refused:
        says = {"text": refused, "tone": "soft"}
    else:
        says = line(left, can, grouped, merged_by)
    return {"prs": prs, "can": can, "how": merged_by, "says": says, "pending": bool(pending), "stopped": bool(last), **({"way": way} if way else {}),
            **({"finished": finished} if finished else {})}


def answer(config, task):
    """What the page is told of this task's PR, with its `stack` if it is in one."""
    seen = {}
    stack = about_stack(config, task, seen)  # first, as it may find that a merge is over
    return merging.about(config, task, seen=seen) | ({"stack": stack} if stack else {})


def judge(config, repo, home, result, pr, below):
    """How this PR is, apart from those under it: (its state, what to say of it, and its colour and whether a check failed if it is ready).
    `below` is the open one it is built on: (its result, what GitHub says of it)."""
    if not home or not pr:
        return "unread", "GitHub can\u2019t be read now.", {}
    if merging.elsewhere(home, pr) or not github.PR_URL.fullmatch(result["pr"]):
        return "held", "It isn\u2019t in the GitHub repo of your checkout, so it can\u2019t be merged here.", {}
    if pr["state"] != "OPEN":
        return "held", f"It is {pr['state'].lower()}.", {}
    if why := merging.worked_on(config, result):
        return "busy", why, {}
    if result["status"] != "done":
        return "partly", "It is only partly done.", {}
    if pr["isCrossRepository"]:
        return "held", "It comes from a fork, so merge it on GitHub.", {}
    under = below and below[1]
    into = under["headRefName"] if under else "main"
    if below and not under:
        return "unread", "The PR it is built on can\u2019t be read now.", {}
    if pr["baseRefName"] != into:
        ours = result.get("base") and pr["baseRefName"] in stacking.chain(result["base"])
        return "elsewhere", f"It goes into {pr['baseRefName']}, not into {into}." + (" Autopilot changes that within minutes, unless it is off." if ours else ""), {}
    told = below and (stacking.latest(result) or {}).get("how") == "conflict"
    if merging.conflicting(pr) or told:
        clash = merging.clash(repo, result)
        if clash is None:
            return "unread", "It can\u2019t be told now whether it has conflicts.", {}
        if clash:
            return "conflict", f"It conflicts with {name(below[0]) if below else 'main'}.", {}
        if not below:
            return "updating", "Autopilot brings what changed on main into it within minutes, unless it is off.", {}
    if under:
        here, there = (github.fetch_branch(repo, p["headRefName"]) for p in (pr, under))
        if (here, there) != (pr["headRefOid"], under["headRefOid"]):
            return "unread", "Something is being pushed to it, or to the PR it is built on.", {}
        if not stacking.within(repo, there, here):
            return "updating", f"Autopilot brings what changed in {name(below[0])} into it within minutes, unless it is off.", {}
    found = merging.fit(pr)
    if not found["can"]:
        return "draft" if pr["isDraft"] else "held", found["text"], {}
    return "ready", found["text"], {k: found[k] for k in ("tone", "failed")}


def line(left, can, grouped, how):
    """What the owner should know before they press the button."""
    stuck = next((p for p in left if p["state"] not in ("ready", "waits")), None)
    if stuck:
        text = f"{stuck['name']}: {stuck['text'][:1].lower() + stuck['text'][1:]}" + (f" Until then only {say.listed([p['name'] for p in left if p['task'] in can])} can be merged." if can else "")
        return {"text": text, "tone": "amber"}
    warn = [f"{p['name']}: {p['text']}" for p in left if p["tone"] in ("red", "amber")]
    if warn:
        return {"text": " ".join(warn), "tone": "red" if any(p["tone"] == "red" for p in left) else "amber"}
    if grouped and len(left) > 1:
        return {"text": "A group is merged in its own way, so these are merged one by one.", "tone": "soft"}
    if len(left) == 1:
        return {"text": "The others are merged, so this one goes to main next.", "tone": "soft"}
    each = {"squash": "each as its own commit", "merge": "each with a merge commit", "rebase": "with all their commits"}[how]
    return {"text": f"They go to main in this order, {each}.", "tone": "soft"}


def stopped(left):
    """Where the last merge of these stopped after it had merged some, as long as the rest of it is still open: {at, text}. Or None."""
    links = {p["pr"] for p in left}
    last = next((m for m in reversed(history.stack_merges().values()) if links & {p["pr"] for p in m["prs"]}), None)
    rest = [p for p in last["prs"] if p["task"] not in last["merged"]] if last and last.get("merged") else []
    return {"at": rest[0]["task"], "text": last["text"]} if rest and {p["pr"] for p in rest} <= links else None


def main_now(repo):
    try:
        return shell.git(repo, "rev-parse", github.main_ref(repo))[1] or None
    except RuntimeError:
        return None


def refusal(repo, left):
    """Why GitHub didn't take a stack of these PRs, if nothing has changed since. Or None."""
    heads = {p["pr"]: p["head"] for p in left}
    refusals[:] = [r for r in refusals if time.monotonic() - r["at"] < HOLDS]
    found = [r for r in refusals if all(heads.get(pr) == head for pr, head in r["prs"].items())]
    now = main_now(repo) if found else None
    return next((r["text"] for r in found if now in (None, r["main"])), None)


def not_taken(repo, prs, text):
    """Keeps why these PRs can't be merged together, for refusal(), and says it."""
    refusals.append({"prs": {p["pr"]: p["head"] for p in prs}, "main": main_now(repo), "text": text, "at": time.monotonic()})
    return store.Refused(text)


def one_by_one(words):
    return f"GitHub can\u2019t merge this stack in one go, so merge it one by one. {quote(words)}"


# The merge.

def note(entry, **more):
    """Writes down what is known of this merge by now."""
    entry |= more
    store.append({"type": "stack_merge", "id": entry["id"], **more})


@contextmanager
def pushing(patience):
    """Whether this has the lock that keeps catch_up() from pushing meanwhile."""
    lock = store.take_lock(patience, LOCK)
    try:
        yield bool(lock)
    finally:
        if lock:
            lock.close()


def merge(config, task, head, failed, how=None, against=None, given=None):
    """Merges the PR of a task that isn't in a stack here. `against` is given if it merges by itself, as for merging.check(),
    and `given` if it is of an adopted session, as for merging.about(). Returns what done() does."""
    with merging.one_at_a_time():
        return alone(config, task, head, failed, how, pushing(PATIENCE), against, given)


def merge_stack(config, task, heads, failed, how):
    """Merges the PR of this task and the open ones below it. `heads` is {task: the commit the page showed}, for just those, `failed`
    {task: whether it showed a failed check}, and `how` the way it named. Returns what done() does. Raises Refused if nothing was merged."""
    with merging.one_at_a_time(), pushing(PATIENCE) as free:
        if not free:
            raise store.Refused("Nothing was merged: autopilot is bringing a PR up to date now. Try it again in a moment.")
        seen = about_stack(config, task, fresh=True)
        if not seen or seen.get("finished"):
            raise store.Refused("Nothing was merged now: the stack is different by now. Look at it again first.")
        prs = [p for p in seen["prs"] if p["state"] != "merged"]
        names = [p["task"] for p in prs]
        prs = prs[:names.index(task) + 1] if task in names else []
        if not prs or [p["task"] for p in prs] != list(heads):
            raise store.Refused("Nothing was merged: the stack has other PRs now than this page showed. Look at it again first.")
        for p in prs:
            if p["head"] and p["head"] != heads[p["task"]]:
                raise store.Refused(f"Nothing was merged: something was pushed to {p['name']} since this page read it. Look at it again first.")
        if task not in seen["can"]:
            stuck = next((p for p in prs if p["state"] not in ("ready", "stopped")), None)
            raise store.Refused(f"Nothing was merged. {stuck['name']}: {stuck['text'] or stuck['word']}" if stuck else f"Nothing was merged. {seen['says']['text']}")
        for p in prs:
            if p["failed"] and not failed.get(p["task"]):
                raise store.Refused(f"Nothing was merged, because of what changed since this page read it. {p['name']}: {p['text']}")
        if how != seen["how"]:
            raise store.Refused("Nothing was merged: GitHub would now merge in another way than this page said. Look at it again first.")
        if len(prs) == 1:
            return alone(config, task, heads[task], failed.get(task), how, nullcontext(True))
        made = several(config, prs, how)
    if made["rest"]:  # those go into a branch that is merged now. This points them at main, so that the rest can be tried at once
        stacking.catch_up(config)
    return made


def begun(config, prs, how, hub, given=None, **more):
    """The entry of a merge of these PRs, which is written down too. prs are as about_stack() gives them."""
    results = {given["task"]: given} if given else history.last_results()
    entry = {"id": uuid.uuid4().hex[:12]}
    note(entry, hub=hub, how=how, repo=results[prs[0]["task"]]["repo"], **more,
         prs=[{**{k: p[k] for k in ("task", "pr", "number", "head", "name")}, "session": results[p["task"]]["session"], **({"origin": given["origin"]} if given else {})} for p in prs])
    return entry


def is_ours(stack, hub):
    """Whether autopilot made this stack on GitHub. Its number may have been lost, and then its PRs tell."""
    mine = [m for m in history.stack_merges().values() if m["hub"] == hub and not m.get("theirs")]
    return any(m.get("stack") == stack["number"] for m in mine) or any(
        "stack" not in m and [p["number"] for p in m["prs"]] == stacks.numbers(stack) and abs(seconds(stack.get("created_at") or m["at"], m["began"])) < LOST for m in mine)


def seconds(later, earlier):
    return (datetime.fromisoformat(later) - datetime.fromisoformat(earlier)).total_seconds()


def clear(repo, hub, prs):
    """Undoes what autopilot left of an earlier merge. Returns the stacks of the owner that these PRs are in."""
    theirs, seen = [], set()
    for p in prs:
        found = stacks.find(repo, hub, p["number"])
        if not found or found["number"] in seen:
            continue
        seen.add(found["number"])
        if not is_ours(found, hub):
            theirs.append(found)
        elif not stacks.undo(repo, hub, found["number"]):
            raise store.Refused("Nothing was merged: GitHub still has a stack from an earlier try, and it can\u2019t be undone now. Try it again in a moment.")
    return theirs


def in_owners_stack(repo, pr):
    """Whether this PR, as merging.about() gives it, is in a stack that the owner made on GitHub, as far as that can be told."""
    try:
        found = stacks.find(repo, pr["repo"], pr["number"])
    except stacks.Unclear:
        return False
    return bool(found and not is_ours(found, pr["repo"]))


def alone(config, task, head, failed, how, lock, against=None, given=None):
    """One PR. GitHub's usual way doesn't work for one that is in a stack there, and that takes `lock`, as pushing() gives it."""
    pr = merging.check(config, task, head, failed, how, against, given)
    result = given or history.last_results()[task]
    repo = Path(config["root"]) / result["repo"]
    shown = {"task": task, "pr": result["pr"], "number": pr["number"], "head": head, "name": name(result)}
    try:
        theirs = clear(repo, pr["repo"], [shown])
    except stacks.Unclear:
        theirs = []  # if it is in one, GitHub refuses it
    if not theirs:
        if against:  # asking about stacks took a while, and the owner may have switched it off
            pr = merging.check(config, task, head, failed, how, against)
        left = merging.land(config, task, pr, bool(against), given)
        return done({"merged": [task], "rest": [], "left": left, "text": ""})
    if against:
        raise store.Refused("Not merged: you made a stack with it on GitHub, so this is left to you.")
    line, numbers = theirs[0]["pull_requests"], stacks.numbers(theirs[0])
    under = [p["number"] for p in line[:numbers.index(pr["number"])] if stacks.is_open(p)] if pr["number"] in numbers else ["?"]
    if under:  # GitHub would merge those too
        raise store.Refused(f"Not merged: on GitHub it is in a stack on top of {say.listed([f'#{n}' for n in under])}. Merge it there.")
    with lock as free:
        if not free:
            raise store.Refused("Not merged: autopilot is bringing a PR up to date now. Try it again in a moment.")
        return go(config, repo, begun(config, [shown], pr["how"], pr["repo"], given, theirs=True, stack=theirs[0]["number"]))


def several(config, prs, how):
    """Makes a stack of these PRs on GitHub, and merges it."""
    repo = Path(config["root"]) / history.last_results()[prs[0]["task"]]["repo"]
    hub = github.read_home(repo)
    if not hub:
        raise store.Refused("Nothing was merged: GitHub can\u2019t be read now.")
    hub = hub["nameWithOwner"]
    try:
        if clear(repo, hub, prs):
            raise not_taken(repo, prs, "You made a stack of these on GitHub, and autopilot leaves that alone. Merge them there, or one by one here.")
        entry = begun(config, prs, how, hub)
        code, made = stacks.make(repo, hub, [p["number"] for p in prs])
    except stacks.Unclear:
        raise store.Refused("Nothing was merged: GitHub didn\u2019t answer clearly. Try it again in a moment.") from None
    if code != 201:
        note(entry, over=True, stack=None)
        raise not_taken(repo, prs, one_by_one(stacks.words(made)))
    note(entry, stack=made["number"])
    try:
        # A worker may have pushed since, and GitHub checks only the top one.
        if [(p["number"], p["head"]["sha"]) for p in made["pull_requests"]] != [(p["number"], p["head"]) for p in prs]:
            raise store.Refused("Nothing was merged: something was pushed to one of them just now. Look at them again first.")
        if (made.get("base") or {}).get("ref") != "main":
            raise store.Refused("Nothing was merged: on GitHub this stack doesn\u2019t go into main.")
        return go(config, repo, entry)
    except store.Refused:
        if not entry.get("asked"):  # else closing() has seen to it
            stacks.undo(repo, hub, entry["stack"])
            note(entry, over=True)
        raise


def go(config, repo, entry):
    """Has GitHub merge this, and waits for the end."""
    top = entry["prs"][-1]
    start = store.take_lock(PATIENCE, store.START)  # no task starts on them, and nothing is sent to their sessions, from here on
    if not start:
        raise store.Refused("Nothing was merged: a task is starting now. Try it again in a moment.")
    with start, decisions.locked():
        sent, links = history.sent(), {p["pr"].lower() for p in entry["prs"]}
        if any(p["task"] in sent for p in entry["prs"]):
            raise store.Refused("Nothing was merged: changes were sent to one of their sessions just now.")
        if now := next((c["task"] for c, prs in stacking.at_work(config) if links & prs), None):
            raise store.Refused(f"Nothing was merged: the task {now} just started to work on one of them.")
        note(entry, asked=True)
    state, what = stacks.begin(repo, entry["hub"], top["number"], top["head"], entry["how"])
    if state == "pending":
        note(entry, uuid=what)
        end = time.monotonic() + LOOKS * BETWEEN
        for _ in range(LOOKS):
            state, what = stacks.look(repo, entry["hub"], top["number"], entry["uuid"])
            if state in ("merged", "failed"):  # "forgotten" can't be so soon, so it isn't known yet
                break
            if time.monotonic() > end:
                return done({"merged": [], "rest": [], "left": "", "text": STILL, "pending": True})
            time.sleep(BETWEEN)
        else:
            return done({"merged": [], "rest": [], "left": "", "text": STILL, "pending": True})
    try:
        found = closing(repo, entry, state, what)
    except stacks.Unclear:
        raise store.Refused(f"GitHub didn\u2019t answer clearly. {UNCLEAR}") from None
    if found["merged"]:
        return found
    if len(entry["prs"]) == 1:
        raise store.Refused(f"Not merged. {quote(what or 'It gave no reason.')}")
    raise not_taken(repo, entry["prs"], found["text"])


def closing(repo, entry, state, words=None):
    """The merge is over, or that is unclear: looks up each PR, whatever GitHub said, and writes down what was merged. Raises Unclear if
    that can't be told. Returns what done() does."""
    prs, ground = entry["prs"], "refs/remotes/origin/main"
    for wait in (0, 2, 3):
        time.sleep(wait)
        views = [github.ask_pr(repo, p["pr"]) for p in prs]
        if all(v and (v["commit"] if v["state"] == "merged" else state != "merged") for v in views):
            break
    else:
        raise stacks.Unclear
    if state != "merged" and any(v["state"] != "merged" for v in views):  # GitHub may say a little late that one is
        time.sleep(LATE)
        views = [github.ask_pr(repo, p["pr"]) for p in prs]
        if not all(v and (v["state"] != "merged" or v["commit"]) for v in views):
            raise stacks.Unclear
    # One that somebody merged into the branch below isn't on main.
    strange = [v for v in views if v["state"] == "merged" and v["into"] != "main"]
    if strange and state != "merged" and not github.fetch(repo, f"+refs/heads/main:{ground}"):
        raise stacks.Unclear
    merged = [(p, v) for p, v in zip(prs, views, strict=True) if v["state"] == "merged" and (v["into"] == "main" or state == "merged" or stacking.within(repo, v["commit"], ground))]
    rest = [p for p in prs if p not in [m for m, _ in merged]]
    if rest and state == "unclear":
        raise stacks.Unclear
    known = {(e["session"], e["pr"]) for e in store.events("merge", adopted=True)}
    for p, view in merged:
        if (p["session"], p["pr"]) in known:
            github.remember(p["pr"], view | {"into": "main"})
        else:
            merging.write_down({**p, "repo": entry["repo"]}, view)
    if rest and not entry.get("theirs"):
        stacks.undo(repo, entry["hub"], entry["stack"])  # if it fails, the next try does it
    words = words or "It gave no reason."
    text = "" if not rest else one_by_one(words) if not merged else \
        f"GitHub merged {say.listed([p['name'] for p, _ in merged])}, and then stopped at {rest[0]['name']}. {quote(words)}"
    note(entry, over=True, merged=[p["task"] for p, _ in merged], text=text)
    left = merging.pulled(repo, merged[-1][1]["commit"]) if merged else ""
    return done({"merged": [p["task"] for p, _ in merged], "rest": [p["task"] for p in rest], "left": left, "text": text})


def done(found):
    """Adds what to say: {merged and rest: the tasks, left: why main wasn't pulled, text}. With `pending` GitHub isn't done yet."""
    if found.get("pending"):
        return found
    n = len(found["merged"])
    both = "Merged" if n == 1 else "Both are merged" if n == 2 else f"All {n} are merged"
    pulled = f"but main was not pulled: {found['left']}" if found["left"] else "and main is up to date in your checkout."
    return found | {"text": f"{found['text']} Main was not pulled: {found['left']}".strip() if found["rest"] and found["left"] else found["text"] or f"{both}, {pulled}"}


def go_on(config, task=None):
    """Goes on with each merge that isn't over, or only with those that have to do with this task. Returns what to say of those that are over now."""
    pending = {m["id"]: m for m in history.being_merged().values()}.values()
    if task and pending:
        results = history.last_results()
        near = {r["pr"] for r in stacking.family(results, results.get(task, {}).get("of") or task).values() if r.get("pr")}
        pending = [m for m in pending if near & {p["pr"] for p in m["prs"]}]
    if not pending:
        return ""
    with merging.one_at_a_time(wait=False) as free, pushing(0) as unpushed:  # not free while it is being merged right now
        return " ".join(filter(None, (resume(config, m) for m in pending))) if free and unpushed else ""


def resume(config, entry):
    """What to say of this merge if it is over now."""
    entry = history.stack_merges()[entry["id"]]
    if entry.get("over"):
        return ""
    repo, top = Path(config["root"]) / entry["repo"], entry["prs"][-1]
    age = seconds(datetime.now(timezone.utc).isoformat(), entry["began"])
    state, what = stacks.look(repo, entry["hub"], top["number"], entry["uuid"]) if entry.get("uuid") else ("unclear", None)
    if age > FORGOTTEN and state != "merged":
        state = "forgotten"
    elif state == "forgotten":  # too soon for that, so it is as if its answer was lost
        state = "unclear"
    elif state == "pending" or state == "unclear" and entry.get("uuid"):
        return ""
    try:
        try:
            found = closing(repo, entry, state, what)
        except stacks.Unclear:
            # Once its PRs are out of the stack, GitHub isn't merging them.
            if state != "unclear" or age < LOST or entry.get("theirs") or not stacks.undo(repo, entry["hub"], entry["stack"]):
                return ""
            found = closing(repo, entry, "failed", "Its answer was lost")
    except stacks.Unclear:
        return ""
    if not found["merged"]:
        not_taken(repo, entry["prs"], found["text"])
    return found["text"]
