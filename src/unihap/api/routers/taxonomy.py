"""
==============================================================================
FILE: src/unihap/api/routers/taxonomy.py
MODULE: REST API — Taxonomy Admin
PURPOSE:
    GET /api/v1/taxonomy: the current effective taxonomy, grouped by Classpath.
    POST /api/v1/taxonomy/upload: replace or merge it from an uploaded CSV/XLSX.
    POST /api/v1/taxonomy/categories: add (or overwrite) one Classpath by hand.
    POST /api/v1/taxonomy/reset: revert to today's hardcoded default taxonomy.

    Every mutation persists through `TaxonomyStore` (`app.state.taxonomy_store`) and then
    calls `UniHAPPipeline.refresh_taxonomy` on the store's running pipeline so classification
    and attribute extraction pick up the change on the next catalog run - no API restart
    required, matching how `catalog.py`'s upload/reset re-run the pipeline in place via
    `ProductStore.reload`.
==============================================================================
"""

import tempfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile

from unihap.api import schemas
from unihap.core.exceptions import IngestError
from unihap.core.models import TaxonomyAttribute, TaxonomyCategory
from unihap.core.taxonomy_store import TaxonomyStore, split_classpath

router = APIRouter(prefix="/api/v1/taxonomy", tags=["taxonomy"])

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def _get_taxonomy_store(request: Request) -> TaxonomyStore:
    return request.app.state.taxonomy_store


def _to_out(cat: TaxonomyCategory) -> schemas.TaxonomyCategoryOut:
    return schemas.TaxonomyCategoryOut(
        classpath=cat.classpath,
        attributes=[
            schemas.TaxonomyAttributeEntryOut(label=a.label, values=a.values, uom=a.uom) for a in cat.attributes
        ],
    )


def _to_list_response(store: TaxonomyStore) -> schemas.TaxonomyListResponse:
    categories = store.list_effective()
    return schemas.TaxonomyListResponse(
        categories=[_to_out(c) for c in categories],
        total_categories=len(categories),
        total_attributes=sum(len(c.attributes) for c in categories),
        is_customized=store.is_customized,
    )


def _refresh_pipeline(request: Request, store: TaxonomyStore) -> None:
    pipeline = request.app.state.store.pipeline
    pipeline.refresh_taxonomy(
        taxonomy_dictionary=store.effective_dictionary(),
        taxonomy_categories=store.effective_graph_categories(),
    )


@router.get("", response_model=schemas.TaxonomyListResponse)
def list_taxonomy(request: Request) -> schemas.TaxonomyListResponse:
    return _to_list_response(_get_taxonomy_store(request))


@router.post("/categories", response_model=schemas.TaxonomyListResponse)
def add_category(body: schemas.TaxonomyCategoryIn, request: Request) -> schemas.TaxonomyListResponse:
    try:
        split_classpath(body.classpath)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    category = TaxonomyCategory(
        classpath=body.classpath.strip(),
        attributes=[TaxonomyAttribute(label=a.label, values=a.values, uom=a.uom) for a in body.attributes],
    )
    store = _get_taxonomy_store(request)
    store.add_category(category)
    _refresh_pipeline(request, store)
    return _to_list_response(store)


@router.post("/upload", response_model=schemas.TaxonomyListResponse)
async def upload_taxonomy(
    request: Request,
    file: UploadFile = File(...),
    mode: Literal["replace", "merge"] = Query(default="replace"),
) -> schemas.TaxonomyListResponse:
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

    store = _get_taxonomy_store(request)
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)

    try:
        store.upload_file(tmp_path, mode=mode)
    except IngestError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to process uploaded taxonomy: {e}") from e
    finally:
        tmp_path.unlink(missing_ok=True)

    _refresh_pipeline(request, store)
    return _to_list_response(store)


@router.post("/reset", response_model=schemas.TaxonomyListResponse)
def reset_taxonomy(request: Request) -> schemas.TaxonomyListResponse:
    store = _get_taxonomy_store(request)
    store.reset()
    _refresh_pipeline(request, store)
    return _to_list_response(store)
