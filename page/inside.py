"""What unfolds under a step of a session: what was asked, such as the whole command, and what came back.

It is read from the session's file only when it is asked for. Everything is hidden first and cut after that, and where Claude Code itself
cut a text, what stands right at that cut is left out too: half a key isn't recognised any more.
"""
import json
import re

from hide import hide

LINES, SHORT = 40, 8000  # lines that come first, and characters, for a text with long ones
MOST = 200_000  # characters that come at all
BEYOND = 60_000  # more that are read, so that what is cut off later was seen whole
EDGE = 200  # characters that are left out at a cut that somebody else made
REMINDER = "<system-reminder>", "</system-reminder>"
LONG = "<persisted-output>"  # how a result begins that Claude Code put in a file of its own
FILE = re.compile(r"tool-results/([^/\s]+)")
PREVIEW = re.compile(r"\nPreview \([^)\n]*\):\n(.*?)(?:\n\.\.\.)?\s*(?:</persisted-output>\s*)?\Z", re.S)
MIDDLE = re.compile(r"\.\.\. \[\d+ characters truncated\] \.\.\.")
REST_OF_KEY = re.compile(r"-----END [^-\n]*PRIVATE KEY-----")


def without_reminders(text):
    """Without what Claude Code adds for itself at the start or the end."""
    opens, closes = REMINDER
    while text.lstrip().startswith(opens) and closes in text:
        text = text.partition(closes)[2]
    while text.rstrip().endswith(closes) and opens in text:
        text = text.rpartition(opens)[0]
    return text


def told(line):
    """What this line tells a worker or a subagent, or nothing if Claude Code added it for itself, or if it is a result."""
    if line.get("isMeta") or line.get("isCompactSummary") or line.get("isVisibleInTranscriptOnly"):
        return ""
    said = line["message"]["content"]
    if not isinstance(said, str):
        if any(part["type"] == "tool_result" for part in said):
            return ""
        said = "\n".join(part["text"] if part["type"] == "text" else named(part) for part in said)
    said = without_reminders(said).strip()
    return "" if said.startswith(("<task-notification>", "[Request interrupted", "<command-", "<local-command-")) else said


def named(part):
    """What stands for a part that isn't text."""
    return {"image": "[An image, which isn\u2019t shown here]", "tool_reference": f"[The tool {part.get('tool_name')}]"}.get(part.get("type"), f"[{part.get('type')}]")


def of(item, path, results, whole):
    """[{its name, its text, how many lines are left out}] of this step or message. `results` is the folder with the long results."""
    with path.open("rb") as f:
        def line(place):
            f.seek(place)
            return json.loads(f.readline())
        began = line(item.place)
        if item.kind == "task":
            return [part("", told(began), whole)]
        given = next(p["input"] for p in began["message"]["content"] if p.get("id") == item.id)
        parts = [part(name, text, whole) for name, text in asked(item.name, given)]
        if item.answered is not None and not item.not_run:
            came = next(p.get("content") for p in line(item.answered)["message"]["content"] if p.get("tool_use_id") == item.id)
            if not isinstance(came, str):
                came = "\n".join(p.get("text") or "" if p.get("type") == "text" else named(p) for p in came or [])
            parts.append(back(came, results, whole))
    return parts


def hidden(value):
    """The same with each text in it hidden: JSON writes some characters in another way, which could split a key."""
    if isinstance(value, dict):
        return {hide(str(key)): hidden(v) for key, v in value.items()}
    return [hidden(v) for v in value] if isinstance(value, list) else hide(value) if isinstance(value, str) else value


def asked(tool, given):
    """[(name, text)] of what a tool was given."""
    def text(value):
        return value if isinstance(value, str) else json.dumps(hidden(value), ensure_ascii=False, indent=2)
    if not isinstance(given, dict):
        return [("What was asked", text(given))]
    edits = given.get("edits") if tool == "MultiEdit" else [given] if tool == "Edit" else None
    if isinstance(edits, list) and edits and all(isinstance(e, dict) and "old_string" in e and "new_string" in e for e in edits):
        return [pair for e in edits for pair in (("Changed from", text(e["old_string"])), ("To", text(e["new_string"])))]
    for known, key, name in (("Bash", "command", "What was asked"), ("Write", "content", "What it wrote"), ("Agent", "prompt", "What it was asked"), ("Task", "prompt", "What it was asked")):
        if tool == known and key in given:
            return [(name, text(given[key]))]
    return [("What was asked", "\n".join(f"{key}: {text(value)}" for key, value in given.items()))]


def back(text, results, whole):
    """What came back. One that Claude Code cut is read from the file beside the session, if that is there."""
    name, text = "What came back", without_reminders(text)
    if text.startswith(LONG):
        # Only a name from the folder's own list is opened, and never through a link.
        found = FILE.search(text[:2000])
        file = found and next((f for f in results.iterdir() if f.name == found[1] and f.is_file() and not f.is_symlink()), None) if results.is_dir() else None
        if file:
            with file.open(encoding="utf-8", errors="replace") as f:
                return part(name, f.read(MOST + BEYOND + 1), whole)
        preview = PREVIEW.search(text)
        return part(name, preview[1] if preview else text, whole, cut=True)
    first, *rest = MIDDLE.split(text)
    if not rest:
        return part(name, text, whole)
    *between, last = map(after_cut, rest)
    return part(name, "\n\n[Claude Code left out what was here]\n\n".join([hide(first)[:-EDGE], *(t[:-EDGE] for t in between), last]), whole)


def after_cut(text):
    """What comes after a cut, hidden, from the first whole word on that is surely not the rest of a key. A key that only begins near the
    cut is there whole, so it is hidden before anything is left out."""
    if (end := REST_OF_KEY.search(text)) and "-----BEGIN" not in text[:end.start()]:
        text = text[end.end():]
    return re.sub(r"\A\S*", "", hide(text)[EDGE:])


def part(name, text, whole, cut=False):
    """Hidden first, then cut: to the lines that come first, or to all that comes at all."""
    if len(text) > MOST + BEYOND:
        text, cut = text[:MOST + BEYOND], True
    text = hide(text)
    if cut:
        text = text[:-EDGE]
    if len(text) > MOST:
        text, cut = text[:MOST], True
    text = text.strip("\n")
    lines, short = text.split("\n"), text
    if not whole:
        short = "\n".join(lines[:LINES])[:SHORT]
    # How many lines are left isn't said where one was cut in its middle.
    return {"name": name, "text": short, "lines": max(0, len(lines) - LINES) if short == "\n".join(lines[:LINES]) else 0, "more": short != text, "cut": cut and short == text}
