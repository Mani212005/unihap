"""
==============================================================================
FILE: tests/test_api_sync.py
MODULE: FastAPI REST Backend — Live Sheets/Excel/Webhook Sync Tests
PURPOSE:
    Exercises GET /api/v1/sync/api-key, POST /api/v1/sync/api-key/generate,
    GET /api/v1/sync/snippets, and POST /api/v1/sync/webhook, mirroring Streamlit's
    Live Google Sheets & Microsoft Excel Sync panel (`app.py:554-606`). Also asserts
    the fabricated "Zero-Hallucination Guardrail: ACTIVE" claim (prior deep-audit
    finding) is gone from the generated Apps Script.
==============================================================================
"""

from unihap.core.sheets_sync import SheetsSyncManager


def test_get_api_key_creates_and_returns_default_key(client):
    r = client.get("/api/v1/sync/api-key")
    assert r.status_code == 200
    key = r.json()["api_key"]
    assert key.startswith("unihap_live_")

    # Calling again returns the same active default key rather than minting a new one.
    r2 = client.get("/api/v1/sync/api-key")
    assert r2.json()["api_key"] == key


def test_generate_api_key_mints_a_new_key(client):
    first = client.get("/api/v1/sync/api-key").json()["api_key"]
    second = client.post("/api/v1/sync/api-key/generate").json()["api_key"]
    assert first != second
    assert second.startswith("unihap_live_")


def test_get_snippets_happy_path(client):
    r = client.get("/api/v1/sync/snippets")
    assert r.status_code == 200
    body = r.json()
    assert body["api_key"] in body["google_apps_script"]
    assert body["api_key"] in body["excel_power_query"]
    assert "syncUniHAPCatalog" in body["google_apps_script"]
    assert "Csv.Document" in body["excel_power_query"]

    # The known-fabricated guardrail claim (prior deep-audit finding) must not survive
    # into what curators are told to paste into their own spreadsheet.
    assert "Zero-Hallucination Guardrail" not in body["google_apps_script"]
    assert "ACTIVE" not in body["google_apps_script"]


def test_sheets_sync_manager_no_longer_claims_guardrail_active():
    script = SheetsSyncManager.generate_google_apps_script(api_key="unihap_live_test")
    assert "Zero-Hallucination Guardrail" not in script


def test_push_webhook_happy_path_via_monkeypatch(client, monkeypatch):
    async def fake_push(webhook_url, records):
        assert webhook_url == "https://example.com/webhook"
        assert len(records) == 4
        return {"status_code": 200, "success": True, "response_text": "ok"}

    monkeypatch.setattr(SheetsSyncManager, "push_to_google_sheet_webhook", staticmethod(fake_push))

    r = client.post("/api/v1/sync/webhook", json={"webhook_url": "https://example.com/webhook"})
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["status_code"] == 200


def test_push_webhook_network_failure_returns_structured_failure_not_500(client):
    r = client.post("/api/v1/sync/webhook", json={"webhook_url": "http://127.0.0.1:1/unreachable"})
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is False
    assert body["status_code"] == 0


def test_push_webhook_rejects_empty_url(client):
    r = client.post("/api/v1/sync/webhook", json={"webhook_url": ""})
    assert r.status_code == 422


def test_push_webhook_rejects_missing_url(client):
    r = client.post("/api/v1/sync/webhook", json={})
    assert r.status_code == 422
