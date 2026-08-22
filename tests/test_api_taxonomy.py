"""
==============================================================================
FILE: tests/test_api_taxonomy.py
MODULE: FastAPI REST Backend — Taxonomy Admin Tests
PURPOSE:
    Exercises GET/POST /api/v1/taxonomy against the real `TaxonomyStore` and the
    `client` fixture's real pipeline - including the end-to-end proof this feature is
    actually for: adding a brand-new category through the API changes what the *next*
    catalog run classifies a matching product into, with no process restart.
==============================================================================
"""

import io


def test_list_taxonomy_default_state(client):
    r = client.get("/api/v1/taxonomy")
    assert r.status_code == 200
    body = r.json()
    assert body["is_customized"] is False
    assert body["total_categories"] == 18
    classpaths = {c["classpath"] for c in body["categories"]}
    assert "Appliances>Large Appliances>Dishwashers" in classpaths


def test_add_category_happy_path(client):
    body = {
        "classpath": "Outdoor Living>Grills & Smokers>Pellet Grills",
        "attributes": [
            {"label": "Fuel Type", "values": ["Wood Pellet", "Hybrid"], "uom": None},
            {"label": "Hopper Capacity", "values": ["18 lb", "22 lb"], "uom": "lb"},
        ],
    }
    r = client.post("/api/v1/taxonomy/categories", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["is_customized"] is True
    assert data["total_categories"] == 19
    added = next(c for c in data["categories"] if c["classpath"] == body["classpath"])
    assert {a["label"] for a in added["attributes"]} == {"Fuel Type", "Hopper Capacity"}


def test_add_category_rejects_malformed_classpath(client):
    r = client.post("/api/v1/taxonomy/categories", json={"classpath": "NotEnoughSegments", "attributes": []})
    assert r.status_code == 400


def test_add_category_then_new_catalog_row_classifies_into_it(client):
    """The actual bar this feature has to clear: a brand-new category added by hand
    changes what the *next* pipeline run classifies a matching product into - not just
    that the taxonomy list shows the entry."""
    add_body = {
        "classpath": "Outdoor Living>Grills & Smokers>Pellet Grills",
        "attributes": [{"label": "Fuel Type", "values": ["Wood Pellet"], "uom": None}],
    }
    r = client.post("/api/v1/taxonomy/categories", json=add_body)
    assert r.status_code == 200

    csv_bytes = (
        b"row_id,MPN,Manufacturer,Brand,Description\n"
        b"ROW_1,PG-500,Traeger,Traeger,"
        b'"Heavy Duty Wood Pellet Grill with digital controller"\n'
    )
    r = client.post(
        "/api/v1/catalog/upload",
        files={"file": ("pellet_grills.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert r.status_code == 200
    # Upload now returns as soon as the file is parsed, before the background
    # pipeline run has classified anything - wait for it to settle before checking
    # the classification result.
    assert client.app.state.store.wait_until_idle(timeout=30.0)

    products = client.get("/api/v1/products?limit=10").json()
    assert products["total"] == 1
    product = products["items"][0]
    assert product["classpath"] == "Outdoor Living > Grills & Smokers > Pellet Grills"
    assert product["fine_category"] == "Pellet Grills"


def test_upload_taxonomy_replace_mode(client):
    csv_bytes = b'Classpath,Attribute Label,Attribute Values,UOM\nCustom>Test>Widget,Color,"Red, Blue",\n'
    r = client.post(
        "/api/v1/taxonomy/upload",
        files={"file": ("taxonomy.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["total_categories"] == 1
    assert data["categories"][0]["classpath"] == "Custom>Test>Widget"
    assert data["categories"][0]["attributes"][0]["values"] == ["Red", "Blue"]


def test_upload_taxonomy_merge_mode_keeps_defaults(client):
    csv_bytes = b"Classpath,Attribute Label,Attribute Values,UOM\nCustom>Test>Widget,Color,Red,\n"
    r = client.post(
        "/api/v1/taxonomy/upload?mode=merge",
        files={"file": ("taxonomy.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["total_categories"] == 19
    classpaths = {c["classpath"] for c in data["categories"]}
    assert "Custom>Test>Widget" in classpaths
    assert "Appliances>Large Appliances>Dishwashers" in classpaths


def test_upload_taxonomy_rejects_empty_file(client):
    r = client.post(
        "/api/v1/taxonomy/upload",
        files={"file": ("empty.csv", io.BytesIO(b""), "text/csv")},
    )
    assert r.status_code == 400


def test_upload_taxonomy_rejects_unsupported_extension(client):
    r = client.post(
        "/api/v1/taxonomy/upload",
        files={"file": ("taxonomy.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert r.status_code == 400


def test_upload_taxonomy_rejects_file_with_no_classpath_column(client):
    csv_bytes = b"Name,Value\nFoo,Bar\n"
    r = client.post(
        "/api/v1/taxonomy/upload",
        files={"file": ("taxonomy.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert r.status_code == 400


def test_reset_taxonomy(client):
    client.post("/api/v1/taxonomy/categories", json={"classpath": "Custom>Test>Widget", "attributes": []})
    r = client.post("/api/v1/taxonomy/reset")
    assert r.status_code == 200
    data = r.json()
    assert data["is_customized"] is False
    assert data["total_categories"] == 18


def test_reset_taxonomy_restores_default_classification(client):
    """After reset, classification of a product matching a since-removed custom
    category must fall back to the default taxonomy's behavior."""
    client.post(
        "/api/v1/taxonomy/categories",
        json={
            "classpath": "Outdoor Living>Grills & Smokers>Pellet Grills",
            "attributes": [{"label": "Fuel Type", "values": ["Wood Pellet"], "uom": None}],
        },
    )
    client.post("/api/v1/taxonomy/reset")

    csv_bytes = (
        b"row_id,MPN,Manufacturer,Brand,Description\n"
        b"ROW_1,PG-500,Traeger,Traeger,"
        b'"Heavy Duty Wood Pellet Grill with digital controller"\n'
    )
    r = client.post(
        "/api/v1/catalog/upload",
        files={"file": ("pellet_grills.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert r.status_code == 200
    assert client.app.state.store.wait_until_idle(timeout=30.0)
    product = client.get("/api/v1/products?limit=10").json()["items"][0]
    assert product["fine_category"] != "Pellet Grills"
