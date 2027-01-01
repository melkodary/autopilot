"""Where Claude Code keeps what a session did, and reading only what is new there.

A session has one file, and a folder of the same name with a file for each of its subagents. Claude Code calls the format
internal, so whoever reads the lines has to go on when one isn't as expected.
"""
import owner


def of(session):
    """The file of this session, or None once Claude Code has deleted it."""
    return next(owner.TRANSCRIPTS.glob(f"*/{session}.jsonl"), None)


def agents(path):
    """For each subagent of the session with this file, the small file that says what it is."""
    return path.with_suffix("").glob("subagents/**/*.meta.json")


def lines_of(meta):
    """The file with what this subagent did."""
    return meta.with_name(meta.name.replace(".meta.json", ".jsonl"))


class Reader:
    """Remembers how far it has read each file."""

    def __init__(self):
        self.read_to = {}  # {path: bytes}

    def new(self, path, begin=lambda size: 0):
        """(the whole lines that were added since the last time, whether it began anew). `begin` tells where to, from the size
        of a file that is new here or became shorter."""
        size, at = path.stat().st_size, self.read_to.get(path)
        anew = at is None or at > size
        if anew:
            at = begin(size)
        if at == size:
            self.read_to[path] = at
            return [], anew
        with path.open("rb") as f:
            f.seek(at)
            new = f.read(size - at)
        whole = new[:new.rfind(b"\n") + 1]  # the last line may still be being written
        self.read_to[path] = at + len(whole)
        return whole.split(b"\n")[:-1], anew
