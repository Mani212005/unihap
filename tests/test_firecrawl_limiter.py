"""
==============================================================================
FILE: tests/test_firecrawl_limiter.py
PURPOSE:
    Tests TokenBucketRateLimiter's pacing behavior in isolation (no live
    network) - the mechanism that prevents ConcurrentBatchRunner's worker pool
    from collectively exceeding the Firecrawl account's real per-minute budget.
==============================================================================
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from types import SimpleNamespace

from unihap.core import firecrawl_limiter
from unihap.core.firecrawl_limiter import TokenBucketRateLimiter


def test_rate_limiter_allows_burst_up_to_capacity():
    """A fresh limiter starts with a full bucket, so calls up to the per-minute
    rate should return near-instantly rather than being paced one at a time."""
    limiter = TokenBucketRateLimiter(rate_per_minute=6)

    t0 = time.monotonic()
    for _ in range(6):
        limiter.acquire()
    elapsed = time.monotonic() - t0

    assert elapsed < 1.0


def test_rate_limiter_paces_calls_beyond_capacity(monkeypatch):
    """Regression test: once the initial burst capacity is exhausted, callers -
    including multiple concurrent threads, matching ConcurrentBatchRunner's
    worker pool - must wait for the token bucket to refill rather than all
    proceeding immediately. This is the mechanism that stops concurrent
    pipeline workers from collectively exceeding the Firecrawl account's real
    rate limit."""
    now = 0.0
    acquired = Queue[float]()
    sleeping = Queue[tuple[float, threading.Event]]()

    def sleep(delay: float) -> None:
        wake = threading.Event()
        sleeping.put((now + delay, wake))
        if not wake.wait(timeout=5):
            raise TimeoutError("Test clock did not wake the limiter worker")

    monkeypatch.setattr(firecrawl_limiter, "time", SimpleNamespace(monotonic=lambda: now, sleep=sleep))
    limiter = TokenBucketRateLimiter(rate_per_minute=6)  # 1 token per 10s

    def worker():
        limiter.acquire()
        acquired.put(now)

    deltas = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        workers = [executor.submit(worker) for _ in range(8)]
        # At each refill, wake every waiting worker so they compete for one token.
        for completed, waiting_count, refill in ((6, 2, 10.0), (1, 1, 20.0)):
            deltas.extend(acquired.get(timeout=5) for _ in range(completed))
            waiting = [sleeping.get(timeout=5) for _ in range(waiting_count)]
            assert all(deadline == refill for deadline, _ in waiting)
            now = refill
            for _, wake in waiting:
                wake.set()

        deltas.append(acquired.get(timeout=5))
        for worker_result in workers:
            worker_result.result()

    deltas.sort()

    # First 6 calls burst through (within initial capacity).
    assert max(deltas[:6]) < 1.0
    # The 7th call must wait for the bucket to refill (~10s at 6/min).
    assert deltas[6] >= 8.0
    # Only one worker can acquire a token at each refill.
    assert deltas[7] == 20.0
