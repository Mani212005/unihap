"""
==============================================================================
FILE: tests/test_ui_app.py
PURPOSE:
    Lightweight static checks on the Streamlit review dashboard source that
    don't require spinning up a full Streamlit session.
==============================================================================
"""

from pathlib import Path


def test_ui_app_does_not_use_deprecated_container_width_param():
    """Regression test for report.md P2-6: `use_container_width` was deprecated by
    Streamlit (removed after 2025-12-31) in favor of `width="stretch"`/`width="content"`.
    Guards against it being reintroduced."""
    app_path = Path(__file__).parent.parent / "src" / "unihap" / "ui" / "app.py"
    source = app_path.read_text(encoding="utf-8")
    assert "use_container_width" not in source
