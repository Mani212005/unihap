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
  `/output`, `/knowledge-graph`, `/benchmark`, `/settings`, `/syndication`) plus a per-product
  attribute correction form on `/catalog/[id]`. Every page is wrapped in a persistent sidebar
  (`components/layout/page-shell.tsx` + `sidebar.tsx`) with two nav tiers: normal (Catalog,
  Output, Syndication, Settings) and admin (Knowledge Graph, Benchmark) - admin routes stay
  directly reachable by URL regardless of role, only their nav entries are gated. The active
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
- L4 (`layers/l4_discovery/discovery.py`) and L11 (`layers/l11_digital_assets/asset_manager.py`)
  only ever return a domain/URL that is either in the ~30-entry `KNOWN_MANUFACTURER_DOMAINS`
  trusted table or independently verified with a live HTTP request (Wikidata's official-website
  claim and/or a Firecrawl search, then an HTTP HEAD/GET liveness check) - never a blind
  string-guessed `f"{name}.com"` or `f"{mpn}_hero.jpg"`. Everything degrades to `None`/`[]` rather
  than fabricating when nothing verifies, matching the "blank beats a fabricated value" rule
  `ChannelSyndicator.to_b2b_industrial_payload`'s `unspsc_code`/`compliance_standards` already
  followed (`core/syndication.py`) - `cad_drawing_url`/`sds_sheet_url` there follow the same rule
  now. This means every `pipeline.process_record()` call does real network I/O (Wikidata always;
  Firecrawl only if `settings.firecrawl_api_key` is set) - the test suite is slower and non-zero-
  cost with a real Firecrawl key in `.env`, and CI (no key) skips the Firecrawl calls but still
  pays real Wikidata latency per unique manufacturer. `data/cache/manufacturer_domains.json` is a
  gitignored on-disk cache of *verified* domains only; delete it if it ever gets seeded with a
  guessed entry from a pre-fix run (it briefly was - `"Milwaukee Accessory": "milwaukeeaccessory.com"`
  was the exact captain-reported broken link, and stale contaminated cache entries bypass
  re-verification since a cache hit returns immediately).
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

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
