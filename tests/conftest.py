"""
==============================================================================
FILE: tests/conftest.py
PURPOSE:
    Shared fixtures for the FastAPI backend test suite (`unihap api`). Every new
    router test file (catalog/knowledge-graph/benchmark/settings/sync/syndication)
    uses the same `pipeline`/`client` shape `test_api.py` established: the real
    4-record `data/raw/sample_catalog.csv` through the real `UniHAPPipeline`, with
    active-learning persistence isolated to a tmp_path so tests never touch the
    repo's real `data/curated_feedback.jsonl`.
==============================================================================
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from unihap.api.app import create_app
from unihap.layers.l10_hitl.curation_store import CurationStore
from unihap.pipeline import UniHAPPipeline

SAMPLE_CATALOG = Path(__file__).parent.parent / "data" / "raw" / "sample_catalog.csv"


@pytest.fixture
def pipeline(tmp_path):
    pl = UniHAPPipeline()
    pl.curation_store = CurationStore(store_path=tmp_path / "curated_feedback.jsonl")
    return pl


@pytest.fixture
def client(pipeline):
    app = create_app(catalog_file=SAMPLE_CATALOG, pipeline=pipeline)
    return TestClient(app)
