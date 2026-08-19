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

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
