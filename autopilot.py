#!/usr/bin/env python3
"""The queue: one TOML file per task in local/queue/, one worker at a time by itself, results in the ledger.

  autopilot.py add --repo R --id NAME --type TYPE [--task TEXT] [--source PATH_OR_LINK ...]   queue a task
  autopilot.py add --repo R --ready-made NAME               queue one of the ready-made tasks
  autopilot.py ready-made                                   the ready-made tasks, and what is wrong with one that can't be used
  autopilot.py retry NAME                                   give a stuck task a fresh start
  autopilot.py edit NAME [--type TYPE] [--task TEXT] [--source X ...]   change a task, which gives it a fresh start
  autopilot.py group NAME NAME [...] [--task TEXT]          make them one task, with one worker and one PR
  autopilot.py ungroup NAME                                 break a group up, or take a task out of one
  autopilot.py order NAME [NAME ...]                        run these first, in this order
  autopilot.py run NAME                                     run a task now, also next to others, whatever waits for your review
  autopilot.py remove NAME                                  take a task out of the queue
  autopilot.py list                                         every queued task and its state
  autopilot.py next --run ID                                what would run next
  autopilot.py work --run ID                                run that task to its end
  autopilot.py page [--port N]                              open the page at http://localhost:8787
  autopilot.py on | off                                     let macOS keep it running, or stop that
  autopilot.py go-on                                        start tasks again after it stopped itself
  autopilot.py let-go [SESSION]                             let your own stopped sessions go on, or one of them
  autopilot.py hook on | off                                let it stop your own sessions too, or not
  autopilot.py ask SESSION                                  what the page starts to have a question about a decision answered
  autopilot.py watch                                        what `on` keeps running: starts tasks by itself

--run names the day (a date), which the page groups the tasks by. The ledger is append-only. In a repo this
script itself only fetches, adds worktrees, and updates the branches of stacked PRs.
"""
import argparse
import errno
import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent / folder) for folder in ("core", "page")]
import agent
import brake
import claude
import history
import readymade
import store
import tasks
import worker


# What only some commands need is imported by those, so a half-finished edit there doesn't stop the others.
def always(what):
    def command():
        import always
        return getattr(always, what)()
    return command


def ask(session):
    import asking
    return asking.answer(session)


def go_on():
    history.go_on()
    return {"ok": True}


def let_go(session):
    return {"let_go": brake.let_go(session)}


def hook(how):
    if how == "on":
        store.refuse_in_worktree()
    agent.of().connect(how == "on")
    return {"hook": how, "in": str(claude.SETTINGS)}


def page(port):
    import ui
    try:
        ui.serve(port)
    except KeyboardInterrupt:
        sys.exit()
    except OSError as err:
        if err.errno != errno.EADDRINUSE:
            raise
        raise store.Refused(f"The page is probably already running: open http://localhost:{port}\n"
                            f"If something else is using that port, add --port {port + 1}") from None


COMMANDS = {"list": tasks.listing, "ready-made": readymade.listing, "next": tasks.pick, "work": worker.work, "add": tasks.add, "edit": tasks.edit, "order": tasks.order,
            "run": worker.run_now, "retry": tasks.retry, "group": tasks.group, "ungroup": tasks.ungroup, "remove": tasks.remove, "page": page, "ask": ask, "go-on": go_on, "let-go": let_go,
            "hook": hook, "on": always("on"), "off": always("off"), "watch": always("watch")}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    sub.add_parser("ready-made")
    for name in ("next", "work"):
        s = sub.add_parser(name)
        s.add_argument("--run", required=True)
        s.add_argument("--skip", action="append", default=[], help="a model to leave out, such as fable")
    for name in ("on", "off", "watch", "go-on"):
        sub.add_parser(name)
    sub.add_parser("let-go").add_argument("session", nargs="?")
    sub.add_parser("ask").add_argument("session")
    sub.add_parser("hook").add_argument("how", choices=("on", "off"))
    s = sub.add_parser("add")
    s.add_argument("--repo", required=True)
    s.add_argument("--id", help="a short name, such as my-app-dark-mode. Needed without --ready-made")
    s.add_argument("--ready-made", help="queue this one of the ready-made tasks. Its name, type, text and sources come from its file")
    types = "research, spec, build, review or custom"
    s.add_argument("--type", help=types)  # not `required`: the refusal says what each gives
    s.add_argument("--task", default="", help="what to do. A build, a review and a spec with sources can do without")
    s.add_argument("--source", dest="sources", action="append", default=[], help="where the work is described: a path from the repo's root, or a link")
    s.add_argument("--after", action="append", default=[], help="a task that must be merged first")
    s.add_argument("--stack", action=argparse.BooleanOptionalAction, help="don't wait for the merge: start from that task's open PR. Left out, it is as set on the page")
    for name in ("model", "effort"):
        s.add_argument(f"--{name}")
    s = sub.add_parser("edit")
    s.add_argument("name")
    s.add_argument("--type", help=types)
    s.add_argument("--task")
    s.add_argument("--source", dest="sources", action="append", help="replaces all its sources. Give \"\" for none")
    s.add_argument("--after", action="append", help="replaces all it waits for. Give \"\" for nothing")
    s.add_argument("--stack", choices=("yes", "no"), help="whether it starts from the open PR of the task before it")
    for name in ("model", "effort"):
        s.add_argument(f"--{name}")
    s = sub.add_parser("group")
    s.add_argument("names", nargs="+", metavar="name", help="in the order to do them")
    s.add_argument("--task", help="what holds for all of them")
    for name in ("model", "effort"):
        s.add_argument(f"--{name}", help="of the worker that leads. Left out: the strongest of its tasks")
    s = sub.add_parser("order")
    s.add_argument("names", nargs="+", metavar="name")
    for name in ("retry", "remove", "run", "ungroup"):
        s = sub.add_parser(name)
        s.add_argument("name")
    s = sub.add_parser("page")
    s.add_argument("--port", type=int, default=store.PORT)
    args = vars(p.parse_args())
    if args["cmd"] == "edit" and args["stack"]:
        args["stack"] = args["stack"] == "yes"
    store.keep_private()
    try:
        done = COMMANDS[args.pop("cmd")](**args)
    except store.Refused as err:
        sys.exit(str(err))
    json.dump(done, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
