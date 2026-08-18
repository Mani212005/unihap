"""
==============================================================================
FILE: tests/test_project_config.py
PURPOSE:
    Meta-tests that verify project configuration (pyproject.toml) rather than
    application behavior.
==============================================================================
"""

import subprocess
import sys
from pathlib import Path


def test_scalability_mark_is_registered_no_unknown_mark_warning():
    """Regression test for report.md P2-8: pytest.mark.scalability must be registered
    in pyproject.toml's [tool.pytest.ini_options] markers list, so pytest doesn't
    emit a PytestUnknownMarkWarning on every collection. Uses --collect-only so this
    stays fast (doesn't actually run the slow scalability benchmarks)."""
    repo_root = Path(__file__).parent.parent
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-W",
            "error::pytest.PytestUnknownMarkWarning",
            str(repo_root / "tests" / "test_scalability.py"),
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
