"""
==============================================================================
FILE: src/unihap/api/routers/metrics.py
MODULE: REST API — Metrics Endpoint
PURPOSE:
    GET /api/v1/metrics: dashboard/landing-page stats computed live from the
    ProductStore's real pipeline records - counts, percentages, and quality averages.
    `trend` is returned empty: this API has no historical time-series storage, and
    this codebase's own audit history is why fabricated per-day numbers are refused
    here rather than synthesized to fill the frontend's TrendPoint[] shape.
==============================================================================
"""

from statistics import mean

from fastapi import APIRouter, Request

from unihap.api import schemas
from unihap.api.store import ProductStore
from unihap.core.models import StatusTag

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])


@router.get("", response_model=schemas.MetricsResponse)
def get_metrics(request: Request) -> schemas.MetricsResponse:
    store: ProductStore = request.app.state.store
    records = store.all()
    total = len(records)

    def _pct(count: int) -> float:
        return round(count / total * 100, 2) if total else 0.0

    auto_approved = sum(1 for r in records if r.overall_status == StatusTag.AUTO_APPROVED)
    needs_review = sum(1 for r in records if r.overall_status == StatusTag.NEEDS_REVIEW)
    rejected = sum(1 for r in records if r.overall_status == StatusTag.REJECTED)

    return schemas.MetricsResponse(
        total_products=total,
        auto_approved_count=auto_approved,
        auto_approved_pct=_pct(auto_approved),
        needs_review_count=needs_review,
        needs_review_pct=_pct(needs_review),
        rejected_count=rejected,
        rejected_pct=_pct(rejected),
        avg_confidence=round(mean(r.overall_confidence for r in records), 4) if total else 0.0,
        avg_lov_conformance_pct=round(mean(r.lov_conformance_pct for r in records), 2) if total else 0.0,
        avg_provenance_coverage_pct=round(mean(r.provenance_coverage_pct for r in records), 2) if total else 0.0,
        last_updated=store.loaded_at,
        trend=[],
    )
