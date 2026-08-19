"""
==============================================================================
FILE: tests/test_api.py
MODULE: FastAPI REST Backend — Endpoint Tests
PURPOSE:
    Exercises the `unihap api` FastAPI backend end-to-end against the real
    12-layer pipeline / ReviewQueueManager / CurationStore (data/raw/sample_catalog.csv,
    4 records), matching PR #5's frontend contract: list/detail/approve/reject/
    bulk-action/metrics, including invalid-input and not-found edge cases.
==============================================================================
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from unihap.api.app import create_app
from unihap.layers.l10_hitl.curation_store import CurationStore
from unihap.pipeline import UniHAPPipeline

SAMPLE_CATALOG = Path(__file__).parent.parent / "data" / "raw" / "sample_catalog.csv"


@pytest.fixture
def pipeline(tmp_path):
    pl = UniHAPPipeline()
    # Isolate active-learning persistence from the repo's real data/curated_feedback.jsonl
    pl.curation_store = CurationStore(store_path=tmp_path / "curated_feedback.jsonl")
    return pl


@pytest.fixture
def client(pipeline):
    app = create_app(catalog_file=SAMPLE_CATALOG, pipeline=pipeline)
    return TestClient(app)


# --- GET /api/v1/products -----------------------------------------------------------


def test_list_products_happy_path(client):
    r = client.get("/api/v1/products")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 4
    assert body["page"] == 1
    assert body["limit"] == 25
    assert body["has_next"] is False
    assert len(body["items"]) == 4
    item = body["items"][0]
    for key in (
        "id",
        "sku",
        "mpn",
        "name",
        "brand",
        "manufacturer",
        "classpath",
        "department",
        "confidence",
        "status",
        "evidence_count",
        "attribute_count",
        "created_at",
        "updated_at",
    ):
        assert key in item


def test_list_products_pagination(client):
    r1 = client.get("/api/v1/products?page=1&limit=2")
    r2 = client.get("/api/v1/products?page=2&limit=2")
    assert r1.status_code == r2.status_code == 200
    b1, b2 = r1.json(), r2.json()
    assert len(b1["items"]) == 2
    assert len(b2["items"]) == 2
    assert b1["has_next"] is True
    assert b2["has_next"] is False
    ids_page1 = {i["id"] for i in b1["items"]}
    ids_page2 = {i["id"] for i in b2["items"]}
    assert ids_page1.isdisjoint(ids_page2)


def test_list_products_page_beyond_total_returns_empty(client):
    r = client.get("/api/v1/products?page=99&limit=25")
    assert r.status_code == 200
    body = r.json()
    assert body["items"] == []
    assert body["total"] == 4
    assert body["has_next"] is False


def test_list_products_status_filter(client):
    r = client.get("/api/v1/products?status=auto-approved")
    assert r.status_code == 200
    body = r.json()
    assert all(item["status"] == "auto-approved" for item in body["items"])


def test_list_products_search_matches_brand(client):
    r = client.get("/api/v1/products?search=Kohler")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["items"][0]["brand"] == "Kohler"


def test_list_products_search_no_match_returns_empty(client):
    r = client.get("/api/v1/products?search=zzz_nonexistent_zzz")
    assert r.status_code == 200
    body = r.json()
    assert body["items"] == []
    assert body["total"] == 0


def test_list_products_sort_confidence_asc(client):
    r = client.get("/api/v1/products?sort=confidence_asc")
    assert r.status_code == 200
    confidences = [item["confidence"] for item in r.json()["items"]]
    assert confidences == sorted(confidences)


def test_list_products_sort_name_asc(client):
    r = client.get("/api/v1/products?sort=name_asc")
    assert r.status_code == 200
    names = [item["name"].lower() for item in r.json()["items"]]
    assert names == sorted(names)


@pytest.mark.parametrize(
    "query",
    [
        "status=not-a-real-status",
        "sort=not-a-real-sort",
        "limit=0",
        "limit=99999",
        "page=0",
        "page=-1",
    ],
)
def test_list_products_rejects_invalid_query_params(client, query):
    r = client.get(f"/api/v1/products?{query}")
    assert r.status_code == 422


def test_list_products_rejects_overlong_search(client):
    r = client.get("/api/v1/products?" + "search=" + "x" * 500)
    assert r.status_code == 422


# --- GET /api/v1/products/{id} ------------------------------------------------------


def test_get_product_detail_happy_path(client):
    r = client.get("/api/v1/products/SKU_001")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "SKU_001"
    assert body["mpn"] == "K-596-BL"
    assert body["manufacturer"] == "Kohler"
    assert isinstance(body["attributes"], list)
    assert len(body["attributes"]) > 0
    attr = body["attributes"][0]
    assert "evidence" in attr
    assert attr["evidence"]["source_url"]
    assert body["descriptions"]["short_title"]
    assert body["approved_by"] is None
    assert body["approval_notes"] is None


def test_get_product_detail_not_found(client):
    r = client.get("/api/v1/products/does-not-exist")
    assert r.status_code == 404
    assert "does-not-exist" in r.json()["detail"]


# --- POST /api/v1/products/{id}/approve|reject --------------------------------------


def test_approve_product_promotes_status_and_records_curator(client, pipeline):
    r = client.post("/api/v1/products/SKU_001/approve", json={"curator": "alice", "notes": "verified spec sheet"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "auto-approved"

    detail = client.get("/api/v1/products/SKU_001").json()
    assert detail["approved_by"] == "alice"
    assert detail["approval_notes"] == "verified spec sheet"
    assert any("alice" in entry for entry in detail["audit_trail"])

    # A record-level approve carries no attribute corrections, so it must not touch
    # CurationStore's active-learning cache (see api/store.py's ProductStore.approve).
    assert pipeline.curation_store.list_all_corrections() == []


def test_reject_product_sets_rejected_status(client):
    r = client.post("/api/v1/products/SKU_002/reject", json={"curator": "bob"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "rejected"

    detail = client.get("/api/v1/products/SKU_002").json()
    assert detail["status"] == "rejected"
    assert detail["approved_by"] == "bob"


def test_approve_already_auto_approved_record_still_works(client):
    """SKU_003 starts AUTO_APPROVED (never queued by add_to_queue, which only enqueues
    NEEDS_REVIEW/REJECTED records); the API must still let a curator act on it."""
    before = client.get("/api/v1/products/SKU_003").json()
    assert before["status"] == "auto-approved"

    r = client.post("/api/v1/products/SKU_003/reject", json={"curator": "carol"})
    assert r.status_code == 200
    assert r.json()["status"] == "rejected"


def test_approve_not_found_product_returns_404(client):
    r = client.post("/api/v1/products/does-not-exist/approve", json={"curator": "alice"})
    assert r.status_code == 404


def test_reject_not_found_product_returns_404(client):
    r = client.post("/api/v1/products/does-not-exist/reject", json={"curator": "alice"})
    assert r.status_code == 404


def test_approve_rejects_empty_curator(client):
    r = client.post("/api/v1/products/SKU_001/approve", json={"curator": ""})
    assert r.status_code == 422


def test_approve_rejects_missing_curator(client):
    r = client.post("/api/v1/products/SKU_001/approve", json={})
    assert r.status_code == 422


def test_approve_rejects_overlong_notes(client):
    r = client.post("/api/v1/products/SKU_001/approve", json={"curator": "alice", "notes": "x" * 5000})
    assert r.status_code == 422


# --- POST /api/v1/products/{id}/correct -----------------------------------------------


def test_correct_attribute_happy_path(client, pipeline):
    detail = client.get("/api/v1/products/SKU_001").json()
    assert any(a["name"] == "Finish" for a in detail["attributes"])

    r = client.post(
        "/api/v1/products/SKU_001/correct",
        json={"attribute": "Finish", "value": "Oil Rubbed Bronze", "curator": "alice", "notes": "verified on site"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "auto-approved"
    finish = next(a for a in body["attributes"] if a["name"] == "Finish")
    assert finish["normalized_value"] == "Oil Rubbed Bronze"
    assert any("alice" in entry for entry in body["audit_trail"])

    # Unlike approve/reject, a single-attribute correction DOES persist to CurationStore
    # for active-learning replay (see api/store.py's ProductStore.correct_attribute).
    corrections = pipeline.curation_store.list_all_corrections()
    assert len(corrections) == 1
    assert corrections[0]["mpn"] == "K-596-BL"
    assert corrections[0]["corrections"] == {"Finish": "Oil Rubbed Bronze"}
    assert corrections[0]["reviewer"] == "alice"


def test_correct_attribute_not_found_product_returns_404(client):
    r = client.post(
        "/api/v1/products/does-not-exist/correct",
        json={"attribute": "Finish", "value": "Chrome", "curator": "alice"},
    )
    assert r.status_code == 404


def test_correct_attribute_rejects_unknown_attribute_name(client):
    r = client.post(
        "/api/v1/products/SKU_001/correct",
        json={"attribute": "Not A Real Attribute", "value": "Chrome", "curator": "alice"},
    )
    assert r.status_code == 400
    assert "Not A Real Attribute" in r.json()["detail"]


def test_correct_attribute_rejects_empty_value(client):
    r = client.post(
        "/api/v1/products/SKU_001/correct",
        json={"attribute": "Finish", "value": "", "curator": "alice"},
    )
    assert r.status_code == 422


def test_correct_attribute_rejects_missing_curator(client):
    r = client.post(
        "/api/v1/products/SKU_001/correct",
        json={"attribute": "Finish", "value": "Chrome"},
    )
    assert r.status_code == 422


# --- POST /api/v1/products/bulk-action -----------------------------------------------


def test_bulk_action_approve_mixed_success_and_failure(client):
    r = client.post(
        "/api/v1/products/bulk-action",
        json={"product_ids": ["SKU_001", "SKU_002", "does-not-exist"], "action": "approve", "curator": "dana"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["success_count"] == 2
    assert body["failed_count"] == 1
    assert {item["id"] for item in body["results"]} == {"SKU_001", "SKU_002"}
    assert all(item["status"] == "auto-approved" for item in body["results"])


def test_bulk_action_reject_all(client):
    r = client.post(
        "/api/v1/products/bulk-action",
        json={"product_ids": ["SKU_003", "SKU_004"], "action": "reject", "curator": "erin"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["success_count"] == 2
    assert body["failed_count"] == 0
    assert all(item["status"] == "rejected" for item in body["results"])


def test_bulk_action_rejects_empty_product_ids(client):
    r = client.post("/api/v1/products/bulk-action", json={"product_ids": [], "action": "approve"})
    assert r.status_code == 422


def test_bulk_action_rejects_invalid_action_enum(client):
    r = client.post("/api/v1/products/bulk-action", json={"product_ids": ["SKU_001"], "action": "delete"})
    assert r.status_code == 422


def test_bulk_action_all_ids_missing_returns_zero_success(client):
    r = client.post(
        "/api/v1/products/bulk-action",
        json={"product_ids": ["ghost-1", "ghost-2"], "action": "approve"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["success_count"] == 0
    assert body["failed_count"] == 2
    assert body["results"] == []


# --- GET /api/v1/metrics -------------------------------------------------------------


def test_metrics_happy_path(client):
    r = client.get("/api/v1/metrics")
    assert r.status_code == 200
    body = r.json()
    assert body["total_products"] == 4
    assert body["auto_approved_count"] + body["needs_review_count"] + body["rejected_count"] == 4
    assert body["auto_approved_pct"] >= 0
    assert 0.0 <= body["avg_confidence"] <= 1.0
    assert isinstance(body["trend"], list)


def test_metrics_reflects_review_decisions(client):
    client.post("/api/v1/products/SKU_001/reject", json={"curator": "alice"})
    r = client.get("/api/v1/metrics")
    body = r.json()
    assert body["rejected_count"] >= 1


# --- CORS -----------------------------------------------------------------------------


def test_cors_allows_configured_localhost_origin(client):
    r = client.get("/api/v1/products", headers={"Origin": "http://localhost:3000"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_cors_rejects_unlisted_origin(client):
    r = client.get("/api/v1/products", headers={"Origin": "http://evil.example.com"})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers.keys()}
