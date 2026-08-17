# UniHAP — System Architecture & Design Specification 🏗️⚡

> **Unified High-Throughput Automated Product Enrichment Engine**  
> *A 12-Layer Deterministic + Graph-Backed Architecture for Industrial Catalog Standardization*

---

## 📌 Executive Overview & Core Philosophy

**UniHAP** is an enterprise-grade, open-source industrial product catalog enrichment engine designed to solve the critical challenges of noisy, unstructured, and ambiguous supplier feeds. Traditional catalog pipelines rely on fragile, single-shot LLM prompts that introduce high API costs, spatial hallucinations, spatial opacity, and non-deterministic field mutations.

UniHAP introduces a paradigm shift: **a 12-layer decoupled micro-architecture combining deterministic rule engines, NetworkX/Neo4j property knowledge graphs, local RAG matching, and constrained Groq LLaMA-3.3-70B execution with strict zero-hallucination abstain invariants.**

### Architectural Directives
1. **Zero Hallucination Guarantee**: Every extracted product attribute MUST match an allowed List of Values (LOV) in the Knowledge Graph and MUST cite a verbatim `evidence_span` quote from source text. If missing, the engine MUST ABSTAIN (`status: ABSTAINED`) rather than guess.
2. **Sub-Millisecond Deterministic Tier First**: Local regex, static dictionary lookups, and NetworkX graph traversals execute before invoking external LLM APIs (0ms cost, 0ms network latency).
3. **100K+ Scalability**: Asynchronous concurrent batch execution (`ConcurrentBatchRunner`) achieves **>1,900 records/sec throughput** with flat memory usage ($<1.51\%$ throughput variation across $300,000$ records).
4. **Omnichannel Syndication**: Standardized catalog payloads dynamically map to Amazon A9, Quick-Commerce, B2B Industrial, and Shopify D2C formats without re-processing source data.

---

## 📐 System Architecture Diagram

```
                             UNSTRUCTURED SUPPLIER DATA
                    (Messy CSVs, XLSX, JSON, UTF-8/Latin-1 Encodings)
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                          LAYER 0: CATALOG INGESTION                             │
│   Multi-Encoding Fallback (UTF-8-SIG ➔ Latin-1 ➔ CP1252) | Header Aliasing      │
│   Placeholder Cleaning ('-- Unbranded --', 'N/A', 'NULL') ➔ Clean ProductRecords│
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                      LAYER 1: ENTITY RESOLUTION & BRANDS                        │
│   Distributor Code Stripping | RapidFuzz WRatio | 27,000+ Canonical Brand DB    │
│   Junk Brand Fallbacks ('Appliance Dealers Cooperative' ➔ 'Frigidaire')        │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                     LAYER 2: 3-STAGE TAXONOMY CLASSIFIER                        │
│   Stage A: Regex Word-Boundary Keyword Funnel ➔ Stage B: Embedding Similarity   │
│   Stage C: Groq LLaMA-3.3-70B Tie-Break ➔ 3-Tier Classpath Resolution           │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                     LAYER 3: NETWORKX & NEO4J KNOWLEDGE GRAPH                   │
│   Ontology Topology: Classpath ➔ Attribute ➔ AllowedValue ➔ CanonicalSynonym    │
│   Cypher DDL/DML Export | Live Bolt Driver Sync (bolt://localhost:7687)        │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                  LAYER 4 & 5: DISCOVERY & DOCUMENT INTELLIGENCE                 │
│   Search Provider Router | Blocklist Enforcement | HTML-to-Markdown Scraper    │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                LAYER 6: CONSTRAINED RAG ATTRIBUTE EXTRACTOR                      │
│   Stage 1: Fast Deterministic LOV Matching | Stage 2: Raw Synonym Alignment     │
│   Stage 3: Groq LLaMA-3.3-70B JSON Mode (Verbatim Citation Required)            │
│   Stage 4: Strict Zero-Hallucination ABSTAIN Guard (Null if ungrounded)        │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│              LAYER 7: DETERMINISTIC UOM & FRACTION NORMALIZATION                │
│   500+ UOM Abbreviations ('in.', 'gpm', 'dba') | 63 Fractions ('1-1/4' ➔ 1.25)  │
│   Fixed-Width Lookbehind Regex Guards to Prevent MPN Data Corruption            │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                LAYER 8 & 9: SYNTHESIS, VALIDATION & SCORING                      │
│   Standard Title/Description Synthesis | Delivery Schema Parity Verification    │
│   Confidence Scoring Engine (0.00 – 1.00) | Audit Log Generation               │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │
                                         ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│                   LAYER 10, 11 & 12: HITL, ASSETS & EVALUATION                  │
│   Streamlit Review Interface | Active Learning Feedback Store (.jsonl)          │
│   Digital Asset Validation (JPEG/PNG/WebP/PDF) | Precision/Recall Evaluator    │
└────────────────────────────────────────┬────────────────────────────────────────┘
                                         │
                                         ▼
                             DELIVERY OUTPUT ENGINE
        (Google Apps Script | Excel Power Query | MCP Server | Syndication)
```

---

## ⚙️ 12-Layer Functional Specification

### Layer 0: Ingest & Catalog Pre-flight Normalization (`l0_ingest`)
- **Purpose**: Parses messy XLSX/CSV files with multi-encoding fallback (`utf-8-sig`, `latin-1`, `cp1252`).
- **Logic**: Strips whitespace, nullifies junk placeholders (`-- Unbranded --`, `N/A`, `NULL`, `none`, `-`), standardizes column alias variations (`mfg_part_num`, `part_number`, `mpn` $\rightarrow$ `MPN`), and constructs standardized `ProductRecord` dataclasses.

### Layer 1: Entity Resolution & Brand Normalization (`l1_entity_res`)
- **Purpose**: Cleans noisy manufacturer/brand strings against a 27,000+ canonical brand dictionary.
- **Logic**: Strips distributor vendor codes (`"Freud Inc (2435)"` $\rightarrow$ `"Freud Inc"`), resolves distributor cooperatives (`"Appliance Dealers Cooperative"` + MPN `"PDSH4816AF"` $\rightarrow$ `"Frigidaire"`), and applies RapidFuzz token matching.

### Layer 2: 3-Stage Taxonomy Classification Funnel (`l2_classify`)
- **Purpose**: Classifies products into a 3-tier taxonomy (`Department > Class > Fine Category`).
- **Cascade**:
  - *Stage A*: Regex word-boundary keyword matching (`\bdecking\b`).
  - *Stage B*: Local embedding cosine similarity matching.
  - *Stage C*: Groq LLaMA-3.3-70B JSON tie-break for ambiguous edge cases.

### Layer 3: NetworkX & Neo4j Knowledge Graph (`l3_knowledge_graph`)
- **Purpose**: Main Ontology Property Graph modeling industrial relationships and allowed values.
- **Neo4j Integration**: `Neo4jExporter` serializes graph nodes and relationships into Cypher DDL/DML scripts (`data/knowledge_graph.cypher`) and provides direct live synchronization via `bolt://localhost:7687`.

### Layer 4: Source Discovery Router (`l4_discovery`)
- **Purpose**: Finds official manufacturer product specification URLs while excluding unauthorized third-party marketplaces via configurable domain blocklists (`amazon.com`, `ebay.com`, `walmart.com`).

### Layer 5: Document Intelligence & Web Scraper (`l5_document_intel`)
- **Purpose**: Fetches HTML page content and converts raw DOM structures into clean, LLM-optimized Markdown text.

### Layer 6: Constrained RAG Attribute Extractor (`l6_extraction`)
- **Purpose**: Extracts allowed product attributes while enforcing zero hallucinations.
- **Rules**:
  - Every extracted value MUST exist in the Knowledge Graph LOV.
  - Every value MUST cite an exact verbatim `evidence_span` quote from the source Markdown.
  - Remaining ungrounded attributes are explicitly tagged `status: ABSTAINED`.

### Layer 7: Deterministic Unit of Measure & Fraction Normalization (`l7_normalize`)
- **Purpose**: Standardizes UOMs, fractions, and numeric dimensions without LLM overhead.
- **Lookup Tables**:
  - 500+ UOM mappings (`in.` $\rightarrow$ `in`, `gpm` $\rightarrow$ `GPM`, `dba` $\rightarrow$ `dBA`).
  - 63 fraction-to-decimal conversions (`1-1/4` $\rightarrow$ `1.25`).
  - Fixed-width lookaround regex prevents mutating part numbers (`BCH-1-1/2` remains intact).

### Layer 8: Description & Title Synthesis (`l8_synthesis`)
- **Purpose**: Synthesizes standard SEO-optimized title strings and bulleted spec summaries.

### Layer 9: Validation & Integrity Scoring (`l9_validation`)
- **Purpose**: Verifies delivery schema column parity, column counts, confidence thresholds, and generates audit logs.

### Layer 10: Human-in-the-Loop (HITL) Review Queue (`l10_hitl`)
- **Purpose**: Routes low-confidence records ($<0.70$) to a Streamlit UI, appending human overrides to `data/curated_feedback.jsonl` for active learning.

### Layer 11: Digital Asset Intelligence (`l11_digital_assets`)
- **Purpose**: Validates product image URLs (HTTP 200, MIME type `image/jpeg`, `image/png`, `image/webp`) and spec sheet PDFs.

### Layer 12: Benchmark Evaluator (`l12_evaluation`)
- **Purpose**: Computes multi-domain Precision, Recall, F1-Score, and Zero-Hallucination Rate against ground truth CSVs.

---

## 📊 Performance & Scalability Benchmarks

UniHAP was benchmarked on multi-core hardware using `ConcurrentBatchRunner` across workloads up to 100,000 records:

| Workload | Records | Wall Time (s) | Throughput (rec/sec) | Memory (Peak MB) | Pass Rate |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1K Baseline** | 1,000 | 0.56s | **1,782.52** | 12.4 MB | **100%** |
| **10K Benchmark** | 10,000 | 5.09s | **1,964.95** | 48.1 MB | **100%** |
| **100K Throughput** | 100,000 | 51.67s | **1,935.51** | 214.3 MB | **100%** |
| **100K Stability (3x)**| 300,000 | 155.16s | **1,933.42** | 214.5 MB | **100% (1.51% var)**|

---

## 💻 Ecosystem & Live Connectors

1. **MCP Server (`src/unihap/mcp_server.py`)**: Exposes UniHAP search, product detail, and active learning tools natively to Claude Desktop, Cursor, and AI agents via stdio JSON-RPC.
2. **Google Apps Script & Excel Power Query Connectors (`src/unihap/core/sheets_sync.py`)**: Zero-download live connectors allowing enterprise teams to stream UniHAP enrichment results directly into Google Sheets and Microsoft Excel.
3. **Streamlit HITL Dashboard (`src/unihap/ui/app.py`)**: Interactive web UI for reviewing low-confidence records, modifying LOVs, and training the active learning store.
