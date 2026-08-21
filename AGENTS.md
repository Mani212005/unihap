# Project agent memory

This file is the project's committed home for project-intrinsic agent knowledge: build, test, release, architecture, and sharp-edge notes that should travel with the code.

- Add durable project-specific notes here as they are discovered through real work.
- Dependencies are managed with `uv`. `uv sync` installs runtime deps; `uv sync --extra dev` also
  installs `pytest`/`ruff`/etc. Run commands via `uv run <cmd>` (e.g. `uv run pytest`, `uv run unihap ...`).
- `unihap api` (`src/unihap/api/`) is the FastAPI REST backend for the Next.js HITL frontend
  (`frontend/`, a separate Next.js app with its own `package.json`/`node_modules`). The API
  starts with **no catalog loaded** (`ProductStore.is_loaded` False, every list/metrics endpoint
  degrades to empty/zero, `GET /api/v1/catalog/source` reports `{"loaded": false, ...}`) unless
  `unihap api --catalog <path>` is passed explicitly - it never auto-runs the bundled sample on
  startup, since evaluators are expected to upload their own dataset. `ProductStore.reload()`
  (`src/unihap/api/store.py`) is the only thing that ever populates state, triggered by an
  explicit `/catalog/upload` or `/catalog/reset` (the latter is the one deliberate exception that
  still targets `DEFAULT_CATALOG_PATH`, the bundled sample, by design). The frontend mirrors this:
  every page that needs product data (`/catalog`, `/output`, `/syndication`, `/benchmark`,
  `/catalog/[id]`) checks `useCatalogSourceQuery().data.loaded` (or an equivalent zero-count check)
  and renders `components/common/no-catalog-empty-state.tsx` instead of an empty/broken table;
  `/knowledge-graph` is the one page that does NOT need this gate, since its taxonomy schema comes
  from `pipeline.graph` and is independent of any uploaded catalog. It serves the result from an
  in-memory `ProductStore` (`src/unihap/api/store.py`) - there is no database. Endpoints and their
  request/response shapes are defined in `src/unihap/api/schemas.py` and `src/unihap/api/routers/`.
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
  `/output`, `/taxonomy`, `/knowledge-graph`, `/benchmark`, `/settings`, `/syndication`) plus a
  per-product attribute correction form on `/catalog/[id]`. Every page is wrapped in a persistent
  sidebar (`components/layout/page-shell.tsx` + `sidebar.tsx`) with two nav tiers: normal (Catalog,
  Output, Syndication, Settings) and admin (Taxonomy, Knowledge Graph, Benchmark) - admin routes
  stay directly reachable by URL regardless of role, only their nav entries are gated. The active
  role is a `localStorage`-backed UI preference (`hooks/use-role.ts`, set from the Settings
  page's "Role" card), not real auth. `/output` previews the same 252-column delivery grid the
  catalog page's CSV download produces, via a paginated JSON endpoint (`GET /api/v1/catalog/
  export/preview`, reusing `DeliveryFormatExporter.record_to_delivery_row` directly rather than
  a second CSV-parsing path). The catalog table's column set and its Settings-page visibility
  picker are both driven by the id list in `frontend/src/lib/catalog-columns.ts`; keep new
  `EnrichedProductRecord` scalar fields flowing through `_to_summary` in `api/routers/
  products.py` (which populates `ProductSummary`) and into that column list together. Any
  `localStorage`-backed setting read by more than one simultaneously-mounted component (role,
  column visibility, the sync token's masked last-4) must go through `hooks/use-local-
  storage.ts`'s `useSyncExternalStore`-based store, not a fresh `useState`, or sibling
  components won't see each other's writes without a full reload.
- Streamlit's confidence-threshold/Groq-model/temperature/JSON-mode widgets (`ui/app.py:491-509`)
  are **not wired to the pipeline** - `QualityValidator` hardcodes `auto_thresh=0.85`/
  `review_thresh=0.55` regardless of `settings.confidence_auto_approve`/`confidence_needs_review`
  (those two settings fields are dead), and both Groq call sites hardcode `temperature=0.0` +
  `response_format={"type":"json_object"}`. `GET /api/v1/settings/config` reports the real operative
  values (read from `pipeline.validator.auto_thresh`/`.review_thresh`, not from `settings`) and marks
  them `thresholds_are_configurable: false` rather than exposing controls that would silently do
  nothing. `settings.groq_model`/`groq_fallback_models` are the one part of that panel that IS real
  (read by `classifier.py`/`extractor.py`).
- `TaxonomyGraph` (`layers/l3_knowledge_graph/graph.py`) keys attribute nodes as
  `(classpath, attribute_name)` tuples, not bare attribute-name strings - shared names like
  `"Series"` used to collide into one node whose `ALLOWS_VALUE` edges unioned every category's
  LOV values regardless of which product was being processed. `get_allowed_values(classpath,
  attribute)` takes both now; `Neo4jExporter._node_key()` maps an attribute node back to its
  plain `data["name"]` for Cypher export, since the exported `Attribute.name` property must stay
  a plain string (and Neo4j's own `Attribute.name` uniqueness constraint still collapses
  same-named attributes across categories on export - that's a pre-existing Neo4j-schema
  limitation, not something this in-memory graph fix addresses).
- `SheetsSyncManager` (`core/sheets_sync.py`) is a known demo stub, not a real Sheets/Excel
  integration - see the open captain decision `unihap-deep-audit-decision-sheets-sync-real-
  implementation`. Do not extend it into a real integration without that decision being resolved.
  Its `get_or_create_default_key()` (used wherever a token needs to be embedded in a generated
  script) always returns the *first* key ever written to `data/api_keys.json`, while
  `generate_api_key()` (the frontend's "Generate Token" action) always appends a new one
  without deactivating earlier keys - the two can point at different live tokens. The
  frontend's masked "Live API Token" display (`frontend/src/components/settings/sync-
  panel.tsx`) intentionally tracks only the explicitly-generated key for this reason rather
  than resyncing from whatever key a script-generation fetch happens to embed.
- The Taxonomy admin page (`/taxonomy`, admin-gated like Knowledge Graph/Benchmark) lets a
  business user upload a CSV/XLSX or hand-add `(Classpath, Attribute Label, Attribute Values,
  UOM)` rows, and actually drives L2 classification + L3's attribute schema from it - see
  `core/taxonomy_store.py`'s `TaxonomyStore` (persisted to `data/taxonomy_overrides.json`,
  gitignored like `api_keys.json`). `effective_dictionary()`/`effective_graph_categories()`
  return `None` until something is customized, so `ProductClassifier`/`TaxonomyGraph` fall
  through to their own untouched hardcoded defaults (`TAXONOMY_DICTIONARY` /
  `l3_knowledge_graph.graph.DEFAULT_CATEGORY_SCHEMAS`) - zero regression for the common case
  of nobody having customized anything. Classpath has two textual formats in play: the
  no-space `"Dept>Class>Fine"` `TaxonomyStore`/`DeliveryFormatExporter` convention vs. the
  `" > "`-spaced `Classpath.full_path`/`TaxonomyGraph` node-key convention -
  `taxonomy_store.split_classpath`/`space_format` convert between them. Once customized,
  `TaxonomyStore` always holds the FULL effective category list (never a delta), and
  `TaxonomyGraph(custom_categories=...)` treats it as a complete replacement of
  `_build_default_classpath_schemas()` rather than an overlay, so a re-uploaded category with
  fewer values can't leave stale `ALLOWS_VALUE` edges behind. A classpath matching one of
  `TAXONOMY_DICTIONARY`'s original 18 keeps its exact hand-tuned Stage-A keywords even after
  customization (only genuinely new classpaths fall back to `_derive_keywords`'s leaf-name
  heuristic), so adding one custom category never degrades classification of the pre-existing
  set. `UniHAPPipeline.refresh_taxonomy()` rebuilds `.classifier`/`.graph` in place (and
  re-points `.extractor.graph`) so the taxonomy router's upload/add/reset endpoints take
  effect on the next catalog run with no API restart.

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
