"""Executable replacements for sharp-edge notes that used to live as prose in the root agent instructions.

Each test pins one claim so it can be enforced by CI instead of remembered by a reader.
"""

import subprocess
from pathlib import Path

import pytest

import unihap
from unihap.core.batch_runner import ConcurrentBatchRunner
from unihap.layers.l4_discovery.discovery import (
    BLOCKLISTED_DOMAINS,
    KNOWN_MANUFACTURER_DOMAINS,
    MANUFACTURER_NAME_ALIASES,
)
from unihap.layers.l6_extraction.extractor import _label_window
from unihap.layers.l10_hitl.curation_store import CurationStore

REPO_ROOT = Path(unihap.__file__).resolve().parents[2]


def test_manufacturer_alias_targets_are_trusted_table_keys():
    """An alias exists only to reuse a trusted domain, so its target must be in the trusted table."""
    missing = {a: t for a, t in MANUFACTURER_NAME_ALIASES.items() if t not in KNOWN_MANUFACTURER_DOMAINS}
    assert not missing


def test_trusted_manufacturer_domains_are_never_marketplaces():
    offenders = [
        d for d in KNOWN_MANUFACTURER_DOMAINS.values() if any(blocked in d.lower() for blocked in BLOCKLISTED_DOMAINS)
    ]
    assert not offenders


def test_batch_runner_default_timeout_leaves_room_for_rate_limiter_wait():
    """A row may wait for a Firecrawl rate-limiter token; a short per-item timeout discards the call it made succeed."""
    assert ConcurrentBatchRunner().timeout >= 30.0


def test_lov_label_window_is_scoped_to_label_line_and_next_line():
    text = "blade diameter: 7-1/4 in\nnumber of wash cycles\n5\nunrelated line 4\n"
    window = _label_window(text, text.index("number of wash cycles"), len("number of wash cycles"))
    assert window == "number of wash cycles\n5"
    assert "7-1/4" not in window and "unrelated" not in window


@pytest.mark.xfail(
    strict=True,
    reason="Known bug: CurationStore default path climbs only to src/, not the repo root. Remove this marker with the fix.",
)
def test_curation_store_default_path_is_documented_repo_root_data_file():
    assert CurationStore().store_path.resolve() == (REPO_ROOT / "data" / "curated_feedback.jsonl").resolve()


@pytest.mark.xfail(
    strict=True,
    reason="Known bug: committed stale corrections (PDSH4816AF / claude_desktop_auditor) replay into every real run.",
)
def test_curation_store_default_has_no_stale_fabricated_corrections():
    assert "PDSH4816AF" not in CurationStore().corrections_cache


def test_git_tracks_no_env_file_or_secret_store():
    """Secrets and local state must be ignored: the real files must never be tracked."""
    if not (REPO_ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    tracked = set(
        subprocess.run(["git", "ls-files"], cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout.split()
    )
    for forbidden in (".env", "data/api_keys.json", "data/taxonomy_overrides.json"):
        assert forbidden not in tracked


@pytest.mark.parametrize(
    "path", [".env", "data/cache/x.json", "data/temp/x.json", "data/api_keys.json", "data/taxonomy_overrides.json"]
)
def test_secret_and_cache_paths_are_gitignored(path):
    if not (REPO_ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    result = subprocess.run(["git", "check-ignore", "-q", path], cwd=REPO_ROOT)
    assert result.returncode == 0, f"{path} must be gitignored"


def test_uv_is_the_only_package_manager():
    for name in ("requirements.txt", "requirements-dev.txt", "poetry.lock", "Pipfile", "Pipfile.lock"):
        assert not (REPO_ROOT / name).exists(), f"{name} found; this project uses uv (pyproject.toml + uv.lock)"
    assert (REPO_ROOT / "uv.lock").exists()


def test_root_agent_instructions_stay_minimal():
    """The ablation (agent-text audit) showed extra instruction prose did not earn its context; guard against regrowth.

    Add a lint or test for a new rule instead of growing these files.
    """
    agents = REPO_ROOT / "AGENTS.md"
    assert agents.stat().st_size <= 1024
    claude = REPO_ROOT / "CLAUDE.md"
    assert claude.is_symlink() and claude.resolve() == agents.resolve()
    for extra in ("GEMINI.md", ".cursor", ".agents", "DESIGN.md", "FUTURE_ENHANCEMENTS.md"):
        assert not (REPO_ROOT / extra).exists(), f"{extra}: extra agent-facing text is not allowed"
    assert not list((REPO_ROOT / "docs").glob("*.md")) or [p.name for p in (REPO_ROOT / "docs").glob("*.md")] == [
        "CHANGELOG.md"
    ]
