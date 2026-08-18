"""
==============================================================================
FILE: tests/test_mcp_server.py
PURPOSE:
    Tests UniHAPMCPServer Model Context Protocol (MCP) tool registrations,
    product fuzzy search, evidence span inspection, curator human override,
    and Schema.org JSON-LD tool execution.
==============================================================================
"""

import io
import json
import sys
from pathlib import Path

import pytest

from unihap.mcp.server import UniHAPMCPServer


def _run_stdio_requests(server: UniHAPMCPServer, requests: list) -> list:
    """Feeds JSON-RPC request dicts to `run_stdio_server` via a redirected stdin/stdout
    and returns the parsed JSON-RPC responses, in order."""
    input_lines = "\n".join(json.dumps(r) for r in requests) + "\n"
    old_stdin, old_stdout = sys.stdin, sys.stdout
    sys.stdin = io.StringIO(input_lines)
    sys.stdout = io.StringIO()
    try:
        server.run_stdio_server()
        output = sys.stdout.getvalue()
    finally:
        sys.stdin, sys.stdout = old_stdin, old_stdout
    return [json.loads(line) for line in output.strip().splitlines() if line.strip()]


def test_mcp_server_tool_definitions():
    server = UniHAPMCPServer()
    tools = server.get_tool_definitions()

    tool_names = [t["name"] for t in tools]
    assert "unihap_search_products" in tool_names
    assert "unihap_get_product_detail" in tool_names
    assert "unihap_inspect_evidence_spans" in tool_names
    assert "unihap_apply_human_override" in tool_names
    assert "unihap_export_schema_org" in tool_names


def test_mcp_server_search_and_product_detail():
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    server = UniHAPMCPServer(catalog_file=input_csv)

    # Test tool search
    search_res = server.execute_tool("unihap_search_products", {"query": "PDSH4816AF", "limit": 5})
    assert len(search_res) >= 1
    assert "PDSH4816AF" in search_res[0]["mpn"]

    # Test tool detail
    detail_res = server.execute_tool("unihap_get_product_detail", {"identifier": "PDSH4816AF"})
    assert detail_res["mpn"] == "PDSH4816AF"
    # PDSH4816AF is a Rheem-manufactured dishwasher per the ground truth (report.md
    # P0-3); this used to assert "Frigidaire" only because MPN_BRAND_PREFIXES had that
    # entry wrong.
    assert detail_res["canonical_manufacturer"] == "Rheem Manufacturing"
    assert "invoice_caps" in detail_res["descriptions"]

    # Test tool evidence inspection
    evidence_res = server.execute_tool("unihap_inspect_evidence_spans", {"identifier": "PDSH4816AF"})
    assert evidence_res["audit_verification"] == "ZERO_HALLUCINATIONS_VERIFIED"
    assert len(evidence_res["evidence_citations"]) >= 1

    # Test tool Schema.org export
    schema_res = server.execute_tool("unihap_export_schema_org", {"identifier": "PDSH4816AF"})
    assert schema_res["@context"] == "https://schema.org/"
    assert schema_res["@type"] == "Product"
    assert schema_res["mpn"] == "PDSH4816AF"


def test_mcp_server_human_override_active_learning():
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    server = UniHAPMCPServer(catalog_file=input_csv)

    override_res = server.execute_tool(
        "unihap_apply_human_override",
        {
            "identifier": "PDSH4816AF",
            "attribute_name": "Sound Level",
            "corrected_value": "44 dBA",
            "reviewer": "claude_desktop_auditor",
        },
    )

    assert override_res["success"] is True
    assert override_res["mpn"] == "PDSH4816AF"
    assert override_res["corrected_attribute"] == "Sound Level"
    assert override_res["new_value"] == "44 dBA"
    assert override_res["persisted_active_learning"] is True


# --- P1-A / P2-B: JSON-RPC error responses must preserve the request id and set isError ----


def test_stdio_server_error_response_preserves_request_id(monkeypatch):
    """Regression test for report.md P1-A: any error path in run_stdio_server - not just
    tool-dispatch errors - must echo back the request's real id. Previously the outer
    except handler hardcoded `id: null`, so a real client could not correlate the error
    response with its pending request."""
    server = UniHAPMCPServer()

    def _boom():
        raise RuntimeError("simulated failure unrelated to tool dispatch")

    monkeypatch.setattr(server, "get_tool_definitions", _boom)

    [response] = _run_stdio_requests(server, [{"jsonrpc": "2.0", "id": 42, "method": "tools/list"}])

    assert response["id"] == 42
    assert "error" in response


def test_stdio_server_tool_errors_preserve_id_and_set_is_error_flag():
    """Regression test for report.md P1-A and P2-B: an unknown tool name, a missing
    required argument, and a wrong-typed argument must each come back as a normal
    JSON-RPC response (not a crash) that preserves the caller's id and marks
    `result.isError: true`, matching the MCP spec's CallToolResult.isError - not buried
    inside response text a programmatic client has to string-sniff."""
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    server = UniHAPMCPServer(catalog_file=input_csv)

    requests = [
        {
            "jsonrpc": "2.0",
            "id": "req-unknown-tool",
            "method": "tools/call",
            "params": {"name": "not_a_real_tool", "arguments": {}},
        },
        {
            "jsonrpc": "2.0",
            "id": "req-missing-args",
            "method": "tools/call",
            "params": {
                "name": "unihap_apply_human_override",
                "arguments": {"identifier": "PDSH4816AF", "attribute_name": "", "corrected_value": ""},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": "req-bad-type",
            "method": "tools/call",
            "params": {"name": "unihap_search_products", "arguments": {"limit": "not_an_int"}},
        },
    ]
    responses = _run_stdio_requests(server, requests)
    by_id = {r["id"]: r for r in responses}

    for req_id in ("req-unknown-tool", "req-missing-args", "req-bad-type"):
        resp = by_id[req_id]
        assert resp["id"] == req_id
        assert resp["result"]["isError"] is True
        content = json.loads(resp["result"]["content"][0]["text"])
        assert "error" in content


def test_stdio_server_valid_call_sets_is_error_false():
    """A successful tool call must explicitly report `isError: false`, not just omit the
    flag, so a client can rely on its presence."""
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    server = UniHAPMCPServer(catalog_file=input_csv)

    [response] = _run_stdio_requests(
        server,
        [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "unihap_search_products", "arguments": {"query": "PDSH4816AF", "limit": 5}},
            }
        ],
    )

    assert response["result"]["isError"] is False


# --- P1-B: required arguments must be validated before dispatch, not defaulted to "" -------


def test_apply_human_override_rejects_missing_required_arguments():
    """Regression test for report.md P1-B: `unihap_apply_human_override` previously let
    `execute_tool`'s `arguments.get(key, "")` default a missing/empty required argument to
    an empty string and proceeded to persist a corrupted `{"": ""}` correction while
    reporting success. Validation must now reject it before the handler ever runs."""
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    server = UniHAPMCPServer(catalog_file=input_csv)

    corrections_before = list(server.pipeline.curation_store.list_all_corrections())

    with pytest.raises(ValueError):
        server.execute_tool(
            "unihap_apply_human_override",
            {"identifier": "PDSH4816AF", "attribute_name": "", "corrected_value": ""},
        )

    corrections_after = list(server.pipeline.curation_store.list_all_corrections())
    assert corrections_after == corrections_before
    assert not any(c.get("corrections") == {"": ""} for c in corrections_after)


# --- P1-C / P2-C: runtime type-checking and enum validation against declared schemas -------


def test_search_products_rejects_non_integer_limit():
    """Regression test for report.md P1-C: a non-numeric `limit` previously reached
    `search_products` directly and raised an uncaught TypeError comparing `len(results)`
    to a string. It must now be rejected as a clean validation error before dispatch."""
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    server = UniHAPMCPServer(catalog_file=input_csv)

    with pytest.raises(ValueError):
        server.execute_tool("unihap_search_products", {"limit": "not_an_int"})


def test_search_products_coerces_numeric_string_limit():
    """A numeric string is a reasonable, coercible input for an integer-typed argument
    (e.g. an MCP client that only sends JSON strings) and should not be rejected."""
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    server = UniHAPMCPServer(catalog_file=input_csv)

    results = server.execute_tool("unihap_search_products", {"query": "", "limit": "2"})
    assert len(results) <= 2


def test_search_products_rejects_invalid_status_enum():
    """Regression test for report.md P2-C: `status`'s declared enum was never enforced at
    runtime - an invalid value silently zeroed out every search result instead of erroring."""
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    server = UniHAPMCPServer(catalog_file=input_csv)

    with pytest.raises(ValueError):
        server.execute_tool("unihap_search_products", {"status": "not-a-real-status"})


def test_search_products_accepts_valid_status_enum():
    input_csv = Path(__file__).parent.parent / "data" / "raw" / "unihack_sample_input.csv"
    server = UniHAPMCPServer(catalog_file=input_csv)

    results = server.execute_tool("unihap_search_products", {"status": "auto-approved", "limit": 3})
    assert isinstance(results, list)
