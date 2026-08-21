"""
==============================================================================
FILE: tests/test_edge_case_hardening.py
PURPOSE:
    Tests edge-case resilience for non-UTF-8 CSVs, punctuated UOMs, word-boundary
    keyword classification, and multi-encoding brand loading.
==============================================================================
"""

import tempfile
from pathlib import Path

import openpyxl
import pytest

from unihap.core.exceptions import IngestError
from unihap.layers.l0_ingest.ingest import CatalogIngestor
from unihap.layers.l1_entity_res.entity_resolution import EntityResolver
from unihap.layers.l2_classify.classifier import ProductClassifier
from unihap.layers.l7_normalize.normalizer import AttributeNormalizer


def test_ingest_latin1_encoding():
    """Verify L0 CatalogIngestor successfully reads non-UTF-8 (Latin-1) encoded CSVs."""
    content = "MPN,Brand,Description\n12345,Möbel,Tisch & Stuhl\n"
    with tempfile.NamedTemporaryFile("w", suffix=".csv", encoding="latin-1", delete=False) as f:
        f.write(content)
        temp_path = Path(f.name)

    try:
        ingestor = CatalogIngestor()
        records = ingestor.parse_file(temp_path)
        assert len(records) == 1
        assert records[0].raw_mpn == "12345"
        assert records[0].raw_brand == "Möbel"
    finally:
        temp_path.unlink(missing_ok=True)


def test_ingest_utf16_encoding():
    """Regression test for report.md P1-1: a UTF-16 CSV (e.g. Excel's "Unicode Text"
    export) must be decoded correctly, not silently mis-decoded by the latin-1
    fallback into a garbled header and blank rows."""
    content = "MPN,Brand,Description\n12345,Möbel,Tisch & Stuhl\n"
    with tempfile.NamedTemporaryFile("w", suffix=".csv", encoding="utf-16", delete=False) as f:
        f.write(content)
        temp_path = Path(f.name)

    try:
        ingestor = CatalogIngestor()
        records = ingestor.parse_file(temp_path)
        assert len(records) == 1
        assert records[0].raw_mpn == "12345"
        assert records[0].raw_brand == "Möbel"
        assert records[0].raw_description == "Tisch & Stuhl"
    finally:
        temp_path.unlink(missing_ok=True)


def test_punctuated_uom_normalization():
    """Verify L7 AttributeNormalizer standardizes punctuated UOMs like 'in.', 'ft.', 'g.p.m.'."""
    normalizer = AttributeNormalizer()

    assert normalizer.normalize_string("12 in. pipe") == "12 in pipe"
    assert normalizer.normalize_string("50 ft. cable") == "50 ft cable"
    assert normalizer.normalize_string("1.8 gpm faucet") == "1.8 GPM faucet"


def test_classifier_word_boundaries_and_null_description():
    """Verify L2 ProductClassifier uses word boundaries and raw_attrs fallback."""
    classifier = ProductClassifier()

    # Should NOT classify "Deck of cards" as Composite Decking
    cp1 = classifier.classify("Deck of playing cards")
    assert cp1.fine_category != "Composite Decking"

    # Should use raw_attrs when description is None
    cp2 = classifier.classify(description=None, raw_attrs={"Category": "Kitchen Faucet", "Brand": "Moen"})
    assert cp2.department == "Plumbing"
    assert cp2.category_class == "Faucets"


def _write_xlsx(rows) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as f:
        temp_path = Path(f.name)
    wb.save(temp_path)
    return temp_path


def test_ingest_xlsx_merged_title_cell_recovers_real_header():
    """Regression test for report.md P0-F: a merged title cell above the real header row
    (a common supplier XLSX pattern) must not silently shift the real header and data rows
    into garbage - the ingestor must locate and use the real header row."""
    temp_path = _write_xlsx(
        [
            ["Q1 2026 Catalog Export", None, None, None],
            ["MPN", "Manufacturer", "Brand", "Description"],
            ["ABC123", "Kohler", "Kohler", "Kitchen Faucet"],
            ["XYZ789", "Moen", "Moen", "Bath Faucet"],
        ]
    )
    # Simulate the merged cell: only A1 is populated in the sheet, matching how Excel
    # stores a merged range (the other cells in the range are genuinely empty).
    wb = openpyxl.load_workbook(temp_path)
    wb.active.merge_cells("A1:D1")
    wb.save(temp_path)

    try:
        records = CatalogIngestor().parse_file(temp_path)
        assert len(records) == 2
        assert records[0].raw_mpn == "ABC123"
        assert records[0].raw_manufacturer == "Kohler"
        assert records[0].raw_description == "Kitchen Faucet"
        assert records[1].raw_mpn == "XYZ789"
        assert records[1].raw_manufacturer == "Moen"
    finally:
        temp_path.unlink(missing_ok=True)


def test_ingest_xlsx_without_merged_header_is_unaffected():
    """A normal XLSX with a real header in row 0 must parse exactly as before - the
    merged-header recovery path must not change behavior for the common case."""
    temp_path = _write_xlsx(
        [
            ["MPN", "Manufacturer", "Brand", "Description"],
            ["ABC123", "Kohler", "Kohler", "Kitchen Faucet"],
        ]
    )
    try:
        records = CatalogIngestor().parse_file(temp_path)
        assert len(records) == 1
        assert records[0].raw_mpn == "ABC123"
        assert records[0].raw_manufacturer == "Kohler"
    finally:
        temp_path.unlink(missing_ok=True)


def test_ingest_xlsx_no_recoverable_header_raises_ingest_error():
    """When no plausible header row can be located within the lookahead window (e.g. a
    merged title followed by sparse, non-tabular rows), the ingestor must raise
    IngestError instead of silently proceeding with misaligned garbage data."""
    temp_path = _write_xlsx(
        [
            ["Totally Malformed Title With No Real Header Below", None, None, None],
            ["note-a", None, None, None],
            [None, "note-b", None, None],
            [None, None, "note-c", None],
            [None, None, None, "note-d"],
            ["note-a2", None, None, None],
            [None, "note-b2", None, None],
        ]
    )
    wb = openpyxl.load_workbook(temp_path)
    wb.active.merge_cells("A1:D1")
    wb.save(temp_path)

    try:
        with pytest.raises(IngestError):
            CatalogIngestor().parse_file(temp_path)
    finally:
        temp_path.unlink(missing_ok=True)


def test_ingest_multiple_brand_columns_first_populated_wins():
    """Regression test: a sheet with multiple brand-signal columns (E1_Brand,
    Unilog_Brand, DIB_Brand) must not collapse them onto one duplicate-labeled
    "Brand" column, which previously caused `Series.to_dict()` to silently keep
    only the last-mapped column's value and discard the others. Real Trex rows in
    the production dataset have E1_Brand populated with DIB_Brand blank; the old
    behavior silently discarded "TREX" in favor of the blank DIB_Brand."""
    content = "MPN,E1_Brand,Unilog_Brand,DIB_Brand,Description\n" "543302126,TREX,,,Decking board\n"
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write(content)
        temp_path = Path(f.name)

    try:
        records = CatalogIngestor().parse_file(temp_path)
        assert len(records) == 1
        assert records[0].raw_brand == "TREX"
    finally:
        temp_path.unlink(missing_ok=True)


def test_ingest_brand_column_priority_order():
    """Regression test: when more than one brand column is genuinely populated for
    the same row, E1_Brand wins over Unilog_Brand, which wins over DIB_Brand."""
    content = (
        "MPN,E1_Brand,Unilog_Brand,DIB_Brand,Description\n"
        "A1,E1Val,UnilogVal,DibVal,First\n"
        "A2,,UnilogVal,DibVal,Second\n"
        "A3,,,DibVal,Third\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write(content)
        temp_path = Path(f.name)

    try:
        records = CatalogIngestor().parse_file(temp_path)
        assert len(records) == 3
        assert records[0].raw_brand == "E1Val"
        assert records[1].raw_brand == "UnilogVal"
        assert records[2].raw_brand == "DibVal"
    finally:
        temp_path.unlink(missing_ok=True)


def test_entity_resolver_latin1_brand_file():
    """Verify L1 EntityResolver loads Latin-1 brand files without character corruption."""
    content = "Möbel Manufacturing\n"
    with tempfile.NamedTemporaryFile("w", suffix=".csv", encoding="latin-1", delete=False) as f:
        f.write(content)
        temp_path = Path(f.name)

    try:
        resolver = EntityResolver(brands_file=temp_path)
        assert "Möbel Manufacturing" in resolver.canonical_mfrs
    finally:
        temp_path.unlink(missing_ok=True)
