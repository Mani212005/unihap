"""
==============================================================================
FILE: src/unihap/layers/l0_ingest/ingest.py
MODULE: Layer 0 — Ingest & Catalog Pre-flight Normalization
PURPOSE:
    Parses messy supplier and distributor catalog sheets (XLSX, CSV). Resolves
    merged cells, multi-row headers, standardizes column aliases, and converts
    junk/placeholder strings ('-- Unbranded --', 'N/A', 'NULL', 'none', '-')
    into clean nullable types so downstream layers are not contaminated.

CLASSES:
    - CatalogIngestor: Main parser responsible for file ingestion, cell cleaning,
      header aliasing, and generating validated ProductRecord instances.

FUNCTIONS / METHODS:
    - CatalogIngestor.clean_cell_value(val: any) -> any:
        Cleans individual cell content, trimming whitespace and nullifying placeholders.
    - CatalogIngestor.parse_file(file_path: Union[str, Path]) -> List[ProductRecord]:
        Reads XLSX/CSV file, applies cell normalization, standardizes column names,
        and constructs a list of ProductRecord objects.

INPUT:
    - Path to raw catalog file (XLSX or CSV)
OUTPUT:
    - List[ProductRecord] instances with standardized attributes and clean fields
==============================================================================
"""

from pathlib import Path
from typing import List, Optional, Union

import pandas as pd

from unihap.core.exceptions import IngestError
from unihap.core.logging import logger
from unihap.core.models import ProductRecord

PLACEHOLDER_STRINGS = {
    "-- unbranded --",
    "-- unknown --",
    "-- no unilog brand --",
    "-- no dib brand --",
    "n/a",
    "na",
    "null",
    "none",
    "-",
    "--",
    "undefined",
    "not specified",
    "generic",
}


class CatalogIngestor:
    """Ingests and cleans raw XLSX/CSV catalog sheets."""

    # Preferred order among distinct upstream brand-signal columns when a sheet has more
    # than one populated for the same row - E1_Brand is the most consistently populated
    # source in the real catalog data, Unilog_Brand next, DIB_Brand last. Any other
    # brand-like column not in this list falls back to sheet order.
    BRAND_COLUMN_PRIORITY = ["E1_Brand", "Unilog_Brand", "DIB_Brand"]

    @staticmethod
    def _read_xlsx_with_header_recovery(p: Path) -> pd.DataFrame:
        """
        Reads an XLSX sheet, detecting and recovering from a merged title cell or other
        non-header first row.

        A plain `pd.read_excel(p, header=0)` trusts row 0 to be the header unconditionally.
        A merged title cell spanning the sheet's width (e.g. "Q1 2026 Catalog Export") only
        populates its own first cell in the underlying XLSX; every other column in that row
        is empty, so pandas renders them as "Unnamed: N" and silently treats the *real*
        header row (and every data row after it) as data - every field ends up misaligned
        under nonsense column names with no exception or warning (report.md P0-F).

        Detects that degenerate shape (a majority of columns unnamed) and, if found, scans
        the next few raw rows for the first one that is actually mostly filled - i.e. a real
        header row - and re-reads using that row as the header. If no such row is found
        within the lookahead window, raises `IngestError` rather than silently proceeding
        with corrupted data.
        """
        df = pd.read_excel(p, engine="openpyxl")
        if df.empty or df.columns.empty:
            return df

        unnamed_count = sum(1 for c in df.columns if str(c).startswith("Unnamed:"))
        if unnamed_count <= len(df.columns) // 2:
            return df

        lookahead = 10
        raw = pd.read_excel(p, engine="openpyxl", header=None, nrows=lookahead)
        header_row_idx: Optional[int] = None
        for i in range(min(lookahead, len(raw))):
            row = raw.iloc[i]
            # A real header row should have almost every column filled; a merged title row
            # (or any other spurious first row) leaves all but its first cell empty.
            if row.notna().sum() >= max(2, len(row) - 1):
                header_row_idx = i
                break

        if header_row_idx is None or header_row_idx == 0:
            raise IngestError(
                f"Could not locate a valid header row in '{p.name}' within the first "
                f"{lookahead} rows - the first row may be a merged title cell, or the sheet "
                "may be missing column headers entirely. Ensure the header row (e.g. MPN, "
                "Manufacturer, Description) is not preceded by a merged/title row."
            )

        recovered = pd.read_excel(p, engine="openpyxl", header=header_row_idx)
        recovered_unnamed = sum(1 for c in recovered.columns if str(c).startswith("Unnamed:"))
        if not recovered.columns.empty and recovered_unnamed > len(recovered.columns) // 2:
            raise IngestError(
                f"Header recovery for '{p.name}' still produced mostly unlabeled columns after "
                f"retrying at row {header_row_idx} - refusing to silently ingest garbage data."
            )
        return recovered

    @staticmethod
    def _read_csv_with_encoding_fallback(p: Path) -> pd.DataFrame:
        """Reads a CSV trying `utf-8-sig`/`utf-8`/`latin-1`/`cp1252` in order (inserting
        `utf-16` first if a UTF-16 BOM is detected, e.g. Excel's "Unicode Text" export) -
        shared by `parse_file` and `TaxonomyIngestor` so both get the same encoding
        recovery instead of a second, divergent CSV-reading path."""
        encodings_to_try = ["utf-8-sig", "utf-8", "latin-1", "cp1252"]
        with open(p, "rb") as raw_head:
            head = raw_head.read(2)
        if head in (b"\xff\xfe", b"\xfe\xff"):
            encodings_to_try.insert(2, "utf-16")
        df = None
        last_err = None
        for enc in encodings_to_try:
            try:
                df = pd.read_csv(p, encoding=enc)
                break
            except UnicodeDecodeError as err:
                # Only a decode failure should fall through to the next encoding; a
                # genuine structural parse error (bad quoting, ragged rows) is not an
                # encoding problem and should surface immediately with its real message.
                last_err = err
        if df is None:
            raise IngestError(f"Failed to parse CSV with standard encodings: {last_err}")
        return df

    @staticmethod
    def clean_cell_value(val: any) -> any:
        """Strips whitespace and converts placeholder strings to None."""
        if pd.isna(val) or val is None:
            return None
        if isinstance(val, str):
            s = val.strip()
            if s.lower() in PLACEHOLDER_STRINGS or not s:
                return None
            return s
        return val

    def parse_file(self, file_path: Union[str, Path]) -> List[ProductRecord]:
        """Reads and standardizes an input catalog file into ProductRecord instances."""
        p = Path(file_path)
        if not p.exists():
            raise IngestError(f"Input catalog file does not exist: {file_path}")

        logger.info(f"[Layer 0: Ingest] Parsing file: {p.name}")

        try:
            if p.suffix.lower() in [".xlsx", ".xls"]:
                df = self._read_xlsx_with_header_recovery(p)
            elif p.suffix.lower() == ".csv":
                # A UTF-16 BOM (little- or big-endian) signals a UTF-16 export, e.g.
                # Excel's "Unicode Text" CSV format. Without this check, utf-8/utf-8-sig
                # correctly fail on it, but latin-1 "succeeds" by misreading the BOM and
                # embedded NUL bytes, silently producing garbled headers and blank rows
                # instead of a real decode. `_read_csv_with_encoding_fallback` detects it
                # up front and tries utf-16 before the lossy 8-bit fallbacks.
                df = self._read_csv_with_encoding_fallback(p)
            else:
                raise IngestError(f"Unsupported file format: {p.suffix}")
        except Exception as e:
            raise IngestError(f"Failed to read file {file_path}: {e}")

        # Clean all cells
        if hasattr(df, "map"):
            df = df.map(self.clean_cell_value)
        else:
            df = df.applymap(self.clean_cell_value)

        # Standardize column headers. A sheet can carry more than one brand-signal column
        # from different upstream sources (e.g. E1_Brand, Unilog_Brand, DIB_Brand) -
        # mapping all of them to the same target "Brand" would create duplicate column
        # labels, and `Series.to_dict()` on a duplicate-labeled row silently keeps only
        # the last one, discarding the others. So brand-like columns keep their own
        # original header through the rename instead of collapsing onto "Brand"; the
        # per-row loop below picks the first genuinely-populated one via
        # `_pick_brand_value` / `BRAND_COLUMN_PRIORITY`.
        col_map = {}
        brand_cols: List[str] = []
        for col in df.columns:
            c_str = str(col).strip()
            c_lower = c_str.lower()
            if "mfg_part_num" in c_lower or "part_num" in c_lower or "mpn" in c_lower or "part_number" in c_lower:
                col_map[col] = "MPN"
            elif "part_manuf" in c_lower or "manuf" in c_lower or "manufacturer" in c_lower:
                col_map[col] = "Manufacturer"
            elif "brand" in c_lower:
                col_map[col] = c_str
                brand_cols.append(c_str)
            elif "part_desc" in c_lower or "desc" in c_lower or "description" in c_lower:
                col_map[col] = "Description"
            elif "row_id" in c_lower or "sku" in c_lower or "part_number" == c_lower:
                col_map[col] = "row_id"
            else:
                col_map[col] = c_str

        df = df.rename(columns=col_map)

        def safe_str(val: any) -> Optional[str]:
            if val is None or pd.isna(val):
                return None
            s = str(val).strip()
            if s.lower() in PLACEHOLDER_STRINGS or not s:
                return None
            return s

        def pick_brand_value(row_dict: dict) -> Optional[str]:
            """Returns the first genuinely-populated brand-like column's value for this
            row, preferring BRAND_COLUMN_PRIORITY before falling back to any other
            brand-like column in sheet order."""
            ordered = [c for c in self.BRAND_COLUMN_PRIORITY if c in brand_cols]
            ordered += [c for c in brand_cols if c not in ordered]
            for col in ordered:
                val = safe_str(row_dict.get(col))
                if val is not None:
                    return val
            return None

        records: List[ProductRecord] = []
        for idx, row in df.iterrows():
            row_dict = row.to_dict()
            row_id = str(row_dict.get("row_id") or f"ROW_{idx + 1}")
            mpn = safe_str(row_dict.get("MPN")) or f"UNKNOWN_MPN_{idx + 1}"
            mfr = safe_str(row_dict.get("Manufacturer"))
            brand = pick_brand_value(row_dict)
            desc = safe_str(row_dict.get("Description"))

            # Store extra columns in raw_attributes
            excluded_cols = ["row_id", "MPN", "Manufacturer", "Description"] + brand_cols
            extra_attrs = {
                k: safe_str(v) if isinstance(v, str) else (None if pd.isna(v) else v)
                for k, v in row_dict.items()
                if k not in excluded_cols and not pd.isna(v)
            }

            rec = ProductRecord(
                row_id=row_id, MPN=mpn, Manufacturer=mfr, Brand=brand, Description=desc, raw_attributes=extra_attrs
            )
            records.append(rec)

        logger.info(f"[Layer 0: Ingest] Ingested {len(records)} product records.")
        return records
