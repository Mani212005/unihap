"""
==============================================================================
FILE: tests/test_api_syndication.py
MODULE: FastAPI REST Backend — Omnichannel Content Syndication Tests
PURPOSE:
    Exercises GET /api/v1/syndication/{product_id} and /{product_id}/{channel},
    mirroring Streamlit's Omnichannel Content Syndication tab (`app.py:618-701`).
==============================================================================
"""


def test_get_all_channels_happy_path(client):
    r = client.get("/api/v1/syndication/SKU_001")
    assert r.status_code == 200
    body = r.json()
    assert body["mpn"] == "K-596-BL"
    assert set(body.keys()) >= {"amazon", "quick_commerce", "b2b_industrial", "d2c_shopify"}
    assert len(body["amazon"]["bullet_points"]) == 5


def test_get_all_channels_not_found_returns_404(client):
    r = client.get("/api/v1/syndication/does-not-exist")
    assert r.status_code == 404


def test_get_amazon_channel_happy_path(client):
    r = client.get("/api/v1/syndication/SKU_001/amazon")
    assert r.status_code == 200
    body = r.json()
    assert body["channel"] == "Amazon Marketplace"
    assert body["external_product_id"] == "K-596-BL"


def test_get_quick_commerce_channel_happy_path(client):
    r = client.get("/api/v1/syndication/SKU_001/quick_commerce")
    assert r.status_code == 200
    assert r.json()["channel"].startswith("Quick Commerce")


def test_get_b2b_industrial_channel_happy_path(client):
    r = client.get("/api/v1/syndication/SKU_001/b2b_industrial")
    assert r.status_code == 200
    body = r.json()
    assert body["channel"].startswith("B2B Industrial")
    # UNSPSC is unverified upstream (prior deep-audit P1-D fix) - must stay unknown
    # rather than assert a fabricated compliance code.
    assert body["unspsc_code"] is None
    assert body["compliance_standards"] == []


def test_get_d2c_shopify_channel_happy_path(client):
    r = client.get("/api/v1/syndication/SKU_001/d2c_shopify")
    assert r.status_code == 200
    body = r.json()
    assert body["channel"].startswith("D2C Brand Store")
    assert "schema_org_jsonld" in body


def test_get_channel_invalid_channel_name_returns_422(client):
    r = client.get("/api/v1/syndication/SKU_001/not_a_real_channel")
    assert r.status_code == 422


def test_get_channel_not_found_product_returns_404(client):
    r = client.get("/api/v1/syndication/does-not-exist/amazon")
    assert r.status_code == 404
