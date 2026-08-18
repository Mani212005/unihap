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
                df = pd.read_excel(p, engine="openpyxl")
            elif p.suffix.lower() == ".csv":
                encodings_to_try = ["utf-8-sig", "utf-8", "latin-1", "cp1252"]
                # A UTF-16 BOM (little- or big-endian) signals a UTF-16 export, e.g.
                # Excel's "Unicode Text" CSV format. Without this check, utf-8/utf-8-sig
                # correctly fail on it, but latin-1 "succeeds" by misreading the BOM and
                # embedded NUL bytes, silently producing garbled headers and blank rows
                # instead of a real decode. Detect it up front and try utf-16 before the
                # lossy 8-bit fallbacks.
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
                        # Only a decode failure should fall through to the next
                        # encoding; a genuine structural parse error (bad quoting,
                        # ragged rows) is not an encoding problem and should surface
                        # immediately with its real message.
                        last_err = err
                if df is None:
                    raise IngestError(f"Failed to parse CSV with standard encodings: {last_err}")
            else:
                raise IngestError(f"Unsupported file format: {p.suffix}")
        except Exception as e:
            raise IngestError(f"Failed to read file {file_path}: {e}")

        # Clean all cells
        if hasattr(df, "map"):
            df = df.map(self.clean_cell_value)
        else:
            df = df.applymap(self.clean_cell_value)

        # Standardize column headers
        col_map = {}
        for col in df.columns:
            c_str = str(col).strip()
            c_lower = c_str.lower()
            if "mfg_part_num" in c_lower or "part_num" in c_lower or "mpn" in c_lower or "part_number" in c_lower:
                col_map[col] = "MPN"
            elif "part_manuf" in c_lower or "manuf" in c_lower or "manufacturer" in c_lower:
                col_map[col] = "Manufacturer"
            elif "brand" in c_lower:
                col_map[col] = "Brand"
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

        records: List[ProductRecord] = []
        for idx, row in df.iterrows():
            row_dict = row.to_dict()
            row_id = str(row_dict.get("row_id") or f"ROW_{idx + 1}")
            mpn = safe_str(row_dict.get("MPN")) or f"UNKNOWN_MPN_{idx + 1}"
            mfr = safe_str(row_dict.get("Manufacturer"))
            brand = safe_str(row_dict.get("Brand"))
            desc = safe_str(row_dict.get("Description"))

            # Store extra columns in raw_attributes
            extra_attrs = {
                k: safe_str(v) if isinstance(v, str) else (None if pd.isna(v) else v)
                for k, v in row_dict.items()
                if k not in ["row_id", "MPN", "Manufacturer", "Brand", "Description"] and not pd.isna(v)
            }

            rec = ProductRecord(
                row_id=row_id, MPN=mpn, Manufacturer=mfr, Brand=brand, Description=desc, raw_attributes=extra_attrs
            )
            records.append(rec)

        logger.info(f"[Layer 0: Ingest] Ingested {len(records)} product records.")
        return records
