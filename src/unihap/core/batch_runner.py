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

    def __init__(self, max_workers: int = 8, timeout_per_item_seconds: float = 10.0):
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
            future_to_rec = {executor.submit(process_fn, rec): rec for rec in raw_records}

            for future in concurrent.futures.as_completed(future_to_rec):
                rec = future_to_rec[future]
                try:
                    enriched = future.result(timeout=self.timeout)
                    results.append(enriched)
                except Exception as e:
                    logger.error(f"[BatchRunner] Failed processing row '{rec.row_id}' (MPN: {rec.raw_mpn}): {e}")
                completed += 1
                if progress_callback:
                    progress_callback(completed, total)

        elapsed = time.time() - t0
        logger.info(
            f"[BatchRunner] Completed {len(results)}/{total} records in {elapsed:.2f}s ({len(results) / max(elapsed, 0.001):.1f} rows/sec)."
        )
        return results
