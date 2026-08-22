"""
==============================================================================
FILE: tests/test_api_catalog.py
MODULE: FastAPI REST Backend — Catalog Source Control & Delivery Export Tests
PURPOSE:
    Exercises GET /api/v1/catalog/source, POST /api/v1/catalog/reset,
    POST /api/v1/catalog/upload, and GET /api/v1/catalog/export/csv against the real
    pipeline - mirrors Streamlit's sidebar "Data Input & Execution" panel
    (`app.py:98-139`) and its 252-column delivery CSV download button (`app.py:181-189`).
==============================================================================
"""

import csv
import io
import threading

from unihap.api.store import DEFAULT_CATALOG_PATH
from unihap.core.delivery_format import DELIVERY_HEADERS

# --- GET /api/v1/catalog/source -------------------------------------------------------


def test_get_source_happy_path(client):
    r = client.get("/api/v1/catalog/source")
    assert r.status_code == 200
    body = r.json()
    assert body["filename"] == "sample_catalog.csv"
    assert body["is_bundled_sample"] is False
    assert body["total_processed"] == 4


# --- POST /api/v1/catalog/reset -------------------------------------------------------


def test_reset_to_bundled_sample_happy_path(client):
    r = client.post("/api/v1/catalog/reset")
    assert r.status_code == 200
    body = r.json()
    assert body["is_bundled_sample"] is True
    assert body["filename"] == DEFAULT_CATALOG_PATH.name
    # The response comes back as soon as the file is parsed - the real pipeline run
    # happens in a background thread - so the 1,000 rows are already visible as raw
    # placeholder records, but not yet fully processed.
    assert body["is_processing"] is True
    assert body["total_processed"] == 0

    # The catalog list must immediately reflect the newly loaded 1,000-row sample's
    # raw rows, not the original 4-row fixture catalog.
    products = client.get("/api/v1/products?limit=1").json()
    assert products["total"] == 1000

    # 1,000 rows of real (non-stubbed) L4 manufacturer-domain discovery against a
    # warm on-disk cache - generous but bounded, same real-network cost this test
    # paid synchronously before this endpoint became async.
    assert client.app.state.store.wait_until_idle(timeout=300.0)
    body = client.get("/api/v1/catalog/source").json()
    assert body["is_processing"] is False
    assert body["processing_failed"] is False
    assert body["total_processed"] == 1000


# --- POST /api/v1/catalog/upload ------------------------------------------------------


def _csv_upload(filename: str, content: bytes, content_type: str = "text/csv"):
    return {"file": (filename, io.BytesIO(content), content_type)}


def test_upload_catalog_happy_path(client):
    # A single-row catalog runs through the real (stubbed-L5) pipeline so fast that
    # the background run can finish before this test's next line even executes -
    # unlike `test_reset_to_bundled_sample_happy_path`'s 1,000 rows, there's no
    # reliable window here to observe the transient "still processing" state, so
    # this test only asserts the immediate response's shape plus the final settled
    # result. `test_store_async_processing.py` covers the transient placeholder
    # state deterministically with a controlled (mocked) background run instead.
    content = b"MPN,Manufacturer,Brand,Description,Finish\nUP-1,Acme Co,Acme,A test widget,Chrome\n"
    r = client.post("/api/v1/catalog/upload", files=_csv_upload("mini_catalog.csv", content))
    assert r.status_code == 200
    body = r.json()
    assert body["filename"] == "mini_catalog.csv"
    assert body["is_bundled_sample"] is False

    assert client.app.state.store.wait_until_idle(timeout=30.0)
    body = client.get("/api/v1/catalog/source").json()
    assert body["is_processing"] is False
    assert body["processing_failed"] is False
    assert body["total_processed"] == 1

    products = client.get("/api/v1/products").json()
    assert products["total"] == 1
    assert products["items"][0]["mpn"] == "UP-1"
    assert products["items"][0]["status"] != "pending"


def test_upload_catalog_rejects_unsupported_extension(client):
    r = client.post("/api/v1/catalog/upload", files=_csv_upload("notes.txt", b"hello", "text/plain"))
    assert r.status_code == 400
    assert ".txt" in r.json()["detail"]


def test_upload_catalog_rejects_empty_file(client):
    r = client.post("/api/v1/catalog/upload", files=_csv_upload("empty.csv", b""))
    assert r.status_code == 400


def test_upload_catalog_rejects_oversized_file(client):
    oversized = b"a" * (20 * 1024 * 1024 + 1)
    r = client.post("/api/v1/catalog/upload", files=_csv_upload("huge.csv", oversized))
    assert r.status_code == 400
    assert "MB limit" in r.json()["detail"]


def test_upload_catalog_does_not_replace_store_on_parse_failure(client):
    # A malformed XLSX (not a real spreadsheet) fails ingestion; the store must keep
    # serving the previously loaded catalog rather than being left half-replaced.
    r = client.post("/api/v1/catalog/upload", files=_csv_upload("broken.xlsx", b"not a real xlsx file", "application/octet-stream"))
    assert r.status_code == 400

    products = client.get("/api/v1/products").json()
    assert products["total"] == 4


def test_upload_catalog_background_failure_reports_processing_failed(client, pipeline, monkeypatch):
    # Unlike a parse failure (which raises synchronously before any state is
    # touched), a failure inside the background pipeline run happens after raw
    # placeholder rows are already visible - the store must land in a clear
    # "processing failed" state rather than an indefinite "processing" spinner, and
    # must not wipe out the placeholder rows already shown. `release` holds the
    # background run open until the test has inspected the immediate "still
    # processing" response, since an instant mocked failure would otherwise race
    # the HTTP response itself (a real pipeline run never resolves that fast).
    release = threading.Event()

    def _raise(raw_records, **kwargs):
        release.wait(timeout=5)
        raise RuntimeError("simulated background pipeline crash")

    monkeypatch.setattr(pipeline, "run_records", _raise)

    content = b"MPN,Manufacturer,Brand,Description\nUP-9,Acme Co,Acme,A test widget\n"
    r = client.post("/api/v1/catalog/upload", files=_csv_upload("mini2.csv", content))
    assert r.status_code == 200
    assert r.json()["is_processing"] is True

    release.set()
    assert client.app.state.store.wait_until_idle(timeout=10.0)
    body = client.get("/api/v1/catalog/source").json()
    assert body["is_processing"] is False
    assert body["processing_failed"] is True
    assert "simulated background pipeline crash" in body["processing_error"]
    assert body["total_processed"] == 0

    # The raw row placeholder is still there - not a broken/empty page.
    products = client.get("/api/v1/products").json()
    assert products["total"] == 1
    assert products["items"][0]["status"] == "pending"


# --- GET /api/v1/catalog/export/csv ---------------------------------------------------


def test_export_delivery_csv_happy_path(client):
    r = client.get("/api/v1/catalog/export/csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "unihap_252_column_delivery.csv" in r.headers["content-disposition"]

    reader = csv.reader(io.StringIO(r.text))
    header_row = next(reader)
    assert header_row == DELIVERY_HEADERS
    data_rows = list(reader)
    assert len(data_rows) == 4


def test_export_delivery_csv_matches_mpns(client):
    r = client.get("/api/v1/catalog/export/csv")
    reader = csv.DictReader(io.StringIO(r.text))
    mpns = {row["Mfg_Part_Num"] for row in reader}
    assert "K-596-BL" in mpns
