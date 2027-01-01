"""What the parts of the page's answers share: names, times and what a worker reported."""
import re
from datetime import datetime

import say

PARTS = ("changes", "checks", "decisions", "left", "noticed")


def name(task, repo):
    words = task.removeprefix(f"{repo}-").replace("-", " ")
    return say.upper(words)


def basics(task, repo, follows):
    """A task's repo, its name and how many changes it makes. `follows` is the follow-up that was sent, if it is one."""
    title, n = name(task, repo or ""), len(follows["changes"]) if follows else 0
    return {"repo": repo, "name": f"{title}: {n} change{'s' * (n != 1)}" if follows else title, "changes": n}


def called(config, id):
    """The name of a task that another one waits for, which may be long gone."""
    return name(id, next((r["name"] for r in config["repos"] if id.startswith(f"{r['name']}-")), ""))


def led(by):
    return f"{by['model'].capitalize()}, {by['effort']} effort"


def when(event):
    return datetime.fromisoformat(event["at"])


def ms(moment):
    return int(moment.timestamp() * 1000)


def sections(result):
    """What the worker reported. In older reports the checks and what is left are one text each, and
    `split` is None: they were not asked for it."""
    report = {"built": "", "split": None, "changes": [], "checks": [], "decisions": [], "left": [], "noticed": [],
              "question": {"ask": "", "why": "", "recommend": ""}, "file": "", "phases": []} | (result.get("report") or {})
    if isinstance(report["checks"], str):
        report["checks"] = [{"what": part, "result": "", "note": ""} for part in report["checks"].split("\n\n") if part.strip()]
    if isinstance(report["left"], str):
        report["left"] = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", report["left"].strip()) if s]
    return report
