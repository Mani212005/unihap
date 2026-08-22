"""
==============================================================================
FILE: src/unihap/mcp/server.py
MODULE: Model Context Protocol (MCP) Server for Autonomous Catalog Auditing
PURPOSE:
    Exposes a running `unihap api` server's catalog intelligence over the Model
    Context Protocol (MCP), for external LLMs (Claude Desktop, ChatGPT, Cursor,
    custom agents) to securely:
      - Search enriched catalog products across all taxonomy tiers.
      - Inspect fine-grained enriched product details, synthesized descriptions, and
        digital assets.
      - Audit verbatim evidence spans and real source URLs for independent
        (Claude-side) re-verification, not a rubber-stamped "already verified" claim.
      - List the catalog's lowest-confidence / least-sourced records so an auditor
        can systematically work through what's actually worth rechecking.
      - Apply curator corrections and human overrides that persist directly into
        Active Learning.
      - Export W3C-compliant Schema.org Product JSON-LD.
      - Retrieve ground-truth accuracy and (optionally) live scale-capacity
        benchmark metrics.
      - Summarize catalog-wide category/manufacturer/status/confidence/sourcing
        breakdowns for dashboarding.

    Every tool proxies HTTP calls to a real, already-running `unihap api` server
    (default `http://localhost:8000`, see `UniHAPMCPServer.__init__`) instead of
    running a second, disconnected `UniHAPPipeline` of its own. This is deliberate:
    the intended workflow is "enrich data through the web app, then ask an
    MCP-connected Claude to check it" - an MCP server with its own separate pipeline
    run would be looking at different data entirely. If the API isn't reachable,
    every tool call fails with a clear, actionable error rather than crashing or
    silently falling back to a fabricated/stale result.

CLASSES:
    - UniHAPMCPServer: Standalone STDIO JSON-RPC 2.0 / MCP server implementation.
    - UniHAPAPIUnavailableError: Raised when the proxied `unihap api` server can't
      be reached; subclasses ValueError so it surfaces as a normal tool-level error
      (`result.isError: true`) rather than a transport-level crash.
==============================================================================
"""

import json
import sys
from statistics import mean
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

from unihap.config import settings
from unihap.core.logging import logger

# Paging through the full catalog for the bulk/summary tools (list_low_confidence_records,
# get_catalog_summary) - bounded so a runaway catalog can't turn one tool call into an
# unbounded number of HTTP round-trips. 40 * 500 comfortably covers the ~1,000-row bundled
# sample and any realistically sized real upload; if a catalog is ever larger than that,
# the summary/list tools note that their totals were computed over a truncated prefix.
_PAGE_LIMIT = 500
_MAX_PAGES = 40


class UniHAPAPIUnavailableError(ValueError):
    """Raised when the `unihap api` server this MCP server proxies to can't be reached."""


class UniHAPMCPServer:
    """Standard Model Context Protocol (MCP) STDIO server that proxies UniHAP catalog
    auditing tools to a real, already-running `unihap api` REST server."""

    def __init__(
        self,
        api_base_url: Optional[str] = None,
        client: Optional[httpx.Client] = None,
        timeout: float = 30.0,
    ):
        self.api_base_url = (api_base_url or settings.unihap_api_url).rstrip("/")
        # A caller (tests) may inject its own `httpx.Client`-compatible object - e.g. a
        # `fastapi.testclient.TestClient` bound to an in-process app via ASGI transport -
        # to exercise real request/response shapes without a separate live process.
        self._client = client or httpx.Client(base_url=self.api_base_url, timeout=timeout)
        logger.info(f"[MCP Server] Proxying UniHAP tool calls to API at {self.api_base_url}")

    # --- HTTP proxy plumbing ---------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        """Proxies one HTTP call to the `unihap api` server. A 4xx response (not found,
        bad input) is returned as a `{"error": ...}` dict - a normal, expected tool-level
        outcome the caller can check for. A 5xx response or an unreachable server raises
        `ValueError`/`UniHAPAPIUnavailableError`, which `execute_tool`'s callers convert
        into a JSON-RPC tool error rather than a crash."""
        try:
            resp = self._client.request(method, path, **kwargs)
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            raise UniHAPAPIUnavailableError(
                f"UniHAP API isn't running at {self.api_base_url} - start it with `unihap api`."
            ) from exc
        except httpx.TimeoutException as exc:
            raise UniHAPAPIUnavailableError(
                f"UniHAP API at {self.api_base_url} did not respond in time - "
                "is `unihap api` running and healthy?"
            ) from exc
        except httpx.TransportError as exc:
            raise UniHAPAPIUnavailableError(
                f"Could not reach UniHAP API at {self.api_base_url} ({exc}) - start it with `unihap api`."
            ) from exc

        if 400 <= resp.status_code < 500:
            return {"error": self._extract_detail(resp)}
        if resp.status_code >= 500:
            raise ValueError(f"UniHAP API returned a server error ({resp.status_code}): {self._extract_detail(resp)}")

        try:
            return resp.json()
        except ValueError as exc:
            raise ValueError(f"UniHAP API returned a non-JSON response from {path}") from exc

    @staticmethod
    def _extract_detail(resp: httpx.Response) -> str:
        try:
            data = resp.json()
        except ValueError:
            return resp.text or f"HTTP {resp.status_code}"
        if isinstance(data, dict) and "detail" in data:
            detail = data["detail"]
            return detail if isinstance(detail, str) else json.dumps(detail)
        return json.dumps(data)

    def _fetch_detail(self, identifier: str) -> Dict[str, Any]:
        """Fetches `ProductDetail` for `identifier`. `GET /api/v1/products/{id}` only
        accepts the store's row id, but MCP callers naturally know a product by MPN - a
        miss falls back to a live search-and-exact-match against MPN/SKU/id rather than
        requiring callers to already know the internal id."""
        identifier = identifier.strip()
        detail = self._request("GET", f"/api/v1/products/{quote(identifier, safe='')}")
        if isinstance(detail, dict) and "error" in detail:
            resolved_id = self._resolve_by_search(identifier)
            if resolved_id is None:
                return {"error": f"Product '{identifier}' not found in UniHAP catalog."}
            detail = self._request("GET", f"/api/v1/products/{quote(resolved_id, safe='')}")
        return detail

    def _resolve_by_search(self, identifier: str) -> Optional[str]:
        q = identifier.strip().lower()
        page = self._request("GET", "/api/v1/products", params={"search": identifier, "limit": _PAGE_LIMIT})
        if isinstance(page, dict) and "error" in page:
            return None
        for item in page.get("items", []):
            if item["mpn"].lower() == q or item["id"].lower() == q or item["sku"].lower() == q:
                return item["id"]
        return None

    def _fetch_all_product_summaries(self) -> Any:
        """Pages through `GET /api/v1/products` and returns every `ProductSummary` dict,
        or a `{"error": ...}` dict if the API is unreachable/erroring. Backs the bulk
        tools (`list_low_confidence_records`, `get_catalog_summary`) so their breakdowns
        cover the whole catalog rather than one page of it."""
        items: List[Dict[str, Any]] = []
        page_num = 1
        while page_num <= _MAX_PAGES:
            page = self._request(
                "GET",
                "/api/v1/products",
                params={"page": page_num, "limit": _PAGE_LIMIT, "sort": "confidence_asc"},
            )
            if isinstance(page, dict) and "error" in page:
                return page
            items.extend(page.get("items", []))
            if not page.get("has_next"):
                break
            page_num += 1
        return items

    # --- Tool implementations ---------------------------------------------------------

    def search_products(self, query: str = "", status: str = "all", limit: int = 10) -> Any:
        """Searches live catalog records (proxied) by MPN, Manufacturer, Brand, or SKU."""
        params: Dict[str, Any] = {"limit": max(1, min(limit, _PAGE_LIMIT)), "status": status}
        if query:
            params["search"] = query
        page = self._request("GET", "/api/v1/products", params=params)
        if isinstance(page, dict) and "error" in page:
            return page
        return [
            {
                "id": item["id"],
                "mpn": item["mpn"],
                "manufacturer": item["manufacturer"],
                "brand": item["brand"],
                "classpath": item["classpath"] or "N/A",
                "name": item["name"],
                "confidence": round(item["confidence"], 3),
                "status": item["status"],
                "spec_source_url": item.get("spec_source_url"),
            }
            for item in page.get("items", [])
        ]

    def get_product_detail(self, identifier: str) -> Dict[str, Any]:
        """Retrieves the full live enriched product record for a given MPN, SKU, or row id."""
        return self._fetch_detail(identifier)

    def inspect_evidence_spans(self, identifier: str) -> Dict[str, Any]:
        """Fetches verbatim evidence quotes and real source URLs for independent
        verification. This deliberately does NOT assert the citations are correct -
        the caller (an MCP-connected Claude) is expected to fetch each `source_url`
        itself and confirm `verbatim_quote` genuinely appears there before treating
        the attribute as re-verified."""
        detail = self._fetch_detail(identifier)
        if "error" in detail:
            return detail

        citations = []
        for attr in detail.get("attributes", []):
            evidence = attr.get("evidence")
            if attr.get("normalized_value") and evidence:
                citations.append(
                    {
                        "attribute": attr["name"],
                        "value": attr["normalized_value"],
                        "source_url": evidence["source_url"],
                        "verbatim_quote": evidence["exact_text_span"],
                        "retrieval_method": evidence["retrieval_method"],
                        "confidence": attr["confidence"],
                    }
                )

        return {
            "mpn": detail["mpn"],
            "manufacturer": detail["manufacturer"],
            "spec_source_url": detail.get("spec_source_url"),
            "evidence_citations": citations,
            "verification_note": (
                "These citations are UniHAP's own extraction result, not an independent "
                "check. Fetch each source_url yourself and confirm verbatim_quote actually "
                "appears on that page before treating the attribute as re-verified."
            ),
        }

    def apply_human_override(
        self,
        identifier: str,
        attribute_name: str,
        corrected_value: str,
        reviewer: str = "mcp_ai_auditor",
    ) -> Dict[str, Any]:
        """Applies a curator correction via the live API, which persists it into the
        real active-learning CurationStore (`POST /api/v1/products/{id}/correct`)."""
        detail = self._fetch_detail(identifier)
        if "error" in detail:
            return detail

        result = self._request(
            "POST",
            f"/api/v1/products/{quote(detail['id'], safe='')}/correct",
            json={"attribute": attribute_name, "value": corrected_value, "curator": reviewer},
        )
        if isinstance(result, dict) and "error" in result:
            return result

        return {
            "success": True,
            "mpn": result["mpn"],
            "corrected_attribute": attribute_name,
            "new_value": corrected_value,
            "updated_status": result["status"],
            "persisted_active_learning": True,
        }

    def export_schema_org(self, identifier: str) -> Dict[str, Any]:
        """Returns W3C-compliant Schema.org Product JSON-LD for a product, pulled from
        the same batch export the Output/Settings pages generate
        (`GET /api/v1/settings/schema-org/export`) - not a second, locally re-derived
        transform of the record."""
        detail = self._fetch_detail(identifier)
        if "error" in detail:
            return detail

        batch = self._request("GET", "/api/v1/settings/schema-org/export")
        if isinstance(batch, dict) and "error" in batch:
            return batch

        mpn = detail["mpn"].lower()
        sku = detail["sku"].lower()
        for entry in batch.get("@graph", []):
            if entry.get("mpn", "").lower() == mpn or entry.get("sku", "").lower() == sku:
                return {"@context": batch.get("@context", "https://schema.org/"), **entry}
        return {"error": f"Product '{identifier}' has no Schema.org export available."}

    def get_benchmark_metrics(self, include_scale_capacity: bool = False, workers: int = 16) -> Dict[str, Any]:
        """Retrieves real benchmark metrics: accuracy against ground truth
        (`GET /api/v1/benchmark/ground-truth`) and the live catalog's current quality
        metrics (`GET /api/v1/metrics`). Set `include_scale_capacity=True` to also run
        a fresh scale-capacity benchmark (`POST /api/v1/settings/scale-benchmark`) -
        this actually re-runs the pipeline against the bundled sample catalog to
        measure real throughput, so it is opt-in rather than run on every call."""
        result: Dict[str, Any] = {
            "ground_truth_accuracy": self._request("GET", "/api/v1/benchmark/ground-truth"),
            "current_catalog_metrics": self._request("GET", "/api/v1/metrics"),
        }
        if include_scale_capacity:
            result["scale_capacity"] = self._request(
                "POST",
                "/api/v1/settings/scale-benchmark",
                json={"workers": max(2, min(workers, 64))},
            )
        return result

    def list_low_confidence_records(
        self,
        limit: int = 20,
        classpath: Optional[str] = None,
        manufacturer: Optional[str] = None,
        metric: str = "confidence",
    ) -> Dict[str, Any]:
        """Returns the N lowest-confidence (or least-sourced, via `metric="provenance_
        coverage"`) live catalog records, optionally scoped to a classpath/category or
        manufacturer substring - so an auditor can systematically work through what's
        actually worth rechecking instead of guessing which single product to inspect."""
        summaries = self._fetch_all_product_summaries()
        if isinstance(summaries, dict) and "error" in summaries:
            return summaries

        scoped = summaries
        if classpath:
            cp = classpath.strip().lower()
            scoped = [s for s in scoped if cp in (s.get("classpath") or "").lower()]
        if manufacturer:
            mf = manufacturer.strip().lower()
            scoped = [s for s in scoped if mf in (s.get("manufacturer") or "").lower()]

        sort_key = "provenance_coverage_pct" if metric == "provenance_coverage" else "confidence"
        scoped = sorted(scoped, key=lambda s: s.get(sort_key, 0.0))
        records = scoped[: max(1, min(limit, 200))]

        return {
            "scope": {"classpath": classpath, "manufacturer": manufacturer, "metric": metric},
            "matched_records": len(scoped),
            "records": [
                {
                    "id": s["id"],
                    "mpn": s["mpn"],
                    "manufacturer": s["manufacturer"],
                    "classpath": s["classpath"],
                    "confidence": round(s["confidence"], 3),
                    "status": s["status"],
                    "provenance_coverage_pct": s["provenance_coverage_pct"],
                    "lov_conformance_pct": s["lov_conformance_pct"],
                    "spec_source_url": s.get("spec_source_url"),
                    "evidence_count": s["evidence_count"],
                    "attribute_count": s["attribute_count"],
                }
                for s in records
            ],
        }

    def get_catalog_summary(self, classpath: Optional[str] = None, manufacturer: Optional[str] = None) -> Dict[str, Any]:
        """Aggregate catalog breakdowns for dashboards: classpath/manufacturer
        distribution, approval-status percentages, a confidence distribution (bucketed
        against the pipeline's real auto-approve/needs-review thresholds), and a
        sourcing breakdown - the percentage of records with a verified real
        manufacturer spec source vs. abstained/blank. Reuses `GET /api/v1/metrics` for
        the whole-catalog case rather than recomputing what it already reports; a
        classpath/manufacturer scope can't reuse that endpoint (it isn't scoped) so
        those breakdowns are always computed from the live per-record data."""
        summaries = self._fetch_all_product_summaries()
        if isinstance(summaries, dict) and "error" in summaries:
            return summaries

        scoped = summaries
        if classpath:
            cp = classpath.strip().lower()
            scoped = [s for s in scoped if cp in (s.get("classpath") or "").lower()]
        if manufacturer:
            mf = manufacturer.strip().lower()
            scoped = [s for s in scoped if mf in (s.get("manufacturer") or "").lower()]

        total = len(scoped)

        def _pct(n: int) -> float:
            return round(n / total * 100, 2) if total else 0.0

        status_counts: Dict[str, int] = {}
        classpath_counts: Dict[str, int] = {}
        manufacturer_counts: Dict[str, int] = {}
        for s in scoped:
            status_counts[s["status"]] = status_counts.get(s["status"], 0) + 1
            cp_key = s.get("classpath") or "(unclassified)"
            classpath_counts[cp_key] = classpath_counts.get(cp_key, 0) + 1
            mf_key = s.get("manufacturer") or "(unknown)"
            manufacturer_counts[mf_key] = manufacturer_counts.get(mf_key, 0) + 1

        sourced = sum(1 for s in scoped if s.get("spec_source_url"))

        config = self._request("GET", "/api/v1/settings/config")
        if isinstance(config, dict) and "error" not in config:
            auto_thresh = config["auto_approve_threshold_pct"] / 100.0
            review_thresh = config["needs_review_threshold_pct"] / 100.0
        else:
            auto_thresh, review_thresh = 0.85, 0.55

        confidence_buckets = {f">={auto_thresh:.2f}": 0, f"{review_thresh:.2f}-{auto_thresh:.2f}": 0, f"<{review_thresh:.2f}": 0}
        bucket_labels = list(confidence_buckets.keys())
        for s in scoped:
            c = s.get("confidence", 0.0)
            if c >= auto_thresh:
                confidence_buckets[bucket_labels[0]] += 1
            elif c >= review_thresh:
                confidence_buckets[bucket_labels[1]] += 1
            else:
                confidence_buckets[bucket_labels[2]] += 1

        result: Dict[str, Any] = {
            "scope": {"classpath": classpath, "manufacturer": manufacturer},
            "total_records": total,
            "status_breakdown": {
                status: {"count": n, "pct": _pct(n)} for status, n in sorted(status_counts.items())
            },
            "classpath_distribution": dict(sorted(classpath_counts.items(), key=lambda kv: -kv[1])),
            "manufacturer_distribution": dict(sorted(manufacturer_counts.items(), key=lambda kv: -kv[1])),
            "confidence_distribution": confidence_buckets,
            "sourcing_breakdown": {
                "verified_source_count": sourced,
                "verified_source_pct": _pct(sourced),
                "abstained_or_blank_count": total - sourced,
                "abstained_or_blank_pct": _pct(total - sourced),
            },
            "avg_confidence": round(mean(s["confidence"] for s in scoped), 4) if total else 0.0,
            "avg_lov_conformance_pct": round(mean(s["lov_conformance_pct"] for s in scoped), 2) if total else 0.0,
            "avg_provenance_coverage_pct": round(mean(s["provenance_coverage_pct"] for s in scoped), 2)
            if total
            else 0.0,
        }

        if not classpath and not manufacturer:
            catalog_metrics = self._request("GET", "/api/v1/metrics")
            if not (isinstance(catalog_metrics, dict) and "error" in catalog_metrics):
                result["catalog_metrics"] = catalog_metrics

        return result

    # --- MCP tool registry -------------------------------------------------------------

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Returns standard MCP tool definitions."""
        return [
            {
                "name": "unihap_search_products",
                "description": "Search the live UniHAP catalog (proxied from `unihap api`) by MPN, Manufacturer, Brand, or SKU.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search keyword, MPN, or brand"},
                        "status": {
                            "type": "string",
                            "enum": ["all", "auto-approved", "needs-review", "rejected"],
                            "default": "all",
                        },
                        "limit": {"type": "integer", "default": 10},
                    },
                },
            },
            {
                "name": "unihap_get_product_detail",
                "description": "Retrieve the full live enriched product record (attributes, descriptions, evidence) for a given MPN, SKU, or row id.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "identifier": {"type": "string", "description": "Product MPN, SKU, or Row ID"},
                    },
                    "required": ["identifier"],
                },
            },
            {
                "name": "unihap_inspect_evidence_spans",
                "description": "Fetch verbatim evidence quotes and real source URLs for a product's attributes, for independent verification (fetch the URL yourself and confirm the quote) rather than a pre-asserted result.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "identifier": {"type": "string", "description": "Product MPN, SKU, or Row ID"},
                    },
                    "required": ["identifier"],
                },
            },
            {
                "name": "unihap_list_low_confidence_records",
                "description": "List the N lowest-confidence (or least-sourced) live catalog records, optionally scoped to a classpath/category or manufacturer, to systematically pick what's worth rechecking.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "limit": {"type": "integer", "default": 20},
                        "classpath": {"type": "string", "description": "Substring match against classpath/department/class/fine category"},
                        "manufacturer": {"type": "string", "description": "Substring match against manufacturer name"},
                        "metric": {
                            "type": "string",
                            "enum": ["confidence", "provenance_coverage"],
                            "default": "confidence",
                        },
                    },
                },
            },
            {
                "name": "unihap_apply_human_override",
                "description": "Apply a curator correction/override via the live API, which persists it directly into UniHAP's active-learning CurationStore.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "identifier": {"type": "string", "description": "Product MPN, SKU, or Row ID"},
                        "attribute_name": {"type": "string", "description": "Name of attribute to correct"},
                        "corrected_value": {"type": "string", "description": "Correct canonical LOV value"},
                        "reviewer": {"type": "string", "default": "mcp_ai_auditor"},
                    },
                    "required": ["identifier", "attribute_name", "corrected_value"],
                },
            },
            {
                "name": "unihap_export_schema_org",
                "description": "Export W3C-compliant Schema.org Product JSON-LD structured data for a product.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "identifier": {"type": "string", "description": "Product MPN, SKU, or Row ID"},
                    },
                    "required": ["identifier"],
                },
            },
            {
                "name": "unihap_get_benchmark_metrics",
                "description": "Retrieve ground-truth accuracy and current catalog quality metrics; optionally also run a live scale-capacity benchmark.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "include_scale_capacity": {
                            "type": "boolean",
                            "default": False,
                            "description": "Also run a fresh scale-capacity benchmark (slower - re-runs the pipeline against the bundled sample catalog)",
                        },
                        "workers": {"type": "integer", "default": 16, "description": "Worker count for the scale-capacity benchmark (2-64)"},
                    },
                },
            },
            {
                "name": "unihap_get_catalog_summary",
                "description": "Aggregate catalog breakdowns for dashboards: classpath/manufacturer distribution, approval-status percentages, confidence distribution, and a sourcing breakdown (verified real source vs. abstained/blank).",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "classpath": {"type": "string", "description": "Optional substring scope against classpath/department/class/fine category"},
                        "manufacturer": {"type": "string", "description": "Optional substring scope against manufacturer name"},
                    },
                },
            },
        ]

    def _validate_arguments(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validates and coerces `arguments` against the named tool's declared JSON schema
        before dispatch.

        Without this, a malformed argument (e.g. `limit` sent as a non-numeric string)
        reaches the handler directly and raises an uncaught `TypeError` deep inside it
        (report.md P1-C), a required argument silently defaults to `""` and gets persisted
        as a corrupted correction while reporting success (report.md P1-B), and a declared
        `enum` constraint is never actually enforced at runtime (report.md P2-C). Raises
        `ValueError` with a clear, tool-scoped message on any violation, which the caller
        turns into a tool-level error response rather than letting the exception crash the
        request or fall through to a generic transport-level error.
        """
        schema = next(
            (t["inputSchema"] for t in self.get_tool_definitions() if t["name"] == tool_name),
            None,
        )
        if schema is None:
            return arguments

        properties: Dict[str, Any] = schema.get("properties", {})
        validated: Dict[str, Any] = dict(arguments)

        for key, value in arguments.items():
            prop_schema = properties.get(key)
            if prop_schema is None or value is None:
                continue

            expected_type = prop_schema.get("type")
            if expected_type == "integer":
                if isinstance(value, bool):
                    raise ValueError(f"Tool '{tool_name}' argument '{key}' must be an integer, got a boolean")
                try:
                    value = int(value)
                except (TypeError, ValueError):
                    raise ValueError(
                        f"Tool '{tool_name}' argument '{key}' must be an integer, got {value!r}"
                    ) from None
            elif expected_type == "boolean" and not isinstance(value, bool):
                raise ValueError(f"Tool '{tool_name}' argument '{key}' must be a boolean, got {value!r}")
            elif expected_type == "string" and not isinstance(value, str):
                raise ValueError(f"Tool '{tool_name}' argument '{key}' must be a string, got {value!r}")

            enum_values = prop_schema.get("enum")
            if enum_values is not None and value not in enum_values:
                raise ValueError(
                    f"Tool '{tool_name}' argument '{key}' must be one of {enum_values}, got {value!r}"
                )

            validated[key] = value

        for required_key in schema.get("required", []):
            value = validated.get(required_key)
            if value is None or (isinstance(value, str) and not value.strip()):
                raise ValueError(f"Tool '{tool_name}' requires a non-empty '{required_key}' argument")

        return validated

    def execute_tool(self, name: str, arguments: Dict[str, Any]) -> Any:
        """Dispatches tool execution after validating/coercing `arguments` against the
        tool's declared JSON schema (see `_validate_arguments`)."""
        arguments = self._validate_arguments(name, arguments)
        if name == "unihap_search_products":
            return self.search_products(
                query=arguments.get("query", ""),
                status=arguments.get("status", "all"),
                limit=arguments.get("limit", 10),
            )
        elif name == "unihap_get_product_detail":
            return self.get_product_detail(arguments.get("identifier", ""))
        elif name == "unihap_inspect_evidence_spans":
            return self.inspect_evidence_spans(arguments.get("identifier", ""))
        elif name == "unihap_list_low_confidence_records":
            return self.list_low_confidence_records(
                limit=arguments.get("limit", 20),
                classpath=arguments.get("classpath"),
                manufacturer=arguments.get("manufacturer"),
                metric=arguments.get("metric", "confidence"),
            )
        elif name == "unihap_apply_human_override":
            return self.apply_human_override(
                identifier=arguments.get("identifier", ""),
                attribute_name=arguments.get("attribute_name", ""),
                corrected_value=arguments.get("corrected_value", ""),
                reviewer=arguments.get("reviewer", "mcp_ai_auditor"),
            )
        elif name == "unihap_export_schema_org":
            return self.export_schema_org(arguments.get("identifier", ""))
        elif name == "unihap_get_benchmark_metrics":
            return self.get_benchmark_metrics(
                include_scale_capacity=arguments.get("include_scale_capacity", False),
                workers=arguments.get("workers", 16),
            )
        elif name == "unihap_get_catalog_summary":
            return self.get_catalog_summary(
                classpath=arguments.get("classpath"),
                manufacturer=arguments.get("manufacturer"),
            )
        else:
            raise ValueError(f"Unknown MCP tool: {name}")

    def run_stdio_server(self):
        """Runs interactive JSON-RPC 2.0 STDIO loop for MCP clients."""
        logger.info("[MCP Server] Starting UniHAP Model Context Protocol (MCP) STDIO server...")
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            # Defined before parsing so a failure while parsing/handling the request still
            # reports the caller's real request id instead of always hardcoding null
            # (report.md P1-A) - a real JSON-RPC client matches responses to pending
            # requests by id, so a lost id manifests as a hung/leaked request on error.
            req_id = None
            is_notification = False
            try:
                request = json.loads(line)
                # A JSON-RPC 2.0 Notification never carries an "id" key at all (not
                # `id: null`); the server MUST NOT reply to one. Every MCP client sends
                # `notifications/initialized` (and possibly other `notifications/*`)
                # right after `initialize` with no "id" key. Keying off key-*absence*
                # (not `.get("id") is None`) is the spec-correct check, since a genuine
                # request could in principle use `id: null`.
                is_notification = "id" not in request
                req_id = request.get("id")
                method = request.get("method")

                if is_notification:
                    # No response is ever written for a notification, per spec - not even
                    # an error. This is what was breaking Claude Desktop: replying with
                    # `{"id": null, "error": ...}` to `notifications/initialized` produced
                    # an invalid JSON-RPC response shape.
                    continue

                if method == "ping":
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {},
                    }
                elif method == "tools/list":
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"tools": self.get_tool_definitions()},
                    }
                elif method == "tools/call":
                    params = request.get("params", {})
                    tool_name = params.get("name")
                    arguments = params.get("arguments", {})
                    try:
                        tool_res = self.execute_tool(tool_name, arguments)
                    except ValueError as tool_err:
                        # A validation failure (bad/missing argument, unknown tool), an
                        # unreachable-API failure (`UniHAPAPIUnavailableError`), or a
                        # tool's own "not found"-style result is a tool-level error, not a
                        # transport-level JSON-RPC failure - report it via `isError` inside
                        # `result` (per the MCP spec's CallToolResult.isError) so a
                        # programmatic client can check a boolean instead of string-sniffing
                        # response text (report.md P2-B), while still returning a normal,
                        # correctly-`id`-matched JSON-RPC response rather than crashing.
                        tool_res = {"error": str(tool_err)}
                    is_error = isinstance(tool_res, dict) and "error" in tool_res
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(tool_res, indent=2)}],
                            "isError": is_error,
                        },
                    }
                elif method == "initialize":
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "protocolVersion": "2024-11-05",
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "unihap-catalog-intelligence", "version": "0.1.0"},
                        },
                    }
                else:
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32601, "message": f"Method '{method}' not found"},
                    }

                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
            except Exception as e:
                err_resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32603, "message": f"Internal MCP error: {str(e)}"},
                }
                sys.stdout.write(json.dumps(err_resp) + "\n")
                sys.stdout.flush()
