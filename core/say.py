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


def upper(text):
    """With a capital first letter, and the rest as it is."""
    return text[:1].upper() + text[1:]


def lower(text):
    return text[:1].lower() + text[1:]
