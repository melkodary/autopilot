"""How much of the owner's plan is used: read from Claude Code now, or else saved by the last run."""
import json
import os
import re
import subprocess
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import say
import shell
import store

# key, name on the page, its limit in config.json, its name in `claude /usage`, what waits when it is over
LIMITS = (("five_hour", "5-hour limit", "stop_at_5_hour_percent", "Current session", "Nothing starts"),
          ("weekly", "Weekly limit", "stop_at_weekly_percent", "Current week (all models)", "Nothing starts"),
          ("fable", "Weekly Fable limit", "stop_at_fable_weekly_percent", "Current week (Fable)", "Fable tasks don't start"))
RESETS = re.compile(r"resets (?:(\w{3} \d+) at )?(\d+)(?::(\d\d))?(am|pm) \(([\w/+-]+)\)")
TRIES = 3
RETRY = float(os.environ.get("AUTOPILOT_RETRY", 10))  # seconds between tries
LOG_SIZE = 200_000  # bytes, then the log starts over and the one before is kept


def on(moment):
    return f"{moment:%a} {moment.day} {moment:%b} at {moment:%H:%M}"


def reset_time(line, now):
    """When the limit resets, or None if the line doesn't say it in a way we know."""
    m = RESETS.search(line)
    if not m:
        return None
    date, hour, minute, half, zone = m.groups()
    try:
        now = now.astimezone(ZoneInfo(zone))
        day = datetime.strptime(f"{date} {now.year}", "%b %d %Y") if date else now
        at = now.replace(month=day.month, day=day.day, hour=int(hour) % 12 + (12 if half == "pm" else 0),
                         minute=int(minute or 0), second=0, microsecond=0)
        if not date and at < now:
            at += timedelta(days=1)
        elif at < now - timedelta(days=1):  # January, read in December
            at = at.replace(year=at.year + 1)
        return at.astimezone()
    except (ValueError, KeyError, OSError):
        return None


def parse(text, now):
    """{key: (percent, reset time or None)}, or None if the text isn't what we know."""
    found = {}
    for key, _, _, label, _ in LIMITS:
        if m := re.search(rf"^{re.escape(label)}: ([\d.]+)% used.*$", text, re.M):
            found[key] = float(m[1]), reset_time(m[0], now)
    return found if {"five_hour", "weekly"} <= found.keys() else None


def read(now):
    """One try: (what `parse` found, None), or (None, why not)."""
    try:
        p = subprocess.run([*shell.claude(), "/usage", "--strict-mcp-config", "--no-session-persistence"], env=shell.clean_env(),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=40)
    except (OSError, subprocess.TimeoutExpired) as err:
        return None, repr(err)
    try:
        said = json.loads(p.stdout)["result"]
        if found := parse(said, now):
            return found, None
    except (ValueError, KeyError, TypeError):
        said = p.stdout
    return None, f"exit code {p.returncode}, said {said[:500]!r}, errors {p.stderr[-500:]!r}"


def note(line):
    """Appends to local/usage.log. A log that can't be written must not fail the reading."""
    file = store.LOCAL / "usage.log"
    try:
        if file.exists() and file.stat().st_size > LOG_SIZE:
            file.replace(file.with_suffix(".log.old"))
        with file.open("a") as log:
            log.write(f"{datetime.now().astimezone().isoformat(timespec='seconds')} pid {os.getpid()}: {line}\n")
    except OSError:
        pass


def live(now, tries=TRIES):
    for n in range(1, tries + 1):
        found, why = read(now)
        if found:
            if n > 1:
                note(f"read on try {n} of {tries}")
            return found
        note(f"try {n} of {tries} failed: {why}")
        if n < tries:
            time.sleep(RETRY)
    return None


def reading():
    """(when it was asked for, what `live` gives)"""
    began = datetime.now().astimezone()
    return began, live(began)


def save(found, began=None):
    """Keeps a reading, for when the page can't read it, and the last hour's, for `runs_out`. Every running task reads, so
    an older answer may come after a newer one. That is passed over: it would look as if the limit was reset."""
    now, five = datetime.now().astimezone(), found["five_hour"][0]
    hour = (last_saved() or {}).get("hour", [])
    if hour and began and began.timestamp() < hour[-1][0] <= now.timestamp():
        return hour
    if hour and five < hour[-1][1]:  # the limit was reset meanwhile
        hour = []
    hour = [[at, used] for at, used in hour if at > now.timestamp() - 3600] + [[now.timestamp(), five]]
    store.write_whole(store.LOCAL / "usage.json", json.dumps({"usage": {k: v for k, (v, _) in found.items()}, "at": now.isoformat(timespec="seconds"), "hour": hour}))
    return hour


def runs_out(found, hour):
    """Whether the last hour's rate would use up the 5-hour limit before it resets. After less than a
    quarter of an hour there is no rate to speak of."""
    (start, before), (end, used) = hour[0], hour[-1]
    if end - start < 900:
        return False
    reset = found["five_hour"][1]
    left = reset.timestamp() - end if reset else 5 * 3600
    return used + (used - before) / (end - start) * left >= 100


def last_saved():
    """The newest reading that `watch` or a worker's script left, or None."""
    return store.read_json(store.LOCAL / "usage.json")


def usage():
    config, now = store.load_config(), datetime.now().astimezone()
    found, saved = live(now, tries=1), None  # the page doesn't wait: it has the saved one
    if not found:
        saved = last_saved()
        found = {k: (v, None) for k, v in saved["usage"].items()} if saved else {}
    limits = []
    for key, name, setting, _, waits in LIMITS:
        if key not in found:
            continue
        (used, resets), stop, warning = found[key], config["limits"][setting], None
        if used >= stop and resets and resets > now:
            warning = f"The {say.lower(name)} is {round(used)}% used. {waits} until it resets on {on(resets)}."
        elif used >= stop and not resets and key != "five_hour":  # that one may have reset since
            warning = f"The {say.lower(name)} was {round(used)}% used at the last reading. {waits} until it resets."
        limits.append({"key": key, "name": name, "used": round(used), "stop": stop,
                       "resets": resets and on(resets), "warning": warning})
    return {"live": not saved and bool(found), "limits": limits,
            "saved": saved and on(datetime.fromisoformat(saved["at"]).astimezone())}
