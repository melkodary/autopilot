"""How autopilot words things for the owner, on the page and in notifications."""
# How a run ended or stands: its label on the page, in a night's headline, and in a notification.
STATUSES = {
    "done": ("Done", "finished", "is done"),
    "partial": ("Partly done", "partly done", "is partly done"),
    "blocked": ("Question", "has a question", "has a question"),
    "failed": ("Failed", "failed", "failed"),
    "limited": ("Hit a usage limit", "hit a usage limit", "hit a usage limit"),
    "stopped": ("Stopped", "stopped early", "was stopped"),
    "runaway": ("Too fast", "used too much too fast", "was stopped"),
    "paused": ("Paused", "paused", "is paused"),
    "running": ("Running", "running", "is running"),
}


def label(status):
    return STATUSES[status][0]


def headline(status):
    return STATUSES[status][1]


def told(status):
    return STATUSES[status][2]


def quoted(claims):
    """The names of these tasks: “A”, “B” and “C”. A group is named after the tasks in it."""
    return listed([f"\u201c{group_title(c.get('group') or [c['task']], c['repo'])}\u201d" for c in claims])


def listed(words):
    return " and ".join(filter(None, [", ".join(words[:-1]), *words[-1:]]))


def upper(text):
    """With a capital first letter, and the rest as it is."""
    return text[:1].upper() + text[1:]


def lower(text):
    return text[:1].lower() + text[1:]


def title(task, repo):
    """What the owner reads for a task's name: "my-app-dark-mode" in my-app is "Dark mode"."""
    return upper(task.removeprefix(f"{repo}-").replace("-", " "))


def group_title(tasks, repo):
    """"Dark mode, and 2 more", from the tasks that are in the group."""
    tasks = list(tasks)
    return title(tasks[0], repo) + (f", and {len(tasks) - 1} more" if len(tasks) > 1 else "")


def came(counts):
    """What a follow-up did with the changes: "1 changed, 1 not changed, 1 new decision"."""
    new = counts["new"]
    solved = [conflicts(counts["conflicts"])] if "conflicts" in counts else []
    return ", ".join(solved + [text for n, text in ((counts["changed"], f"{counts['changed']} changed"), (counts["not"], f"{counts['not']} not changed"),
                                          (new, f"{new} new decision{'s' * (new != 1)}")) if n])


def conflicts(counts):
    """What became of the conflicts. Where one is left to the owner, nothing is merged, so none is solved yet."""
    n, yours = counts["solved"], counts["yours"]
    if yours:
        return f"{yours} conflict{'s' * (yours != 1)} for you to decide"
    return f"{n} conflict{'s' * (n != 1)} resolved" if n else "No conflict found"
