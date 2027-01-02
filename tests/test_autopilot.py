#!/usr/bin/env python3
"""Every check: python3 tests/test_autopilot.py. Or some of them: python3 tests/test_autopilot.py Queue Page.test_reset_times_are_read
Or the second of four parts, as CI runs them on a machine each: python3 tests/test_autopilot.py --part 2/4

Everything runs in temporary folders, with stand-ins for `claude` and `gh`. The page is built first, if its files have no build yet.
"""
import compileall
import importlib
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
modules = [importlib.import_module(f.stem) for f in sorted(HERE.parent.glob("test_*.py")) if f != HERE]
found = {c for m in modules for c in vars(m).values() if isinstance(c, type) and issubclass(c, unittest.TestCase) and c.__module__ != "base"}
kinds = {c.__name__: c for c in sorted(found, key=lambda c: (c.__module__, c.__name__))}
if twice := sorted(f"{c.__module__}.{c.__name__}" for c in found if kinds[c.__name__] is not c):
    sys.exit(f"Another group has the same name, so these would never run: {', '.join(twice)}")


def last(kind):
    """The ones that no other group builds on: those run what they inherit too."""
    return not any(kind in other.__mro__[1:] for other in kinds.values())


def dealt(part, parts):
    """{group: its tests in this part}. They are dealt one by one, as some groups take many times longer than others."""
    found = {}
    for name, test in [(name, test) for name, c in kinds.items() if last(c) for test in unittest.defaultTestLoader.getTestCaseNames(c)][part - 1::parts]:
        found.setdefault(name, []).append(f"{name}.{test}")
    return found


def build():
    """The page that the tests open is the real one. Without it, those that don't need it still run, and the others fail."""
    root = HERE.parent.parent
    for folder in (root, root / "core", root / "page"):  # once, as the tests keep Python from writing what it compiled, and start it many times
        compileall.compile_dir(folder, maxlevels=0, quiet=1)
    subprocess.run([sys.executable, str(root / "page/building.py")], env=os.environ | {"PYTHONPATH": str(root / "core")})


if __name__ == "__main__":
    globals().update(kinds)  # so that they can be asked for by name
    build()
    part, parts = 1, 1
    if sys.argv[1:2] == ["--part"]:
        part, parts = map(int, sys.argv[2].split("/"))
        if not 1 <= part <= parts:
            sys.exit(f"there is no part {sys.argv[2]}")
    elif len(sys.argv) > 1:
        unittest.main()
    # Every group at the same time: they share nothing. Shots takes the longest by far, so it is three.
    groups = [(name, subprocess.Popen([sys.executable, __file__, *some], stderr=subprocess.PIPE, text=True))
              for name, tests in dealt(part, parts).items() for n in range(3 if name == "Shots" else 1) if (some := tests[n::3] if name == "Shots" else tests)]
    for name, group in groups:
        print(name, group.communicate()[1], sep="\n")
    sys.exit(any(group.returncode for _, group in groups))
