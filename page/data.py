"""What the page shows: the nights, the queue and the settings, worked out from the ledger, the queue and GitHub."""
import hashlib
import re
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import always
import decisions
import github
import look
import say
import settings
import stacking
import store
import taskfile
import tasks
from spent import spent
from usage import usage

NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
RECENT = 5
PARTS = ("changes", "checks", "decisions", "left", "noticed")
settled = {}


def name(task, repo):
    words = task.removeprefix(f"{repo}-").replace("-", " ")
    return say.upper(words)


def led(by):
    return f"{by['model'].capitalize()}, {by['effort']} effort"


def number(n):
    return NUMBERS[n] if n < len(NUMBERS) else str(n)


def when(event):
    return datetime.fromisoformat(event["at"])


def ms(moment):
    return int(moment.timestamp() * 1000)


def day(run_id):
    """What a run is listed under: what autopilot ran on a day, and what the owner started by hand, go together."""
    return run_id.removesuffix(store.BY_HAND)


def day_label(day_id):
    try:
        d = datetime.strptime(day_id, "%Y-%m-%d")
        return f"{d:%a} {d.day} {d:%b}"
    except ValueError:
        return day_id


def sections(result):
    """What the worker reported. In older reports the checks and what is left are one text each, and
    `split` is None: they were not asked for it."""
    report = {"built": "", "split": None, "changes": [], "checks": [], "decisions": [], "left": [], "noticed": [],
              "question": {"ask": "", "why": "", "recommend": ""}} | (result.get("report") or {})
    if isinstance(report["checks"], str):
        report["checks"] = [{"what": part, "result": "", "note": ""} for part in report["checks"].split("\n\n") if part.strip()]
    if isinstance(report["left"], str):
        report["left"] = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", report["left"].strip()) if s]
    return report


def nights():
    config, latest = store.load_config(), store.last_results()
    claims, ends = store.events("claim"), {e["run"]: e for e in store.events("end")}  # the old nightly runs left a closing note
    runs, now = store.runs(), store.running(config)
    out = []
    for day_id in sorted({day(c["run"]) for c in claims} | set(ends), reverse=True)[:14]:
        tasks, last = [], {}  # a task that was paused and went on has a row for each part, and counts once
        for c, r in (pair for pair in runs if day(pair[0]["run"]) == day_id):
            if r:
                # When a worker was found left behind says nothing about when it stopped.
                status, to = r["status"], when(c) + timedelta(minutes=10) if r.get("orphan") else when(r)
            elif now and now["session"] == c["session"]:
                status, to = "running", datetime.now(timezone.utc)
            else:
                status, to = "failed", when(c) + timedelta(minutes=10)
            last[c["session"]] = status
            r = r or {}
            report = sections(r)
            went_on = next((when(o) for o in claims if o["session"] == c["session"] and when(o) > when(c)), None)
            error = f"Paused, because {r['error']}." if status == "paused" else r.get("error") or ""
            problem = say.upper(error) or ("Still working." if status == "running" else "It stopped without leaving a result.")
            tasks.append({
                "task": c["task"], "name": name(c["task"], c["repo"]), "repo": c["repo"], "from": ms(when(c)), "to": ms(to),
                "status": say.label(status), "built": report["built"] or problem, "split": report["split"],
                "resumed": any(o["session"] == c["session"] and when(o) < when(c) for o in claims),
                "reported": bool(r.get("report")), "pr": r.get("pr"), "by_hand": c["run"].endswith(store.BY_HAND),
                "lead": led(r) if r.get("model") else "",
                "models": ", ".join(r.get("models") or []),
                "branch": r.get("branch") or c["branch"],
                "cards": decisions.cards_of(r) if r and r == latest.get(c["task"]) else None,
                **{k: report[k] for k in (*PARTS, "question")},
                **spent(c["session"], when(c), went_on)})
        end, counts = ends.get(day_id), Counter(last.values())
        parts = [f"{number(n)} {say.headline(s)}" for s, n in sorted(counts.items(), key=lambda i: list(say.STATUSES).index(i[0]))]
        said = ", ".join(parts) or "nothing ran"
        ran = f"{number(len(last)).capitalize()} {'task' if len(last) == 1 else 'tasks'} ran. " if tasks else ""
        closing = end["why"] if end else ""
        out.append({"id": day_id, "label": day_label(day_id), "headline": say.upper(said),
                    "summary": ran + closing, "tasks": tasks})
    return out


def outcome(root, refs, result):
    """merged | open | closed, for a finished result. A merged or closed one is asked about only once."""
    if result["session"] in settled:
        return settled[result["session"]]
    repo = result["repo"]
    if (not result.get("pr") or result.get("base")) and repo not in refs:
        try:
            refs[repo] = github.main_ref(root / repo)
        except (RuntimeError, OSError):
            return "open"  # can't tell now, so keep showing it
    state = github.review_state(root / repo, refs.get(repo), result)
    if state != "open":
        settled[result["session"]] = state
    return state


def stacked(repo, result):
    """What the owner should know about the PR this one was built on, or nothing."""
    if not result.get("base") or result["pr"] == result["base"]["pr"]:
        return ""
    pr, where, said = github.pr_view(repo, result["pr"]), github.ground(repo, result["base"]), stacking.latest(result)
    if not pr or not where:
        return f"Built on {name(result['base']['task'], result['repo'])}. GitHub can't be read now, so check that one before you merge."
    now, below = where
    title = name(now["task"], result["repo"])
    if pr["state"] == "merged":
        state = (github.ground(repo, result) or (now, {"state": "open"}))[1]
        return {"merged": "It is merged.", "open": f"It was merged into {title}, and gets to main with that one."}.get(
            state["state"], "It was merged into a branch that doesn't get to main any more, so it is not on main. Open a new PR from its branch. To give it up, remove its worktree and its branch on this Mac.")
    if below["state"] in ("closed", "stranded"):
        text = f"Built on {title}, " + ("which you closed without merging" if below["state"] == "closed" else "which never got to main") + ", so its changes are in here too."
        return text + (" Point it at main on GitHub before you merge it, or it won't get there." if pr["into"] in stacking.chain(result["base"]) else "")
    target = "main" if below["state"] == "merged" else below["branch"]
    text = f"Built on {title}, " + ("which is merged." if target == "main" else "so merge that one first.")
    if pr["into"] != target and pr["into"] in stacking.chain(result["base"]):
        text = f"Don't merge it yet: it still goes into the branch of a PR that is merged already. Autopilot points it at {'main' if target == 'main' else title} within minutes, unless it is off."
    how = said and said["how"]
    if how == "conflict":
        text += " It conflicts with what changed there since. Queue a task that links this PR to solve it."
    elif how == "failed":
        text += f" Autopilot could not update it: {said['onto']}."
    elif how == "updated":
        text += " Autopilot has merged what changed there into it since, so the reported checks are from before that."
    return text


def where(repo, result):
    """Where the work is, if the PR doesn't say it all."""
    return stacked(repo, result) if result.get("pr") else f"On the branch {result['branch']}." if result.get("branch") else ""


def cards(config, queued):
    """What needs the owner, what was merged or closed lately, and what became of each finished task: {task: merged, open or closed}."""
    root, states, refs, needs, recent = Path(config["root"]), {t["id"]: t["state"] for t in queued}, {}, [], []
    became = {}
    stuck = {t["id"]: {"task": t["id"], "repo": t["repo"], "status": "failed", "error": "It stopped without leaving a result."}
             for t in queued if t["state"].kind in look.STUCK}
    for r in (stuck | store.last_results()).values():
        report = sections(r)
        told = {"reported": bool(r.get("report")), **{k: report[k] for k in PARTS}, "branch": r.get("branch")}
        title = name(r["task"], r["repo"])
        ended = r["status"] == "done" and outcome(root, refs, r)
        if ended:
            became[r["task"]] = ended
            told["cards"] = decisions.cards_of(r)
        if ended in ("merged", "closed"):
            left_work = r.get("pr") or r.get("branch")
            recent.append({"id": r["task"], "built": report["built"], "name": title, "repo": r["repo"], "pr": r.get("pr"), "at": ms(when(r)), **told,
                           "how": "merged" if ended == "merged" else "closed without a merge" if left_work else "done"})
        elif ended or r["task"] in stuck:
            card = {"task": r["task"], "repo": r["repo"], "name": title, "title": title, "pr": r.get("pr"), **told}
            needs.append(card | need(look.Kind.DONE if ended else states[r["task"]].kind, r, report, root / r["repo"]))
    merged = {e["task"]: ms(when(e)) for e in store.events("merge")}  # on this page: it may have finished long before
    recent = sorted(reversed(recent), key=lambda r: -max(r["at"], merged.get(r["id"], 0)))  # of two in the same second, the later one first
    kinds = ("Too fast", "Question", "Review", "Partly done", "Failed")
    needs.sort(key=lambda n: kinds.index(n["kind"]))
    return needs, recent[:RECENT], became


def need(kind, r, report, repo):
    """What the card of a finished or stuck task says."""
    if kind == look.Kind.DONE:
        return {"kind": "Review", "text": report["built"], "hint": where(repo, r)}
    if kind == look.Kind.BLOCKED:
        q = report["question"]
        return {"kind": "Question", "text": q["why"], "recommend": q["recommend"], "pr": None, "stuck": True,
                "hint": "Add your answer to the task and it runs again."} | ({"title": q["ask"]} if q["ask"] else {})
    if kind == look.Kind.PARTIAL:
        return {"kind": "Partly done", "text": report["built"], "stuck": True, "hint": where(repo, r)}
    if kind == look.Kind.RUNAWAY:
        return {"kind": "Too fast", "text": f"Autopilot stopped it, because {r['error']}. Nothing starts it again until you try again.",
                "hint": where(repo, r), "stuck": True}
    if kind == look.Kind.ORPHANED:
        return {"kind": "Failed", "text": "Autopilot was stopped twice while it ran, so it may be what stops it. Nothing starts it again until you try again.",
                "stuck": True}
    return {"kind": "Failed", "text": f"It failed and has no attempts left. The last error: {r['error']}", "stuck": True}


def queue():
    config = store.load_config()
    queued, now = look.look(config), store.running(config)
    needs, recent, became = cards(config, queued)
    ready, paused = [t for t in queued if t["state"].kind == look.Kind.READY], [t for t in queued if t.get("paused") and t["state"].kind != look.Kind.RUNNING]
    paused.sort(key=lambda t: t["paused"]["at"])  # as they go on
    tonight = tasks.plan(ready, store.events("claim"), f"{datetime.now():%Y-%m-%d}")
    waiting = [t for t in queued if t not in tonight and t not in paused and t["state"].kind not in look.STUCK
               and not (now and now["task"] == t["id"])]

    def why(t):
        text = t["state"].text
        for id in t.get("after", []):
            text = text.replace(f"waits for {id}", f"waits for {called(config, id)}")
        return say.upper(text)

    def item(t, note=""):
        return {"id": t["id"], "repo": t["repo"], "name": name(t["id"], t["repo"] or ""), "note": note, **about(config, t),
                "ready": t["state"].kind == look.Kind.READY, "able": bool(t.get("able")) and not now}

    def doing(claim):
        t = next((t for t in queued if t["id"] == claim["task"]), None)
        asked = store.asked(claim["session"]).exists()
        return {"id": claim["task"], "repo": claim["repo"], **(about(config, t) if t else {}), "name": name(claim["task"], claim["repo"]), "from": ms(when(claim)),
                "pausing": (store.PAUSES / claim["session"]).exists() or asked, "asked": asked}

    return {"form": form(config, queued, needs), "edit": editable(config, [t for t in queued if t not in paused and not (now and now["task"] == t["id"])]),
            "needs": needs, "running": now and doing(now), "paused": [item(t, why(t)) | {"by_owner": bool(t["paused"].get("by_owner")), "waits": not tasks.can_start(t)} for t in paused],
            "recent": recent, "became": became, "fable_next": any("fable" in t["model"] for t in tonight),
            "tonight": [item(t) for t in tonight],
            "waiting": [item(t, why(t)) for t in waiting]}


def marks():
    """{session: {number: what the owner thinks of that decision}}. A change that is in a new task is marked "task",
    and says which one that is and whether it is done."""
    config, results = store.load_config(), store.last_results()

    def shown(d):
        if not (id := d.get("task")):
            return d
        done = id in results and results[id]["status"] == "done"
        return d | {"mark": "task", "task": {"id": id, "name": called(config, id), "done": done}}
    return {f.stem: {n: shown(d) for n, d in decisions.read(f.stem).items()} for f in decisions.FOLDER.glob("*.json")}


def called(config, id):
    """The name of a task that another one waits for, which may be long gone."""
    return name(id, next((r["name"] for r in config["repos"] if id.startswith(f"{r['name']}-")), ""))


def about(config, t):
    """What the page shows of a task as it was written."""
    return {"led": led(t), "task": t["instruction"], "sources": t["sources"],
            "after": [called(config, id) for id in t["after"]], "stack": t["stack"]} if not t["problem"] else {}


def form(config, queued, needs):
    """What can be chosen for a new task."""
    # What it can wait for: one still in the queue, or one waiting for its merge.
    earlier = {t["id"]: t["repo"] for t in queued if not t["problem"]} | {n["task"]: n["repo"] for n in needs}
    return {"repos": [r["name"] for r in config["repos"]], "efforts": taskfile.EFFORTS, "chosen": config["orchestrator"],
            "models": taskfile.models(config), "stack": config["features"]["stack_by_default"],
            "earlier": [{"id": i, "name": f"{name(i, repo)}, in {repo}", "repo": repo} for i, repo in earlier.items()]}


def editable(config, queued):
    """{task: what the form shows of it}"""
    repos = {r["name"] for r in config["repos"]}
    return {t["id"]: {"name": name(t["id"], t["repo"]), "task": t["instruction"], "sources": "\n".join(t["sources"]),
                      "after": "\n".join(t["after"]), "model": t["model"], "effort": t["effort"], "stamp": stamp(t["text"]),
                      "repo": t["repo"], "stack": t["stack"]}
            for t in queued if t["repo"] in repos}


def stamp(text):
    return hashlib.sha1(text.encode()).hexdigest()


def choices(config):
    return {"model": taskfile.models(config), "effort": taskfile.EFFORTS}


def all_settings():
    config = store.load_config()
    options = choices(config)
    return [{**s, "key": settings.key(s), "value": config[s["at"][0]][s["at"][1]], "options": options.get(s["at"][1])} for s in settings.SETTINGS]


class Cached:
    """Keeps a slow answer for a while. One request works it out, the others wait for it."""

    def __init__(self, make, seconds):
        self.make, self.seconds, self.at, self.lock = make, seconds, 0, threading.Lock()

    def get(self):
        with self.lock:
            if time.time() - self.at > self.seconds:
                self.answer, self.at = self.make(), time.time()
            return self.answer

    def forget(self):
        with self.lock:  # after an answer being made now, which may be out of date already
            self.at = 0


answers = {"/nights": Cached(nights, 0), "/queue": Cached(queue, 15), "/usage": Cached(usage, 180),
           "/program": Cached(always.program, 0), "/decisions": Cached(marks, 0), "/settings": Cached(all_settings, 0)}
