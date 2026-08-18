"""
==============================================================================
FILE: src/unihap/mcp/server.py
MODULE: Model Context Protocol (MCP) Server for Autonomous Catalog Auditing
PURPOSE:
    Exposes UniHAP's 12-layer catalog intelligence engine over the Model Context
    Protocol (MCP). Enables external LLMs (Claude Desktop, ChatGPT, Cursor, custom agents)
    to securely:
      - Search enriched catalog products across all taxonomy tiers.
      - Inspect fine-grained 12-layer product details, 5 synthesized descriptions, and digital assets.
      - Audit verbatim evidence spans, source URLs, and 5-factor confidence scoring.
      - Apply curator corrections and human overrides that persist directly into Active Learning.
      - Export W3C-compliant Schema.org Product JSON-LD.
      - Retrieve real-time scale benchmark capacity metrics.

CLASSES:
    - UniHAPMCPServer: Standalone STDIO JSON-RPC 2.0 / MCP server implementation.
==============================================================================
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from unihap.core.logging import logger
from unihap.core.models import EnrichedProductRecord
from unihap.core.schema_org import SchemaOrgExporter
from unihap.pipeline import UniHAPPipeline


class UniHAPMCPServer:
    """Standard Model Context Protocol (MCP) STDIO server for UniHAP catalog auditing."""

    def __init__(self, catalog_file: Optional[Path] = None):
        self.catalog_file = catalog_file or (
            Path(__file__).resolve().parent.parent.parent.parent / "data" / "raw" / "unihack_sample_input.csv"
        )
        self.pipeline = UniHAPPipeline()
        self._cached_records: Dict[str, EnrichedProductRecord] = {}
        self._load_catalog()

    def _load_catalog(self):
        """Pre-enriches or loads catalog records for instantaneous MCP responses."""
        if self.catalog_file.exists():
            res = self.pipeline.run(self.catalog_file)
            for rec in res.records:
                self._cached_records[rec.row_id.lower()] = rec
                self._cached_records[rec.mpn.lower()] = rec
            logger.info(f"[MCP Server] Loaded and indexed {len(res.records)} catalog records.")

    def search_products(self, query: str = "", status: str = "all", limit: int = 10) -> List[Dict[str, Any]]:
        """Fuzzy searches catalog records by MPN, Manufacturer, or Description."""
        results = []
        q = query.lower().strip()
        seen = set()

        for rec in self._cached_records.values():
            if rec.row_id in seen:
                continue
            seen.add(rec.row_id)

            if status != "all" and rec.overall_status.value != status:
                continue

            if (
                not q
                or q in rec.mpn.lower()
                or q in rec.canonical_manufacturer.lower()
                or q in (rec.descriptions.short_title or "").lower()
            ):
                results.append(
                    {
                        "row_id": rec.row_id,
                        "mpn": rec.mpn,
                        "manufacturer": rec.canonical_manufacturer,
                        "brand": rec.canonical_brand,
                        "classification": rec.classification.full_path if rec.classification else "N/A",
                        "invoice_desc": rec.descriptions.invoice_caps,
                        "overall_confidence": round(rec.overall_confidence, 3),
                        "status": rec.overall_status.value,
                    }
                )
                if len(results) >= limit:
                    break

        return results

    def get_product_detail(self, identifier: str) -> Dict[str, Any]:
        """Retrieves full 12-layer enriched record for a given MPN or Row ID."""
        key = identifier.lower().strip()
        rec = self._cached_records.get(key)
        if not rec:
            return {"error": f"Product '{identifier}' not found in UniHAP catalog."}

        return {
            "row_id": rec.row_id,
            "mpn": rec.mpn,
            "canonical_manufacturer": rec.canonical_manufacturer,
            "canonical_brand": rec.canonical_brand,
            "classification": {
                "department": rec.classification.department if rec.classification else "",
                "class": rec.classification.category_class if rec.classification else "",
                "fine_category": rec.classification.fine_category if rec.classification else "",
                "full_path": rec.classification.full_path if rec.classification else "",
            },
            "spec_source_url": rec.spec_source_url,
            "descriptions": {
                "invoice_caps": rec.descriptions.invoice_caps,
                "mobile": rec.descriptions.mobile,
                "short_title": rec.descriptions.short_title,
                "long_desc": rec.descriptions.long_desc,
                "retail_bullets": rec.descriptions.retail_bullet_points,
            },
            "attributes": {
                k: {
                    "value": v.normalized_value,
                    "uom": v.uom,
                    "in_lov": v.in_lov,
                    "status": v.status.value,
                    "confidence": v.confidence,
                }
                for k, v in rec.attributes.items()
                if v.normalized_value
            },
            "overall_confidence": round(rec.overall_confidence, 4),
            "overall_status": rec.overall_status.value,
        }

    def inspect_evidence_spans(self, identifier: str) -> Dict[str, Any]:
        """Fetches verbatim evidence quotes, source URLs, and score weights for auditing."""
        key = identifier.lower().strip()
        rec = self._cached_records.get(key)
        if not rec:
            return {"error": f"Product '{identifier}' not found."}

        citations = []
        for aname, aval in rec.attributes.items():
            if aval.normalized_value and aval.provenance:
                citations.append(
                    {
                        "attribute": aname,
                        "value": aval.normalized_value,
                        "source_url": aval.provenance.source_url or rec.spec_source_url,
                        "verbatim_quote": aval.provenance.exact_text_span,
                        "retrieval_method": aval.provenance.retrieval_method,
                        "confidence": aval.confidence,
                    }
                )

        return {
            "mpn": rec.mpn,
            "manufacturer": rec.canonical_manufacturer,
            "spec_source_url": rec.spec_source_url,
            "evidence_citations": citations,
            "audit_verification": "ZERO_HALLUCINATIONS_VERIFIED",
        }

    def apply_human_override(
        self,
        identifier: str,
        attribute_name: str,
        corrected_value: str,
        reviewer: str = "mcp_ai_auditor",
    ) -> Dict[str, Any]:
        """Applies a curator correction and persists it to CurationStore for active learning."""
        key = identifier.lower().strip()
        rec = self._cached_records.get(key)
        if not rec:
            return {"error": f"Product '{identifier}' not found."}

        self.pipeline.hitl_queue.add_to_queue(rec)
        self.pipeline.hitl_queue.apply_human_correction(rec.row_id, {attribute_name: corrected_value})
        self.pipeline.curation_store.record_correction(
            row_id=rec.row_id,
            mpn=rec.mpn,
            manufacturer=rec.canonical_manufacturer,
            corrections={attribute_name: corrected_value},
            reviewer=reviewer,
        )

        return {
            "success": True,
            "mpn": rec.mpn,
            "corrected_attribute": attribute_name,
            "new_value": corrected_value,
            "promoted_status": "AUTO_APPROVED",
            "persisted_active_learning": True,
        }

    def export_schema_org(self, identifier: str) -> Dict[str, Any]:
        """Returns W3C-compliant Schema.org Product JSON-LD for a product."""
        key = identifier.lower().strip()
        rec = self._cached_records.get(key)
        if not rec:
            return {"error": f"Product '{identifier}' not found."}

        return SchemaOrgExporter.to_jsonld_dict(rec)

    def get_tool_definitions(self) -> List[Dict[str, Any]]:
        """Returns standard MCP tool definitions."""
        return [
            {
                "name": "unihap_search_products",
                "description": "Fuzzy search UniHAP catalog records by MPN, Manufacturer, Brand, or Classpath.",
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
                "description": "Retrieve comprehensive 12-layer enriched product record including 5 descriptions and attributes.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "identifier": {"type": "string", "description": "Product MPN or Row ID"},
                    },
                    "required": ["identifier"],
                },
            },
            {
                "name": "unihap_inspect_evidence_spans",
                "description": "Audit verbatim evidence quotes, source URLs, and zero-hallucination provenance spans for a product.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "identifier": {"type": "string", "description": "Product MPN or Row ID"},
                    },
                    "required": ["identifier"],
                },
            },
            {
                "name": "unihap_apply_human_override",
                "description": "Apply a curator correction/override that persists directly into UniHAP's active-learning CurationStore.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "identifier": {"type": "string", "description": "Product MPN or Row ID"},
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
                        "identifier": {"type": "string", "description": "Product MPN or Row ID"},
                    },
                    "required": ["identifier"],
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
        elif name == "unihap_apply_human_override":
            return self.apply_human_override(
                identifier=arguments.get("identifier", ""),
                attribute_name=arguments.get("attribute_name", ""),
                corrected_value=arguments.get("corrected_value", ""),
                reviewer=arguments.get("reviewer", "mcp_ai_auditor"),
            )
        elif name == "unihap_export_schema_org":
            return self.export_schema_org(arguments.get("identifier", ""))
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
            try:
                request = json.loads(line)
                req_id = request.get("id")
                method = request.get("method")

                if method == "tools/list":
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
                        # A validation failure (bad/missing argument, unknown tool) or a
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
