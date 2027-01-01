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


def name(task, repo):
    """What a task is called on the page: my-app-dark-mode is "Dark mode"."""
    return upper(task.removeprefix(f"{repo}-").replace("-", " "))


def quoted(claims):
    """The names of these tasks: “A”, “B” and “C”."""
    return listed([f"\u201c{name(c['task'], c['repo'])}\u201d" for c in claims])


def listed(words):
    return " and ".join(filter(None, [", ".join(words[:-1]), *words[-1:]]))


def upper(text):
    """With a capital first letter, and the rest as it is."""
    return text[:1].upper() + text[1:]


def lower(text):
    return text[:1].lower() + text[1:]


def came(counts):
    """What a follow-up did with the changes: "1 changed, 1 not changed, 1 new decision"."""
    new = counts["new"]
    return ", ".join(text for n, text in ((counts["changed"], f"{counts['changed']} changed"), (counts["not"], f"{counts['not']} not changed"),
                                          (new, f"{new} new decision{'s' * (new != 1)}")) if n)
