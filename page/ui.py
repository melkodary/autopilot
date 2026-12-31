#!/usr/bin/env python3
"""The autopilot page, on this Mac only: python3 autopilot.py page

It reads the ledger, the queue, GitHub, your Claude usage and what Claude Code
keeps of the workers' sessions. It can add, edit, reorder, run, open, retry and
remove a task, pause the running one, switch the program that starts them, and change its settings, nothing else.
"""
import argparse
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

import always
import autopilot as ap
import brake
import settings
import stacking
from spent import spent
from usage import usage

STATUS = {"done": "Done", "partial": "Partly done", "blocked": "Question", "failed": "Failed",
          "limited": "Hit a usage limit", "stopped": "Stopped", "runaway": "Too fast", "paused": "Paused", "running": "Running"}
SAY = {"done": "finished", "partial": "partly done", "blocked": "has a question", "failed": "failed",
       "limited": "hit a usage limit", "stopped": "stopped early", "runaway": "used too much too fast", "paused": "paused", "running": "running"}
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
RECENT = 5
PARTS = ("changes", "checks", "decisions", "left", "noticed")
settled = {}


def name(task, repo):
    words = task.removeprefix(f"{repo}-").replace("-", " ")
    return words[:1].upper() + words[1:]


def number(n):
    return NUMBERS[n] if n < len(NUMBERS) else str(n)


def when(event):
    return datetime.fromisoformat(event["at"])


def ms(moment):
    return int(moment.timestamp() * 1000)


def day(run_id):
    try:
        d = datetime.strptime(run_id.removesuffix(ap.BY_HAND), "%Y-%m-%d")
        return f"{d:%a} {d.day} {d:%b}{', by hand' if run_id.endswith(ap.BY_HAND) else ''}"
    except ValueError:
        return run_id


def sections(result):
    """What the worker reported. In older reports the checks and what is left are one text each."""
    report = {"built": "", "changes": [], "checks": [], "decisions": [], "left": [], "noticed": [],
              "question": {"ask": "", "why": "", "recommend": ""}} | (result.get("report") or {})
    if isinstance(report["checks"], str):
        report["checks"] = [{"what": part, "result": "", "note": ""} for part in report["checks"].split("\n\n") if part.strip()]
    if isinstance(report["left"], str):
        report["left"] = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", report["left"].strip()) if s]
    return report


def nights():
    config = ap.load_config()
    claims, ends = ap.events("claim"), {e["run"]: e for e in ap.events("end")}
    runs, now = ap.runs(), ap.running(config)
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
            problem = error[:1].upper() + error[1:] or ("Still working." if status == "running" else "It stopped without leaving a result.")
            tasks.append({
                "name": name(c["task"], c["repo"]), "repo": c["repo"], "from": ms(when(c)), "to": ms(to),
                "status": STATUS[status], "built": report["built"] or problem, "reported": bool(r.get("report")), "pr": r.get("pr"),
                "lead": f"{r['model'].capitalize()}, {r['effort']} effort" if r.get("model") else "",
                "models": ", ".join(r.get("models") or []),
                "branch": r.get("branch") or c["branch"],
                **{k: report[k] for k in (*PARTS, "question")},
                **spent(c["session"], when(c), went_on)})
        end, counts = ends.get(run_id), Counter(last.values())
        parts = [f"{number(n)} {SAY[s]}" for s, n in sorted(counts.items(), key=lambda i: list(SAY).index(i[0]))]
        said = ", ".join(parts) or "nothing ran"
        ran = f"{number(len(last)).capitalize()} {'task' if len(last) == 1 else 'tasks'} ran. " if tasks else ""
        closing = end["why"] if end else ""
        out.append({"label": day(run_id), "headline": said[:1].upper() + said[1:],
                    "summary": ran + closing, "tasks": tasks})
    return out


def outcome(root, refs, result):
    """merged | open | closed, for a finished result. A merged or closed one is asked about only once."""
    if result["session"] in settled:
        return settled[result["session"]]
    repo = result["repo"]
    if (not result.get("pr") or result.get("base")) and repo not in refs:
        try:
            refs[repo] = ap.main_ref(root / repo)
        except (RuntimeError, OSError):
            return "open"  # can't tell now, so keep showing it
    state = ap.review_state(root / repo, refs.get(repo), result)
    if state != "open":
        settled[result["session"]] = state
    return state


def stacked(repo, result):
    """What the owner should know about the PR this one was built on, or nothing."""
    if not result.get("base") or result["pr"] == result["base"]["pr"]:
        return ""
    pr, where, said = ap.pr_view(repo, result["pr"]), ap.ground(repo, result["base"]), stacking.latest(result)
    if not pr or not where:
        return f"Built on {name(result['base']['task'], result['repo'])}. GitHub can't be read now, so check that one before you merge."
    now, below = where
    title = name(now["task"], result["repo"])
    if pr["state"] == "merged":
        state = (ap.ground(repo, result) or (now, {"state": "open"}))[1]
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


def queue():
    config = ap.load_config()
    root, limits, tasks = Path(config["root"]), config["limits"], ap.look(config)
    states, refs, needs = {t["id"]: t["state"] for t in tasks}, {}, []
    recent = []
    last = {t["id"]: {"task": t["id"], "repo": t["repo"], "status": "failed", "error": "It stopped without leaving a result."}
            for t in tasks if t["state"].startswith(ap.STUCK)}
    for r in (last | {r["task"]: r for r in ap.events("result")}).values():
        state, report = states.get(r["task"], ""), sections(r)
        told = {"reported": bool(r.get("report")), **{k: report[k] for k in PARTS}}
        card = {"task": r["task"], "repo": r["repo"], "title": name(r["task"], r["repo"]), "pr": r.get("pr"), **told}
        ended = r["status"] == "done" and outcome(root, refs, r)
        if ended in ("merged", "closed"):
            left_work = r.get("pr") or r.get("branch")
            recent.append({"id": r["task"], "built": report["built"], "name": card["title"], "repo": r["repo"], "pr": r.get("pr"), "at": ms(when(r)), **told,
                           "how": "merged" if ended == "merged" else "closed without a merge" if left_work else "done"})
        elif ended:
            needs.append({**card, "kind": "Review", "text": report["built"], "hint": where(root / r["repo"], r)})
        elif state.startswith("blocked"):
            q = report["question"]
            needs.append({**card, "kind": "Question", "title": q["ask"] or card["title"], "text": q["why"],
                          "recommend": q["recommend"], "pr": None, "stuck": True,
                          "hint": "Add your answer to the task and it runs again."})
        elif state.startswith("partial"):
            needs.append({**card, "kind": "Partly done", "text": report["built"], "stuck": True,
                          "hint": where(root / r["repo"], r)})
        elif state.startswith("failed"):
            needs.append({**card, "kind": "Failed", "text": "Autopilot was stopped twice while it ran, so it may be what stops it. Nothing starts it again until you try again."
                          if state.startswith("failed to end") else f"It failed and has no attempts left. The last error: {r['error']}",
                          "stuck": True})
        elif state.startswith("runaway"):
            needs.append({**card, "kind": "Too fast", "text": f"Autopilot stopped it, because {r['error']}. Nothing starts it again until you try again.",
                          "hint": where(root / r["repo"], r), "stuck": True})
    recent = sorted(reversed(recent), key=lambda r: -r["at"])  # of two in the same second, the later one first
    kinds = ("Too fast", "Question", "Review", "Partly done", "Failed")
    needs.sort(key=lambda n: kinds.index(n["kind"]))
    ready, paused = [t for t in tasks if t["state"] == "ready"], [t for t in tasks if t.get("paused") and t["state"] != "running"]
    paused.sort(key=lambda t: t["paused"]["at"])  # as they go on
    on = always.program()["on"]  # then there is no next night, and no limit per repo
    now, tonight = ap.running(config), ap.plan(ready, ap.events("claim"), None, float("inf") if on else limits["tasks_per_repo"])
    waiting = [t for t in tasks if t not in tonight and t not in paused and not t["state"].startswith(ap.STUCK)
               and not (now and now["task"] == t["id"])]

    def called(id):
        """The name of a task that another one waits for, which may be long gone."""
        return name(id, next((r["name"] for r in config["repos"] if id.startswith(f"{r['name']}-")), ""))

    def why(t):
        text = "on a later run, because the next one has enough for this repo" if t["state"] == "ready" else t["state"]
        for id in t.get("after", []):
            text = text.replace(f"waits for {id}", f"waits for {called(id)}")
        return text[:1].upper() + text[1:]

    # What a new task can wait for: one still in the queue, or one waiting for its merge.
    earlier = {t["id"]: t["repo"] for t in tasks if not t["problem"]} | {n["task"]: n["repo"] for n in needs}
    form = {"repos": [r["name"] for r in config["repos"]], "efforts": ap.EFFORTS, "chosen": config["orchestrator"],
            "models": models(config), "stack": config["features"]["stack_by_default"],
            "earlier": [{"id": i, "name": f"{name(i, repo)}, in {repo}", "repo": repo} for i, repo in earlier.items()]}
    edit = {t["id"]: {"name": name(t["id"], t["repo"]), "task": t["instruction"], "sources": "\n".join(t["sources"]),
                      "after": "\n".join(t["after"]), "model": t["model"], "effort": t["effort"], "stamp": stamp(t["text"]),
                      "repo": t["repo"], "stack": t["stack"]}
            for t in tasks if t["repo"] in form["repos"] and t not in paused and not (now and now["task"] == t["id"])}

    def about(t):
        return {"led": f"{t['model'].capitalize()}, {t['effort']} effort", "task": t["instruction"], "sources": t["sources"],
                "after": [called(id) for id in t["after"]], "stack": t["stack"]} if not t["problem"] else {}

    def item(t, note=""):
        return {"id": t["id"], "repo": t["repo"], "name": name(t["id"], t["repo"] or ""), "note": note, **about(t),
                "ready": t["state"] == "ready", "able": bool(t.get("able")) and not now}

    def doing(claim):
        t = next((t for t in tasks if t["id"] == claim["task"]), None)
        return {"id": claim["task"], "repo": claim["repo"], **(about(t) if t else {}), "name": name(claim["task"], claim["repo"]), "from": ms(when(claim)), "by_hand": claim["run"].endswith(ap.BY_HAND),
                "pausing": (ap.PAUSES / claim["session"]).exists() or ap.asked(claim["session"]).exists(), "asked": ap.asked(claim["session"]).exists()}

    return {"form": form, "edit": edit, "needs": needs, "running": now and doing(now), "paused": [item(t, why(t)) | {"by_owner": bool(t["paused"].get("by_owner"))} for t in paused], "recent": recent[:RECENT],
            "runs_at": None if on else config["runs_at"], "fable_next": any("fable" in t["model"] for t in tonight),
            "tonight": [item(t) for t in tonight],
            "waiting": [item(t, why(t)) for t in waiting]}


def stamp(text):
    return hashlib.sha1(text.encode()).hexdigest()


def open_task(task_id):
    """Opens the task and the notes it names, all as text."""
    config = ap.load_config()
    task = next((t for t in ap.load_tasks(config) if t["id"] == task_id and not t["problem"]), None)
    if not task:
        return "That task isn't in the queue any more. Reload the page."
    files = [Path(config["root"]) / task["repo"] / f for f in task["sources"]
             if f.endswith(".md") and not ap.LINK.fullmatch(f)]
    missing = [f.name for f in files if not f.is_file()]
    subprocess.run(["open", "-t", ap.QUEUE / f"{task_id}.toml", *(f for f in files if f.is_file())], check=True)
    return f"{', '.join(missing)} isn't in your checkout. Pull main in that repo first." if missing else None


def try_again(task_id):
    # Editing the task already gave it a fresh start: nothing left to do.
    if any(t["id"] == task_id and t["state"] == "ready" for t in ap.look(ap.load_config())):
        answers["/queue"].forget()
        return None
    return change(ap.cmd_retry, name=task_id)


def change(command, **args):
    """Runs one of autopilot's own commands. Returns why it was refused, or None."""
    try:
        command(argparse.Namespace(**args))
    except (SystemExit, RuntimeError) as err:
        said = str(err)
        return f"{said[:1].upper()}{said[1:]}."
    finally:
        answers["/queue"].forget()
    return None


def add_task(form):
    repo, id = form["repo"], ap.slug(form["name"])
    if id and not id.startswith(f"{ap.slug(repo)}-"):
        id = f"{repo}-{id}"
    return change(ap.cmd_add, repo=repo, task=form["task"].strip(), id=id,
                  source=[s.strip() for s in form["sources"].splitlines() if s.strip()],
                  after=[form["after"]] if form["after"] else [], stack=bool(form.get("stack")), model=form["model"], effort=form["effort"])


def edit_task(form):
    file = next((p for p in ap.QUEUE.glob("*.toml") if p.stem == form["id"]), None)
    if file and stamp(file.read_text()) != form["stamp"]:
        return "The task file has changed since this page read it. Copy what you typed, then reload the page."
    return change(ap.cmd_edit, name=form["id"], task=form["task"].strip(), model=form["model"], effort=form["effort"],
                  source=[s.strip() for s in form["sources"].splitlines() if s.strip()], after=form["after"].splitlines(),
                  stack="yes" if form.get("stack") else "no")


def set_order(names):
    here = {p.stem for p in ap.QUEUE.glob("*.toml")}  # one may have finished since the page was read
    return change(ap.cmd_order, names=[n for n in names if n in here])


def run_now(task_id):
    """Starts the task in a process of its own, which outlives this page. Returns once it has started."""
    config = ap.load_config()
    if now := ap.running(config):
        return f"{name(now['task'], now['repo'])} is still running. Only one task runs at a time."
    with tempfile.TemporaryFile("w+") as said:
        started = subprocess.Popen([sys.executable, ap.ROOT / "autopilot.py", "run", "--", task_id], start_new_session=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=said)
        while started.poll() is None:
            if (now := ap.running(config)) and now["task"] == task_id:
                break
            time.sleep(0.2)
        answers["/queue"].forget()
        if started.returncode:
            said.seek(0)
            why = (said.read().strip().splitlines() or ["It stopped without saying why"])[-1]
            return f"{why[:1].upper()}{why[1:]}."
    return None


def press(button, *args):
    """One of the buttons that change what may run."""
    button(*args)
    answers["/queue"].forget()


def pause(task_id, yes):
    """Asks the running task to pause until the owner runs it again, or takes that back."""
    now = ap.running(ap.load_config())
    answers["/queue"].forget()
    if not now or now["task"] != task_id:
        return "That task isn't running any more."
    file = ap.asked(now["session"])
    if yes:
        file.parent.mkdir(exist_ok=True)
        file.touch()
    else:
        file.unlink(missing_ok=True)
    return None


def models(config):
    return list(dict.fromkeys([*ap.MODELS, config["orchestrator"]["model"]]))


def all_settings():
    config = ap.load_config()
    options = {"model": models(config), "effort": ap.EFFORTS}
    return [{**s, "key": settings.key(s), "value": config[s["at"][0]][s["at"][1]], "options": options.get(s["at"][1])} for s in settings.SETTINGS]


def save_settings(changes):
    if why := settings.save(ap.LOCAL / "config.json", changes, {"model": models(ap.load_config()), "effort": ap.EFFORTS}):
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
           "/remove": lambda sent: change(ap.cmd_remove, name=sent["task"]), "/add": add_task,
           "/edit": edit_task, "/order": lambda sent: set_order(sent["tasks"]), "/run": lambda sent: run_now(sent["task"]),
           "/let-go": lambda sent: press(brake.let_go, str(sent["session"])),
           "/settings": save_settings, "/pause": lambda sent: pause(sent["task"], sent["on"]), "/auto": lambda sent: press(always.switch, bool(sent["on"]))}
answers = {"/nights": Cached(nights, 0), "/queue": Cached(queue, 15), "/usage": Cached(usage, 180),
           "/program": Cached(always.program, 0), "/settings": Cached(all_settings, 0)}


class Page(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Version", version())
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
            elif self.path in answers:
                self.reply(200, json.dumps(answers[self.path].get()))
            else:
                self.reply(404, "Not found", "text/plain")
        self.answer(make)

    def do_POST(self):
        def make():
            if self.path not in actions or self.headers.get("Content-Type") != "application/json":
                return self.reply(404, "Not found", "text/plain")
            problem = actions[self.path](json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.reply(409 if problem else 200, problem or "Done", "text/plain")
        self.answer(make)

    def log_request(self, *args):
        pass


def version():
    """Changes whenever a file the page is made of does."""
    files = [ap.ROOT / "autopilot.py", ap.ROOT / "always.py", ap.ROOT / "brake.py", ap.ROOT / "settings.py", ap.ROOT / "stacking.py", *sorted(Path(__file__).parent.glob("*.*"))]
    return "-".join(str(f.stat().st_mtime_ns) for f in files if f.suffix in (".py", ".html"))


def restart_on_change(started):
    """Starts this program again, in the same terminal, once its files have changed and settled."""
    before = started
    while True:
        time.sleep(1)
        try:
            now = version()
            if now != started and now == before:
                for f in (ap.ROOT / "autopilot.py", ap.ROOT / "always.py", ap.ROOT / "brake.py", ap.ROOT / "settings.py", ap.ROOT / "stacking.py", *Path(__file__).parent.glob("*.py")):
                    compile(f.read_text(), str(f), "exec")  # a half-finished edit must not take the page down
                print("The files changed, so the page is starting again.", flush=True)
                os.execv(sys.executable, [sys.executable, str(ap.ROOT / "autopilot.py"), *sys.argv[1:]])
            before = now
        except (OSError, SyntaxError, ValueError):
            pass


def serve(port):
    started = version()
    server = ThreadingHTTPServer(("127.0.0.1", port), Page)
    print(f"Autopilot is at http://localhost:{port}", flush=True)
    threading.Thread(target=restart_on_change, args=(started,), daemon=True).start()
    server.serve_forever()
