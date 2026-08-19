# Project agent memory

This file is the project's committed home for project-intrinsic agent knowledge: build, test, release, architecture, and sharp-edge notes that should travel with the code.

- Add durable project-specific notes here as they are discovered through real work.
- Dependencies are managed with `uv`. `uv sync` installs runtime deps; `uv sync --extra dev` also
  installs `pytest`/`ruff`/etc. Run commands via `uv run <cmd>` (e.g. `uv run pytest`, `uv run unihap ...`).
- `unihap api` (`src/unihap/api/`) is the FastAPI REST backend for the Next.js HITL frontend
  (frontend lives in a separate PR, not in this tree under `frontend/`). It runs the real
  `UniHAPPipeline` once at startup against `--catalog` and serves the result from an in-memory
  `ProductStore` (`src/unihap/api/store.py`) - there is no database. Endpoints and their request/
  response shapes are defined in `src/unihap/api/schemas.py` and `src/unihap/api/routers/`.
  Approve/reject/bulk-action mutations go through `ReviewQueueManager.apply_human_correction` /
  `apply_human_rejection` (`src/unihap/layers/l10_hitl/review_queue.py`) - the same mechanism the
  Streamlit UI and MCP server use - and deliberately do NOT call `CurationStore.record_correction`,
  since these are record-level status decisions with no attribute-level corrections to persist;
  doing so would silently overwrite any real prior correction cached for that MPN in
  `data/curated_feedback.jsonl`. See the docstring in `store.py`'s `ProductStore.approve` for the
  full reasoning.
- Frontend/backend field-naming mismatches (frontend `id`/`sku`/`brand`/`classpath`/`department` vs.
  backend `row_id`/`mpn`/`canonical_brand`/nested `classification`) are reconciled only in
  `src/unihap/api/routers/products.py`'s `_to_summary`/`_to_detail` - never by renaming the frontend's
  types or `core/models.py`'s domain models.
- `GET /api/v1/metrics`'s `trend` field is always `[]`: there is no historical time-series storage
  behind this API (a single pipeline run is a snapshot), so it is left empty rather than fabricated.
- The API surface beyond core products/metrics lives in one router per feature area under
  `src/unihap/api/routers/`: `catalog.py` (upload/reset/252-col CSV export - `ProductStore.reload()`
  is the single place that re-runs the pipeline and replaces store state; `DEFAULT_CATALOG_PATH` in
  `api/store.py` is the fixed "bundled sample" both `/catalog/reset` and the scale benchmark target),
  `knowledge_graph.py`, `benchmark.py` (ground truth), `settings.py` (config display/scale-engine/
  Schema.org export), `sync.py` (Sheets/Excel/webhook), `syndication.py`. Same pattern as
  products/metrics: routers call straight through to the real `UniHAPPipeline`/`ReviewQueueManager`/
  `CurationStore`/`ScaleEngine`/`SchemaOrgExporter`/`SheetsSyncManager`/`ChannelSyndicator` - no
  second data path. The Next.js frontend mirrors this 1:1 under `frontend/src/app/` (`/catalog`,
  `/knowledge-graph`, `/benchmark`, `/settings`, `/syndication`) plus a per-product attribute
  correction form on `/catalog/[id]`.
- Streamlit's confidence-threshold/Groq-model/temperature/JSON-mode widgets (`ui/app.py:491-509`)
  are **not wired to the pipeline** - `QualityValidator` hardcodes `auto_thresh=0.85`/
  `review_thresh=0.55` regardless of `settings.confidence_auto_approve`/`confidence_needs_review`
  (those two settings fields are dead), and both Groq call sites hardcode `temperature=0.0` +
  `response_format={"type":"json_object"}`. `GET /api/v1/settings/config` reports the real operative
  values (read from `pipeline.validator.auto_thresh`/`.review_thresh`, not from `settings`) and marks
  them `thresholds_are_configurable: false` rather than exposing controls that would silently do
  nothing. `settings.groq_model`/`groq_fallback_models` are the one part of that panel that IS real
  (read by `classifier.py`/`extractor.py`).
- `SheetsSyncManager` (`core/sheets_sync.py`) is a known demo stub, not a real Sheets/Excel
  integration - see the open captain decision `unihap-deep-audit-decision-sheets-sync-real-
  implementation`. Do not extend it into a real integration without that decision being resolved.

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
