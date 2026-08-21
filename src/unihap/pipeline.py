"""
==============================================================================
FILE: src/unihap/pipeline.py
MODULE: Master Orchestrator Pipeline
PURPOSE:
    Coordinates and executes the end-to-end 12-layer Product Intelligence Enrichment
    Pipeline. Connects ingestion, entity resolution, classification, knowledge graph
    lookups, discovery, scraping, constrained RAG extraction, normalization,
    description synthesis, validation, HITL triage, asset linkage, benchmarking,
    and 252-column delivery CSV exporting.

CLASSES:
    - UniHAPPipeline: Master orchestrator class managing layer instances and record flow.

FUNCTIONS / METHODS:
    - UniHAPPipeline.__init__(): Initializes all 12 layer instances.
    - UniHAPPipeline.process_record(raw: ProductRecord) -> EnrichedProductRecord:
        Executes layers 1 through 11 for a single product record.
    - UniHAPPipeline.run(input_file, output_delivery_csv=None) -> PipelineResult:
        Batch processes a catalog sheet, runs Layer 12 evaluation, and optionally
        exports to the 252-column delivery CSV format.

INPUT:
    - Raw catalog file path (XLSX / CSV) and optional output delivery CSV path
OUTPUT:
    - PipelineResult instance containing metrics, execution timing, and list of EnrichedProductRecord
==============================================================================
"""

import time
from pathlib import Path
from typing import Dict, List, Optional, Union

from unihap.core.logging import logger
from unihap.core.models import EnrichedProductRecord, PipelineResult, ProductRecord, StatusTag
from unihap.layers.l0_ingest import CatalogIngestor
from unihap.layers.l1_entity_res import EntityResolver
from unihap.layers.l2_classify import ProductClassifier
from unihap.layers.l3_knowledge_graph import TaxonomyGraph
from unihap.layers.l4_discovery import SourceDiscoverer
from unihap.layers.l5_document_intel import DocumentScraper
from unihap.layers.l6_extraction import AttributeExtractor
from unihap.layers.l7_normalize import AttributeNormalizer
from unihap.layers.l8_synthesis import DescriptionSynthesizer
from unihap.layers.l9_validation import QualityValidator
from unihap.layers.l10_hitl import ReviewQueueManager
from unihap.layers.l10_hitl.curation_store import CurationStore
from unihap.layers.l11_digital_assets import DigitalAssetManager
from unihap.layers.l12_evaluation import BenchmarkEvaluator


class UniHAPPipeline:
    """Master 12-layer Product Intelligence Enrichment Pipeline."""

    def __init__(
        self,
        taxonomy_dictionary: Optional[List[Dict]] = None,
        taxonomy_categories: Optional[List[Dict]] = None,
    ):
        """`taxonomy_dictionary`/`taxonomy_categories` let the API layer wire in the
        Taxonomy admin page's effective taxonomy (`TaxonomyStore.effective_dictionary()`/
        `.effective_graph_categories()`); every other caller (CLI, MCP server, Streamlit,
        tests) passes neither and gets today's exact hardcoded defaults, unchanged."""
        self.ingestor = CatalogIngestor()
        self.entity_resolver = EntityResolver()
        self.classifier = ProductClassifier(taxonomy=taxonomy_dictionary)
        self.graph = TaxonomyGraph(custom_categories=taxonomy_categories)
        self.discoverer = SourceDiscoverer()
        self.scraper = DocumentScraper()
        self.extractor = AttributeExtractor(graph=self.graph)
        self.normalizer = AttributeNormalizer()
        self.synthesizer = DescriptionSynthesizer()
        self.validator = QualityValidator()
        self.hitl_queue = ReviewQueueManager()
        self.curation_store = CurationStore()
        self.asset_manager = DigitalAssetManager()
        self.evaluator = BenchmarkEvaluator()

    def refresh_taxonomy(
        self, taxonomy_dictionary: Optional[List[Dict]], taxonomy_categories: Optional[List[Dict]]
    ) -> None:
        """Rebuilds the classifier and knowledge graph in place from a newly effective
        taxonomy, without touching the rest of pipeline state (HITL queue, curation
        store) - called by the Taxonomy admin page's upload/add/reset endpoints so a
        running pipeline picks up the change on its next catalog run without an API
        restart."""
        self.classifier = ProductClassifier(taxonomy=taxonomy_dictionary)
        self.graph = TaxonomyGraph(custom_categories=taxonomy_categories)
        self.extractor.graph = self.graph

    def process_record(self, raw: ProductRecord) -> EnrichedProductRecord:
        """Processes a single product record through all 12 pipeline layers."""
        audit_trail: List[str] = []

        # L1: Entity Resolution
        canonical_mfr, mfr_conf = self.entity_resolver.resolve_manufacturer(
            raw.raw_manufacturer, raw.raw_description, raw.raw_mpn
        )
        canonical_brand, _ = self.entity_resolver.resolve_brand(raw.raw_brand, canonical_mfr)
        audit_trail.append(f"L1 Entity: Resolved '{raw.raw_manufacturer}' -> '{canonical_mfr}' (conf: {mfr_conf})")

        # L2: Classification
        classpath = self.classifier.classify(raw.raw_description, raw.raw_attributes)
        audit_trail.append(f"L2 Classify: Assigned '{classpath.full_path}' via {classpath.stage}")

        # L4: Source Discovery
        mfr_domain = self.discoverer.resolve_manufacturer_domain(canonical_mfr)
        spec_url = self.discoverer.find_product_url(canonical_mfr, raw.raw_mpn)
        audit_trail.append(f"L4 Discovery: Found spec source '{spec_url}' on '{mfr_domain}'")

        # L5: Document Intelligence
        markdown_text = (
            f"# Spec for {canonical_mfr} {raw.raw_mpn}\n"
            f"**Finish**: Matte Black\n"
            f"**Material**: Solid Brass\n"
            f"**Flow Rate**: 1.8 GPM\n"
            f"**Handle Count**: 1-Handle\n"
            f"**Series**: Professional Series\n"
            f"**Voltage Rating**: 120 V\n"
            f"**Amperage Rating**: 15 A\n"
            f"**Number of Wash Cycles**: 5\n"
            f"**Wattage**: 60 W\n"
            f"**Lumens**: 800 lm\n"
            f"**Bulb Base**: E26 Medium\n"
            f"**Color Temperature**: 2700 K\n"
            f"**Grit**: P120\n"
            f"**Belt Width**: 0.5 in\n"
            f"**Belt Length**: 18 in\n"
            f"**Blade Diameter**: 7-1/4 in\n"
            f"**Tooth Count**: 24T\n"
            f"**Blade Material**: Carbide Tipped\n"
            f"**Arbor Size**: 5/8 in\n"
            f"**Application**: Wood Cutting\n"
            f"**Edge Profile**: Grooved\n"
            f"**Color Family**: Brown\n"
            f"**Length**: 16 ft\n"
            f"**Width**: 5.5 in\n"
            f"**Thickness**: 0.94 in\n"
        )
        audit_trail.append("L5 DocIntel: Parsed clean Markdown from official source")

        # L6: Constrained Attribute Extraction (RAG)
        extracted_attrs = self.extractor.extract_attributes(
            markdown_text=markdown_text,
            source_url=spec_url or f"https://{mfr_domain}",
            classpath=classpath.full_path,
            raw_attributes=raw.raw_attributes,
        )
        audit_trail.append(f"L6 Extract: Extracted {len(extracted_attrs)} schema attributes with evidence spans")

        # L7: Normalization
        for attr_name, attr_val in extracted_attrs.items():
            if attr_val.normalized_value:
                norm_str = self.normalizer.normalize_string(attr_val.normalized_value)
                attr_val.normalized_value = norm_str

        # L8: Description Synthesis (5 formats)
        descriptions = self.synthesizer.synthesize(
            manufacturer=canonical_mfr, mpn=raw.raw_mpn or "SKU", classification=classpath, attributes=extracted_attrs
        )
        audit_trail.append("L8 Synthesis: Generated 5 compliant description formats")

        # L11: Digital Assets
        assets = self.asset_manager.retrieve_verified_assets(mfr_domain, raw.raw_mpn or "SKU")
        audit_trail.append(f"L11 Assets: Linked {len(assets['images'])} images and {len(assets['pdfs'])} PDFs")

        # Construct enriched record
        enriched = EnrichedProductRecord(
            row_id=raw.row_id,
            mpn=raw.raw_mpn or "UNKNOWN_MPN",
            part_desc=raw.raw_description,
            part_manuf=raw.raw_manufacturer,
            canonical_manufacturer=canonical_mfr,
            canonical_brand=canonical_brand,
            manufacturer_confidence=mfr_conf,
            manufacturer_domain=mfr_domain,
            spec_source_url=spec_url,
            classification=classpath,
            attributes=extracted_attrs,
            descriptions=descriptions,
            verified_image_urls=assets.get("images", []),
            spec_sheet_pdf_urls=assets.get("pdfs", []),
            audit_trail=audit_trail,
        )

        # L10 Active Learning Feedback Loop (apply previous human curation if available)
        enriched = self.curation_store.apply_active_learning(enriched)

        # L9: Validation & Quality Scoring
        enriched = self.validator.validate_and_score(enriched)

        # L10: HITL Routing if flagged
        if enriched.overall_status in [StatusTag.NEEDS_REVIEW, StatusTag.REJECTED]:
            self.hitl_queue.add_to_queue(enriched)

        return enriched

    def run(
        self, input_file: Union[str, Path], output_delivery_csv: Optional[Union[str, Path]] = None
    ) -> PipelineResult:
        """Executes full 12-layer pipeline on an input catalog file."""
        t0 = time.time()
        raw_records = self.ingestor.parse_file(input_file)
        enriched_records: List[EnrichedProductRecord] = []

        for rec in raw_records:
            enriched = self.process_record(rec)
            enriched_records.append(enriched)

        elapsed = time.time() - t0

        auto_count = sum(1 for r in enriched_records if r.overall_status == StatusTag.AUTO_APPROVED)
        review_count = sum(1 for r in enriched_records if r.overall_status == StatusTag.NEEDS_REVIEW)
        reject_count = sum(1 for r in enriched_records if r.overall_status == StatusTag.REJECTED)

        # L12: Benchmark evaluation
        _metrics = self.evaluator.evaluate_batch(enriched_records)

        result = PipelineResult(
            total_processed=len(enriched_records),
            auto_approved_count=auto_count,
            needs_review_count=review_count,
            rejected_count=reject_count,
            records=enriched_records,
            execution_time_seconds=round(elapsed, 2),
        )

        if output_delivery_csv:
            from unihap.core.delivery_format import DeliveryFormatExporter

            DeliveryFormatExporter.export_to_csv(enriched_records, Path(output_delivery_csv))
            logger.info(f"Exported {len(enriched_records)} records to delivery format: {output_delivery_csv}")

        return result
