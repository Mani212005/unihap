"""
==============================================================================
FILE: tests/test_curation_store.py
PURPOSE:
    Tests Layer 10 CurationStore active learning persistence, human override
    recording, and automatic feedback application into enriched product records.
==============================================================================
"""

import tempfile
from pathlib import Path

from unihap.core.models import AttributeValue, EnrichedProductRecord, StatusTag
from unihap.layers.l10_hitl.curation_store import CurationStore


def test_curation_store_record_and_active_learning():
    with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False) as tmp:
        store_path = Path(tmp.name)

    store = CurationStore(store_path=store_path)

    # 1. Record human override
    store.record_correction(
        row_id="101",
        mpn="K-596",
        manufacturer="Kohler",
        corrections={"Finish": "Matte Black", "Flow Rate": "1.8 GPM"},
        reviewer="lead_engineer",
    )

    # 2. Verify cache and listing
    corrections = store.list_all_corrections()
    assert len(corrections) == 1
    assert corrections[0]["mpn"] == "K-596"
    assert corrections[0]["corrections"]["Finish"] == "Matte Black"

    # 3. Create mock record and apply active learning
    rec = EnrichedProductRecord(
        row_id="101",
        mpn="K-596",
        canonical_manufacturer="Kohler",
        attributes={"Finish": AttributeValue(attribute_name="Finish", normalized_value="Chrome", in_lov=True)},
    )
    enriched = store.apply_active_learning(rec)

    # 4. Verify attribute was updated and audit trail recorded
    assert enriched.attributes["Finish"].normalized_value == "Matte Black"
    assert enriched.attributes["Flow Rate"].normalized_value == "1.8 GPM"
    assert enriched.attributes["Finish"].status == StatusTag.AUTO_APPROVED
    assert any("Active Learning" in a for a in enriched.audit_trail)

    # Clean up
    store_path.unlink(missing_ok=True)
