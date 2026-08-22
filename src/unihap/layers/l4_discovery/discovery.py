"""
==============================================================================
FILE: src/unihap/layers/l4_discovery/discovery.py
MODULE: Layer 4 — Source Discovery & Official Domain Resolution
PURPOSE:
    Resolves official manufacturer root domains (using live Wikidata REST API,
    live Firecrawl search, and a persisted CompanyProfileStore - see
    `company_profile.py`) and discovers official product spec sheet URLs (via a
    learned per-company URL pattern first, falling back to live Firecrawl API
    search scoped to the resolved domain). Every domain or URL returned is
    either drawn from the hardcoded trusted table or independently verified
    with a real HTTP request before being handed back - a candidate that
    cannot be verified is dropped (returns None) rather than guessed, since a
    fabricated value is worse than an empty one.
    Enforces a strict domain blocklist against third-party distributors and marketplaces
    to guarantee zero third-party data contamination.

CLASSES:
    - SourceDiscoverer: Resolves manufacturer domains/product URLs against a
      `CompanyProfileStore`, using live Wikidata/Firecrawl resolution and HTTP
      liveness verification for anything not already known.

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

import socket
import urllib.parse
from functools import lru_cache
from typing import Dict, Optional

import httpx

from unihap.config import DATA_DIR, settings
from unihap.core.firecrawl_limiter import firecrawl_rate_limiter
from unihap.core.logging import logger
from unihap.core.rate_limit_errors import is_rate_limit_error
from unihap.layers.l4_discovery.company_profile import CompanyProfileStore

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

# Known name-variant collisions: each alias resolves through the trusted-table key of
# record instead of independently running dynamic discovery, which can land on a
# different (and possibly broken) domain purely by chance of which Firecrawl candidate
# ranks first that run. Grounded in confirmed live incidents, not guessed: "Satco
# Products"/"Satco Prod Inc"/"Sat Prod" were each found cached against a different
# broken Satco domain (an expired-cert subdomain, a TLS-internal-error subdomain, and a
# HugeDomains for-sale parking page, respectively) instead of the trusted satco.com;
# "Phillips Lighting" (a misspelling of "Philips Lighting") was cached against an
# unrelated small lighting retailer in Modesto, CA instead of Signify's
# lighting.philips.com. "Festool USA" independently resolved to the exact same domain
# the trusted "Festool" entry already has (festoolusa.com), but as its own cache entry
# it isn't exempt from re-verification and that domain now 403s our own liveness
# probe (a bot-block, not a wrong domain) - aliasing it avoids a false abstain for a
# domain that is, in fact, correct. Keep this list short and evidence-based rather
# than building a general fuzzy-matching system.
MANUFACTURER_NAME_ALIASES: Dict[str, str] = {
    "Satco Products": "Satco",
    "Satco Prod Inc": "Satco",
    "Sat Prod": "Satco",
    "Phillips Lighting": "Philips Lighting",
    "Festool USA": "Festool",
}

# Stealth browser headers matching scraper.py's L5 fetch client, so L4's liveness check
# and L5's actual fetch behave consistently instead of L4 rejecting a URL that L5's more
# tolerant client could have handled (many manufacturer sites WAF-block bare/mismatched
# clients, which would otherwise show up as false-negative liveness checks).
STEALTH_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Sec-Ch-Ua": '"Chromium";v="122", "Not(A:Brand";v="24", "Google Chrome";v="122"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"macOS"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "cross-site",
    "Upgrade-Insecure-Requests": "1",
}
# Kept for backward compatibility with callers (e.g. asset_manager.py) that only need the UA string.
BROWSER_USER_AGENT = STEALTH_HEADERS["User-Agent"]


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
        self.profiles = CompanyProfileStore(
            cache_file=DATA_DIR / "cache" / "company_profiles.json",
            trusted_domains=KNOWN_MANUFACTURER_DOMAINS,
            name_aliases=MANUFACTURER_NAME_ALIASES,
        )
        self._mem_resolution_cache: Dict[str, Optional[str]] = {}

    @staticmethod
    def _is_blocklisted(url_or_domain: str) -> bool:
        lowered = url_or_domain.lower()
        return any(blocked in lowered for blocked in BLOCKLISTED_DOMAINS)

    def _url_is_live(self, url: str, timeout: float = 6.0) -> bool:
        """Confirms a URL actually resolves and serves a successful response.

        Mirrors scraper.py's SSL-verify-then-retry-without-verify fallback: a candidate
        that fails only on certificate verification gets one retry with verification
        disabled before being rejected, so L4 doesn't reject a URL that L5's more
        tolerant fetch client would have actually been able to reach (e.g. an expired
        cert on the manufacturer's own, otherwise-correct domain).

        A hostname-mismatch specifically is exempted from that retry and fails outright
        instead: unlike an expired/self-signed/untrusted-CA cert, it means the server
        answering at this domain isn't even configured to serve it - exactly the signal
        that caught the "Trex Company" -> trexcompany.com cache-poisoning incident (a
        domain that resolves in DNS but serves an unrelated site's certificate).
        Retrying without verification would silently swallow that signal and mark the
        domain "live" again based on whatever unrelated content the mismatched host
        happens to serve.
        """
        for verify_ssl in [True, False]:
            try:
                with httpx.Client(
                    timeout=timeout, follow_redirects=True, headers=STEALTH_HEADERS, verify=verify_ssl
                ) as client:
                    resp = client.head(url)
                    if resp.status_code >= 400:
                        resp = client.get(url)
                    return resp.status_code < 400
            except Exception as e:
                err_str = str(e)
                if "hostname mismatch" in err_str.lower():
                    logger.debug(f"[L4 Discovery] Certificate hostname mismatch for '{url}' - not the real site: {e}")
                    return False
                if verify_ssl and ("SSL" in err_str or "certificate" in err_str.lower()):
                    logger.debug(
                        f"[L4 Discovery] SSL verification failed for '{url}', retrying with unverified SSL: {e}"
                    )
                    continue
                logger.debug(f"[L4 Discovery] Liveness check failed for '{url}': {e}")
                return False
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
                    f"https://www.wikidata.org/w/api.php?action=wbgetentities&ids={entity_id}&props=claims&format=json"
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
            firecrawl_rate_limiter.acquire()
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
            if is_rate_limit_error(e):
                logger.warning(f"[L4 Discovery] Firecrawl rate-limited during domain search for '{manufacturer}': {e}")
            else:
                logger.debug(f"[L4 Discovery] Firecrawl domain search failed for '{manufacturer}': {e}")
        return None

    def _validate_dns_resolution(self, domain: str) -> bool:
        """Verifies domain has valid A/AAAA DNS records before attempting HTTP."""
        return _cached_dns_check(domain)

    def resolve_manufacturer_domain(self, manufacturer: str) -> Optional[str]:
        """Resolves the official root domain for a manufacturer via cache, Wikidata, or Firecrawl.

        Trusted-table and previously-verified cache hits are returned immediately
        (subject only to the cheap DNS-eviction self-heal below). A freshly discovered
        candidate (Wikidata's official-website claim, then a Firecrawl web search) must
        additionally pass a real HTTP liveness check (`_domain_is_live`) before being
        cached and returned - DNS resolving is not sufficient on its own, since a domain
        can resolve fine while serving the wrong site, a broken/expired certificate, or a
        parked "for sale" page. If nothing can be verified, returns None - never a blind
        string-guessed domain.
        """
        if not manufacturer or manufacturer == "UNRESOLVED_MANUFACTURER":
            return None

        canonical = self.profiles.resolve_name(manufacturer)

        if canonical in self._mem_resolution_cache:
            return self._mem_resolution_cache[canonical]

        cached_domain = self.profiles.get_domain(canonical)
        if cached_domain:
            if self._validate_dns_resolution(cached_domain):
                self._mem_resolution_cache[canonical] = cached_domain
                return cached_domain
            else:
                logger.warning(f"[L4 Discovery] Evicting DNS-failing cached domain for '{canonical}': {cached_domain}")
                self.profiles.remove(canonical)

        domain = self._resolve_via_wikidata(canonical)
        method = "wikidata"
        if not domain:
            domain = self._resolve_via_firecrawl_search(canonical)
            method = "firecrawl_search"
        if not domain or not self._validate_dns_resolution(domain) or not self._domain_is_live(domain):
            self._mem_resolution_cache[canonical] = None
            return None

        self._mem_resolution_cache[canonical] = domain
        self.profiles.set_domain(canonical, domain, method)
        return domain

    def find_product_url(self, manufacturer: str, mpn: str) -> Optional[str]:
        """
        Discovers an official product URL - first by trying this company's learned
        URL pattern (if one exists), falling back to a live Firecrawl search scoped
        to the manufacturer domain. Applies strict domain blocklist validation and a
        live HTTP check either way. Returns None rather than a guessed
        `/product/{mpn}` URL when nothing can be verified.
        """
        domain = self.resolve_manufacturer_domain(manufacturer)
        if not domain or self._is_blocklisted(domain):
            if domain:
                logger.warning(f"[L4 Discovery] Rejected blocklisted domain: {domain}")
            return None

        canonical = self.profiles.resolve_name(manufacturer)
        for candidate_url in self.profiles.guess_product_url(canonical, mpn):
            if self._url_is_live(candidate_url):
                logger.info(
                    f"[L4 Discovery] Learned URL pattern for '{canonical}' verified live for '{mpn}': {candidate_url}"
                )
                return candidate_url

        if not settings.firecrawl_api_key:
            return None

        try:
            from firecrawl import FirecrawlApp

            app = FirecrawlApp(api_key=settings.firecrawl_api_key)
            search_query = f"site:{domain} {mpn} spec sheet"
            firecrawl_rate_limiter.acquire()
            result = app.search(search_query, limit=3)
            candidates = (result.web or []) if result else []
            for candidate in candidates:
                found_url = getattr(candidate, "url", None)
                if found_url and domain in found_url and self._url_is_live(found_url):
                    logger.info(f"[L4 Discovery] Firecrawl discovered official URL: {found_url}")
                    self.profiles.record_url_pattern(canonical, domain, found_url, mpn)
                    return found_url
        except Exception as e:
            if is_rate_limit_error(e):
                logger.warning(f"[L4 Discovery] Firecrawl rate-limited during URL search for '{mpn}': {e}")
            else:
                logger.debug(f"[L4 Discovery] Firecrawl search failed for '{mpn}': {e}")

        logger.debug(f"[L4 Discovery] No verified URL discovered for '{mpn}' on '{domain}'. Abstaining.")
        return None
