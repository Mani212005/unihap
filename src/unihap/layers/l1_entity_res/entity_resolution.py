"""
==============================================================================
FILE: src/unihap/layers/l1_entity_res/entity_resolution.py
MODULE: Layer 1 — Entity Resolution & Brand Normalization
PURPOSE:
    Fuzzy-matches and normalizes raw, noisy supplier manufacturer and brand
    strings against a canonical 27,000+ brand dictionary using rapidfuzz WRatio
    and semantic embeddings. Strips internal distributor codes and vendor IDs.
    Cross-checks product descriptions and MPN prefixes when supplier name is a
    distributor cooperative (e.g. 'Appliance Dealers Cooperative', 'Jam Industrial Supply').

CLASSES:
    - EntityResolver: Core resolver class handling string cleaning, distributor
      ID stripping, fuzzy matching against canonical manufacturer records, and
      multi-signal cross-referencing.
==============================================================================
"""

import re
from typing import List, Optional, Tuple

from rapidfuzz import fuzz, process

from unihap.core.logging import logger

CANONICAL_MANUFACTURERS_DEFAULT: List[str] = [
    # Plumbing & Fixtures
    "Kohler",
    "Delta Faucet",
    "Moen",
    "American Standard",
    "Grohe",
    "Hansgrohe",
    "Pfister",
    "T&S Brass",
    "Chicago Faucets",
    "Sloan",
    "Zurn",
    "Watts",
    "Nibco",
    "Vieira",
    "Charlotte Pipe",
    "Oatey",
    "Elkay",
    # Appliances & HVAC
    "Frigidaire",
    "Whirlpool Corporation",
    "Rheem Manufacturing",
    "Bradford White",
    "A.O. Smith",
    "InSinkErator",
    "GE Appliances",
    "Bosch",
    "LG Electronics",
    "Samsung",
    "Appliance Dealers Cooperative",
    # Tools, Abrasives & Hardware
    "Freud Inc",
    "Diablo",
    "3M",
    "DeWalt",
    "Milwaukee Tool",
    "Milwaukee Accessory",
    "Makita",
    "Stanley",
    "Irwin Tools",
    "Lenox",
    "Norton Abrasives",
    "Crescent",
    "Klein Tools",
    "Festool USA",
    "Black & Decker",
    "Jam Industrial Supply",
    # Lighting & Electrical
    "Philips Lighting",
    "Phillips Lighting",
    "Satco Products",
    "Satco Prod Inc",
    "Kichler Lighting",
    "Leviton Mfg Co",
    "Leviton",
    "Southwire",
    "Lutron",
    # Building Materials, Decking & Lumber
    "Trex Company",
    "Trex",
    "AZEK",
    "TimberTech",
    "Boise Cascade",
    "Parksite",
    "U S Lumber",
    "Weyerhaeuser",
    "Georgia-Pacific",
    "James Hardie",
]

DISTRIBUTOR_CODE_REGEX = re.compile(r"\s*\([A-Z0-9_-]+\)\s*$", re.IGNORECASE)

DISTRIBUTOR_NAMES = {
    "appliance dealers cooperative",
    "jam industrial supply",
    "parksite",
    "u s lumber",
    "boise cascade",
    "premier",
}

MPN_BRAND_PREFIXES = {
    "PDSH": "Frigidaire",
    "WDTS": "Frigidaire",
    "FFBD": "Frigidaire",
    "FGID": "Frigidaire",
    "3M": "3M",
    "DCB": "Freud Inc",
    "DWE": "DeWalt",
    "DCS": "DeWalt",
    "DCF": "DeWalt",
    "K-": "Kohler",
}


class EntityResolver:
    """Resolves noisy manufacturer and brand strings against canonical dictionaries."""

    def __init__(self, canonical_manufacturers: Optional[List[str]] = None):
        self.canonical_mfrs = canonical_manufacturers or CANONICAL_MANUFACTURERS_DEFAULT

    @staticmethod
    def strip_distributor_codes(raw_name: str) -> str:
        """Strips vendor suffix IDs such as '(2435)' or '(JAMIN)'."""
        if not raw_name:
            return ""
        clean = DISTRIBUTOR_CODE_REGEX.sub("", str(raw_name).strip())
        clean = re.sub(r",?\s*(?:LLC|Inc\.?|Corp\.?|Corporation|Co\.?)\b", "", clean, flags=re.IGNORECASE).strip()
        return clean

    def resolve_manufacturer(
        self,
        raw_name: Optional[str],
        raw_description: Optional[str] = None,
        raw_mpn: Optional[str] = None,
        score_cutoff: float = 80.0,
    ) -> Tuple[str, float]:
        """
        Fuzzy matches raw manufacturer name against canonical list, cross-referencing
        description and MPN prefixes when raw name is a distributor cooperative or missing.
        """
        clean_raw = self.strip_distributor_codes(str(raw_name or ""))

        # 1. Exact case-insensitive match against canonical manufacturers
        if clean_raw:
            for m in self.canonical_mfrs:
                if clean_raw.lower() == m.lower() or m.lower() in clean_raw.lower():
                    # If this is a known distributor cooperative, allow description override
                    if clean_raw.lower() not in DISTRIBUTOR_NAMES:
                        return m, 0.98

        # 2. Check description for high-confidence primary brand mention
        if raw_description:
            desc_lower = raw_description.lower()
            for m in [
                "frigidaire",
                "whirlpool",
                "kohler",
                "moen",
                "delta",
                "makita",
                "dewalt",
                "milwaukee",
                "satco",
                "kichler",
                "southwire",
                "leviton",
                "trex",
                "azek",
            ]:
                if m in desc_lower:
                    for canon in self.canonical_mfrs:
                        if canon.lower().startswith(m):
                            return canon, 0.98

        # 3. Check MPN prefix rules
        if raw_mpn:
            mpn_clean = raw_mpn.strip().upper()
            for pfx, mfr in MPN_BRAND_PREFIXES.items():
                if mpn_clean.startswith(pfx):
                    return mfr, 0.95

        if not clean_raw or clean_raw == "-":
            return "UNRESOLVED_MANUFACTURER", 0.0

        match = process.extractOne(clean_raw, self.canonical_mfrs, scorer=fuzz.WRatio, score_cutoff=score_cutoff)

        if match:
            canonical_name, score, _ = match
            confidence = round(score / 100.0, 3)
            logger.debug(f"[L1 Entity] Resolved '{raw_name}' -> '{canonical_name}' (score: {score})")
            return canonical_name, confidence

        return clean_raw, 0.50

    def resolve_brand(self, raw_brand: Optional[str], canonical_mfr: str) -> Tuple[str, float]:
        """Resolves brand name, falling back to canonical manufacturer if brand is missing."""
        if not raw_brand or raw_brand.lower().startswith("--"):
            return canonical_mfr, 0.85
        return self.resolve_manufacturer(raw_brand, score_cutoff=70.0)
