"""
==============================================================================
FILE: tests/test_spec_conformance_fixes.py
MODULE: Spec-Conformance Small Mechanical Fixes
PURPOSE:
    Covers the four small, bounded, no-judgment-call fixes identified by the
    unihap-spec-conformance-scoping report:
      1. RETAIL_DESC/MARKETING_DESCRIPTION no longer duplicate LONG_DESC1.
      2. TaxonomyGraph LOV lookups are scoped per (classpath, attribute) and no
         longer leak another category's allowed values.
      3. Part_Desc/Part_Manuf are passed through to the delivery export.
      4. Product Name is singularized rather than using the raw plural category.
==============================================================================
"""

from unihap.core.delivery_format import DeliveryFormatExporter
from unihap.core.models import Classpath, EnrichedProductRecord, ProductDescriptionSet
from unihap.layers.l3_knowledge_graph.graph import TaxonomyGraph


def _make_record(**overrides) -> EnrichedProductRecord:
    defaults = dict(
        row_id="ROW_1",
        mpn="PDSH4816AF",
        part_desc="PDSH4816AF Dishwasher SS - Display Only",
        part_manuf="Appliance Dealers Cooperative (APPDE)",
        canonical_manufacturer="Frigidaire",
        canonical_brand="Frigidaire",
        classification=Classpath(
            department="Appliances",
            category_class="Large Appliances",
            fine_category="Dishwashers",
        ),
        descriptions=ProductDescriptionSet(long_desc="A long spec-dense description of the dishwasher."),
    )
    defaults.update(overrides)
    return EnrichedProductRecord(**defaults)


def test_retail_and_marketing_desc_no_longer_duplicate_long_desc1():
    record = _make_record()
    row = DeliveryFormatExporter.record_to_delivery_row(record)

    assert row["LONG_DESC1"] == "A long spec-dense description of the dishwasher."
    assert row["RETAIL_DESC"] == ""
    assert row["MARKETING_DESCRIPTION"] == ""


def test_part_desc_and_part_manuf_pass_through_to_delivery_row():
    record = _make_record()
    row = DeliveryFormatExporter.record_to_delivery_row(record)

    assert row["Part_Desc"] == "PDSH4816AF Dishwasher SS - Display Only"
    assert row["Part_Manuf"] == "Appliance Dealers Cooperative (APPDE)"


def test_part_desc_and_part_manuf_blank_when_absent():
    record = _make_record(part_desc=None, part_manuf=None)
    row = DeliveryFormatExporter.record_to_delivery_row(record)

    assert row["Part_Desc"] == ""
    assert row["Part_Manuf"] == ""


def test_product_name_is_singularized():
    record = _make_record()
    row = DeliveryFormatExporter.record_to_delivery_row(record)

    assert row["Fine"] == "Dishwashers"
    assert row["Product Name"] == "Dishwasher"


def test_taxonomy_graph_lov_lookup_does_not_leak_across_categories():
    """The scoping report's Appendix B: querying "Series" without a classpath returned
    the union of Decking's and Dishwashers' values. It must now be scoped per category."""
    graph = TaxonomyGraph()

    decking_series = graph.get_allowed_values("Building Materials > Decking & Railing > Composite Decking", "Series")
    dishwasher_series = graph.get_allowed_values("Appliances > Large Appliances > Dishwashers", "Series")

    assert decking_series == ["Transcend", "Enhance", "Select", "Lineage", "Vintage", "Harvest", "Reserve"]
    assert dishwasher_series == ["Professional Series", "Eco Series", "Gallery Series"]

    # Neither category's list leaks the other's values.
    assert not set(decking_series) & set(dishwasher_series)
    assert "Professional Series" not in decking_series
    assert "Transcend" not in dishwasher_series


def test_taxonomy_graph_unknown_classpath_attribute_pair_returns_empty():
    graph = TaxonomyGraph()
    assert graph.get_allowed_values("Nonexistent > Category > Path", "Series") == []
    # A real attribute name queried under the wrong classpath must not resolve either.
    assert graph.get_allowed_values("Tools > Power Tool Accessories > Saw Blades", "Series") == []
