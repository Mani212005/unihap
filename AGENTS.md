# Project agent memory

- Dependencies are managed with `uv`. `uv sync` installs runtime deps; `uv sync --extra dev` also
  installs `pytest`/`ruff`/etc. Run commands via `uv run <cmd>` (e.g. `uv run pytest`, `uv run unihap ...`).
- An LLM or extraction layer may **NEVER** generate a product attribute, specification, or factual claim
  from raw weights without citable proof. Every extracted attribute must be accompanied by an exact
  `evidence_span` and official `source_url`. If no direct source text span exists, the extractor
  **MUST ABSTAIN** (`status: abstained`).
- All external data, URLs, and specifications must originate from **official manufacturer domains only**;
  third-party marketplaces and distributor domains are hard-blocklisted in code.
