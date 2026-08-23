"""
==============================================================================
FILE: tests/test_sheets_sync.py
PURPOSE:
    Tests SheetsSyncManager API key generation, validation, Google Apps Script
    code synthesis, and Microsoft Excel Power Query M-code generation.
==============================================================================
"""

from pathlib import Path

from unihap.core.sheets_sync import SheetsSyncManager


def test_sheets_sync_key_generation_and_validation(tmp_path: Path):
    key_store = tmp_path / "test_api_keys.json"
    manager = SheetsSyncManager(key_store_path=key_store)

    token = manager.generate_api_key(client_name="Test Google Sheets")
    assert token.startswith("unihap_live_")
    assert manager.validate_key(token) is True
    assert manager.validate_key("invalid_token_123") is False


def test_google_apps_script_generation(tmp_path: Path):
    key_store = tmp_path / "test_api_keys.json"
    manager = SheetsSyncManager(key_store_path=key_store)
    token = manager.get_or_create_default_key()

    script = manager.generate_google_apps_script(api_key=token, server_url="http://localhost:8501")
    assert "syncUniHAPCatalog" in script
    assert token in script
    assert "⚡ UniHAP Catalog" in script
    assert "SHEET_NAME" in script


def test_excel_power_query_generation(tmp_path: Path):
    key_store = tmp_path / "test_api_keys.json"
    manager = SheetsSyncManager(key_store_path=key_store)
    token = manager.get_or_create_default_key()

    m_code = manager.generate_excel_power_query(api_key=token, server_url="http://localhost:8501")
    assert "Csv.Document" in m_code
    assert token in m_code
    assert "Authorization" in m_code
    assert 'Web.Contents("http://localhost:8501/api/v1/catalog/export/csv"' in m_code


def test_excel_power_query_default_url_matches_real_api(tmp_path: Path):
    """Regression test: the generated M-code must point at the real FastAPI
    server (settings.unihap_api_url, default port 8000) and the real
    /api/v1/catalog/export/csv endpoint, not Streamlit's port 8501 or the
    nonexistent /api/v1/export/csv path."""
    from unihap.config import settings

    key_store = tmp_path / "test_api_keys.json"
    manager = SheetsSyncManager(key_store_path=key_store)
    token = manager.get_or_create_default_key()

    m_code = manager.generate_excel_power_query(api_key=token)
    expected_url = f"{settings.unihap_api_url}/api/v1/catalog/export/csv"
    assert f'Web.Contents("{expected_url}"' in m_code
    assert "8501" not in m_code
    assert "/api/v1/export/csv" not in m_code
