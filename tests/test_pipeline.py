"""
==============================================================================
FILE: tests/test_pipeline.py
MODULE: Pipeline Smoke & Integration Test
PURPOSE:
    Tests basic pipeline execution on the sample catalog fixture.
==============================================================================
"""

from pathlib import Path

from unihap.core.models import ProductRecord
from unihap.pipeline import UniHAPPipeline


def test_pipeline_end_to_end():
    pipeline = UniHAPPipeline()
    sample_csv = Path(__file__).parent.parent / "data" / "raw" / "sample_catalog.csv"

    result = pipeline.run(sample_csv)
    assert result.total_processed == 4
    assert result.auto_approved_count > 0

    first = result.records[0]
    assert first.canonical_manufacturer == "Kohler"
    assert first.classification is not None
    assert first.classification.fine_category == "Kitchen Faucets"
    assert len(first.descriptions.invoice_caps) <= 40
    assert first.provenance_coverage_pct > 0.0


def test_run_records_single_row_failure_still_gets_fallback(monkeypatch):
    """`run_records` must route a single-record catalog through the same
    ConcurrentBatchRunner safety net as a multi-record one. A prior version special-
    cased `len(raw_records) <= 1` into a direct `process_record()` call with no
    fallback protection at all, so a single-row catalog whose only row failed to
    process would raise straight out of `run_records` instead of degrading to a
    fallback record like every other batch size does."""
    pipeline = UniHAPPipeline()

    def _raise(raw: ProductRecord):
        raise ValueError("simulated single-row processing failure")

    monkeypatch.setattr(pipeline, "process_record", _raise)

    raw_records = [ProductRecord(row_id="1", MPN="MPN-1", Manufacturer=None, Description="Widget")]
    result = pipeline.run_records(raw_records)

    assert result.total_processed == 1
    assert result.records[0].canonical_manufacturer == "UNKNOWN_MANUFACTURER"
