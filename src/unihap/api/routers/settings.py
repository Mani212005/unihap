"""
==============================================================================
FILE: src/unihap/api/routers/settings.py
MODULE: REST API — System Settings & 10x Scale Engine
PURPOSE:
    Mirrors Streamlit's System Settings & 10x Scale tab (`app.py:481-563`):
      - GET  /api/v1/settings/config          Read-only display of the pipeline's real
                                               operative thresholds/model/blocklist config.
      - POST /api/v1/settings/scale-benchmark Runs a live `ScaleEngine.benchmark_scale_capacity`
                                               against the bundled sample catalog.
      - GET  /api/v1/settings/schema-org/preview  Schema.org JSON-LD for one sample record.
      - GET  /api/v1/settings/schema-org/export   Batch Schema.org JSON-LD download.

    `config` reports the values that actually gate behavior (see
    `schemas.SystemConfigResponse` docstring) rather than Streamlit's disconnected
    threshold/model/temperature widgets, and says so via `thresholds_are_configurable`.
==============================================================================
"""

from fastapi import APIRouter, HTTPException, Request, Response

from unihap.api import schemas
from unihap.api.store import DEFAULT_CATALOG_PATH
from unihap.config import settings as app_settings
from unihap.core.scale_engine import ScaleEngine
from unihap.core.schema_org import SchemaOrgExporter
from unihap.layers.l4_discovery.discovery import BLOCKLISTED_DOMAINS

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


@router.get("/config", response_model=schemas.SystemConfigResponse)
def get_config(request: Request) -> schemas.SystemConfigResponse:
    validator = request.app.state.store.pipeline.validator
    return schemas.SystemConfigResponse(
        auto_approve_threshold_pct=round(validator.auto_thresh * 100, 1),
        needs_review_threshold_pct=round(validator.review_thresh * 100, 1),
        groq_primary_model=app_settings.groq_model,
        groq_fallback_models=app_settings.groq_fallback_models,
        extraction_temperature=0.0,
        json_schema_mode_enforced=True,
        groq_api_key_configured=bool(app_settings.groq_api_key),
        blocked_domains=sorted(BLOCKLISTED_DOMAINS),
        thresholds_are_configurable=False,
    )


@router.post("/scale-benchmark", response_model=schemas.ScaleBenchmarkResponse)
def run_scale_benchmark(body: schemas.ScaleBenchmarkRequest) -> schemas.ScaleBenchmarkResponse:
    if not DEFAULT_CATALOG_PATH.exists():
        raise HTTPException(
            status_code=404, detail="Bundled sample catalog is not available on this server for benchmarking."
        )
    engine = ScaleEngine(max_workers=body.workers)
    report = engine.benchmark_scale_capacity(DEFAULT_CATALOG_PATH)
    return schemas.ScaleBenchmarkResponse(**report)


@router.get("/schema-org/preview", response_model=schemas.SchemaOrgPreviewResponse)
def schema_org_preview(request: Request) -> schemas.SchemaOrgPreviewResponse:
    records = request.app.state.store.all()
    if not records:
        raise HTTPException(status_code=404, detail="No records available to preview.")
    sample = records[0]
    return schemas.SchemaOrgPreviewResponse(mpn=sample.mpn, jsonld=SchemaOrgExporter.to_jsonld_dict(sample))


@router.get("/schema-org/export")
def schema_org_export(request: Request) -> Response:
    records = request.app.state.store.all()
    if not records:
        raise HTTPException(status_code=404, detail="No records available to export.")
    body = SchemaOrgExporter.export_batch_jsonld(records)
    return Response(
        content=body,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="unihap_schema_org_batch.json"'},
    )
