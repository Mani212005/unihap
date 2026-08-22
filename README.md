# UniHAP - Product Intelligence Enrichment Pipeline

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![UV](https://img.shields.io/badge/runtime-uv-purple.svg)](https://github.com/astral-sh/uv)
[![Pydantic v2](https://img.shields.io/badge/schema-pydantic%20v2-green.svg)](https://pydantic.dev/)
[![Groq LLaMA-3.1-70B](https://img.shields.io/badge/LLM-Groq%2070B-orange.svg)](https://groq.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

UniHAP takes a messy product catalog and enriches it with attributes, descriptions, and images -
all grounded in evidence pulled from official manufacturer sources. Every fact the pipeline
produces has to trace back to a citable source span; if it can't find one, it abstains instead of
guessing.

The pipeline is 12 layers, ingest through benchmark evaluation. Around it sits a FastAPI backend,
a Next.js review UI, and an MCP server so an AI client can drive the same data.

## Pipeline architecture (12 layers)

```mermaid
flowchart TD
    A[Layer 0: Ingest & Normalize] --> B[Layer 1: Entity Resolution]
    B --> C[Layer 2: 3-Stage Classification]
    C --> D[Layer 3: Knowledge Graph Schema]
    D --> E[Layer 4: Source Discovery]
    E --> F[Layer 5: Document Intelligence]
    F --> G[Layer 6: Constrained Attribute Extraction]
    G --> H[Layer 7: Deterministic Normalization]
    H --> I[Layer 8: Description Synthesis]
    I --> J[Layer 9: Validation & Confidence Scoring]
    J -->|Flagged| K[Layer 10: HITL Review Queue]
    J -->|Approved| L[Layer 11: Digital Assets Pipeline]
    L --> M[Layer 12: Benchmark Evaluation]
```

### Layer summary

| # | Layer | Core Function | Tooling & Implementation | Cost Tier |
|---|---|---|---|---|
| **0** | **Ingest / Normalize** | Clean messy XLSX/CSV, resolve merged cells & multi-row headers, strip placeholders (`-- Unbranded --` etc.) | `pandas`, `openpyxl` | Free |
| **1** | **Entity Resolution** | Fuzzy-match `Part_Manuf`/brand against canonical dictionary (27k list) | `rapidfuzz`, `sentence-transformers` | Free (Local) |
| **2** | **Classification** | 3-stage funnel: (a) LOV keywords, (b) Cosine embeddings, (c) LLM tie-break on ambiguous rows | `sentence-transformers` + Groq API | Mostly Free |
| **3** | **Knowledge Graph** | Classpath -> Attribute -> AllowedValue -> UOM schema; many-to-one synonym edges | `NetworkX` / `Neo4j` | Free |
| **4** | **Source Discovery** | Resolve official root domain (Wikidata) & discover spec URL (Firecrawl search/map) | Wikidata API + `firecrawl-py` | Low |
| **5** | **Document Intelligence** | Fetch official page -> clean Markdown/tables; VLM pass for scanned drawings/nameplates | `Crawl4AI` + Multimodal VLM | Free (+compute) |
| **6** | **Attribute Extraction** | Constrained RAG: extract LOV-only values with mandatory `evidence_span`; abstain if missing | Groq LLaMA-3.3-70B (JSON mode) | Low |
| **7** | **Normalization** | Static lookup tables: UOM abbreviations (~500), fraction-decimal (63-row), house-style | Pure Python lookup tables | Free |
| **8** | **Description Synthesis** | 5 compliant formats (Invoice <=40 CAPS, Mobile 60-80, Short, Long, Retail) strictly from validated attrs | Deterministic templates + Groq | Low |
| **9** | **Validation / Confidence** | Check schema validity, LOV bounds, char limits, provenance -> `auto-approved` / `needs-review` / `rejected` | `Pydantic v2` rules engine | Free |
| **10** | **Human-in-the-Loop** | Curate review queue for flagged fields with source diff view; feedback loops to few-shot cache | Streamlit dashboard + Next.js review UI | Free |
| **11** | **Digital Assets** | Manufacturer-only image & PDF spec sheet retrieval with VLM visual verification | `Crawl4AI` + VLM verification | Low |
| **12** | **Evaluation & Scoring** | Score accuracy, LOV conformance %, fill rates, provenance coverage % against 200-row ground truth | Python evaluation engine | Free |

## System architecture

The pipeline above is the enrichment core. Day to day, most people interact with it through the
Next.js app, which talks to a FastAPI backend that owns the pipeline and an in-memory catalog
store. There's no database - the store holds the results of the most recent upload.

Uploading a catalog is asynchronous: the API parses the file and returns right away with
placeholder rows, then runs the full pipeline in a background thread while the frontend polls for
progress and shows a processing banner. This keeps the UI responsive even though a cold run does
real, rate-limited network calls (Wikidata, Firecrawl) per row and can take minutes.

An MCP server sits alongside the app as a separate client. It proxies over HTTP to the same
running API rather than running its own pipeline, so an MCP-connected AI client sees exactly what
the web app shows for whatever catalog is currently loaded.

```mermaid
flowchart LR
    subgraph Frontend["Next.js frontend"]
        Login[Login gate]
        Catalog[Catalog]
        Output[Output / 252-col export]
        Syndication[Syndication]
        Settings[Settings]
        Detail[Per-product correction]
        subgraph Admin["Engineering (admin-only nav)"]
            Taxonomy[Taxonomy]
            KG[Knowledge Graph]
            Benchmark[Benchmark]
        end
    end

    subgraph Backend["FastAPI backend"]
        API[REST routers]
        Store["ProductStore\n(in-memory, no DB)"]
        Pipeline["UniHAPPipeline\n(12 layers)"]
    end

    MCP[MCP server\nHTTP proxy]

    Login --> Catalog
    Catalog -->|"upload (returns immediately)"| API
    API -->|"phase 1: parse, placeholder rows"| Store
    Store -.->|"phase 2: background run, then poll"| Pipeline
    Output --> API
    Syndication --> API
    Settings --> API
    Detail --> API
    Taxonomy --> API
    KG --> API
    Benchmark --> API
    API --> Store

    MCP -->|same REST endpoints| API
```

## Technical requirements and stack

- **Runtime**: Python 3.11+ managed with `uv`
- **Data ingestion**: `pandas`, `openpyxl`
- **Matching and embeddings**: `rapidfuzz`, `sentence-transformers` (`all-MiniLM-L6-v2`)
- **LLM tier (cascade)**:
  1. Local tier: `Ollama` + `Gemma 3 4B` (short-prompt, low-ambiguity, zero-cost, private)
  2. Cloud tier: `Groq API` (`llama-3.3-70b-versatile`) for structured JSON-schema attribute extraction and tie-breaks
- **Web discovery and scraping**: Wikidata REST API, Firecrawl API, `Crawl4AI` (self-hosted Playwright/Chromium)
- **Knowledge graph**: `NetworkX` (in-memory) and `Neo4j` (optional export target)
- **Validation**: `Pydantic v2`
- **Backend**: FastAPI (`src/unihap/api/`)
- **Frontend**: Next.js (`frontend/`), plus a Streamlit review UI and Typer/Rich CLI
- **MCP**: `unihap mcp` proxies MCP tool calls over HTTP to a running `unihap api` server

## Quickstart

### 1. Clone and install dependencies

```bash
git clone https://github.com/Mani212005/unihap.git
cd unihap

uv sync
```

### 2. Configure environment

```bash
cp .env.example .env
# add your GROQ_API_KEY and FIRECRAWL_API_KEY
```

### 3. Run the pipeline via CLI

```bash
# run the 12-layer pipeline on the sample catalog
uv run unihap run data/raw/sample_catalog.csv

# view system configuration and LLM cascade
uv run unihap info
```

### 4. Launch the apps

```bash
# FastAPI backend (no catalog loaded until you upload one, or pass --catalog)
uv run unihap api

# Next.js review UI (separate app, its own package.json)
cd frontend && npm install && npm run dev

# MCP server, proxies to a running `unihap api`
uv run unihap mcp

# or the older Streamlit HITL UI
uv run unihap ui
```

## Hard sourcing filter

Official manufacturer domains only. Marketplaces and distributor domains (`amazon.com`,
`ebay.com`, `homedepot.com`, `lowes.com`, `ferguson.com`, etc.) are blocklisted in code and never
trusted for factual attribute grounding.

## Evaluation and ground truth metrics

The pipeline evaluates itself against a 200-row benchmark:

- Field-level exact/near-match accuracy
- LOV conformance % (controlled vocabulary compliance)
- Character limit compliance (for example, invoice description <= 40 characters)
- Required-attribute fill rate
- Provenance coverage % (share of values backed by verified source spans)
- Confidence tier distribution (`auto-approved` / `needs-review` / `rejected`)

## Documentation

Architectural, operational, and team collaboration docs live in [`docs/`](docs/):

- [Team & Contribution Rules](docs/rules.md) - architectural invariants, zero-hallucination rules, git workflow, coding standards.
- [Operational & Developer Workflow](docs/WORKFLOW.md) - sequence diagrams, operator guides, HITL curation flow, runbooks.
- [Changelog](docs/CHANGELOG.md) - release notes and version history.
- [Full Technical Specification](docs/spec.md) - 12-layer spec, cost models, prior art.
- [Architecture Guide](docs/architecture.md) - LLM cascade, controlled LOV graph schema, confidence gating.
- [Tech Stack & Requirements](docs/tech_stack.md) - runtime packages and dependencies.

## License

MIT License - free and open source. See [LICENSE](LICENSE) for details.
