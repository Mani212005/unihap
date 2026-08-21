"""
==============================================================================
FILE: src/unihap/core/taxonomy_store.py
MODULE: Taxonomy Admin Store
PURPOSE:
    Persists a business user's custom taxonomy - upload, hand-added categories, a
    merge, or a reset - to `data/taxonomy_overrides.json` (survives a restart, same
    file-backed-state pattern as `ProductStore`/`DEFAULT_CATALOG_PATH`), and derives
    the shapes Layer 2 (`ProductClassifier`'s keyword `taxonomy` dict) and Layer 3
    (`TaxonomyGraph`'s `custom_categories`) actually consume.

    `_categories` stays `None` until something is customized. While it is `None`,
    `effective_dictionary()`/`effective_graph_categories()` both return `None` too, so
    callers fall straight through to each layer's own untouched default (`TAXONOMY_DICTIONARY`
    / `DEFAULT_CATEGORY_SCHEMAS`) - the "nothing regresses until a business user uploads or
    adds something" requirement. `list_effective()` (what the Taxonomy admin page reads)
    still renders that same default state as real `TaxonomyCategory` rows in that case, built
    from those two default sources.

    Once customized, `_categories` always holds the FULL effective category list (defaults
    merged with whatever was added/uploaded), not a delta - `TaxonomyGraph`/`ProductClassifier`
    treat a non-None override as a complete replacement, so a partial upload can't leave stale
    graph edges or lost default categories behind.
==============================================================================
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from unihap.config import PROJECT_ROOT
from unihap.core.exceptions import IngestError
from unihap.core.models import TaxonomyAttribute, TaxonomyCategory
from unihap.layers.l0_ingest.taxonomy_ingest import TaxonomyIngestor
from unihap.layers.l2_classify.classifier import TAXONOMY_DICTIONARY
from unihap.layers.l3_knowledge_graph.graph import DEFAULT_CATEGORY_SCHEMAS

DEFAULT_TAXONOMY_PATH = PROJECT_ROOT / "data" / "taxonomy_overrides.json"

# Words too generic to usefully disambiguate a category when deriving Stage-A keywords
# for a custom classpath that has no hand-tuned keyword list (see `_derive_keywords`).
_KEYWORD_STOPWORDS = {"and", "for", "with", "the", "type", "series"}


def split_classpath(classpath: str) -> tuple[str, str, str]:
    """Splits the stored `"Dept>Class>Fine"` Classpath format into its 3 tiers,
    matching `core.models.Classpath`'s department/category_class/fine_category shape."""
    parts = [p.strip() for p in classpath.split(">")]
    if len(parts) != 3 or not all(parts):
        raise ValueError(
            f"Classpath '{classpath}' must have exactly 3 non-empty segments separated by '>' "
            "(Department>Class>Fine Category)."
        )
    return parts[0], parts[1], parts[2]


def join_classpath(department: str, category_class: str, fine_category: str) -> str:
    """Inverse of `split_classpath`, matching `DeliveryFormatExporter`'s no-space
    `Classpath` output column format (`full_path.replace(" > ", ">")`)."""
    return f"{department.strip()}>{category_class.strip()}>{fine_category.strip()}"


def space_format(classpath: str) -> str:
    """Converts the stored `"Dept>Class>Fine"` format to the `" > "`-spaced format
    `Classpath.full_path` and every `TaxonomyGraph` node key use."""
    dept, klass, fine = split_classpath(classpath)
    return f"{dept} > {klass} > {fine}"


def _derive_keywords(fine_category: str) -> List[str]:
    """Best-effort Stage-A keyword list for a custom classpath with no hand-tuned
    dictionary entry: the full leaf-category phrase plus its significant individual
    words. Deliberately does not pull from attribute values (LOVs often include
    generic values like "Yes"/"120 V" that would false-match unrelated products)."""
    phrase = fine_category.strip().lower()
    words = re.findall(r"[a-z0-9]+", phrase)
    candidates = [phrase] + [w for w in words if len(w) >= 4 and w not in _KEYWORD_STOPWORDS]
    seen: set = set()
    keywords: List[str] = []
    for kw in candidates:
        if kw not in seen:
            seen.add(kw)
            keywords.append(kw)
    return keywords


def _default_categories() -> List[TaxonomyCategory]:
    """Renders today's two hardcoded default sources - `TAXONOMY_DICTIONARY` (L2's 18
    classification categories) and `DEFAULT_CATEGORY_SCHEMAS` (L3's 5 defined attribute
    schemas) - as the Taxonomy admin page's default listing. Classpaths with classifier
    keywords but no defined LOV schema (13 of the 18) render with an empty attributes
    list rather than the graph's generic attribute-name fallback, since that fallback
    isn't actually specific to any one classpath."""
    order: List[str] = []
    by_classpath: Dict[str, TaxonomyCategory] = {}
    for entry in TAXONOMY_DICTIONARY:
        cp = join_classpath(entry["dept"], entry["class"], entry["fine"])
        if cp not in by_classpath:
            by_classpath[cp] = TaxonomyCategory(classpath=cp, attributes=[])
            order.append(cp)
    for space_cp, attributes in DEFAULT_CATEGORY_SCHEMAS.items():
        dept, klass, fine = [p.strip() for p in space_cp.split(">")]
        cp = join_classpath(dept, klass, fine)
        if cp not in by_classpath:
            by_classpath[cp] = TaxonomyCategory(classpath=cp, attributes=[])
            order.append(cp)
        by_classpath[cp].attributes = [
            TaxonomyAttribute(label=name, values=list(values)) for name, values in attributes.items()
        ]
    return [by_classpath[cp] for cp in order]


class TaxonomyStore:
    """Loads any persisted custom taxonomy at construction and exposes it to the API
    router, plus the shapes L2/L3 need to actually use it."""

    def __init__(self, path: Path = DEFAULT_TAXONOMY_PATH):
        self.path = path
        self._categories: Optional[List[TaxonomyCategory]] = self._load()

    def _load(self) -> Optional[List[TaxonomyCategory]]:
        if not self.path.exists():
            return None
        raw = json.loads(self.path.read_text())
        return [TaxonomyCategory(**c) for c in raw]

    def _persist(self, categories: List[TaxonomyCategory]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([c.model_dump() for c in categories], indent=2))
        self._categories = categories

    @property
    def is_customized(self) -> bool:
        return self._categories is not None

    def list_effective(self) -> List[TaxonomyCategory]:
        """The full effective taxonomy the admin page displays: the persisted override
        if one exists, else today's rendered default state."""
        return self._categories if self._categories is not None else _default_categories()

    def reset(self) -> List[TaxonomyCategory]:
        """Deletes any override file and reverts to the hardcoded defaults."""
        if self.path.exists():
            self.path.unlink()
        self._categories = None
        return self.list_effective()

    def add_category(self, category: TaxonomyCategory) -> List[TaxonomyCategory]:
        """Adds (or overwrites, if the Classpath already exists) one category on top of
        whatever is currently effective, starting from today's defaults the first time
        this is called."""
        current = {c.classpath: c for c in self.list_effective()}
        current[category.classpath] = category
        merged = list(current.values())
        self._persist(merged)
        return merged

    def replace_from_upload(self, categories: List[TaxonomyCategory], mode: str = "replace") -> List[TaxonomyCategory]:
        """`mode="replace"` makes the uploaded file the entire effective taxonomy;
        `mode="merge"` upserts its rows into whatever is currently effective by
        Classpath, keeping every category the upload didn't mention."""
        if not categories:
            raise IngestError("Uploaded taxonomy file contained no categories to apply.")
        if mode == "merge":
            current = {c.classpath: c for c in self.list_effective()}
            for c in categories:
                current[c.classpath] = c
            merged = list(current.values())
        else:
            merged = categories
        self._persist(merged)
        return merged

    def upload_file(self, file_path: Path, mode: str = "replace") -> List[TaxonomyCategory]:
        categories = TaxonomyIngestor().parse_file(file_path)
        return self.replace_from_upload(categories, mode=mode)

    def effective_dictionary(self) -> Optional[List[Dict]]:
        """Shape `ProductClassifier(taxonomy=...)` expects, or `None` to mean "use the
        built-in `TAXONOMY_DICTIONARY` unmodified" (today's default, un-customized state).

        Classpaths that match one of `TAXONOMY_DICTIONARY`'s originals keep their exact
        hand-tuned keyword list (brand names, part-number patterns, abbreviations no text
        heuristic could re-derive) even after customization, so adding one custom category
        never degrades classification of the pre-existing 18. Only genuinely new classpaths
        fall back to `_derive_keywords`.
        """
        if self._categories is None:
            return None
        original_keywords = {
            join_classpath(e["dept"], e["class"], e["fine"]): e["keywords"] for e in TAXONOMY_DICTIONARY
        }
        result: List[Dict] = []
        for cat in self._categories:
            dept, klass, fine = split_classpath(cat.classpath)
            keywords = original_keywords.get(cat.classpath) or _derive_keywords(fine)
            result.append({"dept": dept, "class": klass, "fine": fine, "keywords": keywords})
        return result

    def effective_graph_categories(self) -> Optional[List[Dict]]:
        """Shape `TaxonomyGraph(custom_categories=...)` expects, or `None` to mean "use
        `_build_default_classpath_schemas()` unmodified" (today's default state)."""
        if self._categories is None:
            return None
        return [
            {
                "classpath": space_format(cat.classpath),
                "attributes": {a.label: a.values for a in cat.attributes if a.values},
            }
            for cat in self._categories
        ]
