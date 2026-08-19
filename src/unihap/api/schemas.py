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
from typing import List, Optional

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
    confidence: float
    status: str
    evidence_count: int
    attribute_count: int
    created_at: datetime
    updated_at: datetime


class ProductDetail(ProductSummary):
    manufacturer_domain: Optional[str] = None
    spec_source_url: Optional[str] = None
    manufacturer_confidence: float
    lov_conformance_pct: float
    provenance_coverage_pct: float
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
    last_updated: datetime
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
