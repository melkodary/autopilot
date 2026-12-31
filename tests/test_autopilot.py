#!/usr/bin/env python3
"""Every check: python3 tests/test_autopilot.py. Or some of them: python3 tests/test_autopilot.py Queue Page.test_reset_times_are_read

Everything runs in temporary folders, with stand-ins for `claude` and `gh`.
"""
import importlib
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
modules = [importlib.import_module(f.stem) for f in sorted(HERE.parent.glob("test_*.py")) if f != HERE]
kinds = {c.__name__: c for m in modules for c in vars(m).values() if isinstance(c, type) and issubclass(c, unittest.TestCase)}
kinds = {name: c for name, c in kinds.items() if c.__module__ != "base"}


def last(kind):
    """The ones that no other group builds on: those run what they inherit too."""
    return not any(kind in other.__mro__[1:] for other in kinds.values())


if __name__ == "__main__":
    globals().update(kinds)  # so that they can be asked for by name
    if len(sys.argv) > 1:
        unittest.main()
    # Every group at the same time: they share nothing.
    groups = [subprocess.Popen([sys.executable, __file__, name], stderr=subprocess.PIPE, text=True) for name, c in kinds.items() if last(c)]
    for group in groups:
        print(group.args[-1], group.communicate()[1], sep="\n")
    sys.exit(any(g.returncode for g in groups))
