"""Whether the owner is working, from when they last used the agent."""
import time

import agent
import store


def active(minutes):
    """When the owner last used it, or None if not in the last minutes. Raises OSError if that can't be told."""
    workers = {e["copy"] if e["type"] == "copy" else e["session"] for e in store.events() if e["type"] in ("claim", "copy")}
    return agent.of().last_active(time.time() - minutes * 60, workers)
