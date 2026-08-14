"""
==============================================================================
FILE: tests/test_schema_org.py
PURPOSE:
    Tests SchemaOrgExporter W3C-compliant Schema.org Product JSON-LD generation,
    PropertyValue array structures, and batch @graph exports.
==============================================================================
"""

import json

from unihap.core.models import (
    AttributeValue,
    Classpath,
    EnrichedProductRecord,
    ProductDescriptionSet,
    ProvenanceSpan,
    StatusTag,
)
from unihap.core.schema_org import SchemaOrgExporter


def test_schema_org_product_jsonld_structure():
    prov = ProvenanceSpan(
        source_url="https://www.frigidaire.com/product/PDSH4816AF",
        exact_text_span="Voltage Rating: 120 V",
        retrieval_method="constrained_rag",
        confidence_score=0.98,
    )
    attr_val = AttributeValue(
        attribute_name="Voltage Rating",
        raw_value="120 V",
        normalized_value="120 V",
        uom="V",
        in_lov=True,
        provenance=prov,
        status=StatusTag.AUTO_APPROVED,
        confidence=0.98,
    )
    rec = EnrichedProductRecord(
        row_id="ROW_1",
        mpn="PDSH4816AF",
        canonical_manufacturer="Frigidaire",
        canonical_brand="Frigidaire",
        classification=Classpath(
            department="Appliances",
            category_class="Large Appliances",
            fine_category="Dishwashers",
            confidence=0.95,
        ),
        spec_source_url="https://www.frigidaire.com/product/PDSH4816AF",
        verified_image_urls=["https://www.frigidaire.com/assets/PDSH4816AF_hero.jpg"],
        descriptions=ProductDescriptionSet(
            invoice_caps="FRIGIDAI PDSH4816AF DISHWASHERS",
            mobile="Frigidaire PDSH4816AF Dishwashers",
            short_title="Frigidaire PDSH4816AF Dishwashers",
            long_desc="Detailed description of dishwasher.",
        ),
        attributes={"Voltage Rating": attr_val},
        overall_confidence=0.95,
        overall_status=StatusTag.AUTO_APPROVED,
    )

    jsonld_dict = SchemaOrgExporter.to_jsonld_dict(rec)

    assert jsonld_dict["@context"] == "https://schema.org/"
    assert jsonld_dict["@type"] == "Product"
    assert jsonld_dict["mpn"] == "PDSH4816AF"
    assert jsonld_dict["manufacturer"]["name"] == "Frigidaire"
    assert jsonld_dict["brand"]["name"] == "Frigidaire"
    assert jsonld_dict["category"] == "Appliances > Large Appliances > Dishwashers"
    assert len(jsonld_dict["additionalProperty"]) == 1
    assert jsonld_dict["additionalProperty"][0]["name"] == "Voltage Rating"
    assert jsonld_dict["additionalProperty"][0]["value"] == "120 V"
    assert jsonld_dict["additionalProperty"][0]["unitText"] == "V"
    assert jsonld_dict["offers"]["@type"] == "Offer"


def test_schema_org_batch_graph_export():
    rec = EnrichedProductRecord(
        row_id="ROW_2",
        mpn="DCB518",
        canonical_manufacturer="Freud",
        descriptions=ProductDescriptionSet(invoice_caps="FREUD DCB518 SANDING BELT"),
    )
    batch_json = SchemaOrgExporter.export_batch_jsonld([rec])
    parsed = json.loads(batch_json)

    assert parsed["@context"] == "https://schema.org/"
    assert "@graph" in parsed
    assert len(parsed["@graph"]) == 1
    assert parsed["@graph"][0]["mpn"] == "DCB518"
