"""What autopilot needs of an agent's command line, such as Claude Code's. Each agent is a class of its own, and `of()` gives it.

Nothing here is about one agent. What is abstract is required: an agent that can't block merges, or can't say what it uses while it
works, can't be made. The rest has a default that says nothing is known.
"""
import importlib
from abc import ABC, abstractmethod
from datetime import datetime
from typing import NamedTuple

import store

CLAUDE = "claude"  # the only one so far
OWN = "autopilot: "  # how the name of each session begins that autopilot starts itself
USAGE = f"{OWN}usage"  # the one that only reads the usage, and is gone in seconds
ASKED = f"{OWN}a question"
UNKNOWN = (OSError, ValueError, KeyError, TypeError, AttributeError)  # what reading its files may raise: an agent may change what it keeps


# What it is asked to do

class Job(NamedTuple):
    """A run of a worker."""
    session: str
    resumes: bool  # whether it goes on in that session, which then has its worktree
    name: str  # what the session is called, after OWN
    form: dict  # the JSON schema of what it has to hand back
    model: str
    effort: str
    worktree: str | None = None  # the name of the one it makes or takes up, if it begins
    foreign: bool = False  # whether it may meet the files of somebody else, whose settings and hooks must not be loaded


class Question(NamedTuple):
    """About a decision, for a copy of the session that made it. The copy can only read."""
    session: str
    copy: str  # the ID of the copy
    new: bool  # whether the copy has to be made
    form: dict
    model: str | None


# What it says

class Request(NamedTuple):
    """One request to a model, or as much of it as was written down by then."""
    id: str | None
    session: str
    subagent: str  # which one of the session's made it. Empty for the main session
    at: datetime | None
    model: str
    input: int
    cache_write: int  # without `cache_write_long`
    cache_write_long: int  # what is kept for an hour
    cache_read: int
    output: int
    fast: bool = False
    cost: float | None = None  # in dollars, if the agent says it

    @property
    def tokens(self):
        return self.input + self.cache_write + self.cache_write_long + self.cache_read + self.output


class Total(NamedTuple):
    """What the agent itself said a session had cost, up to some moment."""
    cost: float
    least: bool  # whether that leaves out a model
    models: dict  # {model: {"cost", "in", "write", "write_1h", "read", "out"}}


class File(NamedTuple):
    """What one file of a session says: the session's own, or that of a subagent."""
    began: datetime | None
    told: list  # (when, Total), one for each time it ended
    requests: list  # a Request for each line that has one, so one request may be there several times
    odd: list  # when there was an answer whose tokens can't be read


class Subagent(NamedTuple):
    about: dict  # its role, kind, model and effort. Empty if it isn't one that the worker started
    file: File
    id: str = ""  # what the agent calls it


class Result(NamedTuple):
    """What the agent's process said when it ended. Several of the true or false ones can be so at once."""
    report: dict | None = None
    models: tuple = ()
    cost: float | None = None  # the session's total so far
    error: str | None = None
    paused: bool = False  # it waits at a step that the guard held back
    lost: bool = False  # the session that it should go on in can't go on
    gone: bool = False  # it says itself that there is no such session
    limited: bool = False  # it hit a usage limit
    resets: datetime | None = None  # when that limit resets, if it says so
    answered: bool = True  # whether it said anything in its own form. Else it died on the way, or never began


class Agent(ABC):
    MODELS = ()  # what can be chosen, the strongest first
    EFFORTS = ()  # the lowest first
    PROGRAM = None  # the command that has to be on the PATH

    def __init__(self, name):
        self.name = name

    # Required

    @abstractmethod
    def work(self, job):
        """The command for this Job. It has to use `guard`. What the worker is told comes on stdin."""

    @abstractmethod
    def ask(self, question):
        """The command for this Question."""

    @abstractmethod
    def env(self, worker=False):
        """The environment for its commands."""

    @abstractmethod
    def result(self, out, err, code, resumes):
        """The Result of a process that ended, from what it printed and its exit code. `resumes` is whether it went on in a session."""

    @abstractmethod
    def guard(self, session):
        """What blocks merges and pushes to `main`, and holds the next step back once this session's pause file is there."""

    @abstractmethod
    def runs(self, command, session):
        """Whether this line of `ps` is the worker with this session, and not the owner looking into the same one."""

    @abstractmethod
    def reader(self, work=False):
        """An object whose `new(since, sessions=None)` gives each Request from `since` on that is new since its last call, of these sessions
        or of all. Those of the oldest file come first, or a fork would pay for what it copied. Its `names` is {session: (title, folder)}, as far
        as the lines that it read said. With `work` it also notes what a session made: `links(session)` gives the links of its PRs, and
        `branch(session)` the last one it was on, "" for none, or None if that isn't known."""

    # Optional

    def knows(self, model):
        """Whether this can be a model of its, also one that isn't in MODELS."""
        return True

    def usage(self, now):
        """({limit: (percent, when it resets or None)}, None), or (None, why it can't be read)."""
        return None, "this agent doesn't say how much of a plan is used"

    def last_active(self, since, workers):
        """When the owner last used it, or None if not since then. `workers` are the sessions that aren't theirs. OSError if that can't be
        told: None would mean that they are away."""
        raise OSError("this agent doesn't say when it was last used")

    def remembers(self, session):
        """Whether it still has this session, or None if that can't be told."""
        return None

    def changed(self, session):
        """When something was last written to this session, in seconds, or None if it doesn't have it."""
        return None

    def last_request(self, session):
        """The last Request of this session that is readable, or None."""
        return None

    def title(self, session):
        """(what the owner called it, its folder), each None if that isn't known."""
        return None, None

    def recorded(self, session, subagents=True):
        """(its File, its Subagents, the oldest first), or None if it doesn't have it. Without `subagents` that list is empty."""
        return None

    def open_sessions(self):
        """(the list of those that are open on this Mac, None), or (None, why it can't be read)."""
        return None, "this agent doesn't list its open sessions"

    def connected(self):
        """Whether its hook is there that stops the owner's own sessions."""
        return False

    def connect(self, yes):
        """Puts that hook into the owner's settings, or takes it out."""
        raise store.Refused("this agent has no hook that stops your own sessions")


made = {}


def of(name=CLAUDE):
    """The agent with this name, always the same one: it keeps what it read of long files."""
    if name not in made:
        # Two threads may make one each. Only the first is kept.
        made.setdefault(name, importlib.import_module(name).AGENT(name))
    return made[name]


def behind(event):
    """The agent of this claim or result. Those from before there was a choice don't say it, and are Claude's."""
    return of(event.get("agent", CLAUDE))
