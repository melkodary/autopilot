"""How much of the owner's plan is used: read from Claude Code now, or else saved by the last run."""
import json
import re
import subprocess
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import autopilot as ap

# key, name on the page, its limit in config.json, its name in `claude /usage`, what waits when it is over
LIMITS = (("five_hour", "5-hour limit", "stop_at_5_hour_percent", "Current session", "Nothing starts"),
          ("weekly", "Weekly limit", "stop_at_weekly_percent", "Current week (all models)", "Nothing starts"),
          ("fable", "Weekly Fable limit", "stop_at_fable_weekly_percent", "Current week (Fable)", "Fable tasks don't start"))
RESETS = re.compile(r"resets (?:(\w{3} \d+) at )?(\d+)(?::(\d\d))?(am|pm) \(([\w/+-]+)\)")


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


def live(now):
    try:
        p = subprocess.run([*ap.claude(), "/usage", "--strict-mcp-config", "--no-session-persistence"], env=ap.clean_env(),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=40)
        return parse(json.loads(p.stdout)["result"], now)
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return None


def next_run(runs_at, now):
    hour, minute = map(int, runs_at.split(":"))
    at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return at if at > now else at + timedelta(days=1)


def last_saved():
    """The newest reading that the nightly run or `watch` left, or None."""
    left = [e for e in ap.events("end") if e["usage"]][-1:]
    try:
        left.append(json.loads((ap.LOCAL / "usage.json").read_text()))
    except (OSError, ValueError):
        pass
    return max(left, key=lambda e: datetime.fromisoformat(e["at"]), default=None)


def usage():
    config, now = ap.load_config(), datetime.now().astimezone()
    # Switched on, there is no next run to wait for: a limit over its mark matters now.
    run, found, saved = now if ap.lately() is not None else next_run(config["runs_at"], now), live(now), None
    if not found:
        saved = last_saved()
        found = {k: (v, None) for k, v in saved["usage"].items()} if saved else {}
    limits = []
    for key, name, setting, _, waits in LIMITS:
        if key not in found:
            continue
        (used, resets), stop, warning = found[key], config["limits"][setting], None
        if used >= stop and resets and resets > run:
            warning = f"The {name[0].lower() + name[1:] if key != 'five_hour' else name} is {round(used)}% used. {waits} until it resets on {on(resets)}."
        elif used >= stop and not resets and key != "five_hour":  # that one resets long before the next night
            warning = f"The {name[0].lower() + name[1:]} was {round(used)}% used at the last reading. {waits} until it resets."
        limits.append({"key": key, "name": name, "used": round(used), "stop": stop,
                       "resets": resets and on(resets), "warning": warning})
    return {"live": not saved and bool(found), "limits": limits,
            "saved": saved and on(datetime.fromisoformat(saved["at"]).astimezone())}
