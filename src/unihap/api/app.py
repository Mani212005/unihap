"""
==============================================================================
FILE: src/unihap/api/app.py
MODULE: FastAPI Application Factory
PURPOSE:
    Builds the UniHAP REST API and wires a ProductStore into it, then mounts the
    products/metrics routers behind it. `catalog_file` is optional: with none given
    the store starts empty (no catalog loaded) so evaluators see a blank first-run
    state and must explicitly upload their own dataset or reset to the bundled
    sample, rather than the API silently running the pipeline against a fixed
    sample dataset on every startup. CORS is scoped to an explicit local-dev origin
    allowlist, never a wildcard. `taxonomy_store` is likewise injectable (defaults to
    `TaxonomyStore()`'s real `data/taxonomy_overrides.json` path) so tests can isolate
    it to a tmp path the same way `pipeline`'s `curation_store` already is.
==============================================================================
"""

from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from unihap.api.routers import (
    benchmark,
    catalog,
    knowledge_graph,
    metrics,
    products,
    settings,
    sync,
    syndication,
    taxonomy,
)
from unihap.api.store import ProductStore
from unihap.core.taxonomy_store import TaxonomyStore
from unihap.pipeline import UniHAPPipeline

DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def create_app(
    catalog_file: Optional[Path] = None,
    pipeline: Optional[UniHAPPipeline] = None,
    cors_origins: Optional[List[str]] = None,
    taxonomy_store: Optional[TaxonomyStore] = None,
) -> FastAPI:
    """Builds the FastAPI HITL review backend, wired to the real pipeline/ReviewQueueManager."""
    app = FastAPI(
        title="UniHAP Catalog Intelligence API",
        version="0.1.0",
        description="REST backend for the UniHAP human-review (HITL) frontend.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins if cors_origins is not None else DEFAULT_CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    active_taxonomy_store = taxonomy_store or TaxonomyStore()
    active_pipeline = pipeline or UniHAPPipeline(
        taxonomy_dictionary=active_taxonomy_store.effective_dictionary(),
        taxonomy_categories=active_taxonomy_store.effective_graph_categories(),
    )
    app.state.store = ProductStore(pipeline=active_pipeline, catalog_file=catalog_file)
    app.state.taxonomy_store = active_taxonomy_store

    app.include_router(products.router)
    app.include_router(metrics.router)
    app.include_router(catalog.router)
    app.include_router(knowledge_graph.router)
    app.include_router(benchmark.router)
    app.include_router(settings.router)
    app.include_router(sync.router)
    app.include_router(syndication.router)
    app.include_router(taxonomy.router)

    return app
