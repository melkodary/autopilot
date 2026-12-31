#!/usr/bin/env python3
"""The autopilot page, on this Mac only: python3 autopilot.py page

It reads the ledger, the queue, GitHub, your Claude usage and what Claude Code
keeps of the workers' sessions. It can add, edit, reorder, run, open, retry and
remove a task, merge its PR, pause the running one, switch the program that starts them, and change its settings, nothing else.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import always
import github
import store
import taskfile
import tasks
import brake
import look
import merging
import restart
import say
import settings
import stacking
from spent import spent
from usage import usage

NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
RECENT = 5
PARTS = ("changes", "checks", "decisions", "left", "noticed")
settled = {}


def name(task, repo):
    words = task.removeprefix(f"{repo}-").replace("-", " ")
    return say.upper(words)


def number(n):
    return NUMBERS[n] if n < len(NUMBERS) else str(n)


def when(event):
    return datetime.fromisoformat(event["at"])


def ms(moment):
    return int(moment.timestamp() * 1000)


def day(run_id):
    try:
        d = datetime.strptime(run_id.removesuffix(store.BY_HAND), "%Y-%m-%d")
        return f"{d:%a} {d.day} {d:%b}{', by hand' if run_id.endswith(store.BY_HAND) else ''}"
    except ValueError:
        return run_id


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
    config = store.load_config()
    claims, ends = store.events("claim"), {e["run"]: e for e in store.events("end")}  # the old nightly runs left a closing note
    runs, now = store.runs(), store.running(config)
    out = []
    for run_id in sorted({c["run"] for c in claims} | set(ends), reverse=True)[:14]:
        tasks, last = [], {}  # a task that was paused and went on has a row for each part, and counts once
        for c, r in (pair for pair in runs if pair[0]["run"] == run_id):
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
                "name": name(c["task"], c["repo"]), "repo": c["repo"], "from": ms(when(c)), "to": ms(to),
                "status": say.label(status), "built": report["built"] or problem, "split": report["split"],
                "resumed": any(o["session"] == c["session"] and when(o) < when(c) for o in claims),
                "reported": bool(r.get("report")), "pr": r.get("pr"),
                "lead": f"{r['model'].capitalize()}, {r['effort']} effort" if r.get("model") else "",
                "models": ", ".join(r.get("models") or []),
                "branch": r.get("branch") or c["branch"],
                **{k: report[k] for k in (*PARTS, "question")},
                **spent(c["session"], when(c), went_on)})
        end, counts = ends.get(run_id), Counter(last.values())
        parts = [f"{number(n)} {say.headline(s)}" for s, n in sorted(counts.items(), key=lambda i: list(say.STATUSES).index(i[0]))]
        said = ", ".join(parts) or "nothing ran"
        ran = f"{number(len(last)).capitalize()} {'task' if len(last) == 1 else 'tasks'} ran. " if tasks else ""
        closing = end["why"] if end else ""
        out.append({"id": run_id, "label": day(run_id), "headline": say.upper(said),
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
    """What needs the owner, and what was merged or closed lately."""
    root, states, refs, needs, recent = Path(config["root"]), {t["id"]: t["state"] for t in queued}, {}, [], []
    stuck = {t["id"]: {"task": t["id"], "repo": t["repo"], "status": "failed", "error": "It stopped without leaving a result."}
             for t in queued if t["state"].kind in look.STUCK}
    for r in (stuck | store.last_results()).values():
        report = sections(r)
        told = {"reported": bool(r.get("report")), **{k: report[k] for k in PARTS}}
        title = name(r["task"], r["repo"])
        ended = r["status"] == "done" and outcome(root, refs, r)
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
    return needs, recent[:RECENT]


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
    needs, recent = cards(config, queued)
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
            "needs": needs, "running": now and doing(now), "paused": [item(t, why(t)) | {"by_owner": bool(t["paused"].get("by_owner"))} for t in paused],
            "recent": recent, "fable_next": any("fable" in t["model"] for t in tonight),
            "tonight": [item(t) for t in tonight],
            "waiting": [item(t, why(t)) for t in waiting]}


def called(config, id):
    """The name of a task that another one waits for, which may be long gone."""
    return name(id, next((r["name"] for r in config["repos"] if id.startswith(f"{r['name']}-")), ""))


def about(config, t):
    """What the page shows of a task as it was written."""
    return {"led": f"{t['model'].capitalize()}, {t['effort']} effort", "task": t["instruction"], "sources": t["sources"],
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


def open_task(task_id):
    """Opens the task and the notes it names, all as text."""
    config = store.load_config()
    task = next((t for t in taskfile.load_tasks(config) if t["id"] == task_id and not t["problem"]), None)
    if not task:
        return "That task isn't in the queue any more. Reload the page."
    files = [Path(config["root"]) / task["repo"] / f for f in task["sources"]
             if f.endswith(".md") and not taskfile.LINK.fullmatch(f)]
    missing = [f.name for f in files if not f.is_file()]
    subprocess.run(["open", "-t", store.QUEUE / f"{task_id}.toml", *(f for f in files if f.is_file())], check=True)
    return f"{', '.join(missing)} isn't in your checkout. Pull main in that repo first." if missing else None


def try_again(task_id):
    # Editing the task already gave it a fresh start: nothing left to do.
    if any(t["id"] == task_id and t["state"].kind == look.Kind.READY for t in look.look(store.load_config())):
        answers["/queue"].forget()
        return None
    return change(tasks.retry, name=task_id)


def change(command, **args):
    """Runs one of autopilot's own commands. Returns why it was refused, or None."""
    try:
        command(**args)
    except (store.Refused, RuntimeError) as err:
        return f"{say.upper(str(err))}."
    finally:
        answers["/queue"].forget()
    return None


def add_task(form):
    """Puts the new task's id into the form as its `answer`, for the page to open it."""
    def add(**task):
        form["answer"] = tasks.add(**task)["queued"]
    repo, id = form["repo"], tasks.slug(form["name"])
    if id and not id.startswith(f"{tasks.slug(repo)}-"):
        id = f"{repo}-{id}"
    return change(add, repo=repo, task=form["task"].strip(), id=id,
                  sources=[s.strip() for s in form["sources"].splitlines() if s.strip()],
                  after=[form["after"]] if form["after"] else [], stack=bool(form.get("stack")), model=form["model"], effort=form["effort"])


def edit_task(form):
    """Puts the task as it is now into the form as its `answer`: working out the whole queue again takes seconds."""
    file = next((p for p in store.QUEUE.glob("*.toml") if p.stem == form["id"]), None)
    if file and stamp(file.read_text()) != form["stamp"]:
        return "The task file has changed since this page read it. What you typed is still in the form."
    problem = change(tasks.edit, name=form["id"], task=form["task"].strip(), model=form["model"], effort=form["effort"],
                     sources=[s.strip() for s in form["sources"].splitlines() if s.strip()], after=form["after"].splitlines(),
                     stack=bool(form.get("stack")))
    if not problem:
        config = store.load_config()
        now = [t for t in taskfile.load_tasks(config) if t["id"] == form["id"] and "text" in t]
        form["answer"] = json.dumps({"edit": editable(config, now).get(form["id"]), "about": about(config, now[0]) if now else {}})
    return problem


def set_order(names):
    here = {p.stem for p in store.QUEUE.glob("*.toml")}  # one may have finished since the page was read
    return change(tasks.order, names=[n for n in names if n in here])


def run_now(task_id):
    """Starts the task in a process of its own, which outlives this page. Returns once it has started."""
    config = store.load_config()
    if now := store.running(config):
        return f"{name(now['task'], now['repo'])} is still running. Only one task runs at a time."
    with tempfile.TemporaryFile("w+") as said:
        started = subprocess.Popen([sys.executable, store.ROOT / "autopilot.py", "run", "--", task_id], start_new_session=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=said)
        while started.poll() is None:
            if (now := store.running(config)) and now["task"] == task_id:
                break
            time.sleep(0.2)
        answers["/queue"].forget()
        if started.returncode:
            said.seek(0)
            why = (said.read().strip().splitlines() or ["It stopped without saying why"])[-1]
            return f"{say.upper(why)}."
    return None


def merge(sent):
    """Merges the task's PR. Its answer is why main was not pulled after it, or nothing."""
    try:
        sent["answer"] = merging.merge(store.load_config(), sent["task"], sent["head"], bool(sent["failed"]))
    except store.Refused as err:
        return str(err)
    finally:
        answers["/queue"].forget()
    return None


def press(button, *args):
    """One of the buttons that change what may run."""
    button(*args)
    answers["/queue"].forget()


def pause(task_id, yes):
    """Asks the running task to pause until the owner runs it again, or takes that back."""
    now = store.running(store.load_config())
    answers["/queue"].forget()
    if not now or now["task"] != task_id:
        return "That task isn't running any more."
    file = store.asked(now["session"])
    if yes:
        file.parent.mkdir(exist_ok=True)
        file.touch()
    else:
        file.unlink(missing_ok=True)
    return None


def choices(config):
    return {"model": taskfile.models(config), "effort": taskfile.EFFORTS}


def all_settings():
    config = store.load_config()
    options = choices(config)
    return [{**s, "key": settings.key(s), "value": config[s["at"][0]][s["at"][1]], "options": options.get(s["at"][1])} for s in settings.SETTINGS]


def save_settings(changes):
    if why := store.change_settings(changes, choices(store.load_config())):
        return f"{why}."
    answers["/queue"].forget()
    if any(k.startswith("limits.stop_at_") for k in changes):  # it says where each limit stops
        answers["/usage"].forget()
    return None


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


actions = {"/open": lambda sent: open_task(sent["task"]), "/retry": lambda sent: try_again(sent["task"]),
           "/remove": lambda sent: change(tasks.remove, name=sent["task"]), "/add": add_task,
           "/edit": edit_task, "/order": lambda sent: set_order(sent["tasks"]), "/run": lambda sent: run_now(sent["task"]),
           "/let-go": lambda sent: press(brake.let_go, str(sent["session"])),
           "/merge": merge, "/settings": save_settings, "/pause": lambda sent: pause(sent["task"], sent["on"]), "/auto": lambda sent: press(always.switch, bool(sent["on"]))}
answers = {"/nights": Cached(nights, 0), "/queue": Cached(queue, 15), "/usage": Cached(usage, 180),
           "/program": Cached(always.program, 0), "/settings": Cached(all_settings, 0)}


PARTS_OF_PAGE = {".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml"}


def parts():
    """{path: file} of what page.html loads. Nothing else in the folder is served."""
    return {f"/{f.name}": f for f in Path(__file__).parent.iterdir() if f.suffix in PARTS_OF_PAGE}


class Page(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Version", restart.stamp())
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        """Refuses other websites that try to reach this page through your browser."""
        port = self.server.server_port
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (not origin or origin.removeprefix("http://") in hosts)

    def answer(self, make):
        if not self.local():
            return self.reply(403, "Not allowed", "text/plain")
        try:
            make()
        except Exception as err:
            self.log_error("%r", err)
            self.reply(500, f"{type(err).__name__}: {err}", "text/plain")

    def do_GET(self):
        def make():
            if self.path == "/":
                self.reply(200, (Path(__file__).parent / "page.html").read_bytes(), "text/html")
            elif file := parts().get(self.path):
                self.reply(200, file.read_bytes(), PARTS_OF_PAGE[file.suffix])
            elif self.path in answers:
                self.reply(200, json.dumps(answers[self.path].get()))
            elif (asked := urlsplit(self.path)).path == "/pr":
                self.reply(200, json.dumps(merging.about(store.load_config(), parse_qs(asked.query).get("task", [""])[0])))
            else:
                self.reply(404, "Not found", "text/plain")
        self.answer(make)

    def do_POST(self):
        def make():
            if self.path not in actions or self.headers.get("Content-Type") != "application/json":
                return self.reply(404, "Not found", "text/plain")
            if self.path == "/merge" and not self.headers.get("Origin"):  # a browser always sends it, a worker's `curl` doesn't
                return self.reply(403, "Only the page can merge", "text/plain")
            sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            problem = actions[self.path](sent)
            self.reply(409 if problem else 200, problem or sent.get("answer", "Done"), "text/plain")
        self.answer(make)

    def log_request(self, *args):
        pass


def restart_on_change(changes):
    """Starts this program again, in the same terminal, once its files have changed and settled."""
    while not changes.ready():
        time.sleep(1)
    print("The files changed, so the page is starting again.", flush=True)
    os.execv(sys.executable, [sys.executable, str(store.ROOT / "autopilot.py"), *sys.argv[1:]])


def serve(port):
    changes = restart.Changes()
    server = ThreadingHTTPServer(("127.0.0.1", port), Page)
    print(f"Autopilot is at http://localhost:{port}", flush=True)
    threading.Thread(target=restart_on_change, args=(changes,), daemon=True).start()
    server.serve_forever()
