"""Stops a session that uses up the owner's plan too fast, such as one that starts far too many agents.

Claude Code writes each request's model and tokens to its session's transcript, those of subagents too. Added
up over the last ten minutes at API prices, that tells which session it is, which `claude /usage` can't.
It is a rough number, and is only meant to tell a runaway from work. In seven weeks of the owner's history,
nine in ten sessions stayed under $9 in any ten minutes, and $20 would have stopped three of 221.

`autopilot.py work` looks at its own worker, and `watch` at every other session on this Mac. A worker is
killed. The owner's own session gets a file in `STOPPED`, which agents/stopped.py sees at its next step.
The page shows how close each session is (page/climbs.py), and how close they came in the last 30 days
(page/peaks.py), each with a `Meter` of its own.
"""
import json
import math
import os
import shlex
import sys
import time
from collections import defaultdict
from contextlib import suppress
from datetime import datetime
from pathlib import Path

import owner
import say
import history
import store
import transcript

SETTINGS = Path(os.environ.get("AUTOPILOT_SETTINGS", Path.home() / ".claude" / "settings.json"))
STOPPED = Path(os.path.abspath(store.LOCAL / "stopped"))  # a file here, named after a session, ends it. It says why.
ALLOWED = store.LOCAL / "allowed"  # a file here, named after a session: what it used before that doesn't count
CHECK = float(os.environ.get("AUTOPILOT_BRAKE", 15))  # seconds between looks
WINDOW, LIMIT = 600, 20  # seconds, and dollars in that time unless config.json says otherwise
KEPT = 7 * 24 * 3600  # seconds until a stopped session that the owner left is forgotten
# Dollars per million tokens: input, written to the cache for 5 minutes, for an hour, read from it, output.
# From platform.claude.com/docs/en/about-claude/pricing. The first name that fits counts, and a model that
# isn't here counts as the dearest.
DEAREST = (10, 12.5, 20, 1, 50)
PRICES = (("fable-5-2", (8, 10, 16, .2, 40)), ("fable-5-1", (10, 12.5, 20, .25, 50)), ("fable", DEAREST),
          ("opus-5-5", (4, 5, 8, .2, 20)), ("opus-5-6", (4, 5, 8, .2, 20)), ("opus", (5, 6.25, 10, .5, 25)),
          ("sonnet-5-5", (2, 2.5, 4, .1, 10)), ("sonnet-5-6", (2, 2.5, 4, .1, 10)), ("sonnet-5", (2, 2.5, 4, .2, 10)), ("sonnet", (3, 3.75, 6, .3, 15)),
          ("haiku-5", (.5, .625, 1, .05, 2.5)), ("haiku", (1, 1.25, 2, .1, 5)))
SHORT, SHORT_PRICES = 100_000, {"haiku-5": (.1, .125, .2, .01, .5)}  # a prompt of up to so many tokens, all it read from the cache included


def cost(message):
    used, model = message["usage"], message.get("model") or ""
    name, price = next(((name, p) for name, p in PRICES if name in model), ("", DEAREST))
    hour = (used.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    tokens = (used.get("input_tokens") or 0, (used.get("cache_creation_input_tokens") or 0) - hour, hour,
              used.get("cache_read_input_tokens") or 0, used.get("output_tokens") or 0)
    if sum(tokens[:4]) <= SHORT:
        price = SHORT_PRICES.get(name, price)
    return sum(t * p for t, p in zip(tokens, price, strict=True)) / 1e6 * (2 if used.get("speed") == "fast" else 1)


def session_of(path):
    """A subagent's transcript is in a folder named after its session."""
    inside = path.relative_to(owner.TRANSCRIPTS).parts
    return inside[1] if len(inside) > 2 else path.stem


def transcripts():
    """Every session's and every subagent's."""
    return (Path(folder, file) for folder, _, files in os.walk(owner.TRANSCRIPTS) for file in files if file.endswith(".jsonl"))


class Meter:
    """Adds up what sessions used lately. Reads only what is new in a transcript, and nothing that was said."""

    def __init__(self, window=WINDOW):
        """It keeps what was used in the last `window` seconds. The brake itself never looks further back than WINDOW."""
        self.window, self.reader, self.requests = window, transcript.Reader(), {}  # {request: (when, cost, session, path)}

    def read(self, path, since):
        def begin(size):  # new here: only its end can be from lately
            back = 1 << 20
            while back < size and self.begins(path, size - back) > since:
                back *= 4
            return max(0, size - back)
        for line in self.reader.new(path, begin)[0]:
            self.seen(line, path)
            if b'"usage"' not in line or b'"assistant"' not in line:
                continue
            try:
                entry = json.loads(line)
                message, when = entry["message"], datetime.fromisoformat(entry["timestamp"]).timestamp()
                if entry["type"] != "assistant" or when < since:
                    continue
                # A request has a line for each part of its answer, and a fork copies those of the first session.
                old = self.requests.get(message["id"], (when, 0, session_of(path), path))
                self.requests[message["id"]] = (old[0], max(old[1], cost(message)), *old[2:])
            except (ValueError, KeyError, TypeError, AttributeError):
                pass  # cut off, or not a request

    def seen(self, line, path):
        """Every new line, for a meter that notes more of it."""

    @staticmethod
    def begins(path, at):
        """The time of the first line after this place that has one, or now: then it has to look further back."""
        with path.open("rb") as f:
            f.seek(at)
            f.readline()
            for line in f:
                try:
                    return datetime.fromisoformat(json.loads(line)["timestamp"]).timestamp()
                except (ValueError, KeyError, TypeError):
                    pass
        return time.time()

    def look(self, paths):
        since, lately = time.time() - self.window, []
        for path in paths:
            try:
                stat = path.stat()
                if stat.st_mtime > since:
                    lately.append((getattr(stat, "st_birthtime", stat.st_mtime), path))
            except OSError:
                pass  # cleaned up meanwhile
        for _, path in sorted(lately):  # the oldest first, or a fork would be charged for what it copied
            try:
                self.read(path, since)
            except OSError:
                pass
        self.requests = {i: r for i, r in self.requests.items() if r[0] >= since}

    def used(self, session, since=0, until=math.inf):
        """(dollars, how many subagents) of all that it keeps, or from `since` to `until`."""
        mine = [r for r in self.requests.values() if r[2] == session and since <= r[0] <= until]
        return sum(r[1] for r in mine), len({r[3] for r in mine if r[3].stem != session})

    def helped(self, session, since=0, until=math.inf):
        """The dollars of those that its subagents used."""
        return sum(r[1] for r in self.requests.values() if r[2] == session and since <= r[0] <= until and r[3].stem != session)


def limit(config):
    """What config.json says, if that is an amount. A slip there must not switch the brake off."""
    said = config["limits"].get("stop_at_dollars_per_10_minutes")
    return said if type(said) in (int, float) and said > 0 else LIMIT


def exact(dollars):
    """Without what adding up leaves behind, such as 11.999999999999998."""
    return round(dollars, 6)


def spending(dollars, agents):
    """Rounded down: "$20 of $20" must not be said of a session that goes on."""
    helped = f", with {agents} subagent{'s' * (agents != 1)}" if agents else ""
    return f"it used ${math.floor(exact(dollars))} of tokens at API prices within 10 minutes{helped}"


class Worker:
    """Looks at one worker, for the script that runs it."""

    def __init__(self, config, session, since=0):
        """What it used before `since` doesn't count."""
        self.limit, self.session, self.since, self.meter, self.looked = limit(config), session, since, Meter(), 0

    def look(self):
        """Why to stop it, or None. A mistake here must not cost the worker its work."""
        if time.monotonic() - self.looked < CHECK:
            return None
        self.looked = time.monotonic()
        try:
            self.meter.look([*owner.TRANSCRIPTS.glob(f"*/{self.session}.jsonl"), *owner.TRANSCRIPTS.glob(f"*/{self.session}/**/*.jsonl")])
            dollars, agents = self.meter.used(self.session, self.since)
            return spending(dollars, agents) if dollars >= self.limit else None
        except Exception as err:
            print(f"can't tell how fast it uses the plan: {err!r}", file=sys.stderr)
            return None


class Others:
    """Looks at every session on this Mac but the running worker, for `watch`."""

    def __init__(self, notify):
        self.meter, self.notify, self.warned = Meter(), notify, {}

    def look(self):
        most = limit(store.load_config())
        self.meter.look(transcripts())
        for old in stopped():
            if old["at"] < time.time() - KEPT:
                let_go(old["session"], forgotten=True)
        already = {s["session"]: s["at"] for s in stopped()}  # before `since`, or one let go right now would be stopped again
        since = self.since()
        for session in {r[2] for r in self.meter.requests.values()}:
            start = max(since.get(session, 0), already.get(session, 0))
            dollars, agents = self.meter.used(session, start)
            if dollars < most:
                continue
            why, title = spending(dollars, agents), self.title(session)
            kept = {"dollars": exact(dollars), "agents": agents, "helped": exact(self.meter.helped(session, start))}
            if session in already:
                self.warn(session, "goes on", title, f"Still going: {title}", f"Autopilot stopped it, but {why} since. End it yourself", kept)
            elif connected():
                moment = stop(session, title, why, **kept)
                self.notify(f"Stopped: {title}", f"{say.upper(why)}. To let it go on, open {store.PAGE}")
                note("brake", session, title, what="stopped", moment=moment, **kept)
            else:
                self.warn(session, "uses a lot", title, f"Using a lot: {title}", f"{say.upper(why)}. Autopilot can't stop it, because its hook isn't switched on", kept)

    def warn(self, session, what, title, head, text, kept):
        if time.time() - self.warned.get(session, 0) > WINDOW:
            self.warned[session] = time.time()
            self.notify(head, text)
            note("brake", session, title, what=what, **kept)

    @staticmethod
    def since():
        """{session: from when its use counts}. A running worker is looked at by its own script."""
        found = {}
        for r in history.runs():
            found[r.claim["session"]] = datetime.fromisoformat(r.result["at"]).timestamp() + 1 if r.result else float("inf")
        found |= {e["copy"]: float("inf") for e in store.events("copy")}  # as is one that answers a question
        for file in ALLOWED.glob("*"):
            at = file.stat().st_mtime
            if at < time.time() - WINDOW:
                file.unlink(missing_ok=True)
            found[file.name] = max(at, found.get(file.name, 0))
        return found

    @staticmethod
    def title(session):
        """What the owner calls it, or else its folder."""
        return Titles().of(session)


class Titles:
    """What the owner calls each session, or else its folder. Remembers that, and then reads only what is new: a transcript can have
    hundreds of megabytes."""

    def __init__(self):
        self.known = {}  # {session: (its file, how far that was read, title, folder)}

    def of(self, session):
        path, at, title, folder = self.known.get(session) or (None, 0, None, None)
        try:
            if not path or not path.exists() or path.stat().st_size < at:
                path, at, title, folder = transcript.of(session), 0, None, None
            if path:
                with path.open("rb") as f:
                    f.seek(at)
                    for line in f:
                        if not line.endswith(b"\n"):
                            break  # it is still being written
                        at += len(line)
                        title, folder = named(line, title, folder)
                self.known[session] = path, at, title, folder
        except OSError:
            pass
        return called(title, folder)


def named(line, title, folder):
    """(what the owner called the session, its folder), with what this line of its file says of them."""
    if b'"custom-title"' in line or b'"cwd"' in line and not folder:
        try:
            entry = json.loads(line)
            return entry.get("customTitle") or title, folder or os.path.basename(entry.get("cwd") or "")
        except (ValueError, AttributeError, TypeError):
            pass
    return title, folder


def called(title, folder):
    return title or (f"A session in {folder}" if folder else "A session")


def keep_looking(notify):
    """For a thread of `watch`, whose own looks can wait minutes for GitHub."""
    others = Others(notify)
    while True:
        try:
            others.look()
        except (Exception, SystemExit) as err:  # a config being edited, a full disk: the next look is soon
            with suppress(OSError):  # the log is on the same full disk, and this thread must not end
                print(f"can't tell how fast sessions use the plan: {err!r}", flush=True)
        time.sleep(CHECK)


# What is stopped

def note(type, session, title, **more):
    """A line in the ledger for the page. `moment` in it is exact, as the ledger's own times are whole seconds. Not being able to write
    it, such as on a full disk, must not hold up the brake."""
    try:
        store.append({"type": type, "session": session, "title": title, **more})
    except Exception as err:
        with suppress(OSError):  # nor can the log be written then
            print(f"can't write down what the brake did: {err!r}", file=sys.stderr, flush=True)


def stop(session, title, why, **kept):
    """`kept` is what the page shows of it, as numbers. Returns when that was."""
    at = time.time()
    STOPPED.mkdir(exist_ok=True)
    store.write_whole(STOPPED / session, json.dumps({"session": session, "title": title, "used": why, **kept, "at": at, "why":
                                 f"Autopilot stopped this session, because {why}. Only the owner can let it go on: with \"Let it go on\" at "
                                 f"{store.PAGE}, or `python3 {shlex.quote(str(store.ROOT / 'autopilot.py'))} let-go`."}))
    return at


def stopped():
    found = []
    for file in STOPPED.glob("[!.]*"):
        try:
            found.append(json.loads(file.read_text()))
        except (OSError, ValueError):
            pass
    return sorted(found, key=lambda s: s["at"])


def let_go(session=None, forgotten=False):
    """Lets one go on, or all of them. Its ten minutes begin anew. `forgotten` is when nobody did, for a week."""
    gone, moments = [s for s in stopped() if session in (None, s["session"])], {}
    for s in gone:
        ALLOWED.mkdir(exist_ok=True)
        (ALLOWED / s["session"]).touch()
        (STOPPED / s["session"]).unlink(missing_ok=True)
        moments[s["session"]] = time.time()
    try:
        STOPPED.rmdir()  # while it is there, every step of every session starts the hook's script
    except OSError:
        pass  # another one is still stopped
    for s in gone:  # only now: nothing may keep one of them waiting
        note("let_go", s["session"], s["title"], forgotten=forgotten, moment=moments[s["session"]])
    return [s["title"] for s in gone]


def starts():
    """{session: every moment from which what it uses counts anew}, for the page. Others.since() is what the brake goes by, and leaves out a
    running worker. There it is when changes were sent to it, when its run ended, when it was stopped, and when it was let go on."""
    found, ended, paused = defaultdict(set), {}, []
    for r in history.runs():
        session = r.claim["session"]
        if r.resumed:  # its own brake counts from before the pause, so nothing from the end of that run until now is a start any more
            paused.append((session, ended.get(session, 0), datetime.fromisoformat(r.claim["at"]).timestamp()))
        elif r.claim.get("round"):
            found[session].add(datetime.fromisoformat(r.claim["at"]).timestamp())
        if r.result:
            ended[session] = datetime.fromisoformat(r.result["at"]).timestamp() + 1
            found[session].add(ended[session])
    for e in store.events():
        if e["type"] in ("brake", "let_go") and "moment" in e:
            found[e["session"]].add(e["moment"])
    for s in stopped():  # also one whose line couldn't be written
        found[s["session"]].add(s["at"])
    for file in ALLOWED.glob("*"):
        try:
            found[file.name].add(file.stat().st_mtime)
        except OSError:
            pass  # `watch` removed it just now: it is old
    for session, since, until in paused:
        found[session] = {at for at in found[session] if not since <= at < max(until, since + .001)}
    return found


# The hook in the owner's own settings

def command():
    """Does nothing while no session is stopped, or when this checkout is gone. It never fails: python3 exits
    with 2 for a file it can't read, and that would block every step of every session."""
    folder, script = shlex.quote(str(STOPPED)), shlex.quote(str(store.ROOT / "agents" / "stopped.py"))
    return f"if [ -d {folder} ] && [ -f {script} ]; then python3 {script} {folder} || true; fi"


def others(group):
    """The group without autopilot's hook, wherever that points."""
    return group | {"hooks": [h for h in group.get("hooks", []) if "agents/stopped.py" not in h.get("command", "")]}


def connected():
    """Whether the hook is there, and looks where this autopilot writes."""
    try:
        settings = json.loads(SETTINGS.read_text())
        there = [h.get("command") for g in settings.get("hooks", {}).get("PreToolUse", []) for h in g.get("hooks", [])]
        return command() in there and not settings.get("disableAllHooks")
    except (OSError, ValueError):
        return False


def connect(yes):
    """Adds the hook to the owner's settings for every session, or takes it out. The rest stays as it is."""
    file = SETTINGS.resolve()  # it may be a link into the owner's dotfiles
    settings = json.loads(file.read_text()) if file.exists() else {}
    hooks = settings.setdefault("hooks", {})
    groups = [left for g in hooks.get("PreToolUse", []) if (left := others(g))["hooks"] or left == g]
    if yes:
        groups.append({"hooks": [{"type": "command", "command": command(), "timeout": 10}]})
    hooks["PreToolUse"] = groups
    if not groups:
        del hooks["PreToolUse"]
    if not hooks:
        del settings["hooks"]
    draft = file.with_name(f"{file.name}.autopilot")
    draft.touch(mode=0o600)
    draft.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    if file.exists():
        draft.chmod(file.stat().st_mode & 0o777)
    draft.replace(file)
