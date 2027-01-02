"""The queue as the page shows it, and what its form needs: what can be chosen, and the tasks that can be edited."""
import functools
import hashlib
import os
from datetime import datetime
from pathlib import Path

import abilities
import adopted
import auto_merge
import github
import groups
import history
import look
import plan
import readymade
import say
import session
import shell
import store
import taskfile
import tasks
from cards import cards
from tries import tries
from common import basics, called, led, ms, name, title, when


def queue():
    """The queue as autopilot knows it. It never asks GitHub: data.check() does, when a task is opened."""
    with github.reading(shown=True):
        return read_queue()


def saved_queue():
    """The same without git, so at once. The page shows it until queue() is there."""
    with github.reading(shown=True, saved=True):
        return read_queue()


def read_queue():
    config = store.load_config()
    specs = spec_reader(config)
    seen = look.survey(config)
    queued, claims, switched = auto_merge.mark(seen.tasks), history.running(config), auto_merge.lines()
    at_work = {c["task"] for c in claims} | {t["id"] for t in queued if t["state"].kind == look.Kind.RUNNING}  # one may have started or ended in between
    needs, recent, offered, became, sent = cards(config, queued, seen)
    ready = [t for t in queued if t["state"].kind == look.Kind.READY and t["id"] not in at_work]
    paused = history.first_paused(t for t in queued if t.get("paused") and t["id"] not in at_work)
    tonight = tasks.plan(ready, store.events("claim"), f"{datetime.now():%Y-%m-%d}")
    waiting = [t for t in queued if t not in tonight and t not in paused and t["state"].kind not in (*look.STUCK, look.Kind.GROUPED) and t["id"] not in at_work]

    def why(t):
        text = t["state"].text
        for id in t.get("after", []):
            text = text.replace(f"waits for {id}", f"waits for {called(config, id)}")
        return say.upper(text)

    last = history.last_results()

    def called_task(t):
        if "members" in t:
            return say.group_title([m["id"] for m in t["members"]], t["repo"] or "")
        done = last.get(t["id"], {})  # a group that is done has no tasks in the queue any more
        return title(done) if "group" in done else name(t["id"], t["repo"] or "")

    def of_group(t):
        """What the page shows of a group's tasks, and what to know before it runs."""
        if "members" not in t:
            return {}
        return {"own_lead": bool(t.get("chosen")), "queued": t["queued"].replace(" ", "T"), "group": [{"id": m["id"], "name": name(m["id"], t["repo"] or ""), "type": m.get("type", ""), **about(config, m, specs)} for m in t["members"]],
                "warnings": [] if t["problem"] else groups.warnings(t, lambda id: called(config, id))}

    def item(t, note=""):
        return {"id": t["id"], **basics(t["id"], t["repo"], t.get("round"), called_task(t)), **of_group(t), "note": note, "type": t.get("type", ""), **about(config, t, specs),
                "ready": t["state"].kind == look.Kind.READY, "able": bool(t.get("able")), "unfit": tasks.unfit(t)}

    def doing(claim):
        t = next((t for t in queued if t["id"] == claim["task"]), None)
        asked = store.asked(claim["session"]).exists()
        called_it = called_task(t) if t else title(claim)
        return {"id": claim["task"], **session.about(config, claim, True), **basics(claim["task"], claim["repo"], t and t.get("round"), called_it), "of": called_it,
                "type": t.get("type", "") if t else claim.get("task_type", ""),  # the file's, or the claim's if the file is gone
                **(about(config, t, specs) | of_group(t) if t else {}), "from": ms(when(claim)), "auto_merge": auto_merge.of_run(claim, switched), "can_merge": auto_merge.may_run(claim),
                "pausing": (store.PAUSES / claim["session"]).exists() or asked, "asked": asked, "stopping": store.stop_now(claim["session"]).exists()}

    runs = [doing(c) for c in claims]
    stuck = {t["id"]: t for t in queued if "members" in t}
    for n in needs:  # a group that is stuck shows its tasks too
        if t := stuck.get(n["task"]):
            n |= {"led": led(t), "task_text": t["instruction"], **of_group(t)} if not t["problem"] else {}
    fixed = at_work | {t["id"] for t in queued if t.get("paused") or t.get("round")}  # what these have begun would be lost
    # Where a task that is done as part of a group is shown.
    inside = {task: r["of"] for task, r in last.items() if r.get("of") and r["status"] == "done"}
    def noted(t):
        if t.get("again"):
            return "Goes on in the session of its last run"
        return "" if not t.get("round") else "You sent this. It goes before new tasks" if t["round"].get("conflict") else "You sent these. They go before new tasks"
    shown = {"form": form(config, queued, needs), "inside": inside | {t["id"]: t["in_group"] for t in queued if t.get("in_group")},
            "edit": editable(config, [t for t in queued if t["id"] not in fixed and t.get("in_group") not in fixed]),
            "needs": needs, "runs": runs, "running": runs[0] if runs else None,  # `running` is for tabs that were open before an update
            "paused": [item(t, why(t)) | {"by_owner": bool(t["paused"].get("by_owner")), "waits": not tasks.can_start(t)} for t in paused],
            "recent": recent, "onward": offered, "became": became, "sent": sent, "fable_next": any(groups.uses_fable(t) for t in tonight),
            "tonight": [item(t, noted(t)) for t in tonight],
            "waiting": [item(t, why(t)) for t in waiting], "adopted": own_sessions(config), "ready_made": ready_made(config)}
    ran = tries(config)
    for t in (t for kind in ("needs", "runs", "paused", "recent", "onward", "tonight", "waiting") for t in shown[kind]):
        t["tries"] = ran.get(t.get("task") if "kind" in t else t["id"], [])
    for id, t in sent.items():
        t["tries"] = ran.get(id, [])
    return shown


def ready_made(config):
    """The ready-made tasks, with where each is `in` a repo: the `task` that is there now, or when it `last` ran. And those that can't be used,
    and how many examples were `removed`."""
    made, places = readymade.every(), readymade.places(config)

    def where(id, repo):
        place = places.get((id, repo), {})
        return {"task": place["task"]} if "task" in place else {"last": ms(datetime.fromisoformat(place["last"]))} if "last" in place else {}
    return {"all": [{"id": id, **of_made(m), "in": {r["name"]: where(id, r["name"]) for r in config["repos"]}} for id, m in made.items() if not m["problem"]],
            "broken": [{"id": id, "problem": m["problem"]} for id, m in made.items() if m["problem"]], "removed": len(readymade.removed())}


def of_made(m):
    """What its form and its row show of a ready-made task. An empty model or effort is the owner's default."""
    return {**{key: m[key] for key in ("name", "gives", "type", "task")}, "sources": "\n".join(m["sources"]),
            "model": m["orchestrator"].get("model", ""), "effort": m["orchestrator"].get("effort", ""), "stamp": stamp(m["text"])}


def own_sessions(config):
    """The owner's own sessions that are a task, the one that was adopted last at the front. What each does now is in the answer on sessions."""
    claims = list(history.adopted().values())
    look = claims and adopted.Look(config)

    def shown(claim):
        told, (branch, _, prs) = look.told(claim), look.of(claim)
        return {"id": claim["task"], "name": name(claim["task"], claim["repo"]), "repo": claim["repo"], "session": claim["session"], "branch": branch, "cost": told.cost, "agents": told.agents,
                "prs": [{k: p[k] for k in ("pr", "number", "state", "branch")} for p in prs],
                "can": [{"what": what, "name": abilities.NAMES[what], "can": a.can, "why": a.why} for what, a in abilities.of(config, claim, prs, branch).items()]}
    return [shown(c) for c in reversed(claims)]


def about(config, t, specs):
    """What the page shows of a task as it was written, once auto_merge.mark() was there. `specs` is spec_reader()."""
    if t["problem"]:
        return {}
    built = t["type"] == "build" and not t.get("in_group")
    return {"type": t["type"], "led": led(t), "task": t["instruction"], "sources": t["sources"],
            "after": [called(config, id) for id in t["after"]], "stack": t["stack"], "auto_merge": t["auto_merge"], "can_merge": auto_merge.can_switch(t), "plan": phases(specs, t) if built else None,
            "made_from": made_from(t["ready_made"]) if t.get("ready_made") else ""}


def made_from(id):
    """What the ready-made task is called now, or was by its file's name if that is gone."""
    return readymade.every().get(id, {}).get("name") or say.title(id, "")


def spec_reader(config):
    """read(repo, path) gives what plan.read() says of a file on main, None if it isn't there, or False if that can't be
    told. Main is asked once for each repo, and each file once: each call starts a program."""
    @functools.cache
    def main(repo):
        try:
            return github.main_ref(Path(config["root"]) / repo)
        except (OSError, RuntimeError):
            return False

    @functools.cache
    def read(repo, path):
        ref, folder = main(repo), Path(config["root"]) / repo
        if not ref:
            return False
        try:
            code = shell.git(folder, "rev-parse", "--verify", "--quiet", f"{ref}:{path}")[0]
            if code:
                return None if code == 1 else False  # 1: it isn't there
            code, text = shell.git(folder, "show", f"{ref}:{path}")
        except OSError:
            return False
        return False if code else plan.read(text) or []
    return read


def phases(read, t):
    """The panel "Phases": {phases, says}, where `says` is why there are none. None for no panel."""
    files = (os.path.normpath(s) for s in t["sources"] if not taskfile.LINK.fullmatch(s))
    files = [f for f in files if f.endswith(".md") and not f.startswith(("/", "../")) and "\0" not in f]
    absent = False
    for file in files:
        found = read(t["repo"], file)
        if found is False:
            return None
        if found is None:
            absent = True
        elif isinstance(found, str):
            return {"phases": [], "says": f"The table of agents in its spec can\u2019t be read: {found}."}
        elif found:
            return {"phases": found, "says": ""}
    if not files:
        return None
    return {"phases": [], "says": "Its spec isn\u2019t on main yet, so its phases can\u2019t be read." if absent
            else "No phases found in its spec. The worker decides who does what."}


def form(config, queued, needs):
    """What can be chosen for a new task."""
    # What it can wait for: one still in the queue, or one waiting for its merge.
    earlier = {t["id"]: t["repo"] for t in queued if not t["problem"] and "group" not in t} | {n["task"]: n["repo"] for n in needs if not n.get("group")}
    # The tasks of a group can be waited for, not the group.
    earlier |= {s["id"]: n["repo"] for n in needs for s in n.get("sections", []) if s["word"] in (say.label("done"), say.label("partial"))}
    return {"repos": [r["name"] for r in config["repos"]], "efforts": taskfile.EFFORTS, "chosen": config["orchestrator"],
            "models": taskfile.models(config), "stack": config["features"]["stack_by_default"],
            "earlier": [{"id": i, "name": f"{name(i, repo)}, in {repo}", "repo": repo} for i, repo in earlier.items()]}


def editable(config, queued):
    """{task: what the form shows of it}"""
    repos = {r["name"] for r in config["repos"]}

    def of_group(t):
        """A group has only these of its own. An empty model or effort is the strongest of its tasks, which is `best`."""
        usable = [m for m in t["members"] if not m["problem"]]
        return {"name": t["title"], "group": True, "task": t["instruction"], "model": t["chosen"].get("model", ""), "effort": t["chosen"].get("effort", ""),
                "best": taskfile.strongest(usable) if usable else None, "stamp": stamp(t["text"]), "repo": t["repo"]}
    return {t["id"]: of_group(t) if "members" in t else {"name": name(t["id"], t["repo"]), "type": t["type"], "task": t["instruction"], "sources": "\n".join(t["sources"]),
                      "after": "\n".join(t["after"]), "model": t["model"], "effort": t["effort"], "stamp": stamp(t["text"]),
                      "repo": t["repo"], "stack": t["stack"]}
            for t in queued if t["repo"] in repos}


def would_be(names):
    """What a group of these would be, or why it can't be one. Like the saved queue, so at once: making it looks again."""
    config = store.load_config()
    with github.reading(shown=True, saved=True):
        try:
            made = tasks.would_be(names)
        except (store.Refused, RuntimeError) as err:
            return {"refused": f"{say.upper(str(err))}."}
    return {"led": led(made), "own_lead": bool(made["chosen"]), "warnings": groups.warnings(made, lambda id: called(config, id))}


def stamp(text):
    """What changes with what the form shows: the file."""
    return hashlib.sha1(text.encode()).hexdigest()
