"""What sessions used, in dollars at API prices, added up from the model and the tokens that the agent writes down for each request.

The brake counts the last ten minutes with it, and adopted.py a whole session from its beginning. Nothing that was said is read.
"""
import math
import time
from typing import NamedTuple

import agent
import store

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


def own_price(model, prices):
    """What the owner says in config.json that this model costs, such as one behind a gateway, or None. What isn't five amounts is passed
    over: a slip there must not switch the brake off."""
    for name, five in prices.items() if isinstance(prices, dict) else ():
        if name and name in model and isinstance(five, list) and len(five) == 5 and all(type(p) in (int, float) and 0 < p < math.inf for p in five):
            return five
    return None


def cost(request, prices=None):
    """What the agent says of it counts first, then the owner's own `prices`."""
    if request.cost is not None:
        return request.cost
    tokens = request.input, request.cache_write, request.cache_write_long, request.cache_read, request.output
    if not (price := own_price(request.model, prices)):
        name, price = next(((name, p) for name, p in PRICES if name in request.model), ("", DEAREST))
        if sum(tokens[:4]) <= SHORT:
            price = SHORT_PRICES.get(name, price)
    return sum(t * p for t, p in zip(tokens, price, strict=True)) / 1e6 * (2 if request.fast else 1)


class Used(NamedTuple):
    """What is kept of a request."""
    at: float
    cost: float
    session: str
    subagent: str  # empty for the main session
    counted: bool  # whether it had any tokens. Its cost alone doesn't tell


class Meter:
    """Adds up what sessions used lately. It reads only what is new, and nothing that was said."""

    def __init__(self, window=WINDOW, work=False, prices=None):
        """It keeps what was used in the last `window` seconds, or all of it with math.inf. The brake itself never looks further back than WINDOW.
        With `work` its reader also notes what each session made. Without `prices` it goes by the owner's own in config.json at each look."""
        self.window, self.work, self.fixed = window, work, prices
        self.begin(prices)

    def begin(self, prices):
        self.prices, self.reader, self.requests = prices, agent.of().reader(self.work), {}  # {request: Used}

    def look(self, sessions=None):
        """Reads what is new in these sessions, or in all."""
        prices = store.load_config().get("prices") if self.fixed is None else self.fixed
        if prices != self.prices:  # what was read already has to be counted again
            self.begin(prices)
        since = time.time() - self.window
        for r in self.reader.new(since, sessions):
            # A request has a line for each part of its answer, and a fork copies those of the first session.
            old = self.requests.get(r.id, Used(r.at.timestamp(), 0, r.session, r.subagent, False))
            self.requests[r.id] = old._replace(cost=max(old.cost, cost(r, self.prices)), counted=old.counted or r.tokens > 0)
        self.requests = {i: u for i, u in self.requests.items() if u.at >= since}

    def used(self, session, since=0, until=math.inf):
        """(dollars, how many subagents) of all that it keeps, or from `since` to `until`."""
        mine = [u for u in self.requests.values() if u.session == session and since <= u.at <= until]
        return sum(u.cost for u in mine), len({u.subagent for u in mine if u.subagent})

    def helped(self, session, since=0, until=math.inf):
        """The dollars of those that its subagents used."""
        return sum(u.cost for u in self.requests.values() if u.session == session and since <= u.at <= until and u.subagent)
