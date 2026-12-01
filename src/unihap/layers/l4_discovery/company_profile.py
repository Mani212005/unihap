"""
==============================================================================
FILE: src/unihap/layers/l4_discovery/company_profile.py
MODULE: Layer 4 -- Company Profile Store
PURPOSE:
    Consolidates everything L4 knows about a single manufacturer into one
    inspectable record - canonical name, known aliases, verified domain (with
    when/how it was verified), and a learned product-URL path pattern - instead
    of the old bare `Dict[str, str]` name->domain cache. Persisted to disk as
    one JSON file, the single source of truth `SourceDiscoverer` reads and
    writes; nothing else duplicates this state.

CLASSES:
    - CompanyProfile: One manufacturer's resolved domain + learned URL pattern.
    - CompanyProfileStore: Loads/saves profiles, resolves aliases to a
      canonical profile, and records new domains/patterns as they're verified.

FUNCTIONS:
    - extract_url_pattern(domain, product_url, mpn) -> Optional[str]:
        Infers a reusable path template (e.g. "/product/{mpn}") from one
        verified product URL, by locating the MPN inside the URL path and
        dropping any trailing segments that can't be predicted for a
        different product.
    - build_url_from_pattern(domain, pattern, mpn) -> List[str]:
        Fills a stored template with a new MPN, returning candidate URLs to
        verify - never to trust unverified.

INPUT:
    - Manufacturer names/aliases, verified domains, and successful product URLs
OUTPUT:
    - CompanyProfile records and candidate (still-unverified) product URLs
==============================================================================
"""

import json
import tempfile
import threading
import urllib.parse
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from unihap.core.logging import logger

_CACHE_SCHEMA_VERSION = 1


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CompanyProfile:
    """Everything L4 knows about one manufacturer."""

    canonical_name: str
    domain: Optional[str] = None
    aliases: List[str] = field(default_factory=list)
    verification_method: Optional[str] = None  # "trusted_table", "wikidata", "search:<provider>", or "legacy_cache"
    verified_at: Optional[str] = None
    url_pattern: Optional[str] = None
    url_pattern_verified_at: Optional[str] = None
    url_pattern_sample_mpn: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "CompanyProfile":
        return cls(
            canonical_name=data["canonical_name"],
            domain=data.get("domain"),
            aliases=list(data.get("aliases", [])),
            verification_method=data.get("verification_method"),
            verified_at=data.get("verified_at"),
            url_pattern=data.get("url_pattern"),
            url_pattern_verified_at=data.get("url_pattern_verified_at"),
            url_pattern_sample_mpn=data.get("url_pattern_sample_mpn"),
        )


def extract_url_pattern(domain: str, product_url: str, mpn: Optional[str]) -> Optional[str]:
    """Infers a path template from one verified product URL.

    E.g. domain="kohler.com", product_url="https://www.kohler.com/product/K-596-CP/
    kitchen-sink-faucet", mpn="K-596-CP" -> "/product/{mpn}". Everything after the
    path segment that contains the MPN is dropped - it's typically a product-name
    slug that differs per product and can't be predicted for a different MPN.
    Returns None if the URL isn't actually on this domain or the MPN can't be
    located anywhere in the path (e.g. the page uses an internal SKU instead).
    """
    if not mpn:
        return None
    parsed = urllib.parse.urlparse(product_url)
    url_domain = parsed.netloc.lower().removeprefix("www.")
    if url_domain != domain.lower().removeprefix("www."):
        return None

    segments = [s for s in parsed.path.split("/") if s]
    mpn_lower = mpn.lower()
    for i, segment in enumerate(segments):
        decoded = urllib.parse.unquote(segment)
        idx = decoded.lower().find(mpn_lower)
        if idx == -1:
            continue
        templated_segment = decoded[:idx] + "{mpn}" + decoded[idx + len(mpn) :]
        template_segments = segments[:i] + [templated_segment]
        return "/" + "/".join(template_segments)
    return None


def build_url_from_pattern(domain: str, pattern: Optional[str], mpn: Optional[str]) -> List[str]:
    """Fills a stored template with a new MPN. Returns candidate URLs (bare and
    www-prefixed, since the pattern doesn't record which one the original
    successful fetch used) for the caller to verify live - never to trust as-is."""
    if not mpn or not pattern or "{mpn}" not in pattern:
        return []
    quoted_mpn = urllib.parse.quote(mpn, safe="")
    path = pattern.replace("{mpn}", quoted_mpn)
    if not path.startswith("/"):
        path = "/" + path
    bare_domain = domain.lower().removeprefix("www.")
    return [f"https://{bare_domain}{path}", f"https://www.{bare_domain}{path}"]


class CompanyProfileStore:
    """Loads, persists, and resolves `CompanyProfile` records.

    Seeded from a hardcoded trusted domain table and a small list of known
    name-variant aliases (both supplied by the caller), then overlaid with
    the profiles persisted to `cache_file`. The JSON file stores its
    `schema_version` and a `profiles` mapping keyed by canonical name.
    Unversioned profile files still load, with any missing entries imported
    from the old `manufacturer_domains.json` on the first upgrade.

    `SourceDiscoverer` is shared across every worker thread in a
    `ConcurrentBatchRunner` batch (16 by default) processing different rows
    of the same catalog concurrently, so every public method here takes an
    internal re-entrant lock - this store has more moving parts per mutation
    (the profile dict, the alias index, and a JSON file write) than the flat
    `Dict[str, str]` it replaces, so unlike a single dict `[key] = value`
    assignment, an unlocked read/write here really can race.
    """

    def __init__(self, cache_file: Path, trusted_domains: Dict[str, str], name_aliases: Dict[str, str]):
        self.cache_file = cache_file
        self._lock = threading.RLock()
        self._profiles: Dict[str, CompanyProfile] = {}
        self._alias_index: Dict[str, str] = {}

        for name, domain in trusted_domains.items():
            self._profiles[name] = CompanyProfile(
                canonical_name=name, domain=domain, verification_method="trusted_table"
            )
        is_versioned = self._load()
        for alias, canonical in name_aliases.items():
            self._register_alias(canonical, alias)
        if not is_versioned:
            self._migrate_legacy_domains()

    def _register_alias(self, canonical: str, alias: str) -> None:
        if alias == canonical:
            return
        profile = self._profiles.get(canonical)
        if profile and alias not in profile.aliases:
            profile.aliases.append(alias)
        self._alias_index[alias.lower()] = canonical

    @staticmethod
    def _read_cache(path: Path) -> Optional[dict]:
        try:
            with path.open(encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
            logger.warning(f"[L4 Discovery] Expected a JSON object in {path.name}")
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as e:
            logger.warning(f"[L4 Discovery] Failed to load {path.name}: {e}")
        return None

    def _load(self) -> bool:
        """Overlays any previously-persisted profiles on top of the trusted-table
        seed. Returns whether the file already uses the versioned schema."""
        raw = self._read_cache(self.cache_file)
        if raw is None:
            return False
        is_versioned = raw.get("schema_version") == _CACHE_SCHEMA_VERSION
        profiles = raw.get("profiles") if is_versioned else raw
        if not isinstance(profiles, dict):
            return False
        for name, data in profiles.items():
            try:
                profile = CompanyProfile.from_dict(data)
            except (AttributeError, KeyError, TypeError) as e:
                logger.warning(f"[L4 Discovery] Skipping invalid company profile for '{name}': {e}")
                continue
            self._profiles[name] = profile
            for alias in profile.aliases:
                if isinstance(alias, str):
                    self._alias_index[alias.lower()] = name
        return is_versioned

    def _migrate_legacy_domains(self) -> None:
        legacy_file = self.cache_file.with_name("manufacturer_domains.json")
        legacy_domains = self._read_cache(legacy_file)
        if legacy_domains is None:
            return
        for name, domain in legacy_domains.items():
            canonical = self.resolve_name(name)
            if canonical in self._profiles or not name.strip() or not isinstance(domain, str) or not domain.strip():
                continue
            self._profiles[canonical] = CompanyProfile(
                canonical_name=canonical, domain=domain, verification_method="legacy_cache"
            )
        self.save()

    def save(self) -> None:
        with self._lock:
            temp_path = None
            try:
                self.cache_file.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", dir=self.cache_file.parent, delete=False
                ) as f:
                    temp_path = Path(f.name)
                    json.dump(
                        {
                            "schema_version": _CACHE_SCHEMA_VERSION,
                            "profiles": {name: profile.to_dict() for name, profile in self._profiles.items()},
                        },
                        f,
                        indent=2,
                    )
                temp_path.replace(self.cache_file)
            except OSError as e:
                logger.warning(f"[L4 Discovery] Failed to save company profile cache: {e}")
            finally:
                if temp_path is not None:
                    with suppress(OSError):
                        temp_path.unlink()

    def resolve_name(self, name: str) -> str:
        """Maps a manufacturer name or known alias to its canonical profile key.
        Unknown names resolve to themselves (the canonical key they'd be created
        under, if a profile gets created for them later)."""
        with self._lock:
            if name in self._profiles:
                return name
            return self._alias_index.get(name.lower(), name)

    def get(self, name: str) -> Optional[CompanyProfile]:
        with self._lock:
            return self._profiles.get(self.resolve_name(name))

    def get_domain(self, name: str) -> Optional[str]:
        profile = self.get(name)
        return profile.domain if profile else None

    def has(self, name: str) -> bool:
        with self._lock:
            return self.resolve_name(name) in self._profiles

    def set_domain(self, name: str, domain: str, method: str) -> CompanyProfile:
        """Creates or updates the profile's verified domain. `name` may be a
        canonical name or an alias of one; if `name` isn't yet known at all, a
        new profile is created keyed by `name` itself."""
        with self._lock:
            canonical = self.resolve_name(name)
            profile = self._profiles.get(canonical)
            if profile is None:
                profile = CompanyProfile(canonical_name=canonical)
                self._profiles[canonical] = profile
            if profile.domain != domain:
                profile.url_pattern = None
                profile.url_pattern_verified_at = None
                profile.url_pattern_sample_mpn = None
            profile.domain = domain
            profile.verification_method = method
            profile.verified_at = _now_iso()
            self.save()
            return profile

    def remove(self, name: str) -> None:
        """Evicts a profile whose cached domain no longer resolves, so the next
        lookup runs full discovery again instead of trusting a dead domain."""
        with self._lock:
            canonical = self.resolve_name(name)
            profile = self._profiles.pop(canonical, None)
            if profile:
                for alias in profile.aliases:
                    self._alias_index.pop(alias.lower(), None)

    def record_url_pattern(self, name: str, domain: str, product_url: str, mpn: Optional[str]) -> None:
        """Best-effort: infers and stores a reusable URL template from one
        successful, already-verified product URL. Silently no-ops if no pattern
        can be inferred (e.g. the MPN doesn't appear anywhere in the URL path)."""
        pattern = extract_url_pattern(domain, product_url, mpn)
        if not pattern:
            return
        with self._lock:
            canonical = self.resolve_name(name)
            profile = self._profiles.get(canonical)
            if profile is None or profile.domain != domain:
                return
            profile.url_pattern = pattern
            profile.url_pattern_verified_at = _now_iso()
            profile.url_pattern_sample_mpn = mpn
            self.save()

    def guess_product_url(self, name: str, mpn: Optional[str]) -> List[str]:
        """Candidate URLs built from a learned pattern, for the caller to verify
        live before trusting - an unverified guess is never returned as-is."""
        with self._lock:
            profile = self.get(name)
            if not profile or not profile.url_pattern or not profile.domain:
                return []
            return build_url_from_pattern(profile.domain, profile.url_pattern, mpn)
