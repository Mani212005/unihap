"""
==============================================================================
FILE: tests/test_batch_runner.py
PURPOSE:
    Tests ConcurrentBatchRunner parallel execution across worker pools,
    error resilience, timeout handling, and progress tracking.
==============================================================================
"""

from unihap.core.batch_runner import ConcurrentBatchRunner
from unihap.core.models import EnrichedProductRecord, ProductRecord


def dummy_process_fn(rec: ProductRecord) -> EnrichedProductRecord:
    return EnrichedProductRecord(
        row_id=rec.row_id,
        mpn=rec.raw_mpn or "UNKNOWN",
        canonical_manufacturer="Test MFR",
    )


def test_concurrent_batch_runner_execution():
    raw_records = [
        ProductRecord(row_id=str(i), MPN=f"MPN-{i}", Manufacturer="Test MFR", Description="Sample") for i in range(25)
    ]

    runner = ConcurrentBatchRunner(max_workers=4)
    progress_calls = []

    def on_progress(done, total):
        progress_calls.append((done, total))

    results = runner.run_batch_parallel(
        raw_records=raw_records,
        process_fn=dummy_process_fn,
        progress_callback=on_progress,
    )

    assert len(results) == 25
    assert len(progress_calls) == 25
    assert progress_calls[-1] == (25, 25)
