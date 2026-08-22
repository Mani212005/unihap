"""
==============================================================================
FILE: src/unihap/api/schemas.py
MODULE: REST API Request/Response Schemas
PURPOSE:
    Pydantic models for the FastAPI HITL review backend. These reconcile the
    frontend's field naming (flat `brand`/`department`/`classpath`, `id`) against the
    core domain models in `unihap.core.models` (`row_id`/`mpn`, nested `classification`)
    without renaming either side - the mapping lives in `api/routers/products.py`.
    Every request parameter is validated here against a strict type/allowlist before
    it reaches any data access, per this repo's security requirements.
==============================================================================
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class StatusFilter(str, Enum):
    all = "all"
    auto_approved = "auto-approved"
    needs_review = "needs-review"
    rejected = "rejected"


class SortOption(str, Enum):
    confidence_desc = "confidence_desc"
    confidence_asc = "confidence_asc"
    name_asc = "name_asc"
    created_desc = "created_desc"


class BulkAction(str, Enum):
    approve = "approve"
    reject = "reject"


class EvidenceSpanOut(BaseModel):
    source_url: str
    exact_text_span: str
    retrieval_method: str
    confidence_score: float


class AttributeOut(BaseModel):
    name: str
    raw_value: Optional[str] = None
    normalized_value: Optional[str] = None
    uom: Optional[str] = None
    in_lov: bool
    status: str
    confidence: float
    evidence: Optional[EvidenceSpanOut] = None


class DescriptionSetOut(BaseModel):
    invoice_caps: str
    mobile: str
    short_title: str
    long_desc: str
    retail_bullet_points: List[str]


class ProductSummary(BaseModel):
    id: str
    sku: str
    mpn: str
    name: str
    brand: str
    manufacturer: str
    classpath: str
    department: str
    category_class: str
    fine_category: str
    confidence: float
    status: str
    evidence_count: int
    attribute_count: int
    manufacturer_domain: Optional[str] = None
    spec_source_url: Optional[str] = None
    manufacturer_confidence: float
    lov_conformance_pct: float
    provenance_coverage_pct: float
    image_count: int
    spec_sheet_count: int
    created_at: datetime
    updated_at: datetime


class ProductDetail(ProductSummary):
    attributes: List[AttributeOut]
    descriptions: DescriptionSetOut
    audit_trail: List[str]
    approved_by: Optional[str] = None
    approval_notes: Optional[str] = None


class ProductPage(BaseModel):
    items: List[ProductSummary]
    total: int
    page: int
    limit: int
    has_next: bool


class TrendPoint(BaseModel):
    date: str
    auto_approved_pct: float
    total: int


class MetricsResponse(BaseModel):
    total_products: int
    auto_approved_count: int
    auto_approved_pct: float
    needs_review_count: int
    needs_review_pct: float
    rejected_count: int
    rejected_pct: float
    avg_confidence: float
    avg_lov_conformance_pct: float
    avg_provenance_coverage_pct: float
    last_updated: Optional[datetime] = None
    trend: List[TrendPoint]


class ApprovalRequest(BaseModel):
    curator: str = Field(min_length=1, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=2000)


class BulkActionRequest(BaseModel):
    product_ids: List[str] = Field(min_length=1, max_length=500)
    action: BulkAction
    curator: str = Field(default="curator", min_length=1, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=2000)


class BulkActionResult(BaseModel):
    success_count: int
    failed_count: int
    results: List[ProductSummary]


class AttributeCorrectionRequest(BaseModel):
    attribute: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1, max_length=2000)
    curator: str = Field(min_length=1, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=2000)


# --- Catalog source control (Data Source panel + pipeline re-run) -------------------


class DeliveryPreviewResponse(BaseModel):
    """A page of the same 252-column delivery grid `GET /catalog/export/csv` streams,
    rendered as JSON rows so the Output page can preview it in a table without a second,
    client-side CSV-parsing data path."""

    columns: List[str]
    rows: List[Dict[str, str]]
    total: int
    page: int
    limit: int
    has_next: bool


class CatalogSourceInfo(BaseModel):
    """`loaded=False` is the API's genuine first-run/no-catalog state (see
    `ProductStore.is_loaded`): every field below it is meaningless until a user
    uploads a catalog or resets to the bundled sample, so they default to empty/zero
    rather than being omitted.

    `loaded=True` no longer implies the pipeline has finished: `POST /catalog/upload`
    and `/reset` return as soon as the raw rows are parsed, while the real 12-layer
    enrichment runs in a background thread. `is_processing`/`processing_completed`/
    `processing_total` let the frontend poll this endpoint and show a live progress
    indicator instead of blocking; `total_processed`/`auto_approved_count`/etc. stay
    at 0 until processing finishes. `processing_failed`/`processing_error` surface a
    background run that raised, so the frontend can show a clear error with a retry
    path instead of an indefinite "processing" spinner."""

    loaded: bool
    filename: Optional[str] = None
    is_bundled_sample: bool = False
    loaded_at: Optional[datetime] = None
    is_processing: bool = False
    processing_completed: int = 0
    processing_total: int = 0
    processing_failed: bool = False
    processing_error: Optional[str] = None
    total_processed: int = 0
    auto_approved_count: int = 0
    needs_review_count: int = 0
    rejected_count: int = 0
    execution_time_seconds: float = 0.0


# --- Taxonomy Admin --------------------------------------------------------------------


class TaxonomyAttributeIn(BaseModel):
    label: str = Field(min_length=1, max_length=200)
    values: List[str] = Field(default_factory=list, max_length=500)
    uom: Optional[str] = Field(default=None, max_length=50)


class TaxonomyCategoryIn(BaseModel):
    classpath: str = Field(min_length=1, max_length=500)
    attributes: List[TaxonomyAttributeIn] = Field(default_factory=list, max_length=200)


class TaxonomyAttributeEntryOut(BaseModel):
    label: str
    values: List[str]
    uom: Optional[str] = None


class TaxonomyCategoryOut(BaseModel):
    classpath: str
    attributes: List[TaxonomyAttributeEntryOut]


class TaxonomyListResponse(BaseModel):
    categories: List[TaxonomyCategoryOut]
    total_categories: int
    total_attributes: int
    is_customized: bool


# --- Knowledge Graph Visualizer ------------------------------------------------------


class TaxonomyAttributeOut(BaseModel):
    name: str
    allowed_values: List[str]


class TaxonomySchemaOut(BaseModel):
    classpath: str
    attributes: List[TaxonomyAttributeOut]
    cypher_snippet: str


class KnowledgeGraphSchemasResponse(BaseModel):
    schemas: List[TaxonomySchemaOut]


# --- Ground Truth Benchmark -----------------------------------------------------------


class GroundTruthBenchmarkResponse(BaseModel):
    ground_truth_total_rows: int
    matched_evaluated_rows: int
    manufacturer_accuracy_pct: float
    department_accuracy_pct: float
    class_accuracy_pct: float
    fine_category_accuracy_pct: float
    invoice_desc_compliance_pct: float
    mobile_desc_compliance_pct: float
    spec_url_coverage_pct: float


# --- System Settings & 10x Scale Engine ------------------------------------------------


class SystemConfigResponse(BaseModel):
    """Read-only display of the pipeline's actual operative configuration.

    Streamlit's threshold/model/temperature/JSON-mode controls (`app.py:491-509`) are
    local widget state that is never wired back into `QualityValidator`, `settings`, or
    the Groq call sites (`temperature=0.0` and `response_format={"type":"json_object"}`
    are hardcoded at both Groq call sites) - so this reports the values that actually
    gate pipeline behavior, not the dead `settings.confidence_auto_approve`/
    `confidence_needs_review` fields, and marks them non-configurable rather than
    exposing editable controls that would silently do nothing.
    """

    auto_approve_threshold_pct: float
    needs_review_threshold_pct: float
    groq_primary_model: str
    groq_fallback_models: List[str]
    extraction_temperature: float
    json_schema_mode_enforced: bool
    groq_api_key_configured: bool
    blocked_domains: List[str]
    thresholds_are_configurable: bool


class ScaleBenchmarkRequest(BaseModel):
    workers: int = Field(default=16, ge=2, le=64)


class ScaleBenchmarkResponse(BaseModel):
    sample_size_skus: int
    avg_latency_seconds: float
    throughput_skus_per_sec: float
    throughput_skus_per_hour: float
    extrapolated_monthly_capacity: float
    unilog_baseline_monthly: int
    unilog_target_5x_monthly: int
    unihap_target_10x_monthly: int
    scale_multiple_vs_unilog_baseline: str
    scale_multiple_vs_unilog_target: str
    meets_10x_goal: bool
    records_processed: int


class SchemaOrgPreviewResponse(BaseModel):
    mpn: str
    jsonld: Dict[str, Any]


# --- Live Sheets/Excel/Webhook Sync ---------------------------------------------------


class SyncApiKeyResponse(BaseModel):
    api_key: str


class SyncSnippetsResponse(BaseModel):
    api_key: str
    google_apps_script: str
    excel_power_query: str


class WebhookPushRequest(BaseModel):
    webhook_url: str = Field(min_length=1, max_length=2000)


class WebhookPushResponse(BaseModel):
    status_code: int
    success: bool
    response_text: str


# --- Omnichannel Content Syndication --------------------------------------------------


class SyndicationChannel(str, Enum):
    amazon = "amazon"
    quick_commerce = "quick_commerce"
    b2b_industrial = "b2b_industrial"
    d2c_shopify = "d2c_shopify"
