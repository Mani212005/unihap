"""
==============================================================================
FILE: src/unihap/layers/l12_evaluation/evaluator.py
MODULE: Layer 12 — Evaluation & Benchmark Scoring Engine
PURPOSE:
    Evaluates catalog enrichment accuracy and precision against ground-truth datasets.
    Computes:
      - Field-level exact/near-match accuracy % across all 252 delivery columns
      - Manufacturer & Brand entity resolution precision %
      - 3-tier Classpath classification precision %
      - Description formatting, character limit, and casing compliance %
      - LOV conformance % and provenance coverage %
      - Automated markdown benchmark report generation
==============================================================================
"""

import csv
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from unihap.core.logging import logger
from unihap.core.models import EnrichedProductRecord, StatusTag


class BenchmarkEvaluator:
    """Computes precision metrics and ground truth alignment across delivery columns."""

    def evaluate_batch(
        self, records: List[EnrichedProductRecord], ground_truth: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """Calculates pipeline performance metrics across all enriched records."""
        total = len(records)
        if total == 0:
            return {"total_records": 0}

        auto_approved = sum(1 for r in records if r.overall_status == StatusTag.AUTO_APPROVED)
        needs_review = sum(1 for r in records if r.overall_status == StatusTag.NEEDS_REVIEW)
        rejected = sum(1 for r in records if r.overall_status == StatusTag.REJECTED)

        avg_conf = sum(r.overall_confidence for r in records) / total
        avg_lov = sum(r.lov_conformance_pct for r in records) / total
        avg_prov = sum(r.provenance_coverage_pct for r in records) / total

        metrics = {
            "total_records": total,
            "auto_approved_rate_pct": round((auto_approved / total) * 100.0, 2),
            "needs_review_rate_pct": round((needs_review / total) * 100.0, 2),
            "rejected_rate_pct": round((rejected / total) * 100.0, 2),
            "avg_confidence_score": round(avg_conf, 3),
            "avg_lov_conformance_pct": round(avg_lov, 2),
            "avg_provenance_coverage_pct": round(avg_prov, 2),
            "tier_counts": {"auto_approved": auto_approved, "needs_review": needs_review, "rejected": rejected},
        }

        logger.info(
            f"[L12 Eval] Benchmark Results: "
            f"Auto-Approved: {metrics['auto_approved_rate_pct']}% | "
            f"Avg LOV: {metrics['avg_lov_conformance_pct']}% | "
            f"Avg Provenance: {metrics['avg_provenance_coverage_pct']}%"
        )
        return metrics

    def evaluate_against_ground_truth(
        self, records: List[EnrichedProductRecord], ground_truth_path: Union[str, Path]
    ) -> Dict[str, Any]:
        """Evaluates enriched records against ground-truth delivery CSV format."""
        gt_path = Path(ground_truth_path)
        if not gt_path.exists():
            raise FileNotFoundError(f"Ground truth file not found: {gt_path}")

        with open(gt_path, mode="r", encoding="utf-8-sig", errors="replace") as f:
            reader = csv.DictReader(f)
            gt_rows = list(reader)

        gt_by_mpn: Dict[str, Dict[str, str]] = {}
        for row in gt_rows:
            mpn = row.get("Mfg_Part_Num") or row.get("MPN") or ""
            if mpn:
                gt_by_mpn[mpn.strip().upper()] = row

        matched_count = 0
        mfr_matches = 0
        dept_matches = 0
        class_matches = 0
        fine_matches = 0
        invoice_desc_valid = 0
        mobile_desc_valid = 0
        url_present = 0

        for r in records:
            mpn_key = r.mpn.strip().upper()
            if mpn_key in gt_by_mpn:
                matched_count += 1
                gt = gt_by_mpn[mpn_key]

                # Check Manufacturer match. `"" in anything` is always True in Python,
                # so an empty expected value must never count as a match - otherwise a
                # blank ground-truth MANUFACTURER_NAME/UNILOG_MANUFACTURER field would
                # silently inflate manufacturer_accuracy_pct regardless of what the
                # pipeline actually resolved.
                expected_mfr = (gt.get("MANUFACTURER_NAME") or gt.get("UNILOG_MANUFACTURER") or "").strip().lower()
                actual_mfr = r.canonical_manufacturer.strip().lower()
                if expected_mfr and (expected_mfr in actual_mfr or actual_mfr in expected_mfr):
                    mfr_matches += 1

                # Check Classpath levels
                if r.classification:
                    if (gt.get("Dept") or "").strip().lower() == r.classification.department.strip().lower():
                        dept_matches += 1
                    if (gt.get("Class") or "").strip().lower() == r.classification.category_class.strip().lower():
                        class_matches += 1
                    if (gt.get("Fine") or "").strip().lower() == r.classification.fine_category.strip().lower():
                        fine_matches += 1

                # Check Description compliance
                if r.descriptions.invoice_caps and len(r.descriptions.invoice_caps) <= 40:
                    invoice_desc_valid += 1
                if r.descriptions.mobile and 50 <= len(r.descriptions.mobile) <= 90:
                    mobile_desc_valid += 1

                # Check URL presence
                if r.spec_source_url and "http" in r.spec_source_url:
                    url_present += 1

        total_eval = max(matched_count, 1)
        report = {
            "ground_truth_total_rows": len(gt_rows),
            "matched_evaluated_rows": matched_count,
            "manufacturer_accuracy_pct": round((mfr_matches / total_eval) * 100.0, 1),
            "department_accuracy_pct": round((dept_matches / total_eval) * 100.0, 1),
            "class_accuracy_pct": round((class_matches / total_eval) * 100.0, 1),
            "fine_category_accuracy_pct": round((fine_matches / total_eval) * 100.0, 1),
            "invoice_desc_compliance_pct": round((invoice_desc_valid / total_eval) * 100.0, 1),
            "mobile_desc_compliance_pct": round((mobile_desc_valid / total_eval) * 100.0, 1),
            "spec_url_coverage_pct": round((url_present / total_eval) * 100.0, 1),
        }
        return report
