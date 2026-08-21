"""
==============================================================================
FILE: src/unihap/core/firecrawl_limiter.py
MODULE: Firecrawl Account-Aware Rate Limiter
PURPOSE:
    Process-wide token-bucket rate limiter shared by every module that calls the
    Firecrawl SDK (L4 discovery, L11 digital assets), so the pipeline's concurrent
    worker pool (ConcurrentBatchRunner, `pipeline.py`) cannot collectively exceed
    the Firecrawl account's real per-minute request budget. Without this,
    concurrent calls exhaust the account's rate limit within seconds of a real
    run starting, and those 429s were previously caught and logged only at DEBUG
    - indistinguishable from "no real source exists," so an unknown fraction of
    every "abstained" result was actually a rate-limit artifact rather than an
    honest negative.

CLASSES:
    - TokenBucketRateLimiter: Thread-safe blocking token bucket.

VARIABLES:
    - firecrawl_rate_limiter: Singleton instance every Firecrawl call site must
      `.acquire()` a token from immediately before issuing a request.
==============================================================================
"""

import threading
import time

from unihap.config import settings


class TokenBucketRateLimiter:
    """Thread-safe token bucket. `acquire()` blocks the calling thread until a
    token is available, so callers spread across multiple `ThreadPoolExecutor`
    workers pace themselves against one shared budget up front instead of each
    independently discovering the account's limit via 429s."""

    def __init__(self, rate_per_minute: float):
        self._rate_per_sec = rate_per_minute / 60.0
        self._capacity = max(1.0, float(rate_per_minute))
        self._tokens = self._capacity
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                elapsed = now - self._last_refill
                self._last_refill = now
                self._tokens = min(self._capacity, self._tokens + elapsed * self._rate_per_sec)
                if self._tokens >= 1:
                    self._tokens -= 1
                    return
                wait = (1 - self._tokens) / self._rate_per_sec
            time.sleep(wait)


# Shared across every Firecrawl call site in the process (L4 discovery, L11 assets) and
# every ConcurrentBatchRunner worker thread, since they all draw on the same Firecrawl
# account budget - a limiter scoped to just one call site would still let the others
# exhaust the shared budget underneath it. Sized from `settings.firecrawl_rate_limit_per_minute`
# rather than hardcoded, so it can be tuned via FIRECRAWL_RATE_LIMIT_PER_MINUTE if the
# account's plan changes without a code change.
firecrawl_rate_limiter = TokenBucketRateLimiter(rate_per_minute=settings.firecrawl_rate_limit_per_minute)
