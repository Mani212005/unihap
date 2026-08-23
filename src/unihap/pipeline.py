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

import asyncio
import concurrent.futures
import time
from pathlib import Path
from typing import Callable, Coroutine, Dict, List, Optional, Union

from unihap.core.batch_runner import ConcurrentBatchRunner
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


def _run_coroutine_sync(coro: Coroutine):
    """Drives an async coroutine to completion from synchronous code.

    `process_record` is sync but must call the async `DocumentScraper`. Plain
    `asyncio.run()` covers CLI/batch callers with no event loop, but FastAPI's
    `async def upload_catalog` endpoint calls into this pipeline synchronously
    while its own loop is already running, where `asyncio.run()` would raise
    "cannot be called from a running event loop" - so that case is driven from
    a dedicated helper thread with its own fresh loop instead.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coro).result()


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
        markdown_text: Optional[str] = None
        if spec_url:
            markdown_text = _run_coroutine_sync(self.scraper.scrape_page_to_markdown(spec_url))

        if markdown_text:
            audit_trail.append(f"L5 DocIntel: Parsed clean Markdown from official source '{spec_url}'")
        elif spec_url:
            audit_trail.append(f"L5 DocIntel: Source unavailable at '{spec_url}', abstained")
        else:
            audit_trail.append("L5 DocIntel: No source URL discovered, abstained")

        # L6: Constrained Attribute Extraction (RAG)
        extracted_attrs = self.extractor.extract_attributes(
            markdown_text=markdown_text or "",
            source_url=spec_url or (f"https://{mfr_domain}" if mfr_domain else ""),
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
        self,
        input_file: Union[str, Path],
        output_delivery_csv: Optional[Union[str, Path]] = None,
        max_workers: int = 16,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> PipelineResult:
        """Parses `input_file` then executes the full 12-layer pipeline in parallel."""
        raw_records = self.ingestor.parse_file(input_file)
        return self.run_records(
            raw_records,
            output_delivery_csv=output_delivery_csv,
            max_workers=max_workers,
            progress_callback=progress_callback,
        )

    def run_records(
        self,
        raw_records: List[ProductRecord],
        output_delivery_csv: Optional[Union[str, Path]] = None,
        max_workers: int = 16,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> PipelineResult:
        """Executes L1-L12 over already-ingested `raw_records`, in parallel - the
        batch/network-bound core of `run()`, factored out so a caller that already
        has `raw_records` from its own `ingestor.parse_file()` call (e.g. the API's
        async upload flow, which parses once up front to build immediate placeholder
        records) doesn't have to re-read the input file a second time to run the
        pipeline over it. `progress_callback(completed, total)` is invoked as each
        record finishes, letting a caller surface live progress during a long run."""
        t0 = time.time()

        # Always routed through ConcurrentBatchRunner, even for a single record - it's
        # the only place that guards a per-row EnrichedProductRecord construction
        # failure with a clean fallback record. A direct `process_record()` call here
        # for the "just one row" case would bypass that safety net entirely for
        # single-record catalogs.
        runner = ConcurrentBatchRunner(max_workers=max_workers)
        enriched_records = runner.run_batch_parallel(
            raw_records=raw_records,
            process_fn=self.process_record,
            progress_callback=progress_callback,
        )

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
