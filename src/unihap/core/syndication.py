"""
==============================================================================
FILE: src/unihap/core/syndication.py
MODULE: Omnichannel Content Syndication Engine (Unilog CXISSim2 Synergy)
PURPOSE:
    Adapts 12-layer enriched master product records into channel-specific
    e-commerce payloads for multi-channel publishing:
      1. Amazon Marketplace (A9 SEO: 5 Bullet Points, Technical Spec Table, Backend Search Terms).
      2. Quick Commerce (Blinkit / Swiggy Instamart / Zepto: Compact Title <=60 chars, Pack Size, Badges).
      3. B2B Industrial Supply (Grainger / Ferguson / Fastenal: 252-Col Triplets, UNSPSC, CAD/SDS PDFs).
      4. D2C Brand Store (Shopify / BigCommerce: SEO Meta, Rich HTML Narrative, Schema.org JSON-LD).
==============================================================================
"""

import html
from typing import Any, Dict, List

from unihap.core.models import EnrichedProductRecord
from unihap.core.schema_org import SchemaOrgExporter


class ChannelSyndicator:
    """Adapts canonical enriched catalog data into marketplace-specific publishing payloads."""

    @staticmethod
    def to_amazon_payload(record: EnrichedProductRecord) -> Dict[str, Any]:
        """
        Generates Amazon A9 search-optimized product listing package:
        - Product Title (Brand + Series + Category + Key Attribute + MPN, <=200 chars).
        - 5 Structured Key Feature Bullet Points (150-250 chars with ALL-CAPS leading headers).
        - Technical Details Key-Value Table.
        - Backend Search Terms / Keywords.
        """
        brand = record.canonical_brand or record.canonical_manufacturer or "Commercial"
        fine_cat = record.classification.fine_category if record.classification else "Product"
        mpn = record.mpn

        # Amazon Title
        amazon_title = f"{brand} {mpn} {fine_cat}"
        if record.descriptions.short_title:
            amazon_title = record.descriptions.short_title[:190]

        # 5 A9 Key Feature Bullets
        bullets: List[str] = []

        # Bullet 1: Core Performance & Series
        bullets.append(
            f"PROFESSIONAL PERFORMANCE: Engineered by {brand}, the {mpn} delivers industry-grade reliability for demanding residential and commercial installations."
        )

        # Bullet 2: Material & Build Quality
        mat_attr = record.attributes.get("Material") or record.attributes.get("Finish")
        if mat_attr and mat_attr.normalized_value:
            bullets.append(
                f"PREMIUM {mat_attr.attribute_name.upper()}: Features high-durability {mat_attr.normalized_value} construction engineered to withstand daily heavy-duty use and corrosion."
            )
        else:
            bullets.append(
                "ROBUST CONSTRUCTION: Built with precision-grade industrial materials ensuring extended service life and zero-maintenance durability."
            )

        # Bullet 3: Technical Specifications & Power / Rating
        tech_attrs = [
            f"{k}: {v.normalized_value}"
            for k, v in record.attributes.items()
            if v.normalized_value and k not in ("Material", "Finish")
        ]
        if tech_attrs:
            specs_summary = " • ".join(tech_attrs[:3])
            bullets.append(
                f"TECHNICAL SPECIFICATIONS: Rated at {specs_summary}; thoroughly factory-tested for 100% operational precision."
            )
        else:
            bullets.append(
                "VERIFIED SPECIFICATIONS: Calibrated to manufacturer standards with verified provenance and full compliance testing."
            )

        # Bullet 4: Easy Installation & Compatibility
        bullets.append(
            f"SEAMLESS COMPATIBILITY: Direct OEM replacement for standard {fine_cat} applications; includes standardized mounting hardware and clear technical guidelines."
        )

        # Bullet 5: Warranty & Manufacturer Support
        bullets.append(
            f"MANUFACTURER BACKED: Supported by official {brand} warranty protection and dedicated customer technical service."
        )

        # Technical Details Table
        tech_table = {k: v.normalized_value for k, v in record.attributes.items() if v.normalized_value}
        tech_table["Manufacturer Part Number (MPN)"] = record.mpn
        tech_table["Brand"] = brand
        tech_table["Department"] = record.classification.department if record.classification else "General"

        # Backend Search Terms
        search_terms = f"{brand} {mpn} {fine_cat} replacement OEM industrial heavy duty {record.classification.category_class if record.classification else ''}"

        return {
            "channel": "Amazon Marketplace",
            "item_sku": record.row_id,
            "external_product_id": record.mpn,
            "external_product_id_type": "MPN",
            "item_name": amazon_title,
            "brand_name": brand,
            "bullet_points": bullets[:5],
            "technical_specifications": tech_table,
            "generic_keywords": search_terms,
            "main_image_url": record.verified_image_urls[0] if record.verified_image_urls else None,
        }

    @staticmethod
    def to_quick_commerce_payload(record: EnrichedProductRecord) -> Dict[str, Any]:
        """
        Generates Quick Commerce (Blinkit / Swiggy Instamart / Zepto) ultra-fast mobile payload:
        - Compact Title (<=60 chars).
        - Net Quantity / Pack Size badge.
        - Instant Delivery Highlights.
        - Storage & Safety tags.
        """
        brand = record.canonical_brand or record.canonical_manufacturer or "Brand"
        fine_cat = record.classification.fine_category if record.classification else "Item"
        compact_title = f"{brand} {record.mpn} {fine_cat}"[:60]

        # Determine pack size / net quantity
        pack_size = "1 unit"
        for attr_k, attr_v in record.attributes.items():
            if attr_v.normalized_value and (
                "pack" in attr_k.lower()
                or "piece" in attr_k.lower()
                or "count" in attr_k.lower()
                or "quantity" in attr_k.lower()
            ):
                pack_size = attr_v.normalized_value
                break

        highlights = [
            f"Original {brand} authentic item",
            f"Model: {record.mpn}",
            f"Category: {fine_cat}",
        ]
        if record.attributes:
            first_attr = next(
                (f"{k}: {v.normalized_value}" for k, v in record.attributes.items() if v.normalized_value), None
            )
            if first_attr:
                highlights.append(first_attr)

        return {
            "channel": "Quick Commerce (Blinkit / Swiggy Instamart / Zepto)",
            "sku_id": record.row_id,
            "mpn": record.mpn,
            "display_title": compact_title,
            "brand": brand,
            "pack_size_badge": pack_size,
            "key_highlights": highlights,
            "delivery_sla_tier": "10-15 Minutes Instant Delivery",
            "shelf_life_or_storage": "Store in a clean, dry location. Follow OEM installation guidelines.",
            "thumbnail_url": record.verified_image_urls[0] if record.verified_image_urls else None,
        }

    @staticmethod
    def to_b2b_industrial_payload(record: EnrichedProductRecord) -> Dict[str, Any]:
        """
        Generates B2B Industrial Supply (Grainger / Ferguson / Fastenal / Home Depot Pro) payload:
        - UNSPSC & GTIN Codes.
        - 252-Column Technical Attributes Triplet format.
        - CAD Drawings & SDS PDF Manual Links.
        - Standards & Compliance (ADA, Energy Star, UL).
        """
        brand = record.canonical_brand or record.canonical_manufacturer or "Industrial Supplier"
        triplets = []
        for k, v in record.attributes.items():
            if v.normalized_value:
                triplets.append(
                    {
                        "attribute_name": k,
                        "normalized_value": v.normalized_value,
                        "uom": v.uom or "N/A",
                        "in_lov": v.in_lov,
                    }
                )

        return {
            "channel": "B2B Industrial Supply (Grainger / Ferguson / Fastenal)",
            "supplier_row_id": record.row_id,
            "manufacturer_part_number": record.mpn,
            "canonical_manufacturer": record.canonical_manufacturer,
            "canonical_brand": brand,
            "classification_path": record.classification.full_path if record.classification else "Industrial Supplies",
            "invoice_caps_desc": record.descriptions.invoice_caps,
            "technical_attribute_triplets": triplets,
            # UNSPSC classification and regulatory/compliance certifications are not
            # verified anywhere upstream in the pipeline - there is no source of truth for
            # either on `EnrichedProductRecord`. Asserting a fixed value for every SKU
            # regardless of actual category (report.md P1-D) means a B2B buyer would see,
            # e.g., a sanding belt claimed as "Energy Star Certified". Report as unknown
            # rather than fabricate a regulatory claim.
            "unspsc_code": None,
            "official_spec_source": record.spec_source_url,
            # cad_drawing_url/sds_sheet_url used to fall back to a guessed
            # "{domain}/cad_drawing.pdf"-style URL when no verified PDF was found - the
            # same fabrication problem as unspsc_code above. There is no verified SDS
            # source anywhere upstream, so it is always None; the CAD drawing link is
            # only ever a real, HTTP-verified spec_sheet_pdf_urls entry, never a guess.
            "cad_drawing_url": record.spec_sheet_pdf_urls[0] if record.spec_sheet_pdf_urls else None,
            "sds_sheet_url": None,
            "compliance_standards": [],
        }

    @staticmethod
    def to_d2c_shopify_payload(record: EnrichedProductRecord) -> Dict[str, Any]:
        """
        Generates D2C Brand Store (Shopify / BigCommerce / WooCommerce) payload:
        - SEO Meta Title (<=60 chars).
        - SEO Meta Description (<=160 chars).
        - Rich HTML Narrative Description.
        - Embedded Schema.org Product JSON-LD block.
        """
        brand = record.canonical_brand or record.canonical_manufacturer or "Brand"
        fine_cat = record.classification.fine_category if record.classification else "Product"

        seo_title = f"{brand} {record.mpn} {fine_cat} | Official Store"[:60]
        seo_meta_desc = f"Shop the genuine {brand} {record.mpn} {fine_cat}. Engineered for maximum performance with authentic OEM specifications and full warranty protection."[
            :160
        ]

        # Rich HTML Description. Every value below can ultimately trace back to
        # supplier-supplied catalog data (attribute values, brand/MPN, synthesized
        # descriptions), so every interpolation into this HTML fragment must be escaped -
        # otherwise a crafted catalog value becomes a stored-injection sink the moment
        # `body_html` is published to a live storefront.
        safe_brand = html.escape(brand)
        safe_mpn = html.escape(record.mpn)
        safe_fine_cat = html.escape(fine_cat)
        attr_items_html = "".join(
            [
                f"<li><strong>{html.escape(k)}:</strong> {html.escape(v.normalized_value)}</li>"
                for k, v in record.attributes.items()
                if v.normalized_value
            ]
        )
        safe_short_title = html.escape(record.descriptions.short_title) if record.descriptions.short_title else None
        safe_long_desc = html.escape(record.descriptions.long_desc) if record.descriptions.long_desc else None
        rich_html = f"""<div class="unihap-product-container">
  <h2>{safe_short_title or f"{safe_brand} {safe_mpn}"}</h2>
  <p>{safe_long_desc or f"Experience professional-grade craftsmanship with the {safe_brand} {safe_mpn} {safe_fine_cat}."}</p>
  <h3>Key Specifications:</h3>
  <ul>
    {attr_items_html or "<li>Authentic OEM Specification</li>"}
  </ul>
</div>"""

        schema_org_jsonld = SchemaOrgExporter.to_jsonld_dict(record)

        return {
            "channel": "D2C Brand Store (Shopify / BigCommerce)",
            "handle": f"{brand.lower().replace(' ', '-')}-{record.mpn.lower()}",
            "title": record.descriptions.short_title or f"{brand} {record.mpn}",
            "seo_title": seo_title,
            "seo_meta_description": seo_meta_desc,
            "body_html": rich_html,
            "vendor": record.canonical_manufacturer,
            "product_type": fine_cat,
            "tags": [
                brand,
                fine_cat,
                "OEM",
                "In-Stock",
                record.classification.department if record.classification else "General",
            ],
            "schema_org_jsonld": schema_org_jsonld,
        }

    @classmethod
    def to_all_channels(cls, record: EnrichedProductRecord) -> Dict[str, Any]:
        """Bundles all 4 marketplace syndication packages into a unified payload."""
        return {
            "mpn": record.mpn,
            "canonical_manufacturer": record.canonical_manufacturer,
            "amazon": cls.to_amazon_payload(record),
            "quick_commerce": cls.to_quick_commerce_payload(record),
            "b2b_industrial": cls.to_b2b_industrial_payload(record),
            "d2c_shopify": cls.to_d2c_shopify_payload(record),
        }
