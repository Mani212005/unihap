"""
==============================================================================
FILE: tests/test_dataset_loader.py
PURPOSE:
    Tests RealWorldDatasetLoader for downloading, standardizing, and parsing
    genuine real-world e-commerce datasets from open sources.
==============================================================================
"""

import csv
from pathlib import Path

import pytest

from unihap.core.dataset_loader import RealWorldDatasetLoader


@pytest.mark.allow_network
def test_dataset_loader_download_and_standardize(tmp_path: Path):
    target_csv = tmp_path / "real_world_subset.csv"
    out_file = RealWorldDatasetLoader.download_open_dataset(
        source_key="huggingface_pricerunner",
        target_path=target_csv,
        max_rows=25,
    )

    assert out_file.exists()
    assert out_file.stat().st_size > 0

    with open(out_file, "r", encoding="utf-8") as f:
        lines = f.readlines()
        # 1 header + 25 rows = 26 lines
        assert len(lines) == 26
        header = lines[0].strip().split(",")
        assert "Row ID" in header
        assert "Brand" in header
        assert "Description" in header


@pytest.mark.allow_network
def test_dataset_loader_does_not_fabricate_manufacturer_or_mpn(tmp_path: Path):
    """Regression test for report.md P1-E: this loader previously synthesized a fake
    "<brand guess> Corp" Manufacturer and a sequential fake MPN for every row and passed
    both through as if they were genuine dataset fields, directly contradicting this
    module's own "no fabricated data" docstring guarantee. The source dataset has no
    real Manufacturer or MPN column at all, so neither should appear in the standardized
    output - not as a real, made-up-looking value and not as an empty placeholder column
    either, since including the header would itself imply this loader has an opinion
    about those fields that it does not."""
    target_csv = tmp_path / "real_world_subset.csv"
    out_file = RealWorldDatasetLoader.download_open_dataset(
        source_key="huggingface_pricerunner",
        target_path=target_csv,
        max_rows=25,
    )

    with open(out_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert "MPN" not in reader.fieldnames
        assert "Manufacturer" not in reader.fieldnames
        rows = list(reader)

    assert len(rows) == 25
    for row in rows:
        assert "Corp" not in row.get("Brand", "")
