"""
==============================================================================
FILE: src/unihap/core/zyte_limiter.py
MODULE: Zyte API Account-Aware Rate Limiter
PURPOSE:
    Process-wide token-bucket rate limiter shared by every module that calls the
    Zyte API (`ZyteProvider` in `search_provider.py`), mirroring
    `firecrawl_limiter.py`'s pattern so the pipeline's concurrent worker pool
    cannot collectively exceed Zyte's account request budget.

VARIABLES:
    - zyte_rate_limiter: Singleton instance every Zyte API call site must
      `.acquire()` a token from immediately before issuing a request.
==============================================================================
"""

from unihap.config import settings
from unihap.core.firecrawl_limiter import TokenBucketRateLimiter

# Zyte's own docs (docs.zyte.com/zyte-api/usage/rate-limit.html) state a standard
# account limit of 3000 requests/minute, but frame it explicitly as a *rate* limit,
# not a concurrency limit ("Rate limits are based on requests per minute, not
# concurrent requests") - their suggested concurrency is RPM / 60 * average response
# time, which for a slow browser-rendered fetch (our `browserHtml` calls typically
# take several seconds) works out to well under 3000/min in practice. Since this
# integration has never been run against a live Zyte account (no key provisioned
# yet - see CLAUDE.md), default to a conservative 20 requests/minute rather than
# the documented ceiling, matching the spirit of `firecrawl_rate_limit_per_minute`
# defaulting to a safety margin below Firecrawl's measured ceiling rather than the
# theoretical max. Reconfirm against real traffic once a Zyte key exists.
zyte_rate_limiter = TokenBucketRateLimiter(rate_per_minute=settings.zyte_rate_limit_per_minute)
