"""
==============================================================================
FILE: src/unihap/layers/l11_digital_assets/asset_manager.py
MODULE: Layer 11 — Digital Assets & Media Pipeline
PURPOSE:
    Discovers official manufacturer product imagery and specification PDF
    documents via live Firecrawl search scoped to the manufacturer's verified
    domain, and verifies each candidate with a real HTTP request (successful
    status + plausible content type) before returning it. Nothing is returned
    unless it was actually confirmed live - no guessed filenames.

CLASSES:
    - DigitalAssetManager: Asset discovery and verification engine.

FUNCTIONS / METHODS:
    - DigitalAssetManager.retrieve_verified_assets(manufacturer_domain: str, mpn: str) -> Dict[str, List[str]]:
        Discovers and verifies official hero images and PDF spec sheets.

INPUT:
    - Manufacturer domain and MPN
OUTPUT:
    - Dict with 'images' and 'pdfs' lists (verified URLs only, possibly empty)
==============================================================================
"""

from typing import Dict, List, Optional

import httpx

from unihap.config import settings
from unihap.core.firecrawl_limiter import firecrawl_rate_limiter
from unihap.core.logging import logger
from unihap.core.rate_limit_errors import is_rate_limit_error
from unihap.layers.l4_discovery.discovery import BROWSER_USER_AGENT, SourceDiscoverer

ASSET_SEARCH_LIMIT = 5


class DigitalAssetManager:
    """Discovers and verifies official manufacturer images and technical specification PDF assets."""

    def retrieve_verified_assets(self, manufacturer_domain: Optional[str], mpn: str) -> Dict[str, List[str]]:
        """
        Discovers official image and spec sheet assets scoped strictly to manufacturer domain.
        Every returned URL has been confirmed with a live HTTP request. Returns empty
        lists (never guessed URLs) if the domain is unknown or nothing verifies.
        """
        if not manufacturer_domain or SourceDiscoverer._is_blocklisted(manufacturer_domain):
            return {"images": [], "pdfs": []}

        if not settings.firecrawl_api_key:
            logger.debug("[L11 Assets] No Firecrawl API key configured; returning no assets")
            return {"images": [], "pdfs": []}

        try:
            from firecrawl import FirecrawlApp

            app = FirecrawlApp(api_key=settings.firecrawl_api_key)
        except Exception as e:
            logger.debug(f"[L11 Assets] Firecrawl unavailable: {e}")
            return {"images": [], "pdfs": []}

        images = self._discover_images(app, manufacturer_domain, mpn)
        pdfs = self._discover_pdfs(app, manufacturer_domain, mpn)

        logger.debug(f"[L11 Assets] Verified {len(images)} images and {len(pdfs)} PDFs for {mpn} on {manufacturer_domain}")
        return {"images": images, "pdfs": pdfs}

    def _discover_images(self, app, domain: str, mpn: str) -> List[str]:
        verified: List[str] = []
        try:
            firecrawl_rate_limiter.acquire()
            result = app.search(f"site:{domain} {mpn}", sources=["images"], limit=ASSET_SEARCH_LIMIT)
            candidates = (result.images or []) if result else []
        except Exception as e:
            if is_rate_limit_error(e):
                logger.warning(f"[L11 Assets] Firecrawl rate-limited during image search for '{mpn}' on {domain}: {e}")
            else:
                logger.debug(f"[L11 Assets] Image search failed for '{mpn}' on {domain}: {e}")
            return verified

        for candidate in candidates:
            image_url = getattr(candidate, "image_url", None)
            if not image_url or SourceDiscoverer._is_blocklisted(image_url):
                continue
            if self._verify_asset_url(image_url, "image/"):
                verified.append(image_url)
        return verified

    def _discover_pdfs(self, app, domain: str, mpn: str) -> List[str]:
        verified: List[str] = []
        try:
            firecrawl_rate_limiter.acquire()
            result = app.search(f"site:{domain} {mpn} spec sheet filetype:pdf", limit=ASSET_SEARCH_LIMIT)
            candidates = (result.web or []) if result else []
        except Exception as e:
            if is_rate_limit_error(e):
                logger.warning(f"[L11 Assets] Firecrawl rate-limited during PDF search for '{mpn}' on {domain}: {e}")
            else:
                logger.debug(f"[L11 Assets] PDF search failed for '{mpn}' on {domain}: {e}")
            return verified

        for candidate in candidates:
            url = getattr(candidate, "url", None)
            if not url or SourceDiscoverer._is_blocklisted(url):
                continue
            if self._verify_asset_url(url, "application/pdf"):
                verified.append(url)
        return verified

    @staticmethod
    def _verify_asset_url(url: str, content_type_prefix: str, timeout: float = 6.0) -> bool:
        """Confirms a candidate asset URL resolves and serves the expected content type."""
        headers = {"User-Agent": BROWSER_USER_AGENT}
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
                resp = client.head(url)
                if resp.status_code >= 400 or not resp.headers.get("content-type"):
                    resp = client.get(url, headers={**headers, "Range": "bytes=0-2047"})
                if resp.status_code >= 400:
                    return False
                content_type = resp.headers.get("content-type", "").lower()
                return content_type.startswith(content_type_prefix)
        except Exception as e:
            logger.debug(f"[L11 Assets] Asset verification failed for '{url}': {e}")
            return False
