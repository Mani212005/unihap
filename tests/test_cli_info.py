"""`unihap info` must report the thresholds `QualityValidator` really applies, not a stale settings value."""

from typer.testing import CliRunner

from unihap.cli import app
from unihap.layers.l9_validation.validator import QualityValidator


def test_info_reports_validator_thresholds():
    result = CliRunner().invoke(app, ["info"])
    assert result.exit_code == 0
    validator = QualityValidator()
    out = result.stdout + result.stderr if result.stderr_bytes is not None else result.stdout
    assert f"{validator.auto_thresh * 100:.0f}%" in out
    assert f"{validator.review_thresh * 100:.0f}%" in out
