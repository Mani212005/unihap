"""
==============================================================================
FILE: tests/test_taxonomy_store.py
MODULE: Taxonomy Admin Store & Graph Custom-Category Tests
PURPOSE:
    Unit-level coverage for `core.taxonomy_store.TaxonomyStore` (default rendering,
    add/upload/merge/reset, dictionary/graph derivation) and
    `l3_knowledge_graph.graph.TaxonomyGraph`'s `custom_categories` override - the two
    pieces `ProductClassifier`/`TaxonomyGraph` construction reads from L2/L3 no longer
    knows anything about the admin store itself.
==============================================================================
"""

import pytest

from unihap.core.models import TaxonomyAttribute, TaxonomyCategory
from unihap.core.taxonomy_store import TaxonomyStore, join_classpath, space_format, split_classpath
from unihap.layers.l2_classify.classifier import TAXONOMY_DICTIONARY
from unihap.layers.l3_knowledge_graph.graph import DEFAULT_CATEGORY_SCHEMAS, TaxonomyGraph

# --- split_classpath / join_classpath / space_format -----------------------------------


def test_split_classpath_happy_path():
    assert split_classpath("Appliances>Large Appliances>Dishwashers") == (
        "Appliances",
        "Large Appliances",
        "Dishwashers",
    )


def test_split_classpath_trims_whitespace():
    assert split_classpath(" Appliances > Large Appliances > Dishwashers ") == (
        "Appliances",
        "Large Appliances",
        "Dishwashers",
    )


@pytest.mark.parametrize("bad", ["OnlyOneSegment", "Two>Segments", "A>B>C>D", "A>>C", ""])
def test_split_classpath_rejects_wrong_segment_count(bad):
    with pytest.raises(ValueError):
        split_classpath(bad)


def test_join_classpath_matches_delivery_format_convention():
    # Same no-space ">" convention as `DeliveryFormatExporter`'s Classpath output column.
    assert join_classpath("Appliances", "Large Appliances", "Dishwashers") == "Appliances>Large Appliances>Dishwashers"


def test_space_format_matches_graph_node_key_convention():
    assert space_format("Appliances>Large Appliances>Dishwashers") == "Appliances > Large Appliances > Dishwashers"


# --- TaxonomyStore: default state (nothing customized yet) -----------------------------


def test_default_state_is_not_customized(tmp_path):
    store = TaxonomyStore(path=tmp_path / "taxonomy_overrides.json")
    assert store.is_customized is False
    assert store.effective_dictionary() is None
    assert store.effective_graph_categories() is None


def test_default_listing_covers_every_taxonomy_dictionary_classpath(tmp_path):
    store = TaxonomyStore(path=tmp_path / "taxonomy_overrides.json")
    categories = store.list_effective()
    listed = {c.classpath for c in categories}
    expected = {join_classpath(e["dept"], e["class"], e["fine"]) for e in TAXONOMY_DICTIONARY}
    assert listed == expected
    assert len(categories) == len(expected)


def test_default_listing_attaches_defined_schemas_only(tmp_path):
    store = TaxonomyStore(path=tmp_path / "taxonomy_overrides.json")
    by_cp = {c.classpath: c for c in store.list_effective()}

    dishwashers = by_cp["Appliances>Large Appliances>Dishwashers"]
    labels = {a.label for a in dishwashers.attributes}
    assert "Series" in labels
    assert "Voltage Rating" in labels

    # A classpath with classifier keywords but no defined L3 schema renders empty,
    # not the graph's generic attribute-name fallback.
    refrigerators = by_cp["Appliances>Large Appliances>Refrigerators"]
    assert refrigerators.attributes == []


# --- TaxonomyStore: add / upload(replace|merge) / reset ---------------------------------


def test_add_category_appends_to_defaults_and_persists(tmp_path):
    path = tmp_path / "taxonomy_overrides.json"
    store = TaxonomyStore(path=path)
    new_cat = TaxonomyCategory(
        classpath="Outdoor Living>Grills & Smokers>Pellet Grills",
        attributes=[TaxonomyAttribute(label="Fuel Type", values=["Wood Pellet"], uom=None)],
    )
    store.add_category(new_cat)

    assert store.is_customized is True
    assert path.exists()
    classpaths = {c.classpath for c in store.list_effective()}
    assert "Outdoor Living>Grills & Smokers>Pellet Grills" in classpaths
    # The original 18 defaults are still present, not replaced.
    assert "Appliances>Large Appliances>Dishwashers" in classpaths
    assert len(classpaths) == len(TAXONOMY_DICTIONARY) - _dup_count() + 1

    # Reloading from disk (simulating an API restart) reproduces the same state.
    reloaded = TaxonomyStore(path=path)
    assert reloaded.is_customized is True
    assert "Outdoor Living>Grills & Smokers>Pellet Grills" in {c.classpath for c in reloaded.list_effective()}


def _dup_count() -> int:
    unique = {join_classpath(e["dept"], e["class"], e["fine"]) for e in TAXONOMY_DICTIONARY}
    return len(TAXONOMY_DICTIONARY) - len(unique)


def test_add_category_overwrites_same_classpath(tmp_path):
    store = TaxonomyStore(path=tmp_path / "taxonomy_overrides.json")
    cat_v1 = TaxonomyCategory(classpath="Custom>Test>Widget", attributes=[TaxonomyAttribute(label="A", values=["1"])])
    cat_v2 = TaxonomyCategory(classpath="Custom>Test>Widget", attributes=[TaxonomyAttribute(label="B", values=["2"])])
    store.add_category(cat_v1)
    store.add_category(cat_v2)

    by_cp = {c.classpath: c for c in store.list_effective()}
    widget = by_cp["Custom>Test>Widget"]
    assert len(widget.attributes) == 1
    assert widget.attributes[0].label == "B"


def test_replace_upload_drops_defaults(tmp_path):
    store = TaxonomyStore(path=tmp_path / "taxonomy_overrides.json")
    only_cat = TaxonomyCategory(classpath="Custom>Test>Widget", attributes=[])
    store.replace_from_upload([only_cat], mode="replace")

    classpaths = {c.classpath for c in store.list_effective()}
    assert classpaths == {"Custom>Test>Widget"}


def test_merge_upload_keeps_existing_categories(tmp_path):
    store = TaxonomyStore(path=tmp_path / "taxonomy_overrides.json")
    store.add_category(TaxonomyCategory(classpath="Custom>Test>Widget", attributes=[]))
    store.replace_from_upload([TaxonomyCategory(classpath="Custom>Test>Gadget", attributes=[])], mode="merge")

    classpaths = {c.classpath for c in store.list_effective()}
    assert "Custom>Test>Widget" in classpaths
    assert "Custom>Test>Gadget" in classpaths
    assert "Appliances>Large Appliances>Dishwashers" in classpaths


def test_reset_deletes_override_file_and_restores_defaults(tmp_path):
    path = tmp_path / "taxonomy_overrides.json"
    store = TaxonomyStore(path=path)
    store.add_category(TaxonomyCategory(classpath="Custom>Test>Widget", attributes=[]))
    assert path.exists()

    store.reset()
    assert store.is_customized is False
    assert not path.exists()
    classpaths = {c.classpath for c in store.list_effective()}
    assert "Custom>Test>Widget" not in classpaths


# --- TaxonomyStore: effective_dictionary() keyword derivation --------------------------


def test_effective_dictionary_preserves_original_keywords_for_default_classpaths(tmp_path):
    store = TaxonomyStore(path=tmp_path / "taxonomy_overrides.json")
    store.add_category(TaxonomyCategory(classpath="Custom>Test>Widget", attributes=[]))

    dictionary = store.effective_dictionary()
    assert dictionary is not None
    dishwasher_entries = [e for e in dictionary if e["fine"] == "Dishwashers"]
    original_entry = next(e for e in TAXONOMY_DICTIONARY if e["fine"] == "Dishwashers")
    assert dishwasher_entries[0]["keywords"] == original_entry["keywords"]


def test_effective_dictionary_derives_keywords_for_new_classpath(tmp_path):
    store = TaxonomyStore(path=tmp_path / "taxonomy_overrides.json")
    store.add_category(TaxonomyCategory(classpath="Outdoor Living>Grills & Smokers>Pellet Grills", attributes=[]))

    dictionary = store.effective_dictionary()
    entry = next(e for e in dictionary if e["fine"] == "Pellet Grills")
    assert "pellet grills" in entry["keywords"]
    assert "pellet" in entry["keywords"]


# --- TaxonomyGraph: default parity + custom categories ----------------------------------


def test_graph_with_no_override_matches_default_schema_exactly():
    graph = TaxonomyGraph()
    classpaths = {n for n, d in graph.graph.nodes(data=True) if d.get("type") == "classpath"}
    assert classpaths == set(DEFAULT_CATEGORY_SCHEMAS.keys())
    for cp, attrs in DEFAULT_CATEGORY_SCHEMAS.items():
        assert set(graph.get_allowed_attributes(cp)) == set(attrs.keys())


def test_graph_custom_categories_replaces_defaults():
    graph = TaxonomyGraph(
        custom_categories=[{"classpath": "Custom > Test > Widget", "attributes": {"Color": ["Red", "Blue"]}}]
    )
    classpaths = {n for n, d in graph.graph.nodes(data=True) if d.get("type") == "classpath"}
    assert classpaths == {"Custom > Test > Widget"}
    assert graph.get_allowed_values("Custom > Test > Widget", "Color") == ["Red", "Blue"]


def test_graph_custom_categories_no_stale_lov_leak_across_categories():
    graph = TaxonomyGraph(
        custom_categories=[
            {"classpath": "Custom > A > One", "attributes": {"Series": ["Alpha"]}},
            {"classpath": "Custom > B > Two", "attributes": {"Series": ["Beta"]}},
        ]
    )
    assert graph.get_allowed_values("Custom > A > One", "Series") == ["Alpha"]
    assert graph.get_allowed_values("Custom > B > Two", "Series") == ["Beta"]


def test_graph_custom_categories_redefining_default_drops_stale_values():
    # A category the default schema defines with 3 finishes, re-uploaded with just 1 -
    # the old 2 must not linger (this is exactly the stale-edge bug a naive "always
    # call _build_default_classpath_schemas() first" implementation would reintroduce).
    graph = TaxonomyGraph(
        custom_categories=[
            {
                "classpath": "Plumbing > Faucets > Kitchen Faucets",
                "attributes": {"Finish": ["Chrome"]},
            }
        ]
    )
    assert graph.get_allowed_values("Plumbing > Faucets > Kitchen Faucets", "Finish") == ["Chrome"]


def test_graph_synonyms_still_work_with_custom_categories():
    graph = TaxonomyGraph(custom_categories=[{"classpath": "Custom > Test > Widget", "attributes": {}}])
    assert graph.canonicalize_synonym("SS") == "Stainless Steel"
