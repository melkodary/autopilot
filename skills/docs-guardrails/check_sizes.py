#!/usr/bin/env python3
"""Keep the docs an agent loads whole from growing back.

Set LIMITS for this repo, and run this wherever the repo runs its other checks. Raising a limit is
a decision: say why where the repo records decisions. Files that are only searched don't belong here.
"""
import subprocess
import sys
from fnmatch import fnmatch
from pathlib import Path

# Bytes. The first pattern that matches a path counts, so a file with its own limit goes on top.
# `*` also matches across folders.
LIMITS = [
    ("AGENTS.md", 8_000),      # loaded in every session
    ("*/AGENTS.md", 8_000),    # loaded with its folder
    ("*/SKILL.md", 8_000),     # loaded when its work starts
    ("docs/specs/*.md", 32_000),  # read whole by whoever builds it
    ("docs/*.md", 16_000),
]


def main():
    def git(*args):
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout
    root = Path(git("rev-parse", "--show-toplevel").strip())
    # New files too, but not what git ignores.
    names = git("-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
    checked = over = 0
    for name in sorted(set(filter(None, names))):
        limit = next((size for pattern, size in LIMITS if fnmatch(name, pattern)), None)
        path = root / name
        if limit is None or path.is_symlink() or not path.is_file():
            continue
        checked += 1
        size = path.stat().st_size
        if size > limit:
            over += 1
            print(f"{name}: {size:,} bytes, limit {limit:,}. Split it, or move detail to a file that is only searched.")
    print(f"{checked} files checked, {over} over their limit")
    if not checked:
        print("No file matched, so nothing was checked. Look at LIMITS.")
    return 1 if over or not checked else 0


if __name__ == "__main__":
    sys.exit(main())
