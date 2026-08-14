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
    assert b2b["unspsc_code"] == "52141500"
    assert len(b2b["technical_attribute_triplets"]) == 1
    assert b2b["cad_drawing_url"] == "https://www.diablotools.com/specs/DCB518_spec.pdf"


def test_d2c_shopify_syndication_payload():
    rec = _sample_product_record()
    d2c = ChannelSyndicator.to_d2c_shopify_payload(rec)

    assert "D2C Brand Store" in d2c["channel"]
    assert len(d2c["seo_title"]) <= 60
    assert len(d2c["seo_meta_description"]) <= 160
    assert '<div class="unihap-product-container">' in d2c["body_html"]
    assert d2c["schema_org_jsonld"]["@type"] == "Product"


def test_bundle_all_channels():
    rec = _sample_product_record()
    bundled = ChannelSyndicator.to_all_channels(rec)

    assert "amazon" in bundled
    assert "quick_commerce" in bundled
    assert "b2b_industrial" in bundled
    assert "d2c_shopify" in bundled
