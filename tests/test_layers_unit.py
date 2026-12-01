"""
==============================================================================
FILE: tests/test_layers_unit.py
MODULE: Unit Tests for 12 Pipeline Layers
PURPOSE:
    Tests each individual layer in isolation:
      - Layer 0: Ingest & placeholder filtering
      - Layer 1: Fuzzy entity matching & vendor ID stripping
      - Layer 2: 3-stage taxonomy classification
      - Layer 3: Knowledge Graph traversal & synonym canonicalization
      - Layer 4: Manufacturer domain discovery & blocklist enforcement
      - Layer 5: Crawl4AI scraping & VLM nameplate inspection
      - Layer 6: Constrained RAG attribute extraction & abstain logic
      - Layer 7: UOM & fraction normalization
      - Layer 8: 5 description formats synthesis
      - Layer 9: Quality validation & confidence scoring
      - Layer 10: HITL review queue & correction feedback
      - Layer 11: Digital asset discovery
      - Layer 12: Benchmark evaluation engine
==============================================================================
"""

import pytest

from unihap.config import settings
from unihap.core.models import (
    AttributeValue,
    Classpath,
    EnrichedProductRecord,
    ProductDescriptionSet,
    ProvenanceSpan,
    StatusTag,
)
from unihap.layers.l0_ingest import CatalogIngestor
from unihap.layers.l1_entity_res import EntityResolver
from unihap.layers.l2_classify import ProductClassifier
from unihap.layers.l3_knowledge_graph import TaxonomyGraph
from unihap.layers.l4_discovery import SourceDiscoverer
from unihap.layers.l5_document_intel import DocumentScraper
from unihap.layers.l6_extraction import AttributeExtractor
from unihap.layers.l7_normalize import AttributeNormalizer
from unihap.layers.l8_synthesis import DescriptionSynthesizer
from unihap.layers.l9_validation import QualityValidator
from unihap.layers.l10_hitl import ReviewQueueManager
from unihap.layers.l11_digital_assets import DigitalAssetManager
from unihap.layers.l12_evaluation import BenchmarkEvaluator


def test_layer_0_ingest_placeholders():
    ingestor = CatalogIngestor()
    assert ingestor.clean_cell_value("-- Unbranded --") is None
    assert ingestor.clean_cell_value("-- No Unilog Brand --") is None
    assert ingestor.clean_cell_value("N/A") is None
    assert ingestor.clean_cell_value("Valid Product") == "Valid Product"


def test_layer_1_entity_resolution():
    resolver = EntityResolver()
    # Test vendor code stripping
    assert resolver.strip_distributor_codes("Freud Inc (2435)") == "Freud"
    assert resolver.strip_distributor_codes("Jam Industrial Supply LLC (JAMIN)") == "Jam Industrial Supply"

    # Test fuzzy matching
    mfr, conf = resolver.resolve_manufacturer("Freud Inc (2435)")
    assert "Freud" in mfr
    assert conf >= 0.70

    mfr2, conf2 = resolver.resolve_manufacturer("Kohler Co.")
    assert mfr2 == "Kohler"
    assert conf2 >= 0.90


def test_layer_1_mpn_prefix_inference_is_correct_and_gated_below_auto_approve():
    """Regression test for report.md P0-3: the hardcoded MPN_BRAND_PREFIXES table had
    two verifiably wrong entries (PDSH/WDTS both mapped to "Frigidaire" when ground
    truth says Rheem Manufacturing / Whirlpool Corporation respectively), and the
    inference path had no independent source verification yet was trusted at 0.95
    confidence - above the auto-approve bar. Confirms both are now correct AND that
    MPN-prefix-only inference never reaches auto-approve confidence on its own."""
    resolver = EntityResolver()

    mfr, conf = resolver.resolve_manufacturer(
        "-- Unbranded --", "PDSH4816AF Dishwasher SS - Display Only", "PDSH4816AF"
    )
    assert mfr == "Rheem Manufacturing"
    assert conf < 0.85, "MPN-prefix inference must stay below the auto-approve threshold"

    mfr2, conf2 = resolver.resolve_manufacturer(
        "-- Unbranded --", "WDTS7024RZ Dishwasher SS - Display Only", "WDTS7024RZ"
    )
    assert mfr2 == "Whirlpool Corporation"
    assert conf2 < 0.85, "MPN-prefix inference must stay below the auto-approve threshold"


def test_layer_2_classification_funnel():
    classifier = ProductClassifier()
    # Plumbing
    cp1 = classifier.classify("Simplice Pull-Down Kitchen Faucet in Matte Black")
    assert cp1.department == "Plumbing"
    assert cp1.category_class == "Faucets"
    assert cp1.fine_category == "Kitchen Faucets"

    # Appliances
    cp2 = classifier.classify("PDSH4816AF Dishwasher SS - Built-in")
    assert cp2.department == "Appliances"
    assert cp2.fine_category == "Dishwashers"

    # Tools
    cp3 = classifier.classify('Diablo 1/2"x18" - Sanding Belt 6pc')
    assert cp3.department == "Tools"
    assert cp3.fine_category == "Sanding Belts"


def test_layer_2_classification_does_not_misfire_on_bare_brand_name():
    """A dishwasher-brand keyword alone must not force a Dishwashers classification
    for products that are clearly a different appliance category."""
    classifier = ProductClassifier()

    cp1 = classifier.classify("Whirlpool French Door Refrigerator with Ice Maker")
    assert cp1.fine_category != "Dishwashers"
    assert cp1.fine_category == "Refrigerators"

    cp2 = classifier.classify("Frigidaire 30 in. Freestanding Gas Range with Self-Cleaning Oven")
    assert cp2.fine_category != "Dishwashers"
    assert cp2.fine_category == "Ranges & Ovens"

    # Genuine dishwasher-specific terms must still classify correctly.
    cp3 = classifier.classify("Whirlpool Front Control Built-In Dishwasher, 47 dBA")
    assert cp3.department == "Appliances"
    assert cp3.fine_category == "Dishwashers"


def test_layer_3_knowledge_graph_and_synonyms():
    graph = TaxonomyGraph()
    kitchen_attrs = graph.get_allowed_attributes("Plumbing > Faucets > Kitchen Faucets")
    assert "Finish" in kitchen_attrs
    assert "Flow Rate" in kitchen_attrs

    # Check synonym canonicalization
    assert graph.canonicalize_synonym("SS") == "Stainless Steel"
    assert graph.canonicalize_synonym("MB") == "Matte Black"
    assert graph.canonicalize_synonym("1.8gpm") == "1.8 GPM"


def test_layer_4_source_discovery_and_blocklist():
    discoverer = SourceDiscoverer()
    # Official resolution - trusted table, no network required
    assert discoverer.resolve_manufacturer_domain("Kohler") == "kohler.com"
    assert discoverer.resolve_manufacturer_domain("Frigidaire") == "frigidaire.com"

    # Valid product URL (abstains cleanly when Firecrawl search is not configured)
    url = discoverer.find_product_url("Kohler", "K-596-BL")
    assert url is None or "kohler.com" in url


def test_layer_4_unlisted_manufacturer_never_returns_unverified_guess():
    """Regression test: a manufacturer not in the trusted table must never get a blind
    string-guessed domain back."""
    discoverer = SourceDiscoverer()
    domain = discoverer.resolve_manufacturer_domain("Milwaukee Accessory")
    assert domain != "milwaukeeaccessory.com"


def test_layer_4_find_product_url_returns_none_without_verification(monkeypatch):
    """Regression test: when nothing can be verified (no Firecrawl key configured),
    find_product_url must return None - never a guessed /product/{mpn} URL."""
    discoverer = SourceDiscoverer()
    monkeypatch.setattr(settings, "firecrawl_api_key", None)
    assert discoverer.find_product_url("Kohler", "K-596-BL") is None


def test_layer_4_blocklist_is_case_insensitive(monkeypatch):
    """Regression test for report.md P0-4: mixed/upper-case blocklisted domains must
    still be rejected, not just their lowercase form."""
    discoverer = SourceDiscoverer()
    monkeypatch.setattr(discoverer.profiles, "save", lambda: None)

    # Seed the company profile store directly with mixed-case and upper-case
    # blocklisted domains, simulating what a live Wikidata lookup or a
    # pre-populated cache entry could return before this fix.
    discoverer.profiles.set_domain("MixedCaseBrand", "Amazon.com", "test")
    discoverer.profiles.set_domain("UpperCaseBrand", "AMAZON.COM", "test")
    discoverer.profiles.set_domain("LowerCaseBrand", "amazon.com", "test")

    assert discoverer.find_product_url("MixedCaseBrand", "MPN-1") is None
    assert discoverer.find_product_url("UpperCaseBrand", "MPN-2") is None
    assert discoverer.find_product_url("LowerCaseBrand", "MPN-3") is None


def test_layer_4_freshly_discovered_domain_requires_live_http_check(monkeypatch):
    """Regression test: a dynamically-discovered domain that resolves in DNS but
    fails a live HTTP/TLS check (wrong site, expired/mismatched cert, WAF block)
    must not be cached or returned - DNS resolution alone is not sufficient proof
    of a working domain. This is the exact cache-poisoning class that let
    'trexcompany.com' (DNS-resolves, but serves a certificate that doesn't cover
    its own hostname) get permanently cached for 'Trex Company'."""
    discoverer = SourceDiscoverer()
    monkeypatch.setattr(discoverer, "_resolve_via_wikidata", lambda m: "example-bad-domain.test")
    monkeypatch.setattr(discoverer, "_resolve_via_search_provider", lambda m: None)
    monkeypatch.setattr(discoverer, "_validate_dns_resolution", lambda d: True)
    monkeypatch.setattr(discoverer, "_domain_is_live", lambda d: False)

    result = discoverer.resolve_manufacturer_domain("Some Never Before Seen Manufacturer")

    assert result is None
    assert not discoverer.profiles.has("Some Never Before Seen Manufacturer")


def test_layer_4_freshly_discovered_domain_cached_when_dns_and_live(monkeypatch):
    """A dynamically-discovered domain that passes both DNS resolution and the real
    HTTP liveness check should still be cached and returned as before."""
    discoverer = SourceDiscoverer()
    monkeypatch.setattr(discoverer, "_resolve_via_wikidata", lambda m: "example-good-domain.test")
    monkeypatch.setattr(discoverer, "_resolve_via_search_provider", lambda m: None)
    monkeypatch.setattr(discoverer, "_validate_dns_resolution", lambda d: True)
    monkeypatch.setattr(discoverer, "_domain_is_live", lambda d: True)
    monkeypatch.setattr(discoverer.profiles, "save", lambda: None)

    result = discoverer.resolve_manufacturer_domain("Another Never Before Seen Manufacturer")

    assert result == "example-good-domain.test"
    assert discoverer.profiles.get_domain("Another Never Before Seen Manufacturer") == "example-good-domain.test"


def test_layer_4_manufacturer_name_aliases_resolve_to_trusted_domain():
    """Regression test: known name-variant collisions must resolve through the
    already-trusted table entry instead of each independently running dynamic
    discovery and potentially landing on a different (and possibly broken) domain.
    Grounded in confirmed live incidents: 'Satco Products'/'Satco Prod Inc'/'Sat
    Prod' were each found cached against a different broken Satco domain instead of
    the trusted satco.com; 'Phillips Lighting' (a misspelling of 'Philips
    Lighting') was cached against an unrelated small lighting retailer instead of
    Signify's lighting.philips.com."""
    discoverer = SourceDiscoverer()
    assert discoverer.resolve_manufacturer_domain("Satco Products") == "satco.com"
    assert discoverer.resolve_manufacturer_domain("Satco Prod Inc") == "satco.com"
    assert discoverer.resolve_manufacturer_domain("Sat Prod") == "satco.com"
    assert discoverer.resolve_manufacturer_domain("Phillips Lighting") == "lighting.philips.com"
    assert discoverer.resolve_manufacturer_domain("Festool USA") == "festoolusa.com"


def test_layer_4_company_profile_store_creation_alias_lookup_and_persistence(tmp_path):
    """CompanyProfileStore is the single consolidated record of what L4 knows about
    a manufacturer: creation, alias resolution to the same profile, and a disk
    round-trip (a fresh store instance pointed at the same cache file sees what a
    prior instance wrote)."""
    from unihap.layers.l4_discovery.company_profile import CompanyProfileStore

    cache_file = tmp_path / "company_profiles.json"
    store = CompanyProfileStore(
        cache_file=cache_file,
        trusted_domains={"Kohler": "kohler.com"},
        name_aliases={"Kohler Co": "Kohler"},
    )

    assert store.get_domain("Kohler") == "kohler.com"
    assert store.get_domain("Kohler Co") == "kohler.com"
    assert store.has("Kohler") and store.has("Kohler Co")
    assert not store.has("Never Seen Manufacturer")

    profile = store.set_domain("Acme Corp", "acme.com", method="wikidata")
    assert profile.canonical_name == "Acme Corp"
    assert profile.verification_method == "wikidata"
    assert profile.verified_at is not None

    # A fresh store instance pointed at the same file picks up what was persisted.
    reloaded = CompanyProfileStore(cache_file=cache_file, trusted_domains={}, name_aliases={})
    assert reloaded.get_domain("Acme Corp") == "acme.com"
    assert reloaded.get("Acme Corp").verification_method == "wikidata"


def test_layer_4_company_profile_url_pattern_extraction_and_guessing():
    """A learned URL pattern is inferred from one verified product URL by locating
    the MPN in the path and dropping the trailing product-slug segment, then can be
    re-instantiated with a different MPN to build (unverified) candidate URLs."""
    from unihap.layers.l4_discovery.company_profile import build_url_from_pattern, extract_url_pattern

    assert (
        extract_url_pattern("kohler.com", "https://www.kohler.com/product/K-596-CP/kitchen-sink-faucet", "K-596-CP")
        == "/product/{mpn}"
    )
    # Wrong domain - not this company's URL, no pattern inferred.
    assert extract_url_pattern("kohler.com", "https://otherbrand.com/product/K-596-CP", "K-596-CP") is None
    # MPN doesn't appear anywhere in the path (e.g. an internal SKU-based URL).
    assert extract_url_pattern("kohler.com", "https://www.kohler.com/catalog/faucets", "K-596-CP") is None

    assert build_url_from_pattern("kohler.com", "/product/{mpn}", "K-999-XY") == [
        "https://kohler.com/product/K-999-XY",
        "https://www.kohler.com/product/K-999-XY",
    ]
    assert build_url_from_pattern("kohler.com", None, "K-999-XY") == []
    assert build_url_from_pattern("kohler.com", "/product/{mpn}", None) == []


def test_layer_4_second_row_same_or_aliased_manufacturer_skips_domain_discovery(monkeypatch):
    """Verification scenario from the task: the first row for a new manufacturer
    runs full discovery and creates a profile; a second row for the same
    manufacturer (or a known alias) must skip Wikidata/Firecrawl domain discovery
    entirely by hitting the profile store instead."""
    discoverer = SourceDiscoverer()
    monkeypatch.setattr(discoverer.profiles, "save", lambda: None)

    calls = {"wikidata": 0, "firecrawl": 0}

    def fake_wikidata(m):
        calls["wikidata"] += 1
        return "example-newco.test"

    def fake_firecrawl(m):
        calls["firecrawl"] += 1
        return None

    monkeypatch.setattr(discoverer, "_resolve_via_wikidata", fake_wikidata)
    monkeypatch.setattr(discoverer, "_resolve_via_search_provider", fake_firecrawl)
    monkeypatch.setattr(discoverer, "_validate_dns_resolution", lambda d: True)
    monkeypatch.setattr(discoverer, "_domain_is_live", lambda d: True)

    domain1 = discoverer.resolve_manufacturer_domain("New Co")
    assert domain1 == "example-newco.test"
    assert calls["wikidata"] == 1
    assert discoverer.profiles.get("New Co").verification_method == "wikidata"

    domain2 = discoverer.resolve_manufacturer_domain("New Co")
    assert domain2 == "example-newco.test"
    assert calls["wikidata"] == 1
    assert calls["firecrawl"] == 0

    # A known trusted-table alias must also skip discovery entirely (no network
    # resolution call at all, not even a cache-hit "attempt").
    alias_calls = {"wikidata": 0}

    def fake_wikidata_for_alias(m):
        alias_calls["wikidata"] += 1
        return "example-wrong.test"

    monkeypatch.setattr(discoverer, "_resolve_via_wikidata", fake_wikidata_for_alias)
    assert discoverer.resolve_manufacturer_domain("Satco Products") == "satco.com"
    assert alias_calls["wikidata"] == 0


def test_layer_4_find_product_url_uses_learned_pattern_for_new_product(monkeypatch):
    """A second, different product from an already-known company must get its own
    correctly-verified URL from the learned pattern - the guess is re-instantiated
    per-MPN, not the old product's URL reused verbatim."""
    discoverer = SourceDiscoverer()
    monkeypatch.setattr(discoverer.profiles, "save", lambda: None)
    monkeypatch.setattr(discoverer, "resolve_manufacturer_domain", lambda m: "kohler.com")

    discoverer.profiles.record_url_pattern(
        "Kohler", "kohler.com", "https://www.kohler.com/product/K-596-CP/kitchen-sink-faucet", "K-596-CP"
    )

    live_urls = {"https://www.kohler.com/product/K-777-ZZ"}
    monkeypatch.setattr(discoverer, "_url_is_live", lambda url, **kwargs: url in live_urls)

    assert discoverer.find_product_url("Kohler", "K-777-ZZ") == "https://www.kohler.com/product/K-777-ZZ"


def test_layer_4_find_product_url_falls_back_when_pattern_guess_not_live(monkeypatch):
    """If the pattern-based guess doesn't verify live, find_product_url must not
    return it - never trust a candidate just because it came from a learned
    pattern. Here it falls through to abstaining (no Firecrawl key configured),
    proving the guess alone was not enough."""
    discoverer = SourceDiscoverer()
    monkeypatch.setattr(discoverer.profiles, "save", lambda: None)
    monkeypatch.setattr(discoverer, "resolve_manufacturer_domain", lambda m: "kohler.com")
    monkeypatch.setattr(settings, "firecrawl_api_key", None)

    discoverer.profiles.record_url_pattern(
        "Kohler", "kohler.com", "https://www.kohler.com/product/K-596-CP/kitchen-sink-faucet", "K-596-CP"
    )
    monkeypatch.setattr(discoverer, "_url_is_live", lambda url, **kwargs: False)

    assert discoverer.find_product_url("Kohler", "K-999-XY") is None


@pytest.mark.real_network
def test_layer_4_hostname_mismatch_not_tolerated_by_ssl_retry():
    """Regression test: the SSL-verify-then-retry-without-verify fallback added to
    `_url_is_live` must not swallow a certificate hostname mismatch. A mismatch means
    the server answering at this domain isn't configured to serve it at all - the
    exact signal that caught the real 'Trex Company' -> trexcompany.com
    cache-poisoning incident (DNS resolves, but the cert covers an unrelated
    hostname). Retrying without verification would silently mark that domain "live"
    again based on whatever unrelated content it happens to serve, defeating the
    liveness check's purpose. An ordinary certificate problem on the real host
    (e.g. simply expired) must still be tolerated by the retry, matching the
    media.satco.com case this fallback was added for."""
    discoverer = SourceDiscoverer()
    assert discoverer._url_is_live("https://wrong.host.badssl.com/") is False
    assert discoverer._url_is_live("https://expired.badssl.com/") is True


@pytest.mark.real_network
@pytest.mark.asyncio
async def test_layer_5_scrape_fails_closed_on_unreachable_source():
    """Regression test for report.md P0-2: a scrape failure (unreachable domain, DNS
    failure, non-200 response, timeout) must return None - never a fabricated spec
    sheet - and must never be written to the cache, so a temporarily-unreachable page
    is retried next run instead of returning stale fake content forever."""
    scraper = DocumentScraper()
    unreachable_url = "https://this-domain-absolutely-does-not-exist-xyz123.invalid/spec"

    md = await scraper.scrape_page_to_markdown(unreachable_url)
    assert md is None

    cache_path = scraper._url_to_cache_path(unreachable_url)
    assert not cache_path.exists(), "a failed scrape must never be written to the cache"

    vlm_res = scraper.process_scanned_image_vlm("sample_nameplate.jpg")
    assert vlm_res["vlm_status"] == "inspected"


def test_layer_6_constrained_rag_and_abstain():
    extractor = AttributeExtractor()
    sample_md = "**Finish**: Matte Black\n**Flow Rate**: 1.8 GPM"
    attrs = extractor.extract_attributes(
        markdown_text=sample_md,
        source_url="https://www.kohler.com/product/K-596-BL",
        classpath="Plumbing > Faucets > Kitchen Faucets",
    )
    # Grounded values must have provenance
    assert attrs["Finish"].in_lov is True
    assert attrs["Finish"].normalized_value == "Matte Black"
    assert attrs["Finish"].provenance is not None

    # Missing values must ABSTAIN (zero ungrounded facts)
    assert attrs["Spout Reach"].status == StatusTag.ABSTAINED
    assert attrs["Spout Reach"].normalized_value is None


def test_layer_7_normalization():
    normalizer = AttributeNormalizer()
    assert normalizer.normalize_string("1/2 inch pipe 1.8 gpm") == "0.5 in pipe 1.8 GPM"
    assert normalizer.normalize_string('1-1/4" fitting 60 psi') == "1.25 in fitting 60 PSI"
    assert normalizer.normalize_string("41 dba sound") == "41 dBA sound"


def test_layer_8_description_synthesis():
    synthesizer = DescriptionSynthesizer()
    cp = Classpath(department="Plumbing", category_class="Faucets", fine_category="Kitchen Faucets")
    attrs = {
        "Finish": AttributeValue(attribute_name="Finish", normalized_value="Matte Black", in_lov=True),
        "Flow Rate": AttributeValue(attribute_name="Flow Rate", normalized_value="1.8 GPM", in_lov=True),
    }
    desc_set = synthesizer.synthesize("Kohler", "K-596-BL", cp, attrs)
    assert len(desc_set.invoice_caps) <= 40
    assert desc_set.invoice_caps.isupper()
    assert len(desc_set.mobile) <= 80
    assert "Kohler" in desc_set.short_title
    assert len(desc_set.retail_bullet_points) >= 3


def test_layer_9_validation_and_scoring():
    validator = QualityValidator()
    prov = ProvenanceSpan(source_url="https://kohler.com", exact_text_span="Finish: Matte Black")
    rec = EnrichedProductRecord(
        row_id="1",
        mpn="K-596",
        canonical_manufacturer="Kohler",
        manufacturer_confidence=0.98,
        classification=Classpath(
            department="Plumbing", category_class="Faucets", fine_category="Kitchen Faucets", confidence=0.95
        ),
        descriptions=ProductDescriptionSet(invoice_caps="KOHLER K-596 KITCHEN FAUCET"),
        attributes={
            "Finish": AttributeValue(
                attribute_name="Finish", normalized_value="Matte Black", in_lov=True, provenance=prov
            )
        },
    )
    scored = validator.validate_and_score(rec)
    assert scored.overall_confidence > 0.85
    assert scored.overall_status == StatusTag.AUTO_APPROVED
    assert scored.overall_status in [StatusTag.AUTO_APPROVED, StatusTag.NEEDS_REVIEW]


def test_layer_10_hitl_review_queue():
    queue = ReviewQueueManager()
    rec = EnrichedProductRecord(
        row_id="ROW_100", mpn="TEST_MPN", canonical_manufacturer="Unknown", overall_status=StatusTag.NEEDS_REVIEW
    )
    queue.add_to_queue(rec)
    assert len(queue.queue) == 1

    corrected = queue.apply_human_correction("ROW_100", {"Finish": "Chrome"})
    assert corrected is not None
    assert corrected.overall_status == StatusTag.AUTO_APPROVED
    assert "Human correction" in corrected.audit_trail[-1]


def test_layer_11_digital_assets_empty_domain_returns_nothing():
    assets = DigitalAssetManager().retrieve_verified_assets(None, "K-596-BL")
    assert assets == {"images": [], "pdfs": []}


def test_layer_11_digital_assets_returns_empty_without_verification(monkeypatch):
    """Regression test: without a Firecrawl key (or a verified match), retrieve_verified_assets
    must return empty lists - never guessed filenames like {mpn}_hero.jpg."""
    monkeypatch.setattr(settings, "firecrawl_api_key", None)
    assets = DigitalAssetManager().retrieve_verified_assets("kohler.com", "K-596-BL")
    assert assets == {"images": [], "pdfs": []}


def test_layer_12_benchmark_evaluator():
    evaluator = BenchmarkEvaluator()
    rec = EnrichedProductRecord(
        row_id="1",
        mpn="K-596",
        canonical_manufacturer="Kohler",
        overall_status=StatusTag.AUTO_APPROVED,
        overall_confidence=0.95,
        lov_conformance_pct=100.0,
        provenance_coverage_pct=100.0,
    )
    metrics = evaluator.evaluate_batch([rec])
    assert metrics["total_records"] == 1
    assert metrics["auto_approved_rate_pct"] == 100.0
    assert metrics["avg_lov_conformance_pct"] == 100.0


def test_layer_12_evaluator_blank_ground_truth_manufacturer_is_not_a_match(tmp_path):
    """Regression test for report.md P1-5: `"" in anything` is always True in Python,
    so a blank ground-truth manufacturer field must never silently count as a
    manufacturer match regardless of what the pipeline resolved."""
    evaluator = BenchmarkEvaluator()
    gt_csv = tmp_path / "ground_truth.csv"
    gt_csv.write_text(
        "Mfg_Part_Num,MANUFACTURER_NAME,Dept,Class,Fine\nTEST-MPN-1,,,,\n",
        encoding="utf-8",
    )

    rec = EnrichedProductRecord(
        row_id="1",
        mpn="TEST-MPN-1",
        canonical_manufacturer="Kohler",
        overall_status=StatusTag.AUTO_APPROVED,
        overall_confidence=0.95,
    )
    report = evaluator.evaluate_against_ground_truth([rec], gt_csv)
    assert report["matched_evaluated_rows"] == 1
    assert report["manufacturer_accuracy_pct"] == 0.0
