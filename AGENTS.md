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
  full reasoning. `ProductStore.clear()` / `POST /api/v1/catalog/clear` resets the store back to
  that exact same empty `__init__` state (factored into `_reset_state()`, shared by both) - the
  one way to get back to the genuine no-catalog-loaded state without restarting the API process.
  The frontend's Catalog page gates this behind a confirmation dialog (destructive, unlike
  upload/reset which replace in place) and, once confirmed, falls through to the same
  `NoCatalogEmptyState` a fresh app start renders.
- `ProductStore.reload()` (triggered by `/catalog/upload`, `/catalog/reset`, or `ProductStore.__init__`'s
  `catalog_file` arg) is two-phase and asynchronous, not a single blocking call: Phase 1 (synchronous,
  fast) parses the file via `CatalogIngestor.parse_file()` and populates `_records` with placeholder
  `EnrichedProductRecord`s (`ProductStore._build_placeholder()`) carrying only the raw ingested fields
  (mpn/brand/manufacturer/description) and `overall_status=StatusTag.PENDING` - everything pipeline-
  derived stays blank. The endpoint returns immediately at this point. Phase 2 runs in a background
  thread (`ProductStore._start_background_run()`), calling `UniHAPPipeline.run_records()` (the
  batch/network-bound core `run()` now delegates to, added so Phase 2 doesn't have to re-parse the
  file Phase 1 already parsed) and atomically swapping the enriched `PipelineResult.records` in under
  `ProductStore._lock` when it finishes. `is_processing`/`processing_completed`/`processing_total`/
  `processing_failed`/`processing_error` (on the store and mirrored onto `CatalogSourceInfo`) are how
  `GET /api/v1/catalog/source` reports progress - the frontend polls this while `is_processing` is true
  (`useCatalogSourceQuery`'s `refetchInterval`) and shows `components/common/processing-status-
  banner.tsx` (mounted once in `PageShell`, so it's visible on every page) rather than a blank/broken-
  looking page. `ProductStore._generation` is bumped on every `reload()`/`clear()`; a background run
  captures its generation at start and discards its results if a newer `reload()`/`clear()` superseded
  it before it finished, so two overlapping uploads (or an upload racing a clear) can't have the older
  one's stale results clobber the newer state - see `tests/test_store_async_processing.py` for the
  concurrency proof. Do not reintroduce a single-phase blocking `reload()` "for simplicity" - a
  cold-cache upload against real (rate-limited) L4/L5 network calls can take minutes, and the whole
  point of this design is that `/catalog/upload` returns fast regardless. `wait_until_idle()` blocks
  until any in-flight background run settles (success or failure) - it's not used by the API itself,
  only by tests and `tests/conftest.py`'s `client` fixture (which needs the fixture's initial catalog
  load to have actually finished before the test body assumes a fully-processed store).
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
  stay directly reachable by URL regardless of role, only their nav entries are gated. `PageShell`
  also wraps every page in `components/layout/auth-gate.tsx`, a demo login gate: unauthenticated
  visits (typed URL or nav click) render the gate/login modal in place of page content instead of
  redirecting. Login is a fixed-credential, client-only demo (`lib/auth.ts`'s
  `findRoleForCredentials`, two hardcoded email/password pairs) that determines role and is
  surfaced via `hooks/use-auth.ts` - `hooks/use-role.ts` now derives `{ role, isAdmin }` from that
  auth state rather than its own storage key. There is no backend user store, session, or password
  hashing; this is explicitly not real auth (disclaimer text in `components/auth/login-modal.tsx`
  and `components/settings/account-status.tsx`, which replaced the old manual Role toggle with a
  read-only display + logout). `/output` previews the same 252-column delivery grid the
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
  claim and/or a Firecrawl search, then an HTTP HEAD/GET liveness check, with an SSL-verify-then-
  retry-without-verify fallback matching L5's `scraper.py`) - never a blind string-guessed
  `f"{name}.com"` or `f"{mpn}_hero.jpg"`. That SSL retry has one carve-out worth knowing before
  touching it: `_url_is_live` checks the exception message for "hostname mismatch" and fails
  outright on it rather than retrying without verification - a hostname mismatch means the
  server answering at that domain isn't configured to serve it at all (a different failure class
  than an ordinary expired/self-signed/untrusted-CA cert on the real host), and retrying without
  verification would silently swallow exactly the signal that catches cache-poisoning cases like
  `trexcompany.com`/`cmtusa.com` (DNS resolves, but the cert covers an unrelated hostname).
  Broadening that retry to cover hostname mismatches "for consistency" reintroduces the bug.
  Everything degrades to `None`/`[]` rather than
  fabricating when nothing verifies, matching the "blank beats a fabricated value" rule
  `ChannelSyndicator.to_b2b_industrial_payload`'s `unspsc_code`/`compliance_standards` already
  followed (`core/syndication.py`) - `cad_drawing_url`/`sds_sheet_url` there follow the same rule
  now. A *freshly-discovered* domain must pass both DNS resolution and this liveness check before
  being cached; an *already-cached* entry is only re-checked via cheap DNS on load (self-heals a
  fully-dead domain without paying for a full HTTP check every run). This distinction matters
  because DNS-only validation for freshly-discovered domains was a real, shipped regression once
  (a domain can resolve fine while serving the wrong site, an expired/mismatched cert, or a parked
  "for sale" page - confirmed live for both `"Milwaukee Accessory": "milwaukeeaccessory.com"` and
  later `"Trex Company": "trexcompany.com"`) - if you ever find yourself relaxing the
  freshly-discovered path back to DNS-only "for performance," don't; that's this exact regression.
  `MANUFACTURER_NAME_ALIASES` in `discovery.py` aliases a short, evidence-grounded list of known
  name-variant collisions (e.g. "Satco Products"/"Satco Prod Inc"/"Sat Prod"/"Festool USA") to the
  trusted-table key of record, so they share one known-good domain instead of each independently
  re-discovering and potentially landing on a different (and possibly broken) one - extend this
  list only with a concrete repro, not a general fuzzy-matcher. Every Firecrawl call in either
  file goes through `unihap.core.firecrawl_limiter.firecrawl_rate_limiter.acquire()` first - a
  single process-wide token bucket shared across every `ConcurrentBatchRunner` worker thread,
  sized from `settings.firecrawl_rate_limit_per_minute` (the account's live-measured ceiling was
  11 req/min at last check; reconfirm live before changing the default, since account limits can
  change). This is scoped to one process's worker pool, matching the report's framing (16
  concurrent workers within one `pipeline.run()`) - it does *not* coordinate across multiple
  separate pipeline runs/processes hitting the account simultaneously (e.g. two test runs, or two
  API server instances); each paces itself to the configured rate independently, and concurrent
  processes can still collectively exceed the real account limit. True cross-process coordination
  would need shared external state (a file lock, Redis, etc.) - not built here since it wasn't
  the reported problem (a single run's internal concurrency was). Without this limiter, concurrent
  workers exhaust the account's budget within seconds of a real run starting, and those failures
  used to be caught and logged only at DEBUG -
  indistinguishable from a genuine "no source found" abstain; `unihap.core.rate_limit_errors
  .is_rate_limit_error()` is what lets both call sites log a rate-limit failure at WARNING
  instead. `ConcurrentBatchRunner`'s default `timeout_per_item_seconds` is 45s (not a flat 10s)
  specifically so a row has room to wait for a rate-limiter token without the timeout discarding a
  call the limiter made succeed by waiting (`ThreadPoolExecutor` can't cancel the still-running
  thread on timeout). This means every `pipeline.process_record()` call does real network I/O
  (Wikidata always; Firecrawl only if `settings.firecrawl_api_key` is set) - the test suite is
  slower and non-zero-cost with a real Firecrawl key in `.env`, and CI (no key) skips the
  Firecrawl calls but still pays real Wikidata latency per unique manufacturer.
  `SourceDiscoverer.profiles` (a `CompanyProfileStore`, `layers/l4_discovery/company_profile.py`)
  is the single consolidated per-manufacturer record - canonical name, aliases, verified domain
  (with method/timestamp), and a learned product-URL path pattern - persisted to the gitignored
  `data/cache/company_profiles.json`; there is no separate `domain_cache` dict to drift out of
  sync with it. If it ever gets seeded with a guessed/poisoned domain from a pre-fix run, delete
  that entry (stale contaminated cache entries bypass re-verification since a cache hit returns
  immediately). `SourceDiscoverer.find_product_url` tries a company's learned pattern first (built
  via `company_profile.build_url_from_pattern` from a past successful fetch's URL shape, e.g.
  `/product/{mpn}`, and *always* re-verified live for the new MPN before use - a pattern hit is
  never trusted unverified) before falling back to a fresh Firecrawl search; a successful Firecrawl
  hit gets its URL shape learned via `company_profile.extract_url_pattern` for next time. This
  saves redundant *domain/URL-pattern discovery* for an already-known company, not per-product
  scraping - a new product still needs its own page fetched since specs differ per product.
- L4/L11's web search goes through the `SearchProvider` abstraction in `core/search_provider.py`
  (`get_active_provider()`, selected by `settings.scrape_provider` - `firecrawl` default, `zyte`
  alternative) rather than importing `FirecrawlApp` directly; `discovery.py`/`asset_manager.py`
  never touch a vendor SDK themselves anymore. `FirecrawlProvider` is a behavior-preserving wrapper
  around the same `app.search(...)` calls described above (still rate-limited via
  `firecrawl_limiter.py`). `ZyteProvider` exists because the captain wanted Zyte offered as a
  genuine alternative for its different (pay-as-you-go) pricing model - not to replace Firecrawl,
  and the default stays `firecrawl`. Zyte's core product (`/extract` on `api.zyte.com`) is a
  URL-fetch/browser-rendering API, not a hosted search index like Firecrawl's `/search` - there is
  no public self-serve "search the web" Zyte endpoint - so `ZyteProvider` fetches DuckDuckGo's HTML
  results page through Zyte's browser rendering and parses result links out of it (see the class
  docstring); this is a rendered-search-page heuristic that has never been exercised against a live
  Zyte account (none is provisioned - `ZYTE_API_KEY` unset degrades to `[]`, same as a missing
  Firecrawl key), not a claim of search-index parity with Firecrawl. `ZyteProvider.search_images`
  always returns `[]` - no DuckDuckGo-HTML equivalent exists for image search, so Firecrawl remains
  the provider to pick for L11 image discovery. `zyte_rate_limiter` (`core/zyte_limiter.py`)
  reuses `firecrawl_limiter.py`'s `TokenBucketRateLimiter`, defaulted conservatively (20/min) below
  Zyte's documented 3000 req/min account ceiling since that default has never been validated
  against real traffic. Verified pricing for both providers (re-verify before trusting if it's
  been a while) is recorded next to `Settings.scrape_provider` in `config.py`.
- `test_api.py::test_approve_already_auto_approved_record_still_works` (and occasionally
  `test_get_product_detail_happy_path`) is a pre-existing intermittent flake, confirmed unrelated
  to any specific feature work: it reproduces at a similar (~50-70%) rate when run alone, repeatedly,
  under `pytest` even against an unmodified checkout, yet reproduces 0/20 times when the exact same
  `ProductStore`/`create_app`/`TestClient` sequence is driven directly in a plain Python script
  (with or without logging enabled) outside pytest. The failure shape is `ProductStore`'s Phase-2
  background pipeline run apparently not having landed before `wait_until_idle()` returns (a
  still-`PENDING` placeholder record is observed instead of the enriched one), but the race has
  not been pinned down further - whatever's happening is specific to the pytest process/fixture
  environment, not the `ProductStore`/`ConcurrentBatchRunner` logic itself in isolation. Don't
  assume a PR introduced this if you see it fail; rerun a few times and compare against `main`
  before investigating a diff for it.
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
- `DocumentScraper` (L5, `layers/l5_document_intel/scraper.py`) is a real HTTP scraper and is wired
  into `pipeline.py`'s `process_record` via `_run_coroutine_sync()` - a small helper needed because
  `scrape_page_to_markdown` is `async def` while `process_record` is sync, and is itself called both
  from plain sync contexts (CLI, `pipeline.run()`) and from inside FastAPI's `async def
  upload_catalog`, where a loop is already running and bare `asyncio.run()` would raise. L4's URL
  discovery (`l4_discovery/discovery.py`) is a best-effort guess
  (`https://www.<domain>/product/<mpn>`) unless Firecrawl resolves something better, so most rows
  legitimately hit a 404/wrong page today and L6 correctly ABSTAINS rather than fabricating -
  expected until L4 accuracy improves (a separate, tracked effort), not an L5/L6 bug. L6's Step 1 LOV
  match (`l6_extraction/extractor.py`) is scoped to an attribute's own label line plus the next line
  (`_label_window()`), not the whole document - matching against the whole document let one
  attribute's value collide with a same-shaped substring elsewhere in a longer real page.
- `CatalogIngestor.parse_file` (`layers/l0_ingest/ingest.py`) keeps every brand-like source
  column (`E1_Brand`, `Unilog_Brand`, `DIB_Brand`, or any other header containing "brand") under
  its own original name through the column-rename step rather than collapsing them all onto one
  `"Brand"` target column - `Series.to_dict()` on a duplicate-labeled row silently keeps only the
  last one, which used to discard real signal (confirmed live: real Trex rows have
  `E1_Brand="TREX"` populated but it was silently dropped in favor of a blank `DIB_Brand`).
  `pick_brand_value()` inside `parse_file` picks the first genuinely-populated one per row,
  preferring `CatalogIngestor.BRAND_COLUMN_PRIORITY` (`E1_Brand` > `Unilog_Brand` > `DIB_Brand`)
  before falling back to sheet order for any other brand-like column name. If you add a fourth
  upstream brand source, add it to `BRAND_COLUMN_PRIORITY` rather than special-casing it.
- The test suite stubs L5 by default: `tests/conftest.py`'s autouse `_stub_l5_scraper` fixture
  replaces `DocumentScraper.scrape_page_to_markdown` with static multi-category spec text for every
  test, so the broader suite (throughput, batching, classification, CSV export shape...) stays
  fast/offline/deterministic instead of depending on live manufacturer sites staying reachable and
  unchanged. Tests that need the real HTTP path opt out with `@pytest.mark.real_network` (see
  `tests/test_l5_real_scraping.py`).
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

- `frontend/src/components/ui/modal.tsx`'s `Modal` renders via `createPortal(..., document.body)`
  rather than inline in the component tree - it used to render inline, which broke `LoginModal`
  when invoked from `components/layout/header.tsx` (used on the landing page): the header has
  `backdrop-blur-sm` (a `backdrop-filter`), and per the CSS spec any ancestor with `filter`/
  `backdrop-filter`/`transform`/`perspective`/`contain` becomes the containing block for
  `position: fixed` descendants, so the modal's `fixed inset-0` centered itself relative to the
  64px-tall header instead of the viewport (confirmed live: dialog rendered ~300px above the
  visible viewport). Portaling to `document.body` sidesteps this regardless of what ancestor
  styling gets added later - don't revert to inline rendering "for simplicity" without
  re-checking every call site's ancestor chain for filter/transform.

- When driving the frontend with chrome-devtools-axi from a treehouse worktree, set
  `CHROME_DEVTOOLS_AXI_SESSION` to a task-unique name before any other chrome-devtools-axi
  command. Without it, every concurrent crewmate on the machine shares one default bridge/
  browser/tab, so `selectpage`/`open`/snapshot refs silently race with whatever another
  worktree's agent is doing at that moment (confirmed live: commands intended for this
  worktree's `localhost:3002` landed on a sibling worktree's `localhost:3010` tab instead,
  including a stale-page redirect immediately after a correct `open`). Setting the env var
  gives an isolated bridge/port/profile for the whole session - do this before the first
  `open`/`pages` call, not after hitting the symptom.

- `unihap.mcp.server.UniHAPMCPServer` (`unihap mcp`) is a pure HTTP proxy over a running
  `unihap api` server (default `http://localhost:8000`, override via `UNIHAP_API_URL` or
  `unihap mcp --api-url`) - it has no `UniHAPPipeline`/catalog of its own. Every tool call
  forwards to the real REST endpoints (`/products`, `/products/{id}`, `/products/{id}/correct`,
  `/metrics`, `/benchmark/ground-truth`, `/settings/scale-benchmark`, `/settings/schema-org/
  export`) so an MCP-connected client sees exactly what the web app shows for whatever catalog
  is currently loaded there - deliberately not a second, disconnected pipeline run. `identifier`
  arguments accept an MPN, SKU, or row id (`_fetch_detail`/`_resolve_by_search` fall back to a
  live search-and-exact-match when a direct `GET /products/{id}` 404s, since the API itself only
  keys by row id). If the API isn't reachable, every tool raises `UniHAPAPIUnavailableError` (a
  `ValueError` subclass) with an actionable message rather than crashing or fabricating data -
  see `tests/test_mcp_server.py` for the proxy-parity and API-down test pattern (an in-process
  `fastapi.testclient.TestClient` injected as the server's `httpx.Client`, so tests exercise the
  real API/pipeline without a second live process). `unihap_inspect_evidence_spans` deliberately
  does NOT assert a "verified" claim (the old hardcoded `"ZERO_HALLUCINATIONS_VERIFIED"` string
  was itself unverified) - it returns real quotes/URLs plus a note that the caller must fetch
  each source itself to actually re-verify. `run_stdio_server`'s request loop must key
  notification-vs-request off `"id" not in request` (key absence), not `request.get("id") is
  None` - real MCP clients (Claude Desktop included) send `notifications/initialized` right
  after `initialize` with no `id` key at all, and per JSON-RPC 2.0 a server MUST NOT write any
  response (not even an error) to a notification. Replying with `{"id": null, "error": ...}`
  broke Claude Desktop's client-side validator outright. `ping` is the other easy-to-miss case:
  it DOES carry an `id` and must get `{"result": {}}`, not fall into the generic
  "method not found" branch.

- `CurationStore`'s default path (`layers/l10_hitl/curation_store.py`) resolves to
  `src/data/curated_feedback.jsonl`, not the documented `data/curated_feedback.jsonl` at the repo
  root - `Path(__file__).resolve().parent.parent.parent.parent` from that file only climbs to
  `src/`, one level short of the project root. `src/data/curated_feedback.jsonl` already exists
  and is committed (from commit `96f0e99`, the original MCP-server feature work) with stale
  fabricated-looking test corrections (`PDSH4816AF`/`Sound Level`/`44 dBA`/`Frigidaire`,
  reviewer `claude_desktop_auditor`) that silently replay into every real pipeline run's L10
  Active Learning step today (confirmed live via `unihap api` + `unihap mcp`). This is a
  pre-existing pipeline-layer bug, not introduced or fixed by the MCP proxy work - fixing it
  means correcting the path AND deciding what to do with the already-committed stale file, which
  is out of this layer's scope.

- `ConcurrentBatchRunner.run_batch_parallel` (`core/batch_runner.py`) is the *only* place
  a single bad row's `EnrichedProductRecord` construction failure is contained to a
  fallback record instead of killing the entire batch - `UniHAPPipeline.run_records`
  therefore routes every catalog through it unconditionally now, including a
  single-record catalog (a prior `len(raw_records) <= 1` special case called
  `process_record()` directly with no fallback protection at all - a lone failing row
  in that path raised straight out of `run_records`). The per-row `except Exception`
  handler's own fallback construction is itself guarded (`canonical_manufacturer`
  required-str field defaulted via `rec.raw_manufacturer or "UNKNOWN_MANUFACTURER"`,
  with a further minimal-record fallback if even that raises - see commit `c72e17b`),
  and the `progress_callback` invocation right after it is guarded the same way (a
  raising callback used to propagate out of the whole loop, discarding every
  already-collected result exactly like the unguarded fallback bug it sits next to).
  Confirmed live against the real 1,000-row `data/raw/unihack_sample_input.csv` under
  real Firecrawl rate-limiting: a per-row failure at row 394 (matching a real reported
  crash) was caught, logged with row_id/MPN, and the run continued with zero
  `canonical_manufacturer=None` records - do not reintroduce an unguarded path here.
  `ProductStore`'s top-level `except Exception` around `pipeline.run_records(...)`
  (`api/store.py`, in `_start_background_run`'s `_worker`) is a last-resort net for
  errors *not* attributable to one row (since per-row ones no longer escape) - its log
  line and `processing_error` include `processing_completed`/`processing_total` and
  the catalog filename so a real failure there doesn't require correlating log timing
  against a separately-observed progress counter by hand to find where it happened.

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
