"""
==============================================================================
FILE: src/unihap/api/store.py
MODULE: REST API Product Store
PURPOSE:
    Runs a catalog through the real 12-layer UniHAPPipeline - on an explicit upload,
    a `/catalog/reset`, or optionally once at API startup if `--catalog` was passed -
    and serves the resulting EnrichedProductRecord instances to the FastAPI routers.
    Approve/reject actions are thin wrappers around the same ReviewQueueManager the
    Streamlit UI and the MCP server already use - no second, divergent correction path.

    `reload()` is two-phase and asynchronous: it parses the file and populates
    not-yet-enriched placeholder records immediately (fast - this is what makes
    `POST /catalog/upload` return right away instead of blocking on the full pipeline
    run, which now does real, rate-limited network I/O per record and can take
    minutes), then runs the actual pipeline in a background thread and atomically
    swaps in the enriched results when it finishes. `is_processing`/`processing_*`
    let `GET /catalog/source` report progress so the frontend can poll it instead of
    staring at a blank page.
==============================================================================
"""

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, TypedDict

from unihap.config import PROJECT_ROOT
from unihap.core.logging import logger
from unihap.core.models import EnrichedProductRecord, PipelineResult, ProductRecord, StatusTag
from unihap.pipeline import UniHAPPipeline

# The catalog Streamlit's sidebar calls "Use Bundled 1,000-Row Sample Dataset" and the
# CLI's `unihap api --catalog` defaults to - the fixed target `/catalog/reset` and the
# scale benchmark always run against, independent of whatever file is currently loaded.
DEFAULT_CATALOG_PATH = PROJECT_ROOT / "data" / "raw" / "unihack_sample_input.csv"


class ApprovalMeta(TypedDict):
    approved_by: Optional[str]
    approval_notes: Optional[str]


class ProductStore:
    """Serves a single pipeline run's records to the API and mediates HITL mutations.

    Starts with no catalog loaded (`is_loaded` False, `all()` empty, `last_result`
    None) unless `catalog_file` is passed at construction - evaluators uploading
    their own dataset must see an empty first-run state, not the bundled sample, so
    nothing runs the pipeline automatically. `reload()` is the only thing that ever
    populates state, triggered explicitly by an upload or a `/catalog/reset` call.

    Every public method takes `_lock` so a concurrent `GET` never observes a
    half-updated state while a background pipeline run is swapping records in.
    `_generation` is bumped on every `reload()`/`clear()`; a background run captures
    its generation at start and only applies its results if that generation is still
    current when it finishes, so a superseded run (e.g. a second upload started while
    the first was still processing) can't clobber newer state with stale results.
    """

    def __init__(self, pipeline: UniHAPPipeline, catalog_file: Optional[Path] = None):
        self.pipeline = pipeline
        self._lock = threading.RLock()
        self._idle_event = threading.Event()
        self._idle_event.set()
        self._generation = 0
        self._reset_state()
        if catalog_file is not None:
            self.reload(catalog_file)

    def _reset_state(self) -> None:
        self.catalog_file: Optional[Path] = None
        self.last_result: Optional[PipelineResult] = None
        self._records: Dict[str, EnrichedProductRecord] = {}
        self.loaded_at: Optional[datetime] = None
        self._updated_at: Dict[str, datetime] = {}
        self._approvals: Dict[str, ApprovalMeta] = {}
        self.is_processing: bool = False
        self.processing_failed: bool = False
        self.processing_error: Optional[str] = None
        self.processing_completed: int = 0
        self.processing_total: int = 0

    def clear(self) -> None:
        """Resets the store to the same empty, no-catalog-loaded state `__init__`
        starts in - used by `POST /api/v1/catalog/clear` to let a user get back to a
        clean slate without restarting the API process. Also clears the HITL review
        queue, matching `reload`'s handling of stale row_id-keyed entries, and bumps
        `_generation` so a background run still in flight from a prior upload can't
        land its results after the clear."""
        with self._lock:
            self._generation += 1
            self.pipeline.hitl_queue.queue.clear()
            self._reset_state()
            self._idle_event.set()

    @property
    def is_loaded(self) -> bool:
        # True as soon as placeholder records exist (Phase 1 of `reload`), not only
        # once the full pipeline result is in - the raw rows are real, displayable
        # state even before enrichment finishes.
        return self.catalog_file is not None

    @staticmethod
    def _build_placeholder(raw: ProductRecord) -> EnrichedProductRecord:
        """Minimal not-yet-enriched record shown immediately after a fast ingest,
        before the background pipeline run fills in the L1-L11 fields. Every
        pipeline-derived field is left at its blank default; `overall_status` is the
        dedicated `StatusTag.PENDING` value so the frontend can render a clear
        "processing" placeholder instead of mistaking blank fields for a real (but
        empty) enrichment result."""
        return EnrichedProductRecord(
            row_id=raw.row_id,
            mpn=raw.raw_mpn or "",
            part_desc=raw.raw_description,
            part_manuf=raw.raw_manufacturer,
            canonical_manufacturer=raw.raw_manufacturer or "",
            canonical_brand=raw.raw_brand,
            manufacturer_confidence=0.0,
            overall_confidence=0.0,
            overall_status=StatusTag.PENDING,
        )

    def reload(self, catalog_file: Path) -> None:
        """Phase 1 (synchronous, fast): parses `catalog_file` and populates
        placeholder records immediately - a malformed upload (`IngestError`,
        unreadable sheet, etc.) raises here, before any state is touched, so a bad
        upload leaves the store exactly as it was rather than half replaced. Phase 2
        (asynchronous, in a background thread): runs the real 12-layer pipeline over
        those same parsed records and atomically swaps in the enriched results when
        it finishes - see the class docstring for how a superseded run is discarded.
        """
        raw_records = self.pipeline.ingestor.parse_file(catalog_file)

        with self._lock:
            self._generation += 1
            generation = self._generation
            self.pipeline.hitl_queue.queue.clear()
            self.catalog_file = Path(catalog_file)
            self.last_result = None
            self._records = {r.row_id: self._build_placeholder(r) for r in raw_records}
            self.loaded_at = datetime.now(timezone.utc)
            self._updated_at = dict.fromkeys(self._records, self.loaded_at)
            self._approvals = {}
            self.is_processing = True
            self.processing_failed = False
            self.processing_error = None
            self.processing_completed = 0
            self.processing_total = len(raw_records)
            self._idle_event.clear()

        self._start_background_run(generation, raw_records)

    def _start_background_run(self, generation: int, raw_records: List[ProductRecord]) -> None:
        def _on_progress(completed: int, total: int) -> None:
            with self._lock:
                if self._generation == generation:
                    self.processing_completed = completed

        def _worker() -> None:
            try:
                result = self.pipeline.run_records(raw_records, progress_callback=_on_progress)
            except Exception as e:
                # `run_records` -> `ConcurrentBatchRunner.run_batch_parallel` already
                # contains a per-row failure inside a fallback record rather than
                # raising, so a failure reaching here is a batch-level error (not
                # attributable to one row) - the completed/total progress counters are
                # the only "where did it get to" context available, so include them
                # rather than requiring a future debugger to correlate log timing
                # against a separately-observed progress counter by hand.
                with self._lock:
                    completed = self.processing_completed
                    total = self.processing_total
                logger.error(
                    f"[ProductStore] Background pipeline run failed after {completed}/{total} "
                    f"records (catalog: '{self.catalog_file}'): {e}"
                )
                with self._lock:
                    if self._generation == generation:
                        self.is_processing = False
                        self.processing_failed = True
                        self.processing_error = (
                            f"Failed after {completed}/{total} records (catalog: '{self.catalog_file}'): {e}"
                        )
                        self._idle_event.set()
                return

            with self._lock:
                if self._generation != generation:
                    # A newer reload/clear superseded this run while it was in
                    # flight - discard these now-stale results.
                    return
                self.pipeline.hitl_queue.queue.clear()
                self.last_result = result
                self._records = {r.row_id: r for r in result.records}
                now = datetime.now(timezone.utc)
                self._updated_at = dict.fromkeys(self._records, now)
                self._approvals = {}
                self.is_processing = False
                self.processing_failed = False
                self.processing_error = None
                self.processing_completed = self.processing_total
                self._idle_event.set()

        threading.Thread(target=_worker, daemon=True, name="unihap-pipeline-run").start()

    def wait_until_idle(self, timeout: float = 30.0) -> bool:
        """Blocks until any in-flight background pipeline run finishes (success or
        failure). Not used by the API itself (the frontend polls `GET /catalog/source`
        instead) - for callers that need a fully-settled store synchronously, e.g.
        tests and the pytest `client` fixture's initial catalog load."""
        return self._idle_event.wait(timeout)

    def all(self) -> List[EnrichedProductRecord]:
        with self._lock:
            return list(self._records.values())

    def get(self, row_id: str) -> Optional[EnrichedProductRecord]:
        with self._lock:
            return self._records.get(row_id)

    def created_at(self, row_id: str) -> datetime:
        # Only ever called for a row_id present in `_records`, which is populated in
        # lockstep with `loaded_at`, so this fallback never actually fires.
        return self.loaded_at or datetime.now(timezone.utc)

    def updated_at(self, row_id: str) -> datetime:
        with self._lock:
            return self._updated_at.get(row_id) or self.loaded_at or datetime.now(timezone.utc)

    def approval_meta(self, row_id: str) -> ApprovalMeta:
        with self._lock:
            return self._approvals.get(row_id, {"approved_by": None, "approval_notes": None})

    def _ensure_queued(self, rec: EnrichedProductRecord) -> None:
        """Makes `rec` eligible for ReviewQueueManager's mutation methods regardless of
        its current status. `add_to_queue` only enqueues NEEDS_REVIEW/REJECTED records at
        ingest time, but a curator using the review UI must be able to approve or reject
        any product, not only ones the pipeline happened to flag."""
        queue = self.pipeline.hitl_queue.queue
        if not any(queued.row_id == rec.row_id for queued in queue):
            queue.append(rec)

    def approve(self, row_id: str, curator: str, notes: Optional[str]) -> Optional[EnrichedProductRecord]:
        with self._lock:
            rec = self.get(row_id)
            if rec is None:
                return None
            self._ensure_queued(rec)
            # No attribute-level corrections are supplied here (the review UI's approve
            # action is a record-level decision, not an attribute edit), so CurationStore -
            # which persists attribute corrections for active-learning replay - is
            # deliberately not invoked: recording an empty `corrections={}` entry would
            # overwrite any real prior correction cached for this record's MPN.
            updated = self.pipeline.hitl_queue.apply_human_correction(row_id, {}, reviewer_id=curator, notes=notes or "")
            if updated is None:
                return None
            self._updated_at[row_id] = datetime.now(timezone.utc)
            self._approvals[row_id] = {"approved_by": curator, "approval_notes": notes}
            return updated

    def reject(self, row_id: str, curator: str, notes: Optional[str]) -> Optional[EnrichedProductRecord]:
        with self._lock:
            rec = self.get(row_id)
            if rec is None:
                return None
            self._ensure_queued(rec)
            updated = self.pipeline.hitl_queue.apply_human_rejection(row_id, reviewer_id=curator, notes=notes or "")
            if updated is None:
                return None
            self._updated_at[row_id] = datetime.now(timezone.utc)
            self._approvals[row_id] = {"approved_by": curator, "approval_notes": notes}
            return updated

    def correct_attribute(
        self, row_id: str, attribute: str, value: str, curator: str, notes: Optional[str]
    ) -> Optional[EnrichedProductRecord]:
        """Applies a single-attribute human correction (Streamlit's `app.py:331-345`
        "Apply Human Override / Correction" tool). Unlike `approve`/`reject`, this DOES
        also call `CurationStore.record_correction` - there is a real attribute-level
        edit to persist for active-learning replay, unlike a record-level approve/reject
        decision (see this class's module docstring and `approve`'s comment)."""
        with self._lock:
            rec = self.get(row_id)
            if rec is None:
                return None
            self._ensure_queued(rec)
            updated = self.pipeline.hitl_queue.apply_human_correction(
                row_id, {attribute: value}, reviewer_id=curator, notes=notes or ""
            )
            if updated is None:
                return None
            self.pipeline.curation_store.record_correction(
                row_id=row_id,
                mpn=rec.mpn,
                manufacturer=rec.canonical_manufacturer,
                corrections={attribute: value},
                reviewer=curator,
                notes=notes or "Manual attribute correction via HITL UI",
            )
            self._updated_at[row_id] = datetime.now(timezone.utc)
            self._approvals[row_id] = {"approved_by": curator, "approval_notes": notes}
            return updated
