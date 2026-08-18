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
import pytest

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
