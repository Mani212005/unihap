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

    `DocumentScraper.scrape_page_to_markdown` (L5) is stubbed out for every test
    by default (see `_stub_l5_scraper` below) with static multi-category spec
    text, since most of this suite (throughput, batching, classification, CSV
    export shape, ...) is not about L5/L6 and must stay fast, offline, and
    deterministic - not at the mercy of real third-party manufacturer sites'
    current availability. Tests that specifically need the *real* HTTP scraper
    (L5/L6 wiring itself) opt out with `@pytest.mark.real_network`.
==============================================================================
"""

import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from unihap.api.app import create_app
from unihap.core.taxonomy_store import TaxonomyStore
from unihap.layers.l5_document_intel.scraper import DocumentScraper
from unihap.layers.l10_hitl.curation_store import CurationStore
from unihap.pipeline import UniHAPPipeline

SAMPLE_CATALOG = Path(__file__).parent.parent / "data" / "raw" / "sample_catalog.csv"

# Static stand-in for a real scraped spec page, covering attributes across every
# category in the sample fixtures (faucet/dishwasher/lighting/tools/decking) so
# existing tests that were written against the old hardcoded pipeline.py block
# keep seeing the same shape of data. This is deliberately NOT product-specific -
# real per-product variation is exercised by the dedicated `real_network` tests.
_STUB_SPEC_MARKDOWN = (
    "# Spec Sheet\n"
    "**Finish**: Matte Black\n"
    "**Material**: Solid Brass\n"
    "**Flow Rate**: 1.8 GPM\n"
    "**Handle Count**: 1-Handle\n"
    "**Series**: Professional Series\n"
    "**Voltage Rating**: 120 V\n"
    "**Amperage Rating**: 15 A\n"
    "**Number of Wash Cycles**: 5\n"
    "**Wattage**: 60 W\n"
    "**Lumens**: 800 lm\n"
    "**Bulb Base**: E26 Medium\n"
    "**Color Temperature**: 2700 K\n"
    "**Grit**: P120\n"
    "**Belt Width**: 0.5 in\n"
    "**Belt Length**: 18 in\n"
    "**Blade Diameter**: 7-1/4 in\n"
    "**Tooth Count**: 24T\n"
    "**Blade Material**: Carbide Tipped\n"
    "**Arbor Size**: 5/8 in\n"
    "**Application**: Wood Cutting\n"
    "**Edge Profile**: Grooved\n"
    "**Color Family**: Brown\n"
    "**Length**: 16 ft\n"
    "**Width**: 5.5 in\n"
    "**Thickness**: 0.94 in\n"
)


@pytest.fixture(autouse=True)
def _stub_l5_scraper(request, monkeypatch):
    """Stubs the real L5 HTTP scraper for every test except ones opting into
    real network I/O via `@pytest.mark.real_network`."""
    if request.node.get_closest_marker("real_network"):
        yield
        return

    async def _fake_scrape(self, url):
        return _STUB_SPEC_MARKDOWN

    monkeypatch.setattr(DocumentScraper, "scrape_page_to_markdown", _fake_scrape)
    yield


def _offline_connect_blocked(*_args, **_kwargs):
    raise OSError(
        "outbound network is blocked in the default test run (use @pytest.mark.real_network or allow_network)"
    )


@pytest.fixture(autouse=True)
def _offline_network_guard(request, monkeypatch):
    """Keeps the default test run offline and deterministic, like `_stub_l5_scraper`.

    L4 discovery otherwise does a real DNS lookup per trusted manufacturer domain and a
    live Wikidata round trip per unknown manufacturer, repeated for every fresh pipeline
    a test builds - most of the suite's wall time and a source of network-dependent
    flakiness. DNS resolves to a fixed TEST-NET-3 address, and every outbound socket
    connection fails immediately (the L4 callers already treat that as "not resolvable"),
    so no assertion depends on the live network. Tests that genuinely need the network
    opt out with `@pytest.mark.real_network` (excluded from the default CI run) or
    `@pytest.mark.allow_network` (still run by default CI)."""
    if request.node.get_closest_marker("real_network") or request.node.get_closest_marker("allow_network"):
        yield
        return

    monkeypatch.setattr(socket, "gethostbyname", lambda _host: "203.0.113.1")
    monkeypatch.setattr(socket, "create_connection", _offline_connect_blocked)
    monkeypatch.setattr(socket.socket, "connect", _offline_connect_blocked)
    yield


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
    # `ProductStore.reload` (triggered by `catalog_file=SAMPLE_CATALOG` above) now
    # only blocks on parsing; the pipeline run itself happens in a background
    # thread. Every existing test in this suite assumes the 4-record sample catalog
    # is already fully processed by the time it runs, so wait for that initial load
    # to settle here rather than rewriting every test to poll `/catalog/source`.
    assert app.state.store.wait_until_idle(timeout=30.0), "initial sample catalog load did not finish in time"
    return TestClient(app)
