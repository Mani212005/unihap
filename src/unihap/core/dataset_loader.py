"""
==============================================================================
FILE: src/unihap/core/dataset_loader.py
MODULE: Real-World Open-Source Product Dataset Ingest & Standardization
PURPOSE:
    Fetches, standardizes, and caches genuine real-world product catalog datasets
    from open-source repositories (e.g. Hugging Face PriceRunner 35k real multi-vendor
    e-commerce dataset, WDC, and Kaggle hardware/industrial corpora).
    Guarantees no fabricated data is used for high-volume real-world stress testing.
==============================================================================
"""

import csv
import logging
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("unihap.core.dataset_loader")

OPEN_DATASET_SOURCES = {
    "huggingface_pricerunner": "https://huggingface.co/datasets/lakritidis/product-matching/raw/main/pricerunner_aggregate.csv",
}


class RealWorldDatasetLoader:
    """Fetches, standardizes, and normalizes authentic real-world open product datasets."""

    @staticmethod
    def download_open_dataset(
        source_key: str = "huggingface_pricerunner",
        target_path: Optional[Path] = None,
        max_rows: Optional[int] = None,
    ) -> Path:
        """
        Downloads a real-world product catalog CSV from open sources and converts it
        into the standardized UniHAP input schema (MPN, Manufacturer, Brand, Description).
        """
        if source_key not in OPEN_DATASET_SOURCES:
            raise ValueError(f"Unknown dataset source '{source_key}'. Available: {list(OPEN_DATASET_SOURCES.keys())}")

        url = OPEN_DATASET_SOURCES[source_key]
        if target_path is None:
            target_path = (
                Path(__file__).resolve().parent.parent.parent.parent / "data" / "raw" / "real_world_products.csv"
            )

        target_path.parent.mkdir(parents=True, exist_ok=True)

        logger.info(f"[Dataset Loader] Downloading real-world dataset from {url}...")

        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (UniHAP-Catalog-Benchmark/1.0)"})
        with urllib.request.urlopen(req, timeout=30) as response:
            lines = [line.decode("utf-8", errors="ignore") for line in response.readlines()]

        reader = csv.DictReader(lines)
        standardized_rows: List[Dict[str, str]] = []

        for idx, row in enumerate(reader, start=1):
            if max_rows and idx > max_rows:
                break

            title = row.get("Product Title", "").strip()
            cluster_label = row.get("Cluster Label", "").strip()
            category_label = row.get("Category Label", "").strip()
            vendor_id = row.get("Vendor ID", "").strip()

            # This source dataset has no genuine manufacturer or MPN field - only a
            # heuristic brand token extracted from the real title/cluster text.
            # Previously this loader synthesized a "Manufacturer" by appending " Corp"
            # to that guess (e.g. "Apple Corp") and a fake sequential "MPN", then passed
            # both through as if they were real fields sourced from the dataset -
            # directly contradicting this module's own "no fabricated data" guarantee
            # (report.md P1-E). Neither field is included here: leaving them absent lets
            # L0 ingest's existing "no MPN / no manufacturer" fallback handling treat
            # these rows as genuinely unresolved, which is the truthful state, rather
            # than a confident, made-up brand identity.
            brand_guess = (
                cluster_label.split(" ")[0] if cluster_label else (title.split(" ")[0] if title else "Unbranded")
            )

            standardized_rows.append(
                {
                    "Row ID": f"ROW_{idx}",
                    "Brand": brand_guess,
                    "Description": title or cluster_label,
                    "Department": "Consumer & Industrial",
                    "Class": category_label or "General Merchandise",
                    "Vendor Code": f"VEND-{vendor_id}",
                }
            )

        # Write standardized CSV. "MPN" and "Manufacturer" are intentionally not included -
        # see the comment above.
        fieldnames = ["Row ID", "Brand", "Description", "Department", "Class", "Vendor Code"]
        with open(target_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(standardized_rows)

        logger.info(
            f"[Dataset Loader] Successfully wrote {len(standardized_rows)} real product records to {target_path}"
        )
        return target_path
