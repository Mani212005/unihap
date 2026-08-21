"""
==============================================================================
FILE: tests/conftest.py
PURPOSE:
    Shared fixtures for the FastAPI backend test suite (`unihap api`). Every new
    router test file (catalog/knowledge-graph/benchmark/settings/sync/syndication/
    taxonomy) uses the same `pipeline`/`client` shape `test_api.py` established: the
    real 4-record `data/raw/sample_catalog.csv` through the real `UniHAPPipeline`, with
    active-learning persistence isolated to a tmp_path so tests never touch the repo's
    real `data/curated_feedback.jsonl`, and likewise `taxonomy_store` isolated to a
    tmp_path so no test run ever writes the repo's real `data/taxonomy_overrides.json`.
==============================================================================
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from unihap.api.app import create_app
from unihap.core.taxonomy_store import TaxonomyStore
from unihap.layers.l10_hitl.curation_store import CurationStore
from unihap.pipeline import UniHAPPipeline

SAMPLE_CATALOG = Path(__file__).parent.parent / "data" / "raw" / "sample_catalog.csv"


@pytest.fixture
def taxonomy_store(tmp_path):
    return TaxonomyStore(path=tmp_path / "taxonomy_overrides.json")


@pytest.fixture
def pipeline(tmp_path):
    pl = UniHAPPipeline()
    pl.curation_store = CurationStore(store_path=tmp_path / "curated_feedback.jsonl")
    return pl


@pytest.fixture
def client(pipeline, taxonomy_store):
    app = create_app(catalog_file=SAMPLE_CATALOG, pipeline=pipeline, taxonomy_store=taxonomy_store)
    return TestClient(app)
