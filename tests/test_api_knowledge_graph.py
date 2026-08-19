"""
==============================================================================
FILE: tests/test_api_knowledge_graph.py
MODULE: FastAPI REST Backend — Knowledge Graph Visualizer Tests
PURPOSE:
    Exercises GET /api/v1/knowledge-graph/schemas against the real in-memory
    `TaxonomyGraph`, mirroring Streamlit's Knowledge Graph tab (`app.py:360-417`).
==============================================================================
"""


def test_get_schemas_happy_path(client):
    r = client.get("/api/v1/knowledge-graph/schemas")
    assert r.status_code == 200
    body = r.json()
    classpaths = [s["classpath"] for s in body["schemas"]]

    # All 5 category schemas Streamlit's dropdown lists must be present.
    assert "Plumbing > Faucets > Kitchen Faucets" in classpaths
    assert "Building Materials > Decking & Railing > Composite Decking" in classpaths
    assert "Tools > Power Tool Accessories > Saw Blades" in classpaths
    assert "Electrical > Lighting > Light Bulbs" in classpaths
    assert "Appliances > Large Appliances > Dishwashers" in classpaths
    assert len(classpaths) == 5


def test_get_schemas_attributes_and_allowed_values(client):
    r = client.get("/api/v1/knowledge-graph/schemas")
    body = r.json()
    faucets = next(s for s in body["schemas"] if s["classpath"] == "Plumbing > Faucets > Kitchen Faucets")

    attr_names = {a["name"] for a in faucets["attributes"]}
    assert "Finish" in attr_names
    assert "Handle Count" in attr_names

    finish_attr = next(a for a in faucets["attributes"] if a["name"] == "Finish")
    assert "Matte Black" in finish_attr["allowed_values"]
    assert "Chrome" in finish_attr["allowed_values"]


def test_get_schemas_cypher_snippet_references_classpath(client):
    r = client.get("/api/v1/knowledge-graph/schemas")
    body = r.json()
    faucets = next(s for s in body["schemas"] if s["classpath"] == "Plumbing > Faucets > Kitchen Faucets")
    assert "MATCH" in faucets["cypher_snippet"]
    assert "Plumbing > Faucets > Kitchen Faucets" in faucets["cypher_snippet"]
    assert "HAS_ATTRIBUTE" in faucets["cypher_snippet"]
    assert "ALLOWS_VALUE" in faucets["cypher_snippet"]
