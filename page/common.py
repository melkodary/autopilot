"""What the parts of the page's answers share: names, times and what a worker reported."""
import re
from datetime import datetime

import history
import say

PARTS = ("conflicts", "changes", "checks", "decisions", "left", "noticed")


def name(task, repo):
    return say.title(task, repo)


def title(event):
    """What a claim or result is called. A run of a group is named after its tasks."""
    return say.group_title(event["group"], event["repo"]) if "group" in event else name(event["task"], event["repo"])


def follow_up_name(task, repo, sent):
    n = len(sent["changes"])
    last = history.last_results().get(task, {})
    return f"{title(last) if 'group' in last else name(task, repo)}: {'conflicts' if sent.get('conflict') else f'{n} change' + 's' * (n != 1)}"


def basics(task, repo, follows, title):
    """A task's repo, what it is called and how many changes it makes. `follows` is the follow-up that was sent, if it is
    one. Else it is called `title`. Solving conflicts counts as one change, and says so in `conflict`."""
    conflict = bool(follows and follows.get("conflict"))
    return {"repo": repo, "name": follow_up_name(task, repo, follows) if follows else title, "changes": len(follows["changes"]) + conflict if follows else 0, "conflict": conflict}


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
    report = {"built": "", "split": None, "conflicts": [], "changes": [], "checks": [], "decisions": [], "left": [], "noticed": [],
              "question": {"ask": "", "why": "", "recommend": ""}, "file": "", "phases": []} | (result.get("report") or {})
    if isinstance(report["checks"], str):
        report["checks"] = [{"what": part, "result": "", "note": ""} for part in report["checks"].split("\n\n") if part.strip()]
    if isinstance(report["left"], str):
        report["left"] = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", report["left"].strip()) if s]
    return report


def group_sections(event, result):
    """A section for each task of a group's run, as the page shows it. `event` is its claim or result."""
    found = (result.get("report") or {}).get("tasks") or {}
    return [{"id": task, "name": name(task, event["repo"]), "type": event.get("types", {}).get(task, ""), "word": "Back in line" if s.get("back") else say.label(s["status"]),
             # Nothing of a blocked one is in the PR, whatever the worker listed.
             "built": s.get("built") or "", "changes": [] if s["status"] == "blocked" else s.get("changes") or [],
             "commits": [] if s["status"] == "blocked" else s.get("commits") or [],
             "ask": "" if s.get("back") else (s.get("question") or {}).get("ask") or "", "branch": s.get("branch") or "",
             "unmarked": bool(s.get("unmarked"))}
            for task in event.get("group", {}) if (s := found.get(task))]
