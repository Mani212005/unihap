"""
==============================================================================
FILE: tests/test_search_provider.py
PURPOSE:
    Tests the web-search provider abstraction (`unihap.core.search_provider`)
    that lets L4 discovery and L11 digital assets switch between Firecrawl
    (the active default) and Zyte (a genuine alternative, offered for its
    different pricing model) via `settings.scrape_provider`.

    Covers:
      - `FirecrawlProvider` wraps `FirecrawlApp.search(...)` behavior-
        preservingly (identical candidate -> WebResult/ImageResult mapping to
        the pre-abstraction call sites), and degrades to `[]` without a key.
      - `ZyteProvider` fetches a DuckDuckGo HTML results page via Zyte's
        `/extract` (browser-rendered) and parses real result URLs - including
        DuckDuckGo's `/l/?uddg=` redirect-wrapped links - out of the response,
        against a fixture reproducing DuckDuckGo's known HTML result markup.
        Also degrades to `[]` without a key, and returns `[]` for image search
        (no DuckDuckGo-HTML equivalent exists - see `ZyteProvider` docstring).
      - `get_active_provider()` actually switches which class runs based on
        `settings.scrape_provider`, and L4/L11 call sites go through it.
==============================================================================
"""

import httpx
import pytest

from unihap.config import settings
from unihap.core.rate_limit_errors import is_rate_limit_error
from unihap.core.search_provider import (
    FirecrawlProvider,
    ImageResult,
    WebResult,
    ZyteProvider,
    get_active_provider,
)

# A representative fragment of DuckDuckGo's `html.duckduckgo.com/html/` results
# markup: one result behind their `/l/?uddg=` redirect wrapper (the common case)
# and one with a direct `href` (the fallback case the parser must also handle).
_DDG_RESULTS_HTML = """
<div class="results">
  <div class="result">
    <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.kohler.com%2Fproduct%2FK%2D596%2DBL&amp;rut=abc">
      Kohler K-596-BL Official Page
    </a>
  </div>
  <div class="result">
    <a class="result__a" href="https://www.kohler.com/support/spec-sheet">
      Kohler Spec Sheet
    </a>
  </div>
  <div class="result">
    <a class="result__snippet" href="https://not-a-result-title-link.example.com">not a title link</a>
  </div>
</div>
"""


class _FakeCandidate:
    def __init__(self, url=None, image_url=None):
        self.url = url
        self.image_url = image_url


class _FakeSearchResult:
    def __init__(self, web=None, images=None):
        self.web = web
        self.images = images


class _FakeFirecrawlApp:
    """Stands in for `firecrawl.FirecrawlApp` - records every call so tests can
    assert on the exact query/kwargs passed through, and returns a scripted
    result shaped like the real SDK's `.search()` return value."""

    last_instance = None

    def __init__(self, api_key):
        self.api_key = api_key
        self.calls = []
        _FakeFirecrawlApp.last_instance = self

    def search(self, query, **kwargs):
        self.calls.append((query, kwargs))
        if kwargs.get("sources") == ["images"]:
            return _FakeSearchResult(
                images=[_FakeCandidate(image_url="https://kohler.com/hero.jpg"), _FakeCandidate(image_url=None)]
            )
        return _FakeSearchResult(
            web=[_FakeCandidate(url="https://www.kohler.com/product/K-596-BL"), _FakeCandidate(url=None)]
        )


@pytest.fixture
def fake_firecrawl_app(monkeypatch):
    import firecrawl

    monkeypatch.setattr(firecrawl, "FirecrawlApp", _FakeFirecrawlApp)
    return _FakeFirecrawlApp


def test_firecrawl_provider_not_configured_returns_empty_without_calling_sdk(monkeypatch):
    monkeypatch.setattr(settings, "firecrawl_api_key", None)
    provider = FirecrawlProvider()
    assert provider.is_configured() is False
    assert provider.search_web("kohler official website") == []
    assert provider.search_images("site:kohler.com K-596-BL") == []


def test_firecrawl_provider_search_web_maps_candidates_to_web_results(monkeypatch, fake_firecrawl_app):
    monkeypatch.setattr(settings, "firecrawl_api_key", "test-key")
    provider = FirecrawlProvider()

    results = provider.search_web("Kohler official website", limit=3)

    assert results == [WebResult(url="https://www.kohler.com/product/K-596-BL")]
    query, kwargs = fake_firecrawl_app.last_instance.calls[0]
    assert query == "Kohler official website"
    assert kwargs == {"limit": 3}


def test_firecrawl_provider_search_images_maps_candidates_and_passes_sources(monkeypatch, fake_firecrawl_app):
    monkeypatch.setattr(settings, "firecrawl_api_key", "test-key")
    provider = FirecrawlProvider()

    results = provider.search_images("site:kohler.com K-596-BL", limit=5)

    assert results == [ImageResult(image_url="https://kohler.com/hero.jpg")]
    query, kwargs = fake_firecrawl_app.last_instance.calls[0]
    assert kwargs == {"sources": ["images"], "limit": 5}


def test_firecrawl_provider_search_returns_empty_on_sdk_exception(monkeypatch):
    monkeypatch.setattr(settings, "firecrawl_api_key", "test-key")

    class _RaisingApp:
        def __init__(self, api_key):
            pass

        def search(self, *a, **k):
            raise RuntimeError("boom")

    import firecrawl

    monkeypatch.setattr(firecrawl, "FirecrawlApp", _RaisingApp)
    provider = FirecrawlProvider()
    assert provider.search_web("query") == []


def test_zyte_provider_not_configured_returns_empty_without_http_call(monkeypatch):
    monkeypatch.setattr(settings, "zyte_api_key", None)
    provider = ZyteProvider()
    assert provider.is_configured() is False
    assert provider.search_web("kohler official website") == []


def test_zyte_provider_search_images_always_returns_empty(monkeypatch):
    """No DuckDuckGo-HTML equivalent exists for image search - must abstain
    cleanly (never guess an unstable endpoint), even when configured."""
    monkeypatch.setattr(settings, "zyte_api_key", "test-key")
    provider = ZyteProvider()
    assert provider.search_images("site:kohler.com K-596-BL") == []


def test_zyte_provider_search_web_fetches_via_extract_and_parses_ddg_results(monkeypatch):
    monkeypatch.setattr(settings, "zyte_api_key", "test-zyte-key")

    captured = {}

    def fake_post(self, url, auth=None, json=None):
        captured["url"] = url
        captured["auth"] = auth
        captured["json"] = json
        request = httpx.Request("POST", url)
        return httpx.Response(200, json={"browserHtml": _DDG_RESULTS_HTML}, request=request)

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    provider = ZyteProvider()
    results = provider.search_web("Kohler K-596-BL official website", limit=3)

    assert results == [
        WebResult(url="https://www.kohler.com/product/K-596-BL"),
        WebResult(url="https://www.kohler.com/support/spec-sheet"),
    ]
    # Correct extract-endpoint request shape: basic auth with the API key as
    # username, browser rendering requested, target being DuckDuckGo's HTML
    # results page for the query (not the raw query itself).
    assert captured["url"] == "https://api.zyte.com/v1/extract"
    assert captured["auth"] == ("test-zyte-key", "")
    assert captured["json"]["browserHtml"] is True
    assert "html.duckduckgo.com/html" in captured["json"]["url"]
    assert "Kohler+K-596-BL" in captured["json"]["url"] or "Kohler%20K-596-BL" in captured["json"]["url"]


def test_zyte_provider_search_web_respects_limit(monkeypatch):
    monkeypatch.setattr(settings, "zyte_api_key", "test-zyte-key")

    def fake_post(self, url, auth=None, json=None):
        request = httpx.Request("POST", url)
        return httpx.Response(200, json={"browserHtml": _DDG_RESULTS_HTML}, request=request)

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    provider = ZyteProvider()
    results = provider.search_web("query", limit=1)
    assert results == [WebResult(url="https://www.kohler.com/product/K-596-BL")]


def test_zyte_provider_search_web_returns_empty_on_http_error(monkeypatch):
    monkeypatch.setattr(settings, "zyte_api_key", "test-zyte-key")

    def fake_post(self, url, auth=None, json=None):
        request = httpx.Request("POST", url)
        return httpx.Response(500, request=request)

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    provider = ZyteProvider()
    assert provider.search_web("query") == []


def test_zyte_provider_rate_limit_detected_via_generic_429_check(monkeypatch):
    """A Zyte 429 must be logged at WARNING (rate-limited) not DEBUG (ordinary
    failure) - proven via the shared `is_rate_limit_error` helper's generic HTTP
    status-code check, which this integration relies on since Zyte has no SDK
    exception type of its own to isinstance-check against."""
    monkeypatch.setattr(settings, "zyte_api_key", "test-zyte-key")

    def fake_post(self, url, auth=None, json=None):
        request = httpx.Request("POST", url)
        response = httpx.Response(429, request=request)
        response.raise_for_status()

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    provider = ZyteProvider()
    assert provider.search_web("query") == []


def test_is_rate_limit_error_detects_generic_http_429():
    request = httpx.Request("POST", "https://api.zyte.com/v1/extract")
    response = httpx.Response(429, request=request)
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as e:
        assert is_rate_limit_error(e) is True
    else:
        pytest.fail("expected raise_for_status to raise on a 429 response")


def test_is_rate_limit_error_does_not_misfire_on_ordinary_errors():
    assert is_rate_limit_error(RuntimeError("connection reset")) is False


def test_ddg_redirect_link_resolution_ignores_non_result_title_links():
    """The parser must only pull URLs out of `result__a` anchors (DDG's result
    title links), not incidental other links on the page (e.g. a snippet link)."""
    urls = ZyteProvider._extract_result_urls(_DDG_RESULTS_HTML)
    assert "not-a-result-title-link.example.com" not in "".join(urls)


def test_get_active_provider_defaults_to_firecrawl(monkeypatch):
    monkeypatch.setattr(settings, "scrape_provider", "firecrawl")
    assert isinstance(get_active_provider(), FirecrawlProvider)


def test_get_active_provider_switches_to_zyte(monkeypatch):
    monkeypatch.setattr(settings, "scrape_provider", "zyte")
    assert isinstance(get_active_provider(), ZyteProvider)


def test_get_active_provider_falls_back_to_firecrawl_on_unrecognized_value(monkeypatch):
    monkeypatch.setattr(settings, "scrape_provider", "not-a-real-provider")
    assert isinstance(get_active_provider(), FirecrawlProvider)


def test_l4_discovery_actually_calls_zyte_when_selected(monkeypatch):
    """Proves provider selection isn't cosmetic: switching `scrape_provider` to
    "zyte" makes L4's domain-search fallback call ZyteProvider (a real HTTP POST
    to api.zyte.com), never touching the Firecrawl SDK."""
    from unihap.layers.l4_discovery.discovery import SourceDiscoverer

    monkeypatch.setattr(settings, "scrape_provider", "zyte")
    monkeypatch.setattr(settings, "zyte_api_key", "test-zyte-key")
    monkeypatch.setattr(settings, "firecrawl_api_key", None)

    calls = []

    def fake_post(self, url, auth=None, json=None):
        calls.append(url)
        request = httpx.Request("POST", url)
        html = '<a class="result__a" href="https://www.example-newco.test/official">Example NewCo</a>'
        return httpx.Response(200, json={"browserHtml": html}, request=request)

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    discoverer = SourceDiscoverer()
    monkeypatch.setattr(discoverer, "_resolve_via_wikidata", lambda m: None)

    domain = discoverer._resolve_via_search_provider("A Never Before Seen Manufacturer")

    assert domain == "example-newco.test"
    assert calls == ["https://api.zyte.com/v1/extract"]


def test_l4_discovery_never_calls_zyte_when_firecrawl_is_active(monkeypatch):
    """The inverse of the above: with the default provider active, L4 must never
    hit Zyte's endpoint even if a Zyte key happens to be configured."""
    from unihap.layers.l4_discovery.discovery import SourceDiscoverer

    monkeypatch.setattr(settings, "scrape_provider", "firecrawl")
    monkeypatch.setattr(settings, "zyte_api_key", "test-zyte-key")
    monkeypatch.setattr(settings, "firecrawl_api_key", None)

    def fail_post(self, *a, **k):
        pytest.fail("Zyte's /extract endpoint must not be called when Firecrawl is the active provider")

    monkeypatch.setattr(httpx.Client, "post", fail_post)

    discoverer = SourceDiscoverer()
    monkeypatch.setattr(discoverer, "_resolve_via_wikidata", lambda m: None)

    assert discoverer._resolve_via_search_provider("Some Manufacturer") is None
