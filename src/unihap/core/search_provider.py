"""
==============================================================================
FILE: src/unihap/core/search_provider.py
MODULE: Web Search/Discovery Provider Abstraction
PURPOSE:
    Lets L4 discovery (`layers/l4_discovery/discovery.py`) and L11 digital
    assets (`layers/l11_digital_assets/asset_manager.py`) issue web searches
    without importing a specific vendor SDK directly, so `settings.scrape_provider`
    can select which backend actually serves those searches - Firecrawl (the
    active default, a real hosted `/search` index) or Zyte (a genuine
    alternative offered for its different pricing model - see `Settings` in
    `config.py` for verified pricing figures).

CLASSES:
    - WebResult / ImageResult: minimal result shapes both providers return.
    - SearchProvider: abstract interface both providers implement.
    - FirecrawlProvider: thin wrapper around the existing `FirecrawlApp.search()`
      calls - behavior-preserving, produces identical results to the pre-
      abstraction code path.
    - ZyteProvider: see its own docstring for the real scoping problem this
      solves (Zyte has no hosted search index - only a URL-fetch API) and how
      it's addressed.

FUNCTIONS:
    - get_active_provider() -> SearchProvider: returns the provider selected by
      `settings.scrape_provider`, constructing a fresh instance per call (both
      providers are stateless aside from their module-level rate limiters).
==============================================================================
"""

from __future__ import annotations

import html as html_module
import re
import urllib.parse
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Optional

import httpx

from unihap.config import settings
from unihap.core.logging import logger
from unihap.core.rate_limit_errors import is_rate_limit_error


@dataclass(frozen=True)
class WebResult:
    url: str


@dataclass(frozen=True)
class ImageResult:
    image_url: str


class SearchProvider(ABC):
    """A web-discovery backend: search for pages/images matching a query.

    Both `search_web` and `search_images` degrade to an empty list (never raise)
    when the provider isn't configured (missing API key) or the underlying call
    fails - matching this codebase's "blank beats a fabricated value" rule.
    Callers apply their own domain-blocklist/liveness checks to whatever a
    provider returns; providers themselves make no trust claims about a result.
    """

    @abstractmethod
    def is_configured(self) -> bool:
        """True if this provider has the credentials it needs to run a search."""

    @abstractmethod
    def search_web(self, query: str, limit: int = 3) -> List[WebResult]:
        """General web search - domain discovery, product-URL/spec-sheet/PDF search."""

    @abstractmethod
    def search_images(self, query: str, limit: int = 5) -> List[ImageResult]:
        """Image search, scoped by the caller embedding `site:<domain>` in `query`."""


class FirecrawlProvider(SearchProvider):
    """Wraps Firecrawl's `app.search(...)` - the only Firecrawl call shape this
    codebase has ever used (there is no `app.scrape()` call anywhere; L5's own
    scraper uses plain httpx directly). Behavior-preserving: produces identical
    results to the pre-abstraction call sites in `discovery.py`/`asset_manager.py`.
    """

    def is_configured(self) -> bool:
        return bool(settings.firecrawl_api_key)

    def search_web(self, query: str, limit: int = 3) -> List[WebResult]:
        if not self.is_configured():
            return []
        try:
            from firecrawl import FirecrawlApp

            from unihap.core.firecrawl_limiter import firecrawl_rate_limiter

            app = FirecrawlApp(api_key=settings.firecrawl_api_key)
            firecrawl_rate_limiter.acquire()
            result = app.search(query, limit=limit)
            candidates = (result.web or []) if result else []
            results = []
            for candidate in candidates:
                url = getattr(candidate, "url", None)
                if url:
                    results.append(WebResult(url=url))
            return results
        except Exception as e:
            self._log_error(e, query)
            return []

    def search_images(self, query: str, limit: int = 5) -> List[ImageResult]:
        if not self.is_configured():
            return []
        try:
            from firecrawl import FirecrawlApp

            from unihap.core.firecrawl_limiter import firecrawl_rate_limiter

            app = FirecrawlApp(api_key=settings.firecrawl_api_key)
            firecrawl_rate_limiter.acquire()
            result = app.search(query, sources=["images"], limit=limit)
            candidates = (result.images or []) if result else []
            results = []
            for candidate in candidates:
                image_url = getattr(candidate, "image_url", None)
                if image_url:
                    results.append(ImageResult(image_url=image_url))
            return results
        except Exception as e:
            self._log_error(e, query)
            return []

    @staticmethod
    def _log_error(e: Exception, query: str) -> None:
        if is_rate_limit_error(e):
            logger.warning(f"[Firecrawl] Rate-limited during search for '{query}': {e}")
        else:
            logger.debug(f"[Firecrawl] Search failed for '{query}': {e}")


DUCKDUCKGO_HTML_SEARCH_URL = "https://html.duckduckgo.com/html/"
ZYTE_EXTRACT_URL = "https://api.zyte.com/v1/extract"

# DuckDuckGo's no-JS HTML results page (chosen over Google's SERP for its more
# permissive terms of use) wraps every outbound result link through its own
# redirect - `//duckduckgo.com/l/?uddg=<url-encoded-target>&rut=...` - rather than
# linking directly to the target, so a result URL has to be unwrapped out of the
# `uddg` query param. `result__a` is DDG's stable CSS class for a result title
# anchor; this regex is a heuristic over the rendered page's HTML, not a documented
# API contract, since DDG can change markup without notice.
_RESULT_LINK_RE = re.compile(r'class="result__a"[^>]*href="([^"]+)"')


class ZyteProvider(SearchProvider):
    """Wraps Zyte API's `/extract` browser-rendering endpoint (api.zyte.com) as a
    web-search provider.

    THE REAL SCOPING PROBLEM: Zyte's core product is a proxy/anti-bot/browser-
    rendering fetcher for a KNOWN URL - it is not a web-search index like
    Firecrawl's `/search`. There is no public self-serve "search the web for X"
    Zyte endpoint (their separate Search Engine Scraper product is enterprise/
    custom-quoted, not wired up here). To offer an equivalent capability without
    papering over that mismatch, this fetches DuckDuckGo's HTML search-results
    page through Zyte's `/extract` with `browserHtml: true` (these results pages
    are JS-heavy enough to warrant browser rendering rather than a plain HTTP
    fetch), then parses result links out of the returned HTML - the exact same
    domain-blocklist/liveness-check logic the Firecrawl path already applies is
    still run by the caller afterward.

    This is a rendered-search-page heuristic, not a hosted search index - result
    quality, ranking, and coverage may differ from Firecrawl's `/search`, and this
    has never been exercised against a live Zyte account (no key has been
    provisioned yet). The request/response shape below (basic-auth with the API
    key as username, `{"url": ..., "browserHtml": true}` request body, plain-
    string `browserHtml` response field) is drawn directly from Zyte's own docs
    (docs.zyte.com/zyte-api/usage/{http,browser}.html) rather than guessed.
    """

    def is_configured(self) -> bool:
        return bool(settings.zyte_api_key)

    def search_web(self, query: str, limit: int = 3) -> List[WebResult]:
        html = self._fetch_rendered_search_page(query)
        if html is None:
            return []
        urls = self._extract_result_urls(html)
        return [WebResult(url=u) for u in urls[:limit]]

    def search_images(self, query: str, limit: int = 5) -> List[ImageResult]:
        # DuckDuckGo's no-JS HTML results endpoint has no image-search variant -
        # their image search is served by a separate JSON endpoint gated behind a
        # token minted by their JS image-search UI, not reachable via a plain page
        # fetch. Rather than guess at an unstable/undocumented endpoint, image
        # search degrades to empty when Zyte is the active provider (Firecrawl
        # remains the provider to pick for image discovery).
        logger.debug(f"[Zyte] Image search has no DuckDuckGo-HTML equivalent; abstaining for query='{query}'")
        return []

    def _fetch_rendered_search_page(self, query: str) -> Optional[str]:
        if not self.is_configured():
            return None
        search_url = f"{DUCKDUCKGO_HTML_SEARCH_URL}?q={urllib.parse.quote(query)}"
        try:
            from unihap.core.zyte_limiter import zyte_rate_limiter

            zyte_rate_limiter.acquire()
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(
                    ZYTE_EXTRACT_URL,
                    auth=(settings.zyte_api_key, ""),
                    json={"url": search_url, "browserHtml": True},
                )
                resp.raise_for_status()
                return resp.json().get("browserHtml")
        except Exception as e:
            if is_rate_limit_error(e):
                logger.warning(f"[Zyte] Rate-limited during search for '{query}': {e}")
            else:
                logger.debug(f"[Zyte] Search failed for '{query}': {e}")
            return None

    @staticmethod
    def _extract_result_urls(rendered_html: str) -> List[str]:
        urls: List[str] = []
        for raw_href in _RESULT_LINK_RE.findall(rendered_html):
            href = html_module.unescape(raw_href)
            target = ZyteProvider._resolve_result_href(href)
            if target:
                urls.append(target)
        return urls

    @staticmethod
    def _resolve_result_href(href: str) -> Optional[str]:
        if "duckduckgo.com/l/" in href:
            normalized = href if "://" in href else f"https:{href}"
            query = urllib.parse.urlparse(normalized).query
            uddg = urllib.parse.parse_qs(query).get("uddg")
            return uddg[0] if uddg else None
        if href.startswith("http://") or href.startswith("https://"):
            return href
        return None


def get_active_provider() -> SearchProvider:
    """Returns the `SearchProvider` selected by `settings.scrape_provider`.

    Unrecognized values fall back to Firecrawl (the default) rather than raising,
    consistent with this codebase's preference for degrading gracefully over
    crashing on bad config.
    """
    if settings.scrape_provider == "zyte":
        return ZyteProvider()
    return FirecrawlProvider()
