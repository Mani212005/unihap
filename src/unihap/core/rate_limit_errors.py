"""
==============================================================================
FILE: src/unihap/core/rate_limit_errors.py
MODULE: Firecrawl Rate-Limit Error Detection
PURPOSE:
    Detects whether a caught exception from a Firecrawl SDK call is a rate-limit
    error, so callers can log it at a visible level (WARNING/INFO) instead of the
    DEBUG level used for ordinary "nothing found" failures. Without this, a
    rate-limited call is indistinguishable in the logs from a genuine "no source
    exists" abstain, silently contaminating an unknown fraction of results.

FUNCTIONS:
    - is_rate_limit_error(exc: Exception) -> bool
==============================================================================
"""


def is_rate_limit_error(exc: Exception) -> bool:
    """True if `exc` is (or looks like) a Firecrawl rate-limit error.

    Prefers an isinstance check against the SDK's own `RateLimitError` when
    importable, and falls back to matching the message text - the SDK's internal
    module path isn't a stable public API to depend on across versions, but the
    "rate limit" wording in the raised message has stayed consistent.
    """
    try:
        from firecrawl.v2.utils.error_handler import RateLimitError

        if isinstance(exc, RateLimitError):
            return True
    except ImportError:
        pass
    return "rate limit" in str(exc).lower()
