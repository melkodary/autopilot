"""The queue as the page shows it, and what its form needs: what can be chosen, and the tasks that can be edited."""
import hashlib
from datetime import datetime
from pathlib import Path

import github
import history
import look
import say
import store
import taskfile
import tasks
from cards import cards, settled
from common import basics, called, led, ms, name, when


def queue():
    with github.reading(last=True):
        found, unread = read_queue(), github.unread()
        seen = github.seen()
        for n in found["needs"]:
            if n.get("pr") in unread:
                n["unread"] = {"since": seen.get(n["pr"], {}).get("seen")}
        return found


def saved_queue():
    """The queue at once, from what is on this Mac. The page shows it until queue() has asked GitHub."""
    with github.reading(saved=True):
        return read_queue()


def read_queue():
    config = store.load_config()
    root, results = Path(config["root"]), [r for r in history.last_results().values() if r["status"] == "done" and r["session"] not in settled]
    github.ask_ahead([], [(root / r["repo"], r) for r in results])
    queued, claims = look.look(config), history.running(config)
    at_work = {c["task"] for c in claims}
    needs, recent, became, sent = cards(config, queued)
    ready, paused = [t for t in queued if t["state"].kind == look.Kind.READY], [t for t in queued if t.get("paused") and t["state"].kind != look.Kind.RUNNING]
    paused.sort(key=lambda t: t["paused"]["at"])  # as they go on
    tonight = tasks.plan(ready, store.events("claim"), f"{datetime.now():%Y-%m-%d}")
    waiting = [t for t in queued if t not in tonight and t not in paused and t["state"].kind not in look.STUCK and t["id"] not in at_work]

    def why(t):
        text = t["state"].text
        for id in t.get("after", []):
            text = text.replace(f"waits for {id}", f"waits for {called(config, id)}")
        return say.upper(text)

    def item(t, note=""):
        return {"id": t["id"], **basics(t["id"], t["repo"], t.get("round")), "note": note, "type": t.get("type", ""), **about(config, t),
                "ready": t["state"].kind == look.Kind.READY, "able": bool(t.get("able")) and not claims}

    def doing(claim):
        t = next((t for t in queued if t["id"] == claim["task"]), None)
        asked = store.asked(claim["session"]).exists()
        return {"id": claim["task"], "session": claim["session"], **basics(claim["task"], claim["repo"], t and t.get("round")), "of": name(claim["task"], claim["repo"]),
                "type": t.get("type", "") if t else claim.get("task_type", ""),  # the file's, or the claim's if the file is gone
                **(about(config, t) if t else {}), "from": ms(when(claim)),
                "pausing": (store.PAUSES / claim["session"]).exists() or asked, "asked": asked}

    runs = [doing(c) for c in claims]
    return {"form": form(config, queued, needs), "edit": editable(config, [t for t in queued if t not in paused and not t.get("round") and t["id"] not in at_work]),
            "needs": needs, "runs": runs, "running": runs[0] if runs else None,  # `running` is for tabs that were open before an update
            "paused": [item(t, why(t)) | {"by_owner": bool(t["paused"].get("by_owner")), "waits": not tasks.can_start(t)} for t in paused],
            "recent": recent, "became": became, "sent": sent, "fable_next": any("fable" in t["model"] for t in tonight),
            "tonight": [item(t, "You sent these. They go before new tasks" if t.get("round") else "") for t in tonight],
            "waiting": [item(t, why(t)) for t in waiting]}


def about(config, t):
    """What the page shows of a task as it was written."""
    return {"type": t["type"], "led": led(t), "task": t["instruction"], "sources": t["sources"],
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
    return {t["id"]: {"name": name(t["id"], t["repo"]), "type": t["type"], "task": t["instruction"], "sources": "\n".join(t["sources"]),
                      "after": "\n".join(t["after"]), "model": t["model"], "effort": t["effort"], "stamp": stamp(t["text"]),
                      "repo": t["repo"], "stack": t["stack"]}
            for t in queued if t["repo"] in repos}


def stamp(text):
    return hashlib.sha1(text.encode()).hexdigest()
