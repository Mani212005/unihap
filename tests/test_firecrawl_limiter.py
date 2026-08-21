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


def test_rate_limiter_paces_calls_beyond_capacity():
    """Regression test: once the initial burst capacity is exhausted, callers -
    including multiple concurrent threads, matching ConcurrentBatchRunner's
    worker pool - must wait for the token bucket to refill rather than all
    proceeding immediately. This is the mechanism that stops concurrent
    pipeline workers from collectively exceeding the Firecrawl account's real
    rate limit."""
    limiter = TokenBucketRateLimiter(rate_per_minute=6)  # 1 token per 10s

    acquire_times = []
    lock = threading.Lock()

    def worker():
        limiter.acquire()
        with lock:
            acquire_times.append(time.monotonic())

    t0 = time.monotonic()
    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    deltas = sorted(t - t0 for t in acquire_times)

    # First 6 calls burst through (within initial capacity).
    assert max(deltas[:6]) < 1.0
    # The 7th call must wait for the bucket to refill (~10s at 6/min).
    assert deltas[6] >= 8.0
