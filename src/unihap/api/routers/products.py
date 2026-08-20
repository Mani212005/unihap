"""
==============================================================================
FILE: src/unihap/api/routers/products.py
MODULE: REST API — Products Endpoints
PURPOSE:
    GET /api/v1/products, GET /api/v1/products/{id}, approve/reject, and bulk-action.
    Translates between the core EnrichedProductRecord domain model and the frontend's
    flat ProductSummary/ProductDetail contract, and re-validates every query parameter
    (page, limit, status, search, sort) against a strict allowlist/type before it
    touches ProductStore - the frontend already validates client-side, but this layer
    never trusts that.
==============================================================================
"""

from typing import Callable, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from unihap.api import schemas
from unihap.api.store import ProductStore
from unihap.core.models import AttributeValue, EnrichedProductRecord

router = APIRouter(prefix="/api/v1/products", tags=["products"])


def _attribute_out(name: str, av: AttributeValue) -> schemas.AttributeOut:
    evidence = None
    if av.provenance is not None:
        evidence = schemas.EvidenceSpanOut(
            source_url=av.provenance.source_url,
            exact_text_span=av.provenance.exact_text_span,
            retrieval_method=av.provenance.retrieval_method,
            confidence_score=av.provenance.confidence_score,
        )
    return schemas.AttributeOut(
        name=name,
        raw_value=av.raw_value,
        normalized_value=av.normalized_value,
        uom=av.uom,
        in_lov=av.in_lov,
        status=av.status.value,
        confidence=av.confidence,
        evidence=evidence,
    )


def _evidence_count(rec: EnrichedProductRecord) -> int:
    return sum(1 for a in rec.attributes.values() if a.provenance is not None)


def _to_summary(store: ProductStore, rec: EnrichedProductRecord) -> schemas.ProductSummary:
    return schemas.ProductSummary(
        id=rec.row_id,
        sku=rec.row_id,
        mpn=rec.mpn,
        name=rec.descriptions.short_title or rec.mpn,
        # canonical_brand is Optional on the domain model but the frontend types `brand`
        # as a non-nullable string; fall back to the (always-present) manufacturer rather
        # than emit null into a field the UI renders directly.
        brand=rec.canonical_brand or rec.canonical_manufacturer,
        manufacturer=rec.canonical_manufacturer,
        classpath=rec.classification.full_path if rec.classification else "",
        department=rec.classification.department if rec.classification else "",
        category_class=rec.classification.category_class if rec.classification else "",
        fine_category=rec.classification.fine_category if rec.classification else "",
        confidence=rec.overall_confidence,
        status=rec.overall_status.value,
        evidence_count=_evidence_count(rec),
        attribute_count=len(rec.attributes),
        manufacturer_domain=rec.manufacturer_domain,
        spec_source_url=rec.spec_source_url,
        manufacturer_confidence=rec.manufacturer_confidence,
        lov_conformance_pct=rec.lov_conformance_pct,
        provenance_coverage_pct=rec.provenance_coverage_pct,
        image_count=len(rec.verified_image_urls),
        spec_sheet_count=len(rec.spec_sheet_pdf_urls),
        created_at=store.created_at(rec.row_id),
        updated_at=store.updated_at(rec.row_id),
    )


def _to_detail(store: ProductStore, rec: EnrichedProductRecord) -> schemas.ProductDetail:
    summary = _to_summary(store, rec)
    approval = store.approval_meta(rec.row_id)
    return schemas.ProductDetail(
        **summary.model_dump(),
        attributes=[_attribute_out(name, av) for name, av in rec.attributes.items()],
        descriptions=schemas.DescriptionSetOut(**rec.descriptions.model_dump()),
        audit_trail=rec.audit_trail,
        approved_by=approval["approved_by"],
        approval_notes=approval["approval_notes"],
    )


_SORT_SPECS: dict[schemas.SortOption, tuple[Callable[[schemas.ProductSummary], object], bool]] = {
    schemas.SortOption.confidence_desc: (lambda s: s.confidence, True),
    schemas.SortOption.confidence_asc: (lambda s: s.confidence, False),
    schemas.SortOption.name_asc: (lambda s: s.name.lower(), False),
    schemas.SortOption.created_desc: (lambda s: s.created_at, True),
}


def _get_store(request: Request) -> ProductStore:
    return request.app.state.store


@router.get("", response_model=schemas.ProductPage)
def list_products(
    request: Request,
    page: int = Query(default=1, ge=1, description="1-indexed page number"),
    limit: int = Query(default=25, ge=1, le=500, description="Page size"),
    status: schemas.StatusFilter = Query(default=schemas.StatusFilter.all),
    search: Optional[str] = Query(default=None, max_length=200),
    sort: schemas.SortOption = Query(default=schemas.SortOption.confidence_desc),
) -> schemas.ProductPage:
    store = _get_store(request)
    summaries = [_to_summary(store, rec) for rec in store.all()]

    if status != schemas.StatusFilter.all:
        summaries = [s for s in summaries if s.status == status.value]

    if search and search.strip():
        q = search.strip().lower()
        summaries = [
            s
            for s in summaries
            if q in s.name.lower() or q in s.sku.lower() or q in s.mpn.lower() or q in s.brand.lower()
        ]

    key_fn, reverse = _SORT_SPECS[sort]
    summaries.sort(key=key_fn, reverse=reverse)

    total = len(summaries)
    start = (page - 1) * limit
    page_items = summaries[start : start + limit]
    has_next = start + limit < total

    return schemas.ProductPage(items=page_items, total=total, page=page, limit=limit, has_next=has_next)


@router.post("/bulk-action", response_model=schemas.BulkActionResult)
def bulk_action(body: schemas.BulkActionRequest, request: Request) -> schemas.BulkActionResult:
    store = _get_store(request)
    results: List[schemas.ProductSummary] = []
    failed_count = 0

    for product_id in body.product_ids:
        if body.action == schemas.BulkAction.approve:
            rec = store.approve(product_id, curator=body.curator, notes=body.notes)
        else:
            rec = store.reject(product_id, curator=body.curator, notes=body.notes)

        if rec is None:
            failed_count += 1
        else:
            results.append(_to_summary(store, rec))

    return schemas.BulkActionResult(success_count=len(results), failed_count=failed_count, results=results)


@router.get("/{product_id}", response_model=schemas.ProductDetail)
def get_product(product_id: str, request: Request) -> schemas.ProductDetail:
    store = _get_store(request)
    rec = store.get(product_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    return _to_detail(store, rec)


@router.post("/{product_id}/approve", response_model=schemas.ProductSummary)
def approve_product(product_id: str, body: schemas.ApprovalRequest, request: Request) -> schemas.ProductSummary:
    store = _get_store(request)
    rec = store.approve(product_id, curator=body.curator, notes=body.notes)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    return _to_summary(store, rec)


@router.post("/{product_id}/reject", response_model=schemas.ProductSummary)
def reject_product(product_id: str, body: schemas.ApprovalRequest, request: Request) -> schemas.ProductSummary:
    store = _get_store(request)
    rec = store.reject(product_id, curator=body.curator, notes=body.notes)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    return _to_summary(store, rec)


@router.post("/{product_id}/correct", response_model=schemas.ProductDetail)
def correct_attribute(
    product_id: str, body: schemas.AttributeCorrectionRequest, request: Request
) -> schemas.ProductDetail:
    store = _get_store(request)
    rec = store.get(product_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    if body.attribute not in rec.attributes:
        raise HTTPException(
            status_code=400, detail=f"Attribute '{body.attribute}' does not exist on product '{product_id}'"
        )
    updated = store.correct_attribute(product_id, body.attribute, body.value, curator=body.curator, notes=body.notes)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    return _to_detail(store, updated)
