"""
==============================================================================
FILE: tests/test_l5_real_scraping.py
PURPOSE:
    Regression coverage for wiring Layer 5 (`DocumentScraper`) into
    `UniHAPPipeline.process_record` for real, per-product HTTP scraping instead
    of the previous hardcoded, identical-for-every-record markdown block.

    Covers:
      - The real scraper produces genuinely different Markdown per product
        (served from a local HTTP server so this is deterministic/offline-safe,
        not dependent on a live third-party manufacturer site staying up).
      - Genuine abstention (no fabricated attributes) when there is no spec URL
        at all, and when the real scrape of a spec URL fails.
      - The L5 audit-trail line honestly reflects which of those three cases
        happened.
      - The Layer 6 extractor's LOV substring match is scoped to a window
        around each attribute's own label, so an unrelated section of a longer
        document can no longer masquerade as another attribute's value
        (regression for the "Number of Wash Cycles" -> wrong "4" bug from the
        spec-conformance report's Evidence Appendix A).

    Tests marked `@pytest.mark.real_network` intentionally bypass the
    session-wide L5 stub in `conftest.py` and exercise the real
    `DocumentScraper` HTTP code path.
==============================================================================
"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from unihap.core.models import ProductRecord, StatusTag
from unihap.layers.l6_extraction.extractor import AttributeExtractor
from unihap.pipeline import UniHAPPipeline

DISHWASHER_CLASSPATH = "Appliances > Large Appliances > Dishwashers"


class _FixedPagesHandler(BaseHTTPRequestHandler):
    """Serves distinct HTML per path so two different "product URLs" genuinely
    return two different pages, the way two different manufacturer product
    pages would."""

    pages = {
        "/product/FAUCET-1": (
            "<html><body><h1>Simplice Kitchen Faucet</h1>"
            "<p>Finish: Matte Black</p><p>Flow Rate: 1.8 GPM</p></body></html>"
        ),
        "/product/DISHWASHER-1": (
            "<html><body><h1>Built-In Dishwasher</h1>"
            "<p>Series: Professional Series</p><p>Number of Wash Cycles: 5</p></body></html>"
        ),
    }

    def do_GET(self):  # noqa: N802 - required BaseHTTPRequestHandler signature
        body = self.pages.get(self.path)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        encoded = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format, *args):  # noqa: A002 - silence default stderr logging
        pass


@pytest.fixture
def local_pages_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FixedPagesHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)


@pytest.fixture
def isolated_scraper_cache(tmp_path, monkeypatch):
    """Points DocumentScraper's disk cache at a tmp dir so real_network tests
    never write into the repo's real data/cache/scraped_markdown/."""
    monkeypatch.setattr("unihap.layers.l5_document_intel.scraper.DATA_DIR", tmp_path)


@pytest.mark.real_network
def test_real_scraper_produces_genuinely_different_markdown_per_product(local_pages_server, isolated_scraper_cache):
    from unihap.layers.l5_document_intel.scraper import DocumentScraper

    scraper = DocumentScraper()
    import asyncio

    faucet_md = asyncio.run(scraper.scrape_page_to_markdown(f"{local_pages_server}/product/FAUCET-1"))
    dishwasher_md = asyncio.run(scraper.scrape_page_to_markdown(f"{local_pages_server}/product/DISHWASHER-1"))

    assert faucet_md is not None
    assert dishwasher_md is not None
    assert faucet_md != dishwasher_md
    assert "Simplice Kitchen Faucet" in faucet_md
    assert "Matte Black" in faucet_md
    assert "Built-In Dishwasher" in dishwasher_md
    assert "Number of Wash Cycles" in dishwasher_md
    # Neither is the old shared fake template.
    assert "Spec for" not in faucet_md
    assert "Spec for" not in dishwasher_md


@pytest.mark.real_network
def test_pipeline_extracts_genuinely_different_attributes_per_real_product(
    local_pages_server, isolated_scraper_cache, monkeypatch
):
    pipeline = UniHAPPipeline()

    urls = {
        "K-596-BL": f"{local_pages_server}/product/FAUCET-1",
        "WDTS7024RZ": f"{local_pages_server}/product/DISHWASHER-1",
    }
    monkeypatch.setattr(pipeline.discoverer, "find_product_url", lambda mfr, mpn: urls[mpn])

    faucet = pipeline.process_record(
        ProductRecord(row_id="1", MPN="K-596-BL", Manufacturer="Kohler", Description="Simplice Kitchen Faucet")
    )
    dishwasher = pipeline.process_record(
        ProductRecord(
            row_id="2", MPN="WDTS7024RZ", Manufacturer="Whirlpool Corporation", Description="Built-In Dishwasher"
        )
    )

    assert faucet.attributes["Finish"].normalized_value == "Matte Black"
    assert faucet.attributes["Finish"].status == StatusTag.AUTO_APPROVED
    assert any("Parsed clean Markdown from official source" in line for line in faucet.audit_trail)

    assert dishwasher.attributes["Number of Wash Cycles"].normalized_value == "5"
    assert dishwasher.attributes["Series"].normalized_value == "Professional Series"


def test_pipeline_abstains_cleanly_with_no_source_url(monkeypatch):
    """A blocklisted/unresolvable manufacturer domain means L4 hands back no
    spec_url at all - L6 must abstain, not fabricate, and the audit trail must
    say so honestly."""
    pipeline = UniHAPPipeline()
    monkeypatch.setattr(pipeline.discoverer, "find_product_url", lambda mfr, mpn: None)

    enriched = pipeline.process_record(
        ProductRecord(row_id="1", MPN="NO-URL-MPN", Manufacturer="Kohler", Description="Some Kitchen Faucet")
    )

    for attr_val in enriched.attributes.values():
        assert attr_val.status == StatusTag.ABSTAINED
        assert attr_val.normalized_value is None
        assert attr_val.provenance is None

    assert any("No source URL discovered, abstained" in line for line in enriched.audit_trail)


@pytest.mark.real_network
def test_pipeline_abstains_cleanly_when_real_scrape_fails(monkeypatch, isolated_scraper_cache):
    """A spec_url that genuinely cannot be reached must produce a clean
    abstention, not a fabricated fallback - and the audit trail must say the
    source was unavailable, not silently claim success."""
    pipeline = UniHAPPipeline()
    unreachable_url = "https://this-domain-absolutely-does-not-exist-xyz123.invalid/spec"
    monkeypatch.setattr(pipeline.discoverer, "find_product_url", lambda mfr, mpn: unreachable_url)

    enriched = pipeline.process_record(
        ProductRecord(row_id="1", MPN="UNREACHABLE-MPN", Manufacturer="Kohler", Description="Some Kitchen Faucet")
    )

    for attr_val in enriched.attributes.values():
        assert attr_val.status == StatusTag.ABSTAINED
        assert attr_val.normalized_value is None

    assert any(f"Source unavailable at '{unreachable_url}', abstained" in line for line in enriched.audit_trail)


def test_extractor_scopes_lov_match_to_attribute_label_not_whole_document():
    """Regression test for the spec-conformance report's Evidence Appendix A:
    a real, longer scraped page can contain another attribute's value ("4",
    inside "Blade Diameter: 7-1/4 in") far away from "Number of Wash Cycles".
    An unscoped substring search over the whole document matched that "4" for
    Wash Cycles instead of the real "5" that appears right after its own
    label - the fix scopes the search to a window around each attribute's own
    label occurrence."""
    extractor = AttributeExtractor()

    markdown_text = (
        "# Official Manufacturer Spec\n"
        "## Dishwasher Overview\n"
        "This built-in dishwasher features a stainless steel tub.\n\n"
        "## Specifications\n"
        "Series: Professional Series\n"
        "Number of Wash Cycles: 5\n"
        "Voltage Rating: 120 V\n\n"
        "## Compatible Accessories (unrelated cross-sell section)\n"
        "Also available: Saw Blade Diameter: 7-1/4 in, Tooth Count: 24T\n"
    )

    attrs = extractor.extract_attributes(
        markdown_text=markdown_text,
        source_url="https://example-manufacturer.com/product/WDTS7024RZ",
        classpath=DISHWASHER_CLASSPATH,
    )

    assert attrs["Number of Wash Cycles"].normalized_value == "5", (
        "unscoped substring matching would have picked up the '4' from the unrelated "
        "'Blade Diameter: 7-1/4 in' line instead of this attribute's real value"
    )
    assert attrs["Number of Wash Cycles"].status == StatusTag.AUTO_APPROVED
    assert attrs["Number of Wash Cycles"].provenance.exact_text_span == "Number of Wash Cycles: 5"


def test_extractor_still_abstains_when_label_present_but_no_lov_value_nearby():
    """A label with no recognizable LOV value in its own vicinity must still
    abstain, not grab an unrelated value from elsewhere in the document."""
    extractor = AttributeExtractor()

    markdown_text = (
        "Number of Wash Cycles: please contact us for details\n"
        + ("filler text " * 50)
        + "\nElsewhere in this document: 4 total accessories included.\n"
    )

    attrs = extractor.extract_attributes(
        markdown_text=markdown_text,
        source_url="https://example-manufacturer.com/product/X",
        classpath=DISHWASHER_CLASSPATH,
    )

    assert attrs["Number of Wash Cycles"].status == StatusTag.ABSTAINED
    assert attrs["Number of Wash Cycles"].normalized_value is None
