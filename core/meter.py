"""What sessions used, in dollars at API prices, added up from the model and the tokens that Claude Code writes down for each request.

The brake counts the last ten minutes with it, and adopted.py a whole session from its beginning. Nothing that was said is read.
"""
import json
import math
import time
from datetime import datetime

import owner
import transcript

WINDOW = 600  # seconds that the brake looks at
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


class Meter:
    """Adds up what sessions used lately. Reads only what is new in a transcript, and nothing that was said."""

    def __init__(self, window=WINDOW):
        """It keeps what was used in the last `window` seconds, or all of it with math.inf. The brake itself never looks further back than WINDOW."""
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
