"""
==============================================================================
FILE: src/unihap/core/models.py
MODULE: Core Data Models & Pydantic Schemas
PURPOSE:
    Defines the canonical data schemas for all UniHAP pipeline layers.
    Enforces type safety, JSON validation, provenance tracking, and quality status
    tagging across the entire enrichment lifecycle.

CLASSES:
    - StatusTag(Enum): AUTO_APPROVED, NEEDS_REVIEW, REJECTED, ABSTAINED.
    - ProvenanceSpan: Verifiable source citation (source URL, exact text span, confidence).
    - AttributeValue: Single extracted attribute with raw value, normalized value, UOM, and provenance.
    - Classpath: 3-tier taxonomy classification (Dept > Class > Fine).
    - ProductDescriptionSet: 5 standardized description tiers (Invoice <=40 CAPS, Mobile, Short, Long, Bullets).
    - ProductRecord: Raw un-enriched incoming supplier row.
    - EnrichedProductRecord: Fully enriched 12-layer product object.
    - PipelineResult: Summary result containing aggregate counts and processed records.
==============================================================================
"""

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class StatusTag(str, Enum):
    """Validation and review status for an enriched field or product."""

    AUTO_APPROVED = "auto-approved"
    NEEDS_REVIEW = "needs-review"
    REJECTED = "rejected"
    ABSTAINED = "abstained"
    # A record ingested but not yet run through L1-L11 - the async upload flow's
    # immediate placeholder state (see `ProductStore._build_placeholder`), distinct
    # from NEEDS_REVIEW (a real, scored pipeline outcome). Never set by the pipeline
    # itself, and excluded from every AUTO_APPROVED/NEEDS_REVIEW/REJECTED count since
    # none of those comparisons match it.
    PENDING = "pending"


class ProvenanceSpan(BaseModel):
    """Source evidence span backing any extracted attribute fact."""

    source_url: str = Field(description="URL of the official manufacturer domain page")
    exact_text_span: str = Field(description="Exact character span retrieved from markdown/table")
    retrieval_method: str = Field(default="crawl4ai_scrape", description="Method used to fetch page")
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0)


class AttributeValue(BaseModel):
    """Represents an extracted and normalized attribute value with provenance."""

    attribute_name: str
    raw_value: Optional[str] = None
    normalized_value: Optional[str] = None
    uom: Optional[str] = None
    in_lov: bool = Field(default=False, description="Whether normalized value belongs to List of Values")
    provenance: Optional[ProvenanceSpan] = None
    status: StatusTag = StatusTag.NEEDS_REVIEW
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class Classpath(BaseModel):
    """Hierarchical taxonomy classification (Dept > Class > Fine)."""

    department: str
    category_class: str
    fine_category: str
    raw_string: str = ""
    confidence: float = 1.0
    stage: str = "keyword"  # keyword, embedding, or groq_tie_break

    @property
    def full_path(self) -> str:
        return f"{self.department} > {self.category_class} > {self.fine_category}"


class ProductDescriptionSet(BaseModel):
    """5 standardized description formats generated from validated attributes."""

    invoice_caps: str = Field(default="", max_length=40, description="<=40 characters, ALL CAPS")
    mobile: str = Field(default="", description="60-80 characters for mobile viewport")
    short_title: str = Field(default="", description="Standard e-commerce title")
    long_desc: str = Field(default="", description="Detailed narrative description")
    retail_bullet_points: List[str] = Field(default_factory=list, description="Key selling bullet points")


class ProductRecord(BaseModel):
    """Raw incoming product record from messy XLSX / CSV catalog."""

    row_id: str = Field(description="Unique row or SKU identifier")
    raw_mpn: Optional[str] = Field(default=None, alias="MPN")
    raw_manufacturer: Optional[str] = Field(default=None, alias="Manufacturer")
    raw_brand: Optional[str] = Field(default=None, alias="Brand")
    raw_description: Optional[str] = Field(default=None, alias="Description")
    raw_attributes: Dict[str, Any] = Field(default_factory=dict)


class EnrichedProductRecord(BaseModel):
    """Complete 12-layer enriched product deliverable."""

    row_id: str
    mpn: str
    part_desc: Optional[str] = None
    part_manuf: Optional[str] = None
    canonical_manufacturer: str
    canonical_brand: Optional[str] = None
    manufacturer_confidence: float = 1.0
    manufacturer_domain: Optional[str] = None
    spec_source_url: Optional[str] = None

    # L2 Classification
    classification: Optional[Classpath] = None

    # L6 & L7 Attributes
    attributes: Dict[str, AttributeValue] = Field(default_factory=dict)

    # L8 Descriptions
    descriptions: ProductDescriptionSet = Field(default_factory=ProductDescriptionSet)

    # L9 Overall Status & Quality Scoring
    overall_confidence: float = 0.0
    overall_status: StatusTag = StatusTag.NEEDS_REVIEW
    provenance_coverage_pct: float = 0.0
    lov_conformance_pct: float = 0.0

    # L11 Assets
    verified_image_urls: List[str] = Field(default_factory=list)
    spec_sheet_pdf_urls: List[str] = Field(default_factory=list)

    # Audit Trail
    audit_trail: List[str] = Field(default_factory=list)


class PipelineResult(BaseModel):
    """Aggregate result from executing the UniHAP enrichment pipeline."""

    total_processed: int = 0
    auto_approved_count: int = 0
    needs_review_count: int = 0
    rejected_count: int = 0
    records: List[EnrichedProductRecord] = Field(default_factory=list)
    execution_time_seconds: float = 0.0


class TaxonomyAttribute(BaseModel):
    """One `(Classpath, Attribute)` row's LOV shape, matching the reference file format
    the hackathon organizers described: `Attribute Label | Attribute Values | UOM`."""

    label: str = Field(min_length=1, max_length=200)
    values: List[str] = Field(default_factory=list)
    uom: Optional[str] = Field(default=None, max_length=50)


class TaxonomyCategory(BaseModel):
    """One Classpath's full attribute schema - the unit the Taxonomy admin store persists,
    uploads are parsed into, and `TaxonomyStore` converts into the shapes `ProductClassifier`
    and `TaxonomyGraph` consume. `classpath` uses the same `"Dept>Class>Fine"` (no spaces)
    format as `DeliveryFormatExporter`'s `Classpath` output column, not `Classpath.full_path`'s
    `" > "` spacing - see `unihap.core.taxonomy_store.space_format`."""

    classpath: str = Field(min_length=1, max_length=500)
    attributes: List[TaxonomyAttribute] = Field(default_factory=list)
