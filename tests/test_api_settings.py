"""
==============================================================================
FILE: tests/test_api_settings.py
MODULE: FastAPI REST Backend — System Settings & 10x Scale Engine Tests
PURPOSE:
    Exercises GET /api/v1/settings/config, POST /api/v1/settings/scale-benchmark, and
    GET /api/v1/settings/schema-org/{preview,export}, mirroring Streamlit's System
    Settings & 10x Scale tab (`app.py:481-563`).
==============================================================================
"""

import json


def test_get_config_reports_real_operative_values(client):
    r = client.get("/api/v1/settings/config")
    assert r.status_code == 200
    body = r.json()

    # These must match QualityValidator's actual hardcoded defaults (0.85 / 0.55) - not
    # the disconnected `settings.confidence_auto_approve` (0.90) / `confidence_needs_review`
    # (0.70) fields, which nothing in the pipeline reads.
    assert body["auto_approve_threshold_pct"] == 85.0
    assert body["needs_review_threshold_pct"] == 55.0
    assert body["extraction_temperature"] == 0.0
    assert body["json_schema_mode_enforced"] is True
    assert body["thresholds_are_configurable"] is False
    assert "amazon.com" in body["blocked_domains"]
    assert isinstance(body["groq_fallback_models"], list)


def test_scale_benchmark_happy_path(client):
    r = client.post("/api/v1/settings/scale-benchmark", json={"workers": 4})
    assert r.status_code == 200
    body = r.json()
    assert body["sample_size_skus"] == 1000
    assert body["records_processed"] == 1000
    assert body["throughput_skus_per_sec"] > 0
    assert isinstance(body["meets_10x_goal"], bool)


def test_scale_benchmark_uses_default_workers(client):
    r = client.post("/api/v1/settings/scale-benchmark", json={})
    assert r.status_code == 200


def test_scale_benchmark_rejects_workers_below_minimum(client):
    r = client.post("/api/v1/settings/scale-benchmark", json={"workers": 1})
    assert r.status_code == 422


def test_scale_benchmark_rejects_workers_above_maximum(client):
    r = client.post("/api/v1/settings/scale-benchmark", json={"workers": 128})
    assert r.status_code == 422


def test_schema_org_preview_happy_path(client):
    r = client.get("/api/v1/settings/schema-org/preview")
    assert r.status_code == 200
    body = r.json()
    assert body["mpn"]
    assert body["jsonld"]["@type"] == "Product"
    assert body["jsonld"]["mpn"] == body["mpn"]


def test_schema_org_export_happy_path(client):
    r = client.get("/api/v1/settings/schema-org/export")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    assert "unihap_schema_org_batch.json" in r.headers["content-disposition"]
    payload = json.loads(r.content)
    assert payload["@context"] == "https://schema.org/"
    assert len(payload["@graph"]) == 4
