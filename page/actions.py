"""What the page's buttons do. Each returns why it was refused, or None."""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import adopted
import always
import asking
import auto_merge
import bell
import brake
import decisions
import github
import look
import merging
import onward
import readymade
import say
import history
import ideas
import store
import taskfile
import tasks
import together
from data import answers, choices, marks
from queued import about, editable, of_made, spec_reader, stamp

GONE = "That task isn't running any more."
LONGEST_NOTE = 2000  # characters


def open_task(task_id):
    """Opens the task and the notes it names, all as text."""
    config = store.load_config()
    queued = taskfile.load_tasks(config)
    task = next((t for t in queued if t["id"] == task_id and not t["problem"]), None)
    if not task:
        return "That task isn't in the queue any more. Reload the page."
    files = [Path(config["root"]) / task["repo"] / f for f in task["sources"]
             if f.endswith(".md") and not taskfile.LINK.fullmatch(f)]
    missing = [f.name for f in files if not f.is_file()]
    toml = [store.QUEUE / f"{i}.toml" for i in (task_id, *(m["id"] for m in task.get("members") or []))]
    subprocess.run(["open", "-t", *toml, *(f for f in files if f.is_file())], check=True)
    return f"{', '.join(missing)} isn't in your checkout. Pull main in that repo first." if missing else None


def try_again(task_id, session=None, words=""):
    """A fresh start, or going on in this session. Either is told these words."""
    # Editing the task already gave it a fresh start: nothing left to do.
    if not session and not words.strip() and any(t["id"] == task_id and t["state"].kind == look.Kind.READY for t in look.look(store.load_config())):
        answers["/queue"].forget()
        return None
    return change(tasks.retry, name=task_id, session=session, words=words)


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
    """Puts the new task's id into the form as its `answer`, for the page to open it. If the form was filled in with
    `changes` to decisions, they are noted as being in this task. For a ready-made one it has only that and the repo."""
    def add(**task):
        def new():
            form["answer"] = tasks.add(**task)["queued"]
            return form["answer"]
        if changes := form.get("changes"):
            decisions.hand_over(changes["task"], changes["session"], changes["asked"], new)
        else:
            new()
    if "ready_made" in form:  # never with changes, which hold a lock of their own
        def made():
            form["answer"] = tasks.add(form["repo"], ready_made=str(form["ready_made"]))["queued"]
        return change(made)
    repo, id = form["repo"], tasks.slug(form["name"])
    if id and not id.startswith(f"{tasks.slug(repo)}-"):
        id = f"{repo}-{id}"
    # Only a tab that was open during the update sends no type, and what was typed there must not get lost.
    return change(add, repo=repo, type=form.get("type") or "custom", task=form["task"].strip(), id=id,
                  sources=[s.strip() for s in form["sources"].splitlines() if s.strip()],
                  after=form["after"].splitlines(), stack=bool(form.get("stack")), model=form["model"], effort=form["effort"])


def edit_task(form):
    """Puts the task as it is now into the form as its `answer`: working out the whole queue again takes seconds."""
    file, config = next((p for p in store.QUEUE.glob("*.toml") if p.stem == form["id"]), None), store.load_config()
    task = next((t for t in auto_merge.mark(taskfile.load_tasks(config)) if t["id"] == form["id"]), {})
    if file and stamp(file.read_text()) != form["stamp"]:
        return "The task file has changed since this page read it. What you typed is still in the form."
    grouped = file and "group" in task or "sources" not in form  # a group's form has none
    problem = change(tasks.edit, name=form["id"], task=form["task"].strip(), model=form["model"], effort=form["effort"]) if grouped else \
        change(tasks.edit, name=form["id"], type=form.get("type") or None, task=form["task"].strip(), model=form["model"], effort=form["effort"],
                     sources=[s.strip() for s in form["sources"].splitlines() if s.strip()], after=form["after"].splitlines(),
                     stack=bool(form.get("stack")), by_itself=task.get("auto_merge") or None)  # your own change keeps the switch on
    if not problem:
        now = [t for t in auto_merge.mark(taskfile.load_tasks(config)) if t["id"] == form["id"] and "text" in t]
        with github.reading(shown=True, saved=True):  # without git's fetch, and keeping what is kept of the other tasks
            said = about(config, now[0], spec_reader(config)) if now else {}
        form["answer"] = json.dumps({"edit": editable(config, now).get(form["id"]), "about": said})
    return problem


def group(sent):
    """Makes one group of these tasks. Its answer is the group's name, for the page to open it."""
    def make():
        sent["answer"] = tasks.group(sent["tasks"])["grouped"]
    return change(make)


def arrange(sent):
    """Its answer is the order that the group's tasks got."""
    def put():
        sent["answer"] = json.dumps(tasks.arrange(sent["task"], sent["tasks"])["order"])
    return change(put)


def ready_made(sent):
    """What the screen of the ready-made tasks does: `do` says which. The answer of a saved one is that as it is now."""
    def save():
        data = {"name": sent["name"].strip(), "gives": sent["gives"].strip(), "type": sent["type"], "task": sent["task"].strip(),
                "sources": [s.strip() for s in sent["sources"].splitlines() if s.strip()],
                "orchestrator": {key: sent[key] for key in ("model", "effort") if sent[key]}}
        if id is None:
            made = readymade.add(data, tasks.slug(data["name"]))
        else:
            made = id
            readymade.edit(id, data, lambda text: stamp(text) == sent["stamp"])
        sent["answer"] = json.dumps({"id": made, **of_made(readymade.one(made))})

    def show():
        if not (found := readymade.every().get(id)):
            raise store.Refused(f"there is no ready-made task called {id}")
        subprocess.run(["open", "-t", found["file"]], check=True)
    id = sent.get("id")
    return change({"save": save, "remove": lambda: readymade.remove(id), "put back": readymade.put_back, "open": show}[sent["do"]])


def remove(sent):
    """Its answer is the name of the kept file, by which it can be put back, or nothing for one that only had changes taken back."""
    def take():
        kept = Path(tasks.remove(sent["task"])["kept_as"])
        sent["answer"] = kept.name if kept.parent == store.REMOVED else ""
    return change(take)


def set_order(names):
    here = {p.stem for p in store.QUEUE.glob("*.toml")}  # one may have finished since the page was read
    return change(tasks.order, names=[n for n in names if n in here])


def run_now(task_id):
    """Starts the task next to whatever runs, in a process of its own, which outlives this page. Returns once it has started."""
    config = store.load_config()
    if now := history.running_task(config, task_id):  # the tab showed what was before
        return f"{say.quoted([now])} runs already."
    with tempfile.TemporaryFile("w+") as said:
        started = subprocess.Popen([sys.executable, store.ROOT / "autopilot.py", "run", "--", task_id], start_new_session=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=said)
        while started.poll() is None:
            if (now := history.running_task(config, task_id)) and now.get("pid") == started.pid:  # else another press was first
                break
            time.sleep(0.2)
        answers["/queue"].forget()
        if started.returncode:
            said.seek(0)
            why = (said.read().strip().splitlines() or ["It stopped without saying why"])[-1]
            return f"{say.upper(why)}."
    return None


def decide(sent):
    """Its answer is what is kept of the decisions in this report. The queue stays as it is."""
    try:
        decisions.decide(sent["task"], sent["session"], sent["number"], sent["mark"], sent.get("want", ""))
    except store.Refused as err:
        return f"{say.upper(str(err))}."
    sent["answer"] = json.dumps(marks(sent["session"]).get(sent["session"], {}))
    return None


def about_question(command):
    """Something about the questions to a session. Its answer is what is kept of the decisions in this report."""
    def done(sent):
        try:
            command(sent["task"], sent["session"], sent["number"], **{k: sent[k] for k in ("words", "again", "place") if k in sent})
        except store.Refused as err:
            return f"{say.upper(str(err))}."
        sent["answer"] = json.dumps(marks(sent["session"]).get(sent["session"], {}))
        return None
    return done


def send(sent):
    """Sends the changes to the task's session."""
    return follow_up(sent, decisions.send, asked=sent["asked"])


def solve(sent):
    """Asks the task's session to solve the conflicts of its PR, if it still has any."""
    pr = merging.about(store.load_config(), sent["task"])
    if not pr.get("conflict"):
        return f"Nothing was sent. {pr['text'] or 'This PR has no conflict any more.'}"
    return follow_up(sent, decisions.send_conflicts, words=sent.get("words", ""))


def follow_up(sent, how, **what):
    """Sends the task's session something to do, and starts that if the owner wants it done `now`."""
    task = sent["task"]
    if problem := change(how, task=task, session=sent["session"], **what):
        return problem
    asking.wait_until_over(sent["session"])  # sending stopped its questions
    if not sent["now"] or not (problem := run_now(task)):
        return None
    follows = history.sent().get(task)
    if follows and not follows["began"]:  # nothing came of it, so nothing is left waiting that the owner didn't queue
        change(decisions.take_back, task=task)
    return problem


def merge(sent):
    """Merges the task's PR, or with a `pr` that one of an adopted session. Its answer is why main was not pulled after it, or nothing."""
    try:
        config = store.load_config()
        try:
            given = adopted.as_result(config, sent["task"], sent["pr"]) if "pr" in sent else None
        except store.Refused as err:
            return f"Not merged: {err}."
        made = together.merge(config, sent["task"], sent["head"], bool(sent["failed"]), sent.get("how"), given=given)
        if made.get("pending"):
            return made["text"]
        sent["answer"] = made["left"]
    except store.Refused as err:
        return str(err)
    finally:
        answers["/queue"].forget()
    return None


def merge_stack(sent):
    """Merges the task's PR with those it is built on. Its answer is what became of them."""
    try:
        sent["answer"] = json.dumps(together.merge_stack(store.load_config(), sent["task"], sent["heads"], sent["failed"], sent["how"]))
    except store.Refused as err:
        return str(err)
    finally:
        answers["/queue"].forget()
    return None


def go_on(sent):
    """Queues what comes after research or a spec. Its answer is the first new task."""
    def add():
        sent["answer"] = onward.queue(store.load_config(), sent["task"], sent["session"], sent["asked"], sent["tasks"])
    return change(add)


def leave(task_id):
    """Puts away a result that is only a report, once the owner has read it, or the next step of research or a spec."""
    with github.reading(shown=True, part=True):
        steps = onward.Steps(store.load_config())
        result = steps.last.get(task_id)
        if not result or not result.get("only_report") and not ("group" not in result and steps.documents(result) and (steps.step(result) or {}).get("state") == "offered"):
            return "There is no report of that task to put away, and no next step."
    read = result.get("only_report") and any((e["task"], e["session"]) == (task_id, result["session"]) for e in store.events("leave"))
    if not read and (result.get("only_report") or not steps.is_left(result)):  # what was said of its file says nothing of a report
        store.append({"type": "leave", "task": task_id, "session": result["session"]})
    answers["/queue"].forget()
    return None


def build_idea(sent):
    """Queues the build of a spec that is on main, or the spec of research. Its answer is the new task."""
    def add():
        sent["answer"] = ideas.build(store.load_config(), sent["repo"], sent["file"])
    return change(add)


def adopt(sent):
    """Makes a task of one of the owner's own sessions. Its answer is the task."""
    def make():
        sent["answer"] = adopted.adopt(sent["session"])
    return change(make)


def press(button, *args):
    """One of the buttons that change what may run."""
    button(*args)
    answers["/queue"].forget()


def looked(upto):
    """The owner opened the bell, whose list went up to this line of the ledger."""
    bell.looked(upto)
    answers["/bell"].forget()


def pause(task_id, yes):
    """Asks this running task to pause until the owner runs it again, or takes that back."""
    now = history.running_task(store.load_config(), task_id)
    answers["/queue"].forget()
    if not now:
        return GONE
    file = store.asked(now["session"])
    if yes:
        file.parent.mkdir(exist_ok=True)
        file.touch()
    else:
        file.unlink(missing_ok=True)
    return None


def stop(task_id):
    """Ends this running task at once. It then waits as a paused one does."""
    now = history.running_task(store.load_config(), task_id)
    answers["/queue"].forget()
    if not now:
        return GONE
    store.PAUSES.mkdir(exist_ok=True)
    store.asked(now["session"]).touch()  # first, so that what comes of it counts as the owner's
    if now.get("notes"):  # else its program is from before an update, and only knows how to pause it
        store.stop_now(now["session"]).touch()
    return None


def tell(sent):
    """Leaves a note for the worker of this running task, which reads it before its next step. With `pause` it pauses there
    first, and reads it as it goes on."""
    config, words = store.load_config(), str(sent["words"]).strip()
    if not config["features"]["notes"]:
        return "Notes are switched off."
    now = history.running_task(config, sent["task"])
    if not now:
        return GONE
    if not words:
        return "There is nothing to tell it."
    if len(words) > LONGEST_NOTE:
        return f"A note can have {LONGEST_NOTE:,} characters, and this one has {len(words):,}."
    if not now.get("notes"):
        return "This task started before notes could be sent."
    if sent.get("pause"):  # first, or it would read the note before it hears of the pause
        pause(sent["task"], True)
    store.NOTES.mkdir(exist_ok=True)
    file = store.note(now["session"])
    store.write_whole(file, json.dumps({"at": round(time.time() * 1000), "words": words}))
    if not history.running_task(config, sent["task"]) and sent["task"] not in history.paused():  # it ended just now, so nobody would read it
        file.unlink(missing_ok=True)
        return GONE
    return None


def untell(sent):
    """Takes back the note that waits."""
    now = history.running_task(store.load_config(), sent["task"])
    if not now:
        return GONE
    try:
        store.note(now["session"]).unlink()
    except FileNotFoundError:
        return "It has read that already."
    return None


def save_settings(changes):
    if why := store.change_settings(changes, choices(store.load_config())):
        return f"{why}."
    answers["/queue"].forget()
    if any(k.startswith("limits.stop_at_") or k == "features.follow_plan" for k in changes):  # it says where each limit stops, and whether any does
        answers["/usage"].forget()
    return None


ACTIONS = {"/open": lambda sent: open_task(sent["task"]), "/retry": lambda sent: try_again(sent["task"], sent.get("session"), str(sent.get("words") or "")),
           "/remove": remove, "/restore": lambda sent: change(tasks.restore, kept=str(sent.get("file", ""))), "/undo": lambda sent: change(tasks.undo, name=sent["task"]), "/ungroup": lambda sent: change(tasks.ungroup, name=sent["task"]), "/group": group, "/arrange": arrange, "/add": add_task, "/ready-made": ready_made,
           "/edit": edit_task, "/order": lambda sent: set_order(sent["tasks"]), "/run": lambda sent: run_now(sent["task"]),
           "/let-go": lambda sent: press(brake.let_go, str(sent["session"])),
           "/merge": merge, "/merge-stack": merge_stack, "/merge-by-itself": lambda sent: change(auto_merge.switch, name=sent["task"], on=bool(sent["on"])), "/dont-merge": lambda sent: change(auto_merge.turn_off, name=sent["task"]), "/decide": decide, "/ask": about_question(asking.ask), "/stop-asking": about_question(asking.stop), "/saw": about_question(asking.saw), "/send": send, "/solve": solve, "/take-back": lambda sent: change(decisions.take_back, task=sent["task"]), "/next": go_on, "/leave": lambda sent: leave(sent["task"]), "/build-idea": build_idea, "/adopt": adopt, "/put-away": lambda sent: change(adopted.put_away, task=sent["task"]), "/idea": lambda sent: change(ideas.put_off, config=store.load_config(), repo=sent["repo"], file=sent["file"], how=sent["how"]), "/settings": save_settings, "/looked": lambda sent: looked(int(sent["upto"])), "/pause": lambda sent: pause(sent["task"], sent["on"]), "/stop": lambda sent: stop(sent["task"]), "/tell": tell, "/untell": untell, "/auto": lambda sent: press(always.switch, bool(sent["on"]))}
