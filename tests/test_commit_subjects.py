"""`scripts/check_commit_subjects.py` encodes the Conventional Commits rule the docs used to state in prose."""

import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "check_commit_subjects", Path(__file__).resolve().parents[1] / "scripts" / "check_commit_subjects.py"
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


@pytest.mark.parametrize(
    "subject",
    [
        "feat: add thing",
        "fix(discovery): migrate profiles",
        "docs!: drop section",
        "test(api): cover cors",
        "Merge pull request #1",
        "no-mistakes(review): remove source-grep modal test",
        "no-mistakes(ci): allow pipeline fix commits",
    ],
)
def test_accepts_conventional_subjects(subject):
    assert module.is_conventional(subject)


@pytest.mark.parametrize(
    "subject", ["Move Settings under Admin", "polish(login): tweak", "feat:missing space", "fix: "]
)
def test_rejects_other_subjects(subject):
    assert not module.is_conventional(subject)
