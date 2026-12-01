import json
from unittest.mock import Mock

import httpx
import pytest

from unihap.config import settings
from unihap.core.search_provider import WebResult
from unihap.layers.l4_discovery import discovery
from unihap.layers.l5_document_intel import scraper
from unihap.layers.l10_hitl.curation_store import CurationStore
from unihap.layers.l11_digital_assets import asset_manager
from unihap.pipeline import UniHAPPipeline

MANUFACTURER = "Rivulet Fixtures"
DOMAIN = "rivulet.example"
FIRST_URL = f"https://{DOMAIN}/products/RV-101"


@pytest.fixture
def catalog_discovery(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "DATA_DIR", tmp_path)
    monkeypatch.setattr(scraper, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "groq_api_key", None)
    monkeypatch.setattr(discovery, "_cached_dns_check", lambda domain: domain == DOMAIN)
    monkeypatch.setattr(
        asset_manager.DigitalAssetManager, "retrieve_verified_assets", lambda *args: {"images": [], "pdfs": []}
    )

    provider = Mock()
    provider.is_configured.return_value = True
    provider.search_web.return_value = [WebResult(FIRST_URL)]
    monkeypatch.setattr(discovery, "get_active_provider", lambda: provider)

    specs = {FIRST_URL: httpx.Response(200)}
    requests = []

    def handle_request(request):
        requests.append(str(request.url))
        if request.url.host == "www.wikidata.org":
            if request.url.params["action"] == "wbsearchentities":
                return httpx.Response(200, json={"search": [{"id": "Q1"}]})
            claim = {"mainsnak": {"datavalue": {"value": f"https://{DOMAIN}"}}}
            return httpx.Response(200, json={"entities": {"Q1": {"claims": {"P856": [claim]}}}})
        if request.url.host == f"www.{DOMAIN}" and request.url.path == "/":
            return httpx.Response(200)
        return specs.get(str(request.url), httpx.Response(404))

    client = httpx.Client
    monkeypatch.setattr(
        discovery.httpx, "Client", lambda **kwargs: client(transport=httpx.MockTransport(handle_request), **kwargs)
    )

    def run_catalog(mpn):
        catalog = tmp_path / "catalog.csv"
        catalog.write_text(
            f"MPN,Manufacturer,Description\n{mpn},{MANUFACTURER},Pull-down kitchen faucet\n", encoding="utf-8"
        )
        pipeline = UniHAPPipeline()
        pipeline.curation_store = CurationStore(store_path=tmp_path / "curated_feedback.jsonl")
        (record,) = pipeline.run(catalog, max_workers=1).records
        assert record.manufacturer_domain == DOMAIN
        return record.spec_source_url

    return run_catalog, requests, specs, provider


def test_second_catalog_uses_persisted_pattern_without_domain_or_product_discovery(catalog_discovery):
    run_catalog, requests, specs, provider = catalog_discovery
    assert run_catalog("RV-101") == FIRST_URL
    provider.search_web.assert_called_once_with(f"site:{DOMAIN} RV-101 spec sheet", limit=3)
    assert any(url.startswith("https://www.wikidata.org/") for url in requests)
    assert f"https://www.{DOMAIN}" in requests

    requests.clear()
    provider.reset_mock()
    second_url = f"https://{DOMAIN}/products/RV-202"
    specs[second_url] = httpx.Response(200)

    assert run_catalog("RV-202") == second_url
    assert requests == [second_url]
    provider.search_web.assert_not_called()


@pytest.mark.parametrize(
    "redirect_target",
    [None, f"https://www.{DOMAIN}/", "https://unrelated.example/products/RV-202"],
    ids=["missing-page", "homepage-redirect", "off-site-redirect"],
)
def test_stale_pattern_falls_back_to_search_and_learns_replacement(catalog_discovery, redirect_target):
    run_catalog, requests, specs, provider = catalog_discovery
    assert run_catalog("RV-101") == FIRST_URL
    requests.clear()
    provider.reset_mock()
    stale_url = f"https://{DOMAIN}/products/RV-202"
    if redirect_target:
        specs[stale_url] = httpx.Response(302, headers={"Location": redirect_target})
        specs[redirect_target] = httpx.Response(200)
    second_url = f"https://{DOMAIN}/catalog/specs/RV-202"
    specs[second_url] = httpx.Response(200)
    provider.search_web.return_value = [WebResult(second_url)]

    assert run_catalog("RV-202") == second_url
    assert requests[0] == stale_url
    provider.search_web.assert_called_once_with(f"site:{DOMAIN} RV-202 spec sheet", limit=3)

    provider.reset_mock()
    requests.clear()
    third_url = f"https://{DOMAIN}/catalog/specs/RV-303"
    specs[third_url] = httpx.Response(200)
    assert run_catalog("RV-303") == third_url
    assert requests == [third_url]
    provider.search_web.assert_not_called()


@pytest.mark.parametrize("has_profiles", [False, True])
def test_legacy_domain_cache_migrates_without_losing_current_profiles(tmp_path, catalog_discovery, has_profiles):
    run_catalog, requests, _, _ = catalog_discovery
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    legacy_domains = {
        MANUFACTURER: DOMAIN,
        "Satco Products": "stale.example",
        "Extra Fixtures": "stale.example",
        "Invalid": None,
    }
    legacy_file = cache_dir / "manufacturer_domains.json"
    legacy_file.write_text(json.dumps(legacy_domains), encoding="utf-8")
    cache_file = cache_dir / "company_profiles.json"
    if has_profiles:
        cache_file.write_text(
            json.dumps({"Extra Fixtures": {"canonical_name": "Extra Fixtures", "domain": "fresh.example"}}),
            encoding="utf-8",
        )

    assert run_catalog("RV-101") == FIRST_URL
    assert requests == [FIRST_URL]
    profiles = json.loads(cache_file.read_text(encoding="utf-8"))["profiles"]
    assert profiles[MANUFACTURER]["domain"] == DOMAIN
    assert profiles[MANUFACTURER]["verification_method"] == "legacy_cache"
    assert profiles[MANUFACTURER]["verified_at"] is None
    assert profiles[MANUFACTURER]["url_pattern"] == "/products/{mpn}"
    assert profiles["Satco"]["domain"] == "satco.com"
    assert "Satco Products" in profiles["Satco"]["aliases"]
    assert "Satco Products" not in profiles
    assert "Invalid" not in profiles
    expected_extra_domain = "fresh.example" if has_profiles else "stale.example"
    assert profiles["Extra Fixtures"]["domain"] == expected_extra_domain
    assert json.loads(legacy_file.read_text(encoding="utf-8")) == legacy_domains
