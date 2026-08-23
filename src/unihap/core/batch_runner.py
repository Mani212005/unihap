"""
==============================================================================
FILE: src/unihap/core/batch_runner.py
MODULE: High-Throughput Concurrent Batch Runner
PURPOSE:
    Provides asynchronous and thread-pooled concurrent batch execution for the
    12-layer pipeline. Allows processing thousands of catalog rows in parallel
    with configurable worker concurrency, timeout protection, rate limiting,
    and thread-safe progress tracking.

CLASSES:
    - ConcurrentBatchRunner: Thread-pool and asyncio executor for catalog batches.
==============================================================================
"""

import concurrent.futures
import time
from typing import Callable, List, Optional

from unihap.core.logging import logger
from unihap.core.models import EnrichedProductRecord, ProductRecord


class ConcurrentBatchRunner:
    """Executes single-record pipeline transformations across a worker pool."""

    def __init__(self, max_workers: int = 8, timeout_per_item_seconds: float = 45.0):
        # 45s (up from a flat 10s) accounts for the Firecrawl rate limiter
        # (unihap.core.firecrawl_limiter) now pacing calls across all workers - a row
        # needing 1-2 Firecrawl calls can legitimately wait several seconds per call for
        # a token under real 16-worker concurrency before the request even goes out.
        # Too short a timeout here would silently discard a call the rate limiter made
        # succeed by waiting, replacing it with an empty fallback record anyway
        # (ThreadPoolExecutor can't cancel the still-running thread on timeout).
        self.max_workers = max_workers
        self.timeout = timeout_per_item_seconds

    def run_batch_parallel(
        self,
        raw_records: List[ProductRecord],
        process_fn: Callable[[ProductRecord], EnrichedProductRecord],
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> List[EnrichedProductRecord]:
        """Executes process_fn on all records across max_workers threads."""
        total = len(raw_records)
        results: List[EnrichedProductRecord] = []
        completed = 0
        t0 = time.time()

        logger.info(f"[BatchRunner] Starting parallel execution for {total} records on {self.max_workers} workers.")

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_list = [executor.submit(process_fn, rec) for rec in raw_records]

            for rec, future in zip(raw_records, future_list):
                try:
                    enriched = future.result(timeout=self.timeout)
                    results.append(enriched)
                except Exception as e:
                    logger.error(f"[BatchRunner] Failed processing row '{rec.row_id}' (MPN: {rec.raw_mpn}): {e}")
                    # Construct clean fallback record so total count is 100% preserved.
                    # This construction must itself never be allowed to raise - a
                    # required-field validation error here would otherwise escape this
                    # handler and take down the whole batch, defeating the point of the
                    # fallback path. Guard every field that could plausibly be None, and
                    # if construction still fails, fall back to a maximally minimal record
                    # rather than let the exception propagate.
                    try:
                        fallback = EnrichedProductRecord(
                            row_id=rec.row_id,
                            mpn=rec.raw_mpn or "UNKNOWN_MPN",
                            part_desc=rec.raw_description,
                            part_manuf=rec.raw_manufacturer,
                            canonical_manufacturer=rec.raw_manufacturer or "UNKNOWN_MANUFACTURER",
                            canonical_brand=rec.raw_brand,
                        )
                    except Exception as fallback_error:
                        logger.error(
                            f"[BatchRunner] Fallback record construction also failed for row "
                            f"'{rec.row_id}' (MPN: {rec.raw_mpn}): {fallback_error}"
                        )
                        fallback = EnrichedProductRecord(
                            row_id=rec.row_id,
                            mpn="UNKNOWN_MPN",
                            canonical_manufacturer="UNKNOWN_MANUFACTURER",
                        )
                    results.append(fallback)
                completed += 1
                if progress_callback:
                    # Must never be allowed to raise either - an exception escaping
                    # here would propagate out of run_batch_parallel and discard every
                    # already-collected result in `results`, the same "single bad
                    # thing kills the whole batch" failure mode the per-row fallback
                    # above exists to prevent.
                    try:
                        progress_callback(completed, total)
                    except Exception as callback_error:
                        logger.warning(
                            f"[BatchRunner] progress_callback raised at {completed}/{total} "
                            f"(row '{rec.row_id}', MPN: {rec.raw_mpn}): {callback_error}"
                        )

        elapsed = time.time() - t0
        logger.info(
            f"[BatchRunner] Completed {len(results)}/{total} records in {elapsed:.2f}s ({len(results) / max(elapsed, 0.001):.1f} rows/sec)."
        )
        return results
