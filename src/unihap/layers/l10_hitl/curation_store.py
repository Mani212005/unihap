"""
==============================================================================
FILE: src/unihap/layers/l10_hitl/curation_store.py
MODULE: Layer 10 — Persistent Curation Store & Active Learning Feedback Loop
PURPOSE:
    Persists human reviewer overrides, approved attribute edits, and custom mappings
    to durable JSONL storage (`data/curated_feedback.jsonl`). Provides active learning
    integration:
      - Automatically loads historical human corrections during pipeline runs
      - Overrides ambiguous or low-confidence extractions with verified human knowledge
      - Updates audit trails with reviewer provenance

CLASSES:
    - CurationStore: Manages disk persistence and in-memory active learning lookup.
==============================================================================
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from unihap.core.logging import logger
from unihap.core.models import AttributeValue, EnrichedProductRecord, ProvenanceSpan, StatusTag


class CurationStore:
    """Manages persistent curation logs and active learning feedback into the pipeline."""

    def __init__(self, store_path: Optional[Path] = None):
        self.store_path = store_path or (
            Path(__file__).resolve().parent.parent.parent.parent / "data" / "curated_feedback.jsonl"
        )
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        self.corrections_cache: Dict[str, Dict[str, Any]] = {}
        self._load_cache()

    def _load_cache(self):
        """Loads historical curation decisions into memory for fast active learning lookups."""
        if not self.store_path.exists():
            return
        try:
            with open(self.store_path, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        entry = json.loads(line)
                        mpn = entry.get("mpn") or entry.get("row_id")
                        if mpn:
                            self.corrections_cache[mpn.strip().upper()] = entry
        except Exception as e:
            logger.warning(f"[L10 Curation] Error loading curation store: {e}")

    def record_correction(
        self,
        row_id: str,
        mpn: str,
        manufacturer: str,
        corrections: Dict[str, Any],
        reviewer: str = "curator",
        notes: str = "Manual curation override",
    ) -> Dict[str, Any]:
        """Saves a reviewer correction to disk and updates in-memory cache."""
        entry = {
            "row_id": row_id,
            "mpn": mpn,
            "manufacturer": manufacturer,
            "corrections": corrections,
            "reviewer": reviewer,
            "notes": notes,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        with open(self.store_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

        self.corrections_cache[mpn.strip().upper()] = entry
        logger.info(f"[L10 Curation] Saved correction for MPN '{mpn}': {corrections}")
        return entry

    def apply_active_learning(self, record: EnrichedProductRecord) -> EnrichedProductRecord:
        """Applies historical human corrections to an enriched record if available."""
        mpn_key = record.mpn.strip().upper()
        if mpn_key in self.corrections_cache:
            entry = self.corrections_cache[mpn_key]
            corrections = entry.get("corrections", {})
            for attr_name, attr_val in corrections.items():
                record.attributes[attr_name] = AttributeValue(
                    attribute_name=attr_name,
                    raw_value=str(attr_val),
                    normalized_value=str(attr_val),
                    in_lov=True,
                    status=StatusTag.AUTO_APPROVED,
                    confidence=1.0,
                    provenance=ProvenanceSpan(
                        source_url="internal://curation_store",
                        exact_text_span=f"Curated by {entry.get('reviewer', 'human')}",
                        retrieval_method="human_override",
                        confidence_score=1.0,
                    ),
                )
            record.audit_trail.append(
                f"L10 Active Learning: Applied {len(corrections)} human-curated attributes from {entry.get('reviewer')}"
            )
        return record

    def list_all_corrections(self) -> List[Dict[str, Any]]:
        """Returns all recorded curation logs."""
        return list(self.corrections_cache.values())
