"""How much of the owner's plan is used: read from the agent now, or else saved by the last run."""
import json
import os
from datetime import datetime

import agent
import say
import store

# key, name on the page, its limit in config.json, what waits when it is over
LIMITS = (("five_hour", "5-hour limit", "stop_at_5_hour_percent", "Nothing starts"),
          ("weekly", "Weekly limit", "stop_at_weekly_percent", "Nothing starts"),
          ("fable", "Weekly Fable limit", "stop_at_fable_weekly_percent", "Fable tasks don't start"))
LOG_SIZE = 200_000  # bytes, then the log starts over and the one before is kept


def followed(config):
    """Whether the owner has a plan whose limits count. Without one nothing is read, and no percentage makes a task wait or pause."""
    return config["features"]["follow_plan"] is not False


def on(moment):
    return f"{moment:%a} {moment.day} {moment:%b} at {moment:%H:%M}"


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


def live(now):
    """{limit: (percent, when it resets or None)}, or None. One try: whoever needs it tries again later, so nothing is held up."""
    found, why = agent.of().usage(now)
    if not found:
        note(f"reading failed: {why}")
    return found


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
    if not followed(config):
        return {"live": False, "limits": [], "saved": None, "plan": False}
    found, saved = live(now), None
    if not found:
        saved = last_saved()
        found = {k: (v, None) for k, v in saved["usage"].items()} if saved else {}
    limits = []
    for key, name, setting, waits in LIMITS:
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
            "saved": saved and on(datetime.fromisoformat(saved["at"]).astimezone()), "plan": True}
