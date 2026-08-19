"""
==============================================================================
FILE: src/unihap/api/app.py
MODULE: FastAPI Application Factory
PURPOSE:
    Builds the UniHAP REST API: runs the real 12-layer pipeline once against a
    catalog file, wires the result into a ProductStore, and mounts the products/
    metrics routers behind it. CORS is scoped to an explicit local-dev origin
    allowlist, never a wildcard.
==============================================================================
"""

from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from unihap.api.routers import benchmark, catalog, knowledge_graph, metrics, products, settings, sync, syndication
from unihap.api.store import ProductStore
from unihap.pipeline import UniHAPPipeline

DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def create_app(
    catalog_file: Path,
    pipeline: Optional[UniHAPPipeline] = None,
    cors_origins: Optional[List[str]] = None,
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

    active_pipeline = pipeline or UniHAPPipeline()
    app.state.store = ProductStore(pipeline=active_pipeline, catalog_file=catalog_file)

    app.include_router(products.router)
    app.include_router(metrics.router)
    app.include_router(catalog.router)
    app.include_router(knowledge_graph.router)
    app.include_router(benchmark.router)
    app.include_router(settings.router)
    app.include_router(sync.router)
    app.include_router(syndication.router)

    return app
