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
