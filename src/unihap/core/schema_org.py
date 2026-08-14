"""
==============================================================================
FILE: src/unihap/core/schema_org.py
MODULE: Schema.org Standard JSON-LD Exporter
PURPOSE:
    Transforms EnrichedProductRecord objects into W3C-compliant Schema.org Product
    JSON-LD structured data. Complies with Google Merchant Center, B2B marketplaces,
    and enterprise PIM syndication standards.

CLASSES:
    - SchemaOrgExporter: Generates Product JSON-LD dictionaries and strings.
==============================================================================
"""

import json
from typing import Any, Dict, List

from unihap.core.models import EnrichedProductRecord


class SchemaOrgExporter:
    """Exports enriched catalog records to W3C-compliant Schema.org Product JSON-LD."""

    @staticmethod
    def to_jsonld_dict(record: EnrichedProductRecord) -> Dict[str, Any]:
        """Converts an EnrichedProductRecord into a Schema.org Product dictionary."""
        product_dict: Dict[str, Any] = {
            "@context": "https://schema.org/",
            "@type": "Product",
            "name": (record.descriptions.short_title if record.descriptions else record.mpn),
            "mpn": record.mpn,
            "sku": record.row_id,
            "description": (record.descriptions.long_desc if record.descriptions else record.raw_description),
        }

        # Manufacturer and Brand
        if record.canonical_manufacturer:
            product_dict["manufacturer"] = {
                "@type": "Organization",
                "name": record.canonical_manufacturer,
            }
        if record.canonical_brand:
            product_dict["brand"] = {
                "@type": "Brand",
                "name": record.canonical_brand,
            }
        elif record.canonical_manufacturer:
            product_dict["brand"] = {
                "@type": "Brand",
                "name": record.canonical_manufacturer,
            }

        # Category and Classpath
        if record.classification:
            product_dict["category"] = record.classification.full_path
            product_dict["disambiguatingDescription"] = (
                f"Dept: {record.classification.department} | "
                f"Class: {record.classification.category_class} | "
                f"Fine: {record.classification.fine_category}"
            )

        # URLs and Digital Assets
        if record.spec_source_url:
            product_dict["url"] = record.spec_source_url
        if record.verified_image_urls:
            product_dict["image"] = record.verified_image_urls

        # Structured Attribute Specifications (additionalProperty -> PropertyValue)
        additional_properties: List[Dict[str, Any]] = []
        for attr_name, attr_val in record.attributes.items():
            if attr_val.normalized_value:
                prop: Dict[str, Any] = {
                    "@type": "PropertyValue",
                    "name": attr_name,
                    "value": attr_val.normalized_value,
                }
                if attr_val.uom:
                    prop["unitText"] = attr_val.uom
                if attr_val.provenance and attr_val.provenance.source_url:
                    prop["url"] = attr_val.provenance.source_url
                additional_properties.append(prop)

        if additional_properties:
            product_dict["additionalProperty"] = additional_properties

        # Standard B2B Commercial Offer Skeleton
        product_dict["offers"] = {
            "@type": "Offer",
            "priceCurrency": "USD",
            "availability": "https://schema.org/InStock",
            "itemCondition": "https://schema.org/NewCondition",
        }

        return product_dict

    @classmethod
    def to_jsonld_string(cls, record: EnrichedProductRecord, indent: int = 2) -> str:
        """Converts an EnrichedProductRecord into a formatted JSON-LD string."""
        return json.dumps(cls.to_jsonld_dict(record), indent=indent, ensure_ascii=False)

    @classmethod
    def export_batch_jsonld(cls, records: List[EnrichedProductRecord], indent: int = 2) -> str:
        """Exports a list of records as a JSON-LD @graph array."""
        graph_dict = {
            "@context": "https://schema.org/",
            "@graph": [cls.to_jsonld_dict(r) for r in records],
        }
        return json.dumps(graph_dict, indent=indent, ensure_ascii=False)
