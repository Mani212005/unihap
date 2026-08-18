"""
==============================================================================
FILE: tests/test_cli.py
PURPOSE:
    Tests the `unihap` Typer CLI entry points for correctness and resilience
    on realistic edge-case inputs.
==============================================================================
"""

from pathlib import Path

from typer.testing import CliRunner

from unihap import cli
from unihap.cli import app
from unihap.core.logging import console as logging_console

runner = CliRunner()


def test_cli_console_is_the_shared_stderr_bound_singleton():
    """Regression test for report.md P2-D: cli.py previously constructed its own
    `Console()` with no `stderr=True`, a second singleton separate from the one already
    fixed for this exact bug class in core/logging.py (commit 6e5eae4, which routes Rich
    output to stderr so it can never corrupt the MCP server's JSON-RPC stdout stream).
    Any future `console.print(...)` added inside cli.py's `mcp()` command - or any code
    importing `cli.console` for user feedback - would silently reintroduce that bug
    unless both call sites share the same stderr-bound instance."""
    assert cli.console is logging_console
    assert cli.console.stderr is True


def test_run_command_on_empty_catalog_does_not_crash(tmp_path: Path):
    """Regression test for report.md P1-G: `unihap run` on a header-only/empty catalog
    (a realistic input - e.g. a supplier template with no rows yet, or an upstream
    filter that produced zero valid records) previously crashed with an unhandled
    ZeroDivisionError instead of reporting a clean 0-row summary."""
    empty_catalog = tmp_path / "empty_catalog.csv"
    empty_catalog.write_text("MPN,Manufacturer,Brand,Description\n", encoding="utf-8")

    result = runner.invoke(app, ["run", str(empty_catalog)])

    assert result.exit_code == 0
    assert result.exception is None
    assert "N/A" in result.output
    assert "Total Processed" in result.output


def test_run_command_on_populated_catalog_reports_percentages(tmp_path: Path):
    """The percentage columns must still compute normally for a non-empty catalog -
    guarding the zero case must not change behavior for the common case."""
    catalog = tmp_path / "sample_catalog.csv"
    catalog.write_text(
        "MPN,Manufacturer,Brand,Description\nK-596-BL,Kohler,Kohler,Kitchen Faucet\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["run", str(catalog)])

    assert result.exit_code == 0
    assert result.exception is None
    assert "Total Processed" in result.output
    assert "%" in result.output
