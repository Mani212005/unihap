"""
==============================================================================
FILE: src/unihap/api/routers/catalog.py
MODULE: REST API — Catalog Source Control & Delivery Export
PURPOSE:
    GET /api/v1/catalog/source, POST /api/v1/catalog/reset, POST /api/v1/catalog/upload,
    and GET /api/v1/catalog/export/csv. Mirrors Streamlit's sidebar "Data Input &
    Execution" panel (`app.py:98-139`) - choose the bundled sample or upload a custom
    CSV/XLSX and re-run the full 12-layer pipeline - plus its 252-column delivery CSV
    download button (`app.py:181-189`). Every re-run goes through the same
    `UniHAPPipeline.run` the CLI's `run` command uses, via `ProductStore.reload`.
==============================================================================
"""

import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile

from unihap.api import schemas
from unihap.api.store import DEFAULT_CATALOG_PATH, ProductStore
from unihap.core.delivery_format import DELIVERY_HEADERS, DeliveryFormatExporter

router = APIRouter(prefix="/api/v1/catalog", tags=["catalog"])

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def _get_store(request: Request) -> ProductStore:
    return request.app.state.store


def _to_source_info(store: ProductStore) -> schemas.CatalogSourceInfo:
    if not store.is_loaded or store.catalog_file is None or store.last_result is None:
        return schemas.CatalogSourceInfo(loaded=False)
    return schemas.CatalogSourceInfo(
        loaded=True,
        filename=store.catalog_file.name,
        is_bundled_sample=store.catalog_file.resolve() == DEFAULT_CATALOG_PATH.resolve(),
        loaded_at=store.loaded_at,
        total_processed=store.last_result.total_processed,
        auto_approved_count=store.last_result.auto_approved_count,
        needs_review_count=store.last_result.needs_review_count,
        rejected_count=store.last_result.rejected_count,
        execution_time_seconds=store.last_result.execution_time_seconds,
    )


@router.get("/source", response_model=schemas.CatalogSourceInfo)
def get_source(request: Request) -> schemas.CatalogSourceInfo:
    return _to_source_info(_get_store(request))


@router.post("/reset", response_model=schemas.CatalogSourceInfo)
def reset_to_sample(request: Request) -> schemas.CatalogSourceInfo:
    if not DEFAULT_CATALOG_PATH.exists():
        raise HTTPException(status_code=404, detail="Bundled sample catalog is not available on this server")
    store = _get_store(request)
    store.reload(DEFAULT_CATALOG_PATH)
    return _to_source_info(store)


@router.post("/clear", response_model=schemas.CatalogSourceInfo)
def clear_catalog(request: Request) -> schemas.CatalogSourceInfo:
    store = _get_store(request)
    store.clear()
    return _to_source_info(store)


@router.post("/upload", response_model=schemas.CatalogSourceInfo)
async def upload_catalog(request: Request, file: UploadFile = File(...)) -> schemas.CatalogSourceInfo:
    original_name = Path(file.filename or "").name
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400, detail=f"Unsupported file type '{suffix or '(none)'}'. Upload a .csv or .xlsx file."
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=400, detail=f"Uploaded file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit."
        )

    store = _get_store(request)
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        store.reload(tmp_path)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to process uploaded catalog: {e}") from e
    finally:
        tmp_path.unlink(missing_ok=True)

    # Uploaded content is already fully ingested into memory; keep the original filename
    # (not the temp path) visible in source info for display purposes only.
    store.catalog_file = Path(original_name)
    return _to_source_info(store)


@router.get("/export/csv")
def export_delivery_csv(request: Request) -> Response:
    store = _get_store(request)
    records = store.all()
    if not records:
        raise HTTPException(status_code=404, detail="No catalog records available to export.")
    csv_bytes = DeliveryFormatExporter.export_to_csv_bytes(records)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="unihap_252_column_delivery.csv"'},
    )


@router.get("/export/preview", response_model=schemas.DeliveryPreviewResponse)
def preview_delivery_export(
    request: Request,
    page: int = 1,
    limit: int = 25,
) -> schemas.DeliveryPreviewResponse:
    """JSON page of the same 252-column grid `export/csv` streams - the Output page's
    table preview reads this instead of parsing the downloaded CSV client-side."""
    page = max(page, 1)
    limit = max(1, min(limit, 200))
    store = _get_store(request)
    records = store.all()
    total = len(records)
    start = (page - 1) * limit
    page_records = records[start : start + limit]
    rows = [DeliveryFormatExporter.record_to_delivery_row(r) for r in page_records]
    return schemas.DeliveryPreviewResponse(
        columns=DELIVERY_HEADERS,
        rows=rows,
        total=total,
        page=page,
        limit=limit,
        has_next=start + limit < total,
    )
