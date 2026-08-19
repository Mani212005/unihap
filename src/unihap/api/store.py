"""
==============================================================================
FILE: src/unihap/api/store.py
MODULE: REST API Product Store
PURPOSE:
    Loads a catalog through the real 12-layer UniHAPPipeline once at API startup
    and serves the resulting EnrichedProductRecord instances to the FastAPI routers.
    Approve/reject actions are thin wrappers around the same ReviewQueueManager the
    Streamlit UI and the MCP server already use - no second, divergent correction path.
==============================================================================
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, TypedDict

from unihap.core.models import EnrichedProductRecord
from unihap.pipeline import UniHAPPipeline


class ApprovalMeta(TypedDict):
    approved_by: Optional[str]
    approval_notes: Optional[str]


class ProductStore:
    """Serves a single pipeline run's records to the API and mediates HITL mutations."""

    def __init__(self, pipeline: UniHAPPipeline, catalog_file: Path):
        self.pipeline = pipeline
        result = pipeline.run(catalog_file)
        self._records: Dict[str, EnrichedProductRecord] = {r.row_id: r for r in result.records}
        self.loaded_at = datetime.now(timezone.utc)
        self._updated_at: Dict[str, datetime] = dict.fromkeys(self._records, self.loaded_at)
        self._approvals: Dict[str, ApprovalMeta] = {}

    def all(self) -> List[EnrichedProductRecord]:
        return list(self._records.values())

    def get(self, row_id: str) -> Optional[EnrichedProductRecord]:
        return self._records.get(row_id)

    def created_at(self, row_id: str) -> datetime:
        return self.loaded_at

    def updated_at(self, row_id: str) -> datetime:
        return self._updated_at.get(row_id, self.loaded_at)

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
