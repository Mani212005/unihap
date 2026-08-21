"""
==============================================================================
FILE: src/unihap/layers/l0_ingest/taxonomy_ingest.py
MODULE: Layer 0 — Taxonomy Reference File Ingest
PURPOSE:
    Parses a business user's uploaded taxonomy reference sheet (CSV/XLSX) - one row per
    `(Classpath, Attribute)` pair: `Classpath | Attribute Label | Attribute Values | UOM` -
    into `TaxonomyCategory` entries, grouped by Classpath. Reuses `CatalogIngestor`'s
    header-row recovery and CSV encoding-fallback parsing instead of a second, fragile
    spreadsheet-reading path, since a real taxonomy reference file is just as likely to
    have a merged title row or a non-UTF-8 export as a product catalog sheet.
==============================================================================
"""

from pathlib import Path
from typing import Dict, List, Union

import pandas as pd

from unihap.core.exceptions import IngestError
from unihap.core.logging import logger
from unihap.core.models import TaxonomyAttribute, TaxonomyCategory
from unihap.layers.l0_ingest.ingest import CatalogIngestor

_CLASSPATH_ALIASES = ("classpath", "class path", "category path")
_LABEL_ALIASES = ("attribute label", "attribute name", "label")
_VALUES_ALIASES = ("attribute values", "attribute value", "values", "allowed values", "lov")
_UOM_ALIASES = ("uom", "unit of measure", "unit")


def _match_column(columns: List[str], aliases: tuple) -> str | None:
    lowered = {c: str(c).strip().lower() for c in columns}
    for col, low in lowered.items():
        if low in aliases:
            return col
    for col, low in lowered.items():
        if any(alias in low for alias in aliases):
            return col
    return None


class TaxonomyIngestor:
    """Parses a taxonomy reference CSV/XLSX into `TaxonomyCategory` entries."""

    def parse_file(self, file_path: Union[str, Path]) -> List[TaxonomyCategory]:
        p = Path(file_path)
        if not p.exists():
            raise IngestError(f"Input taxonomy file does not exist: {file_path}")

        logger.info(f"[Layer 0: Taxonomy Ingest] Parsing file: {p.name}")

        try:
            if p.suffix.lower() in [".xlsx", ".xls"]:
                df = CatalogIngestor._read_xlsx_with_header_recovery(p)
            elif p.suffix.lower() == ".csv":
                df = CatalogIngestor._read_csv_with_encoding_fallback(p)
            else:
                raise IngestError(f"Unsupported file format: {p.suffix}")
        except Exception as e:
            raise IngestError(f"Failed to read taxonomy file {file_path}: {e}")

        if df.empty:
            raise IngestError(f"Taxonomy file '{p.name}' has no data rows.")

        df = (
            df.map(CatalogIngestor.clean_cell_value)
            if hasattr(df, "map")
            else df.applymap(CatalogIngestor.clean_cell_value)
        )

        columns = list(df.columns)
        classpath_col = _match_column(columns, _CLASSPATH_ALIASES)
        label_col = _match_column(columns, _LABEL_ALIASES)
        if classpath_col is None or label_col is None:
            raise IngestError(
                f"Could not find a 'Classpath' and 'Attribute Label' column in '{p.name}'. "
                f"Found columns: {columns}. Expected a header like "
                "'Classpath | Attribute Label | Attribute Values | UOM'."
            )
        values_col = _match_column(columns, _VALUES_ALIASES)
        uom_col = _match_column(columns, _UOM_ALIASES)

        categories: Dict[str, TaxonomyCategory] = {}
        order: List[str] = []
        for _, row in df.iterrows():
            classpath = row.get(classpath_col)
            label = row.get(label_col)
            if not classpath or not label or pd.isna(classpath) or pd.isna(label):
                continue
            classpath = str(classpath).strip()
            raw_values = row.get(values_col) if values_col else None
            values = _split_values(raw_values)
            uom = row.get(uom_col) if uom_col else None
            uom = str(uom).strip() if uom and not pd.isna(uom) else None

            if classpath not in categories:
                categories[classpath] = TaxonomyCategory(classpath=classpath, attributes=[])
                order.append(classpath)
            categories[classpath].attributes.append(TaxonomyAttribute(label=str(label).strip(), values=values, uom=uom))

        if not categories:
            raise IngestError(f"Taxonomy file '{p.name}' had no valid (Classpath, Attribute Label) rows to ingest.")

        result = [categories[cp] for cp in order]
        logger.info(f"[Layer 0: Taxonomy Ingest] Ingested {len(result)} classpath(s) from '{p.name}'.")
        return result


def _split_values(raw: object) -> List[str]:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return []
    text = str(raw).strip()
    if not text:
        return []
    delimiter = "|" if "|" in text else ","
    return [v.strip() for v in text.split(delimiter) if v.strip()]
