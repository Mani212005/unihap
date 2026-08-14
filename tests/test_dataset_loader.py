"""
==============================================================================
FILE: tests/test_dataset_loader.py
PURPOSE:
    Tests RealWorldDatasetLoader for downloading, standardizing, and parsing
    genuine real-world e-commerce datasets from open sources.
==============================================================================
"""

from pathlib import Path

from unihap.core.dataset_loader import RealWorldDatasetLoader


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
        assert "MPN" in header
        assert "Manufacturer" in header
        assert "Brand" in header
        assert "Description" in header
