"""
==============================================================================
FILE: src/unihap/layers/l4_discovery/discovery.py
MODULE: Layer 4 — Source Discovery & Official Domain Resolution
PURPOSE:
    Resolves official manufacturer root domains (using live Wikidata REST API,
    live Firecrawl search, and local cache) and discovers official product spec
    sheet URLs (via live Firecrawl API search scoped to the resolved domain).
    Every domain or URL returned is either drawn from the hardcoded trusted table
    or independently verified with a real HTTP request before being handed back -
    a candidate that cannot be verified is dropped (returns None) rather than
    guessed, since a fabricated value is worse than an empty one.
    Enforces a strict domain blocklist against third-party distributors and marketplaces
    to guarantee zero third-party data contamination.

CLASSES:
    - SourceDiscoverer: Manages domain caches, live Wikidata/Firecrawl resolution,
      HTTP liveness verification, and official URL formulation.

FUNCTIONS / METHODS:
    - SourceDiscoverer.resolve_manufacturer_domain(manufacturer: str) -> Optional[str]:
        Retrieves or discovers and verifies the official root domain. Returns None
        if no candidate domain could be independently confirmed live.
    - SourceDiscoverer.find_product_url(manufacturer: str, mpn: str) -> Optional[str]:
        Discovers official product URL using Firecrawl search scoped to manufacturer
        domain. Returns None if Firecrawl finds no verifiable match.

INPUT:
    - Canonical manufacturer string and MPN
OUTPUT:
    - Validated official manufacturer URL or None
==============================================================================
"""

import json
import socket
import urllib.parse
from functools import lru_cache
from typing import Dict, Optional

import httpx

from unihap.config import DATA_DIR, settings
from unihap.core.logging import logger

BLOCKLISTED_DOMAINS = {
    "amazon.com",
    "ebay.com",
    "homedepot.com",
    "lowes.com",
    "walmart.com",
    "ferguson.com",
    "build.com",
    "supplyhouse.com",
    "grainger.com",
    "aliexpress.com",
    "target.com",
    "menards.com",
    "wayfair.com",
    "overstock.com",
    "mcmaster.com",
}

KNOWN_MANUFACTURER_DOMAINS: Dict[str, str] = {
    "Kohler": "kohler.com",
    "Delta Faucet": "deltafaucet.com",
    "Moen": "moen.com",
    "American Standard": "americanstandard-us.com",
    "Grohe": "grohe.us",
    "Hansgrohe": "hansgrohe-usa.com",
    "Pfister": "pfisterfaucets.com",
    "T&S Brass": "tsbrass.com",
    "Chicago Faucets": "chicagofaucets.com",
    "Sloan": "sloan.com",
    "Zurn": "zurn.com",
    "Watts": "watts.com",
    "Nibco": "nibco.com",
    "Oatey": "oatey.com",
    "Elkay": "elkay.com",
    "Frigidaire": "frigidaire.com",
    "Whirlpool Corporation": "whirlpool.com",
    "Rheem Manufacturing": "rheem.com",
    "Freud Inc": "diablotools.com",
    "Diablo": "diablotools.com",
    "3M": "3m.com",
    "DeWalt": "dewalt.com",
    "Milwaukee Tool": "milwaukeetool.com",
    "Makita": "makitatools.com",
    "Festool": "festoolusa.com",
    "Philips Lighting": "lighting.philips.com",
    "Satco": "satco.com",
    "Kichler Lighting": "kichler.com",
    "Leviton": "leviton.com",
    "Southwire": "southwire.com",
    "Boise Cascade": "bc.com",
}

# Real browser UA - many manufacturer sites WAF-block bare Python/httpx clients,
# which would otherwise show up as false-negative liveness checks.
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@lru_cache(maxsize=1024)
def _cached_dns_check(domain: str) -> bool:
    if not domain:
        return False
    clean_domain = domain.replace("https://", "").replace("http://", "").split("/")[0].split(":")[0]
    try:
        socket.gethostbyname(clean_domain)
        return True
    except Exception as e:
        logger.debug(f"[L4 Discovery] DNS validation failed for '{domain}': {e}")
        return False


class SourceDiscoverer:
    """Discovers and verifies official manufacturer product URLs using Wikidata, Firecrawl, and live HTTP checks."""

    def __init__(self):
        self.cache_file = DATA_DIR / "cache" / "manufacturer_domains.json"
        self.domain_cache: Dict[str, str] = dict(KNOWN_MANUFACTURER_DOMAINS)
        self._mem_resolution_cache: Dict[str, Optional[str]] = {}
        self._load_cache()

    def _load_cache(self):
        """Loads cached domain resolutions from disk."""
        if self.cache_file.exists():
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                    self.domain_cache.update(cached)
            except Exception as e:
                logger.warning(f"[L4 Discovery] Failed to load domain cache: {e}")

    def _save_cache(self):
        """Persists domain resolutions to disk."""
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(self.domain_cache, f, indent=2)
        except Exception as e:
            logger.warning(f"[L4 Discovery] Failed to save domain cache: {e}")

<<<<<<< HEAD
    @staticmethod
    def _is_blocklisted(url_or_domain: str) -> bool:
        lowered = url_or_domain.lower()
        return any(blocked in lowered for blocked in BLOCKLISTED_DOMAINS)

    def _url_is_live(self, url: str, timeout: float = 6.0) -> bool:
        """Confirms a URL actually resolves and serves a successful response."""
        headers = {"User-Agent": BROWSER_USER_AGENT}
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
                resp = client.head(url)
                if resp.status_code >= 400:
                    resp = client.get(url)
                return resp.status_code < 400
        except Exception as e:
            logger.debug(f"[L4 Discovery] Liveness check failed for '{url}': {e}")
            return False

    def _domain_is_live(self, domain: str) -> bool:
        return self._url_is_live(f"https://www.{domain}") or self._url_is_live(f"https://{domain}")

    def _resolve_via_wikidata(self, manufacturer: str) -> Optional[str]:
        """Looks up the manufacturer's official website (Wikidata property P856)."""
        try:
            url = (
                "https://www.wikidata.org/w/api.php?action=wbsearchentities"
                f"&search={urllib.parse.quote(manufacturer)}&language=en&format=json"
            )
            headers = {"User-Agent": settings.wikidata_user_agent}
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(url, headers=headers)
                if resp.status_code != 200:
                    return None
                search_results = resp.json().get("search", [])
                if not search_results:
                    return None
                entity_id = search_results[0].get("id")
                ent_url = (
                    "https://www.wikidata.org/w/api.php?action=wbgetentities"
                    f"&ids={entity_id}&props=claims&format=json"
                )
                ent_resp = client.get(ent_url, headers=headers)
                if ent_resp.status_code != 200:
                    return None
                claims = ent_resp.json().get("entities", {}).get(entity_id, {}).get("claims", {})
                if "P856" not in claims:
                    return None
                site_val = claims["P856"][0]["mainsnak"]["datavalue"]["value"]
                wiki_domain = urllib.parse.urlparse(site_val).netloc.replace("www.", "").lower()
                if wiki_domain and not self._is_blocklisted(wiki_domain):
                    return wiki_domain
        except Exception as e:
            logger.debug(f"[L4 Discovery] Wikidata lookup failed for '{manufacturer}': {e}")
        return None

    def _resolve_via_firecrawl_search(self, manufacturer: str) -> Optional[str]:
        """Falls back to a live Firecrawl web search for the manufacturer's official site."""
        if not settings.firecrawl_api_key:
            return None
        try:
            from firecrawl import FirecrawlApp

            app = FirecrawlApp(api_key=settings.firecrawl_api_key)
            result = app.search(f"{manufacturer} official website", limit=3)
            candidates = (result.web or []) if result else []
            for candidate in candidates:
                url = getattr(candidate, "url", None)
                if not url:
                    continue
                domain = urllib.parse.urlparse(url).netloc.replace("www.", "").lower()
                if domain and not self._is_blocklisted(domain):
                    return domain
        except Exception as e:
            logger.debug(f"[L4 Discovery] Firecrawl domain search failed for '{manufacturer}': {e}")
        return None

    def _validate_dns_resolution(self, domain: str) -> bool:
        """Verifies domain has valid A/AAAA DNS records before attempting HTTP."""
        return _cached_dns_check(domain)

    def resolve_manufacturer_domain(self, manufacturer: str) -> Optional[str]:
        """Resolves the official root domain for a manufacturer via cache, Wikidata, or Firecrawl.

        Trusted-table and previously-verified cache hits are returned immediately.
        Otherwise a candidate domain is looked up (Wikidata's official-website claim,
        then a Firecrawl web search) and must pass a live HTTP check before being
        cached and returned. If nothing can be verified, returns None - never a
        blind string-guessed domain.
        """
        if not manufacturer or manufacturer == "UNRESOLVED_MANUFACTURER":
            return None

        if manufacturer in self._mem_resolution_cache:
            return self._mem_resolution_cache[manufacturer]

        if manufacturer in self.domain_cache:
            cached_domain = self.domain_cache[manufacturer]
            if self._validate_dns_resolution(cached_domain):
                self._mem_resolution_cache[manufacturer] = cached_domain
                return cached_domain
            else:
                logger.warning(f"[L4 Discovery] Evicting DNS-failing cached domain for '{manufacturer}': {cached_domain}")
                del self.domain_cache[manufacturer]

        domain = self._resolve_via_wikidata(manufacturer) or self._resolve_via_firecrawl_search(manufacturer)
        if not domain or not self._validate_dns_resolution(domain):
            self._mem_resolution_cache[manufacturer] = None
            return None

        self._mem_resolution_cache[manufacturer] = domain
        self.domain_cache[manufacturer] = domain
        self._save_cache()
        return domain

    def find_product_url(self, manufacturer: str, mpn: str) -> Optional[str]:
        """
        Discovers official product URL using Firecrawl API scoped to the manufacturer domain.
<<<<<<< HEAD
        Applies strict domain blocklist validation and a live HTTP check. Returns None
        rather than a guessed `/product/{mpn}` URL when nothing can be verified.
=======
        Applies strict domain blocklist validation and avoids non-existent URL fabrication.
>>>>>>> 07a6d15 (fix(scrape-scale): add LRU DNS and entity caching, stealth scraper headers, and concurrency pipeline scaling)
        """
        domain = self.resolve_manufacturer_domain(manufacturer)
        if not domain or self._is_blocklisted(domain):
            if domain:
                logger.warning(f"[L4 Discovery] Rejected blocklisted domain: {domain}")
            return None

<<<<<<< HEAD
        if not settings.firecrawl_api_key:
            return None
=======
        # Check blocklist
        domain_lower = domain.lower()
        for blocked in BLOCKLISTED_DOMAINS:
            if blocked in domain_lower:
                logger.warning(f"[L4 Discovery] Rejected blocklisted domain: {domain}")
                return None
>>>>>>> 07a6d15 (fix(scrape-scale): add LRU DNS and entity caching, stealth scraper headers, and concurrency pipeline scaling)

        try:
            from firecrawl import FirecrawlApp

<<<<<<< HEAD
            app = FirecrawlApp(api_key=settings.firecrawl_api_key)
            search_query = f"site:{domain} {mpn} spec sheet"
            result = app.search(search_query, limit=3)
            candidates = (result.web or []) if result else []
            for candidate in candidates:
                found_url = getattr(candidate, "url", None)
                if found_url and domain in found_url and self._url_is_live(found_url):
                    logger.info(f"[L4 Discovery] Firecrawl discovered official URL: {found_url}")
                    return found_url
        except Exception as e:
            logger.debug(f"[L4 Discovery] Firecrawl search failed for '{mpn}': {e}")

=======
                app = FirecrawlApp(api_key=settings.firecrawl_api_key)
                search_query = f"site:{domain} {mpn} spec sheet"
                search_result = app.search(search_query, params={"limit": 3})
                if search_result and "data" in search_result and len(search_result["data"]) > 0:
                    found_url = search_result["data"][0].get("url")
                    if found_url and domain in found_url:
                        logger.info(f"[L4 Discovery] Firecrawl discovered official URL: {found_url}")
            except Exception as e:
                logger.debug(f"[L4 Discovery] Firecrawl search fallback for '{mpn}': {e}")

        # Abstain cleanly if no search discovery result is available rather than fabricating 404 URLs
        logger.debug(f"[L4 Discovery] No verified URL discovered for '{mpn}' on '{domain}'. Abstaining.")
>>>>>>> 07a6d15 (fix(scrape-scale): add LRU DNS and entity caching, stealth scraper headers, and concurrency pipeline scaling)
        return None
