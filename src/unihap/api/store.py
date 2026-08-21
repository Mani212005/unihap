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
==============================================================================
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, TypedDict

from unihap.config import PROJECT_ROOT
from unihap.core.models import EnrichedProductRecord, PipelineResult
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

    Starts with no catalog loaded (`is_loaded` False, `all()` empty, `last_result` None)
    unless `catalog_file` is passed at construction - evaluators uploading their own
    dataset must see an empty first-run state, not the bundled sample, so nothing runs
    the pipeline automatically. `reload()` is the only thing that ever populates state,
    triggered explicitly by an upload or a `/catalog/reset` call.
    """

    def __init__(self, pipeline: UniHAPPipeline, catalog_file: Optional[Path] = None):
        self.pipeline = pipeline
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

    def clear(self) -> None:
        """Resets the store to the same empty, no-catalog-loaded state `__init__` starts
        in - used by `POST /api/v1/catalog/clear` to let a user get back to a clean
        slate without restarting the API process. Also clears the HITL review queue,
        matching `reload`'s handling of stale row_id-keyed entries."""
        self.pipeline.hitl_queue.queue.clear()
        self._reset_state()

    @property
    def is_loaded(self) -> bool:
        return self.last_result is not None

    def reload(self, catalog_file: Path) -> PipelineResult:
        """Re-runs the pipeline against `catalog_file` and replaces the store's state.

        Runs the pipeline first so a bad upload (`IngestError`, malformed sheet, etc.)
        raises before any existing state is touched, instead of leaving the store half
        replaced. The HITL queue is only cleared once that succeeds, since queue entries
        are keyed by row_id and a fresh catalog can otherwise reintroduce a stale entry
        under a reused row_id.
        """
        result = self.pipeline.run(catalog_file)
        self.pipeline.hitl_queue.queue.clear()
        self.catalog_file = Path(catalog_file)
        self.last_result = result
        self._records: Dict[str, EnrichedProductRecord] = {r.row_id: r for r in result.records}
        self.loaded_at = datetime.now(timezone.utc)
        self._updated_at: Dict[str, datetime] = dict.fromkeys(self._records, self.loaded_at)
        self._approvals: Dict[str, ApprovalMeta] = {}
        return result

    def all(self) -> List[EnrichedProductRecord]:
        return list(self._records.values())

    def get(self, row_id: str) -> Optional[EnrichedProductRecord]:
        return self._records.get(row_id)

    def created_at(self, row_id: str) -> datetime:
        # Only ever called for a row_id present in `_records`, which is populated in
        # lockstep with `loaded_at`, so this fallback never actually fires.
        return self.loaded_at or datetime.now(timezone.utc)

    def updated_at(self, row_id: str) -> datetime:
        return self._updated_at.get(row_id) or self.loaded_at or datetime.now(timezone.utc)

    def approval_meta(self, row_id: str) -> ApprovalMeta:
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
