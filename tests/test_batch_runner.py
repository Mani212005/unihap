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


def test_fallback_record_survives_null_manufacturer():
    """A row with a blank Manufacturer column whose process_fn raises must not
    crash the whole batch: EnrichedProductRecord.canonical_manufacturer is a
    required str, and rec.raw_manufacturer can legitimately be None."""

    def raising_process_fn(rec: ProductRecord) -> EnrichedProductRecord:
        raise ValueError("simulated processing failure")

    raw_records = [
        ProductRecord(row_id="1", MPN="MPN-1", Manufacturer=None, Description="Sample"),
        ProductRecord(row_id="2", MPN="MPN-2", Manufacturer="Real MFR", Description="Sample"),
    ]

    runner = ConcurrentBatchRunner(max_workers=2)
    results = runner.run_batch_parallel(raw_records=raw_records, process_fn=raising_process_fn)

    assert len(results) == 2
    for r in results:
        assert isinstance(r.canonical_manufacturer, str)
        assert r.canonical_manufacturer

    by_row = {r.row_id: r for r in results}
    assert by_row["1"].canonical_manufacturer == "UNKNOWN_MANUFACTURER"


def test_fallback_record_survives_null_mpn():
    """Locks in the pre-existing UNKNOWN_MPN guard: a row with a blank MPN
    column whose process_fn raises must still produce a valid fallback."""

    def raising_process_fn(rec: ProductRecord) -> EnrichedProductRecord:
        raise ValueError("simulated processing failure")

    raw_records = [
        ProductRecord(row_id="1", MPN=None, Manufacturer="Real MFR", Description="Sample"),
    ]

    runner = ConcurrentBatchRunner(max_workers=1)
    results = runner.run_batch_parallel(raw_records=raw_records, process_fn=raising_process_fn)

    assert len(results) == 1
    assert results[0].mpn == "UNKNOWN_MPN"


def test_progress_callback_failure_does_not_discard_completed_results():
    """A raising progress_callback must not lose already-collected results: before
    this guard, an exception escaping the progress_callback call would propagate out
    of run_batch_parallel entirely, discarding every row processed so far - the same
    "one bad thing kills the whole batch" failure mode the per-row fallback exists to
    prevent, just triggered from the callback instead of process_fn."""

    def on_progress(done, total):
        if done == 3:
            raise RuntimeError("simulated progress_callback failure")

    raw_records = [ProductRecord(row_id=str(i), MPN=f"MPN-{i}", Manufacturer="Real MFR") for i in range(5)]

    runner = ConcurrentBatchRunner(max_workers=1)
    results = runner.run_batch_parallel(
        raw_records=raw_records, process_fn=dummy_process_fn, progress_callback=on_progress
    )

    assert len(results) == 5
    assert {r.row_id for r in results} == {"0", "1", "2", "3", "4"}
