"""
==============================================================================
FILE: tests/test_syndication.py
PURPOSE:
    Tests ChannelSyndicator for Amazon A9, Quick-Commerce, B2B Industrial,
    and Shopify D2C marketplace payload generation.
==============================================================================
"""

from unihap.core.models import (
    AttributeValue,
    Classpath,
    EnrichedProductRecord,
    ProductDescriptionSet,
    ProvenanceSpan,
    StatusTag,
)
from unihap.core.syndication import ChannelSyndicator


def _sample_product_record() -> EnrichedProductRecord:
    prov = ProvenanceSpan(
        source_url="https://www.diablotools.com/product/DCB518ASTS06G",
        exact_text_span="Material: Ceramic Alumina",
    )
    attr_mat = AttributeValue(
        attribute_name="Material",
        raw_value="Ceramic Alumina",
        normalized_value="Ceramic Alumina",
        in_lov=True,
        provenance=prov,
        status=StatusTag.AUTO_APPROVED,
    )
    return EnrichedProductRecord(
        row_id="ROW_1",
        mpn="DCB518ASTS06G",
        canonical_manufacturer="Freud",
        canonical_brand="Diablo",
        classification=Classpath(
            department="Tools",
            category_class="Abrasives & Sanding",
            fine_category="Sanding Belts",
        ),
        spec_source_url="https://www.diablotools.com/product/DCB518ASTS06G",
        verified_image_urls=["https://www.diablotools.com/assets/DCB518_hero.jpg"],
        spec_sheet_pdf_urls=["https://www.diablotools.com/specs/DCB518_spec.pdf"],
        descriptions=ProductDescriptionSet(
            invoice_caps="DIABLO DCB518 SANDING BELT 6PK",
            mobile="Diablo DCB518 Sanding Belt 6pk",
            short_title="Diablo DCB518 Sanding Belt 6-Pack",
            long_desc="High performance ceramic alumina sanding belt designed for heavy stock removal.",
        ),
        attributes={"Material": attr_mat},
        overall_confidence=0.96,
        overall_status=StatusTag.AUTO_APPROVED,
    )


def test_amazon_syndication_payload():
    rec = _sample_product_record()
    amz = ChannelSyndicator.to_amazon_payload(rec)

    assert amz["channel"] == "Amazon Marketplace"
    assert amz["external_product_id"] == "DCB518ASTS06G"
    assert len(amz["bullet_points"]) == 5
    assert "Material" in amz["technical_specifications"]
    assert "Diablo" in amz["brand_name"]


def test_quick_commerce_syndication_payload():
    rec = _sample_product_record()
    qc = ChannelSyndicator.to_quick_commerce_payload(rec)

    assert "Quick Commerce" in qc["channel"]
    assert len(qc["display_title"]) <= 60
    assert len(qc["key_highlights"]) >= 3
    assert qc["delivery_sla_tier"] == "10-15 Minutes Instant Delivery"


def test_b2b_industrial_syndication_payload():
    rec = _sample_product_record()
    b2b = ChannelSyndicator.to_b2b_industrial_payload(rec)

    assert "B2B Industrial Supply" in b2b["channel"]
    assert len(b2b["technical_attribute_triplets"]) == 1
    assert b2b["cad_drawing_url"] == "https://www.diablotools.com/specs/DCB518_spec.pdf"


def test_b2b_industrial_payload_does_not_fabricate_unspsc_or_compliance_claims():
    """Regression test for report.md P1-D: the UNSPSC code and compliance/certification
    list were previously hardcoded identically for every SKU regardless of actual
    category (e.g. a sanding belt reported as "Energy Star Certified"), which is a
    fabricated regulatory claim with no source anywhere upstream. Neither field is
    verified today, so both must report "unknown" rather than assert a fixed value."""
    rec = _sample_product_record()
    b2b = ChannelSyndicator.to_b2b_industrial_payload(rec)

    assert b2b["unspsc_code"] is None
    assert b2b["compliance_standards"] == []


def test_b2b_industrial_payload_does_not_fabricate_cad_or_sds_urls():
    """Regression test: cad_drawing_url/sds_sheet_url used to fall back to a guessed
    '{domain}/cad_drawing.pdf'-style URL whenever no verified PDF asset was found - the
    same class of bug as the milwaukeeaccessory.com domain fabrication. With no verified
    spec_sheet_pdf_urls entry, both must report None rather than a constructed URL."""
    rec = _sample_product_record()
    rec.spec_sheet_pdf_urls = []
    b2b = ChannelSyndicator.to_b2b_industrial_payload(rec)

    assert b2b["cad_drawing_url"] is None
    assert b2b["sds_sheet_url"] is None


def test_d2c_shopify_syndication_payload():
    rec = _sample_product_record()
    d2c = ChannelSyndicator.to_d2c_shopify_payload(rec)

    assert "D2C Brand Store" in d2c["channel"]
    assert len(d2c["seo_title"]) <= 60
    assert len(d2c["seo_meta_description"]) <= 160
    assert '<div class="unihap-product-container">' in d2c["body_html"]
    assert d2c["schema_org_jsonld"]["@type"] == "Product"


# --- P0-D regression: unescaped HTML injection into Shopify body_html -----------------------
#
# report.md P0-D: attribute values (which can originate from unverified supplier CSV data via
# L6's raw-attribute fallback) were spliced directly into `body_html` with zero escaping,
# confirmed live with a <script> payload landing verbatim in the generated HTML - a stored-XSS
# shape if `body_html` is ever published to a live Shopify/BigCommerce storefront.


def test_d2c_shopify_body_html_escapes_malicious_attribute_value():
    rec = _sample_product_record()
    payload = "<script>alert(document.cookie)</script>"
    rec.attributes["Material"].normalized_value = payload

    d2c = ChannelSyndicator.to_d2c_shopify_payload(rec)

    assert payload not in d2c["body_html"]
    assert "&lt;script&gt;alert(document.cookie)&lt;/script&gt;" in d2c["body_html"]


def test_d2c_shopify_body_html_escapes_malicious_brand_and_mpn():
    rec = _sample_product_record()
    rec.canonical_brand = None
    rec.canonical_manufacturer = '"><img src=x onerror=alert(1)>'
    rec.mpn = "MPN-<b>bold</b>"
    # Force the fallback title/description branches (not the synthesized short_title/long_desc)
    # so the raw brand/mpn values are the ones interpolated into the HTML.
    rec.descriptions.short_title = ""
    rec.descriptions.long_desc = ""

    d2c = ChannelSyndicator.to_d2c_shopify_payload(rec)

    assert '"><img src=x onerror=alert(1)>' not in d2c["body_html"]
    assert "<b>bold</b>" not in d2c["body_html"]
    assert "&lt;img src=x onerror=alert(1)&gt;" in d2c["body_html"]
    assert "MPN-&lt;b&gt;bold&lt;/b&gt;" in d2c["body_html"]


def test_d2c_shopify_body_html_escapes_malicious_synthesized_descriptions():
    rec = _sample_product_record()
    rec.descriptions.short_title = "<img src=x onerror=alert(1)>"
    rec.descriptions.long_desc = "Great product <script>steal()</script> for your home."

    d2c = ChannelSyndicator.to_d2c_shopify_payload(rec)

    assert "<img src=x onerror=alert(1)>" not in d2c["body_html"]
    assert "<script>steal()</script>" not in d2c["body_html"]
    assert "&lt;img src=x onerror=alert(1)&gt;" in d2c["body_html"]
    assert "&lt;script&gt;steal()&lt;/script&gt;" in d2c["body_html"]


def test_bundle_all_channels():
    rec = _sample_product_record()
    bundled = ChannelSyndicator.to_all_channels(rec)

    assert "amazon" in bundled
    assert "quick_commerce" in bundled
    assert "b2b_industrial" in bundled
    assert "d2c_shopify" in bundled
