"""
==============================================================================
FILE: src/unihap/config.py
MODULE: Global Configuration & Environment Settings
PURPOSE:
    Provides centralized, environment-aware configuration using Pydantic Settings.
    Manages API keys (Groq, Firecrawl), Ollama local endpoints, confidence thresholds,
    file paths, and Knowledge Graph connection parameters.

CLASSES:
    - Settings: Pydantic BaseSettings class loading from .env and environment variables.

VARIABLES:
    - settings: Singleton instance of Settings available application-wide.
    - PROJECT_ROOT: Path to repository root.
    - DATA_DIR: Path to data storage directory.
    - LOOKUP_DIR: Path to static lookup tables directory.
==============================================================================
"""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Base Directory paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
LOOKUP_DIR = DATA_DIR / "lookup_tables"


class Settings(BaseSettings):
    """Global configuration settings for UniHAP pipeline."""

    model_config = SettingsConfigDict(env_file=str(PROJECT_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore")

    # Environment
    unihap_env: str = Field(default="development", alias="UNIHAP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # API Keys & Endpoints
    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    groq_model: str = Field(default="llama-3.1-70b-versatile", alias="GROQ_MODEL")
    groq_fallback_models: list[str] = Field(default=["llama-3.1-70b-versatile", "qwen-2.5-32b", "llama-3.1-8b-instant"])

    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="gemma3:4b", alias="OLLAMA_MODEL")

    # `unihap mcp`'s default target: the real `unihap api` REST server it proxies tool
    # calls to, rather than running its own disconnected pipeline (see mcp/server.py).
    unihap_api_url: str = Field(default="http://localhost:8000", alias="UNIHAP_API_URL")

    firecrawl_api_key: str | None = Field(default=None, alias="FIRECRAWL_API_KEY")
    # Live-measured account ceiling was 11 req/min at last check (see CLAUDE.md); kept a
    # notch below that as a safety margin rather than pinned exactly to the ceiling, since
    # multiple pipeline workers/processes can draw on the same account concurrently.
    firecrawl_rate_limit_per_minute: float = Field(default=10, alias="FIRECRAWL_RATE_LIMIT_PER_MINUTE")
    wikidata_user_agent: str = Field(
        default="UniHAP-CatalogBot/1.0 (contact@unihap.local)", alias="WIKIDATA_USER_AGENT"
    )

    # Web-discovery/scraping backend selection - see `unihap/core/search_provider.py`.
    # Firecrawl stays the active default (a real, hosted `/search` index); `zyte` is a
    # genuine alternative provider offered so evaluators can choose a different cost
    # model, not a replacement for Firecrawl. Selecting "zyte" without ZYTE_API_KEY set
    # degrades to empty results (logged), matching the missing-Firecrawl-key behavior -
    # it never crashes and never silently falls back to Firecrawl.
    #
    # Real verified pricing, confirmed directly against firecrawl.dev/pricing and
    # zyte.com/pricing on 2026-08-23 (re-verify before trusting this if it's been a
    # while - both providers' pricing pages, not third-party summaries):
    #   - Firecrawl: the Search endpoint costs 2 credits per 10 results. The Scale plan
    #     is $599/mo (that rate is for annual billing; monthly-billed pricing may be
    #     higher - not confirmable from the page's static pricing table) for 1,000,000
    #     credits/month, plus $397 per additional 350,000 credits.
    #   - Zyte: the true pay-as-you-go tier has NO minimum commitment ($0.13-$1.27 per
    #     1,000 basic HTTP requests, $1.01-$16.08 per 1,000 browser-rendered requests,
    #     varying by target-site difficulty across 5 published tiers each) plus a $5
    #     free trial credit. $100/200/350/500-per-month are separate OPTIONAL
    #     commitment tiers that unlock progressively lower per-request rates - not a
    #     requirement of the PAYG tier itself. Rate limit is 3000 req/min on standard
    #     plans (a rate limit, not a concurrency cap - see zyte_limiter.py).
    scrape_provider: str = Field(default="firecrawl", alias="SCRAPE_PROVIDER")
    zyte_api_key: str | None = Field(default=None, alias="ZYTE_API_KEY")
    # See the "no live Zyte account exists yet" note in zyte_limiter.py for why this
    # defaults conservatively rather than to Zyte's documented 3000 RPM ceiling.
    zyte_rate_limit_per_minute: float = Field(default=20, alias="ZYTE_RATE_LIMIT_PER_MINUTE")

    # Knowledge Graph
    neo4j_uri: str | None = Field(default=None, alias="NEO4J_URI")
    neo4j_user: str | None = Field(default=None, alias="NEO4J_USER")
    neo4j_password: str | None = Field(default=None, alias="NEO4J_PASSWORD")

    # Local Models
    embedding_model_name: str = "all-MiniLM-L6-v2"

    # Confidence Thresholds
    confidence_auto_approve: float = Field(default=0.90, alias="CONFIDENCE_THRESHOLD_AUTO_APPROVE")
    confidence_needs_review: float = Field(default=0.70, alias="CONFIDENCE_THRESHOLD_NEEDS_REVIEW")


settings = Settings()
