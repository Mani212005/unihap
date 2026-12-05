#!/usr/bin/env python3
"""Fail if any non-merge commit subject in a git revision range is not a Conventional Commit.

usage: check_commit_subjects.py <rev-range>   e.g. origin/main..HEAD
"""

import re
import subprocess
import sys

TYPES = (
    "feat",
    "fix",
    "docs",
    "test",
    "refactor",
    "perf",
    "style",
    "chore",
    "ci",
    "build",
    "no-mistakes",
)
PATTERN = re.compile(rf"^(?:{'|'.join(TYPES)})(?:\([^)\s]+\))?!?: \S")


def is_conventional(subject: str) -> bool:
    return bool(PATTERN.match(subject)) or subject.startswith(("Merge ", "Revert "))


def main(rev_range: str) -> int:
    subjects = subprocess.run(
        ["git", "log", "--no-merges", "--format=%s", rev_range], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    bad = [s for s in subjects if not is_conventional(s)]
    for s in bad:
        print(f"not a Conventional Commit subject: {s!r}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
