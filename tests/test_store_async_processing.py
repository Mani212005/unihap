"""
==============================================================================
FILE: tests/test_store_async_processing.py
MODULE: ProductStore — Two-Phase Async Upload/Reload Tests
PURPOSE:
    Exercises the raw-placeholder-then-background-pipeline-swap behavior in
    `ProductStore.reload()` behind `POST /api/v1/catalog/upload`/`reset`: placeholder
    records visible immediately, `is_processing`/progress fields, an atomic swap to
    enriched results once the background run succeeds, a clear "processing failed"
    state (not an indefinite spinner) when it raises, and that a superseded (stale)
    background run can never clobber newer state from a later `reload`/`clear` call.

    Uses a monkeypatched `pipeline.run_records` to control Phase 2 timing and outcome
    deterministically, instead of depending on real (or even stubbed-L5) pipeline
    layers - these tests are about `ProductStore`'s concurrency/state-machine
    behavior, not the 12-layer enrichment itself.
==============================================================================
"""

import threading
import time
from pathlib import Path

from unihap.api.store import ProductStore
from unihap.core.models import EnrichedProductRecord, PipelineResult, StatusTag

CSV_A = b"MPN,Manufacturer,Brand,Description\nA-1,Acme Co,Acme,Widget A\nA-2,Acme Co,Acme,Widget B\n"
CSV_B = b"MPN,Manufacturer,Brand,Description\nB-1,Zenith Inc,Zenith,Widget C\n"


def _write_csv(tmp_path: Path, name: str, content: bytes) -> Path:
    p = tmp_path / name
    p.write_bytes(content)
    return p


def _instant_result(raw_records) -> PipelineResult:
    records = [
        EnrichedProductRecord(
            row_id=r.row_id,
            mpn=r.raw_mpn or "",
            canonical_manufacturer=r.raw_manufacturer or "",
            canonical_brand=r.raw_brand,
            overall_status=StatusTag.AUTO_APPROVED,
            overall_confidence=0.95,
        )
        for r in raw_records
    ]
    return PipelineResult(total_processed=len(records), auto_approved_count=len(records), records=records)


def test_reload_populates_placeholder_records_before_pipeline_finishes(pipeline, tmp_path, monkeypatch):
    ready = threading.Event()
    release = threading.Event()

    def _run_records(raw_records, **kwargs):
        ready.set()
        release.wait(timeout=5)
        return _instant_result(raw_records)

    monkeypatch.setattr(pipeline, "run_records", _run_records)

    store = ProductStore(pipeline=pipeline)
    csv_path = _write_csv(tmp_path, "a.csv", CSV_A)
    store.reload(csv_path)

    assert ready.wait(5), "background pipeline run never started"
    assert store.is_loaded is True
    assert store.is_processing is True
    assert store.processing_total == 2
    assert store.processing_completed == 0

    records = store.all()
    assert {r.row_id for r in records} == {"ROW_1", "ROW_2"}
    for rec in records:
        assert rec.overall_status == StatusTag.PENDING
        assert rec.canonical_manufacturer == "Acme Co"
        assert rec.classification is None
        assert rec.overall_confidence == 0.0

    release.set()
    assert store.wait_until_idle(timeout=5)
    assert store.is_processing is False
    assert store.processing_failed is False
    assert store.processing_completed == store.processing_total
    assert all(r.overall_status == StatusTag.AUTO_APPROVED for r in store.all())


def test_reload_processing_failure_sets_error_state_without_losing_placeholders(pipeline, tmp_path, monkeypatch):
    def _raise(raw_records, **kwargs):
        raise RuntimeError("boom: simulated pipeline crash")

    monkeypatch.setattr(pipeline, "run_records", _raise)

    store = ProductStore(pipeline=pipeline)
    csv_path = _write_csv(tmp_path, "a.csv", CSV_A)
    store.reload(csv_path)

    assert store.wait_until_idle(timeout=5)
    assert store.is_processing is False
    assert store.processing_failed is True
    assert store.processing_error is not None
    assert "boom" in store.processing_error

    # A background failure must not leave the catalog looking empty/broken - the raw
    # placeholder rows parsed in Phase 1 are still there.
    records = store.all()
    assert len(records) == 2
    assert all(r.overall_status == StatusTag.PENDING for r in records)


def test_stale_background_run_does_not_clobber_newer_reload(pipeline, tmp_path, monkeypatch):
    ready1 = threading.Event()
    release1 = threading.Event()
    calls = {"n": 0}

    def _run_records(raw_records, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            ready1.set()
            release1.wait(timeout=5)
        return _instant_result(raw_records)

    monkeypatch.setattr(pipeline, "run_records", _run_records)

    store = ProductStore(pipeline=pipeline)
    csv_a = _write_csv(tmp_path, "a.csv", CSV_A)
    csv_b = _write_csv(tmp_path, "b.csv", CSV_B)

    store.reload(csv_a)
    assert ready1.wait(5), "first background run never started"

    # A second reload starts while the first is still blocked mid-flight - it must
    # win, and its (fast, unblocked) background run completes on its own.
    store.reload(csv_b)
    assert store.wait_until_idle(timeout=5)
    assert {r.row_id for r in store.all()} == {"ROW_1"}
    assert store.all()[0].canonical_manufacturer == "Zenith Inc"
    assert store.is_processing is False

    # Now let the stale first run finish - its results must be discarded, not
    # applied on top of the newer catalog.
    release1.set()
    time.sleep(0.2)
    assert {r.row_id for r in store.all()} == {"ROW_1"}
    assert store.all()[0].canonical_manufacturer == "Zenith Inc"
    assert store.is_processing is False


def test_clear_discards_in_flight_processing_run(pipeline, tmp_path, monkeypatch):
    ready = threading.Event()
    release = threading.Event()

    def _run_records(raw_records, **kwargs):
        ready.set()
        release.wait(timeout=5)
        return _instant_result(raw_records)

    monkeypatch.setattr(pipeline, "run_records", _run_records)

    store = ProductStore(pipeline=pipeline)
    csv_a = _write_csv(tmp_path, "a.csv", CSV_A)
    store.reload(csv_a)
    assert ready.wait(5)

    store.clear()
    assert store.is_loaded is False
    assert store.is_processing is False
    assert store.all() == []

    # Unblock the stale run after the clear - it must not resurrect the cleared
    # catalog.
    release.set()
    time.sleep(0.2)
    assert store.is_loaded is False
    assert store.all() == []
