"""
==============================================================================
FILE: tests/test_mcp_server.py
PURPOSE:
    Tests UniHAPMCPServer as a pure HTTP proxy over a real `unihap api` FastAPI app
    (via the `client` fixture from `conftest.py`, an in-process ASGI TestClient bound
    to the real 4-record sample catalog) - never a second, disconnected pipeline run.
    Confirms every tool returns data sourced from that same live app state, that the
    API-not-running case fails with a clear error instead of crashing, and that the
    existing JSON-RPC STDIO behavior (id preservation, isError) still holds.
==============================================================================
"""

import io
import json
import sys

import httpx
import pytest

from unihap.mcp.server import UniHAPAPIUnavailableError, UniHAPMCPServer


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


@pytest.fixture
def mcp_server(client):
    """An `UniHAPMCPServer` proxying to the real in-process API app the `client`
    fixture builds (real pipeline, real 4-record sample catalog, fully processed)."""
    return UniHAPMCPServer(api_base_url="http://testserver", client=client)


def test_mcp_server_tool_definitions():
    server = UniHAPMCPServer()
    tool_names = {t["name"] for t in server.get_tool_definitions()}

    assert tool_names == {
        "unihap_search_products",
        "unihap_get_product_detail",
        "unihap_inspect_evidence_spans",
        "unihap_list_low_confidence_records",
        "unihap_apply_human_override",
        "unihap_export_schema_org",
        "unihap_get_benchmark_metrics",
        "unihap_get_catalog_summary",
    }


# --- Proxy behavior: every tool must reflect the real live API's data, not a second --------
# --- independently-computed result. -------------------------------------------------------


def test_search_and_product_detail_proxy_live_api_data(client, mcp_server):
    live_page = client.get("/api/v1/products", params={"limit": 10}).json()
    assert live_page["items"], "sample catalog fixture produced no products"
    live_item = live_page["items"][0]

    search_res = mcp_server.execute_tool("unihap_search_products", {"query": live_item["mpn"], "limit": 5})
    assert any(r["mpn"] == live_item["mpn"] for r in search_res)
    matched = next(r for r in search_res if r["mpn"] == live_item["mpn"])
    assert matched["confidence"] == round(live_item["confidence"], 3)
    assert matched["status"] == live_item["status"]

    live_detail = client.get(f"/api/v1/products/{live_item['id']}").json()
    detail_res = mcp_server.execute_tool("unihap_get_product_detail", {"identifier": live_item["id"]})
    assert detail_res["mpn"] == live_detail["mpn"]
    assert detail_res["manufacturer"] == live_detail["manufacturer"]
    assert detail_res["attributes"] == live_detail["attributes"]


def test_get_product_detail_resolves_identifier_by_mpn_not_only_row_id(client, mcp_server):
    live_item = client.get("/api/v1/products", params={"limit": 1}).json()["items"][0]

    detail_res = mcp_server.execute_tool("unihap_get_product_detail", {"identifier": live_item["mpn"]})

    assert "error" not in detail_res
    assert detail_res["sku"] == live_item["id"]
    assert detail_res["mpn"] == live_item["mpn"]


def test_get_product_detail_unknown_identifier_returns_not_found_error(mcp_server):
    result = mcp_server.execute_tool("unihap_get_product_detail", {"identifier": "totally-not-a-real-product"})
    assert "error" in result


def test_inspect_evidence_spans_returns_real_urls_with_no_fabricated_verification_claim(client, mcp_server):
    live_item = client.get("/api/v1/products", params={"limit": 1}).json()["items"][0]
    live_detail = client.get(f"/api/v1/products/{live_item['id']}").json()

    evidence_res = mcp_server.execute_tool("unihap_inspect_evidence_spans", {"identifier": live_item["id"]})

    live_citations = [a for a in live_detail["attributes"] if a["normalized_value"] and a["evidence"]]
    assert len(evidence_res["evidence_citations"]) == len(live_citations)
    for citation, attr in zip(evidence_res["evidence_citations"], live_citations):
        assert citation["source_url"] == attr["evidence"]["source_url"]
        assert citation["verbatim_quote"] == attr["evidence"]["exact_text_span"]

    # The old tool used to assert a hardcoded "ZERO_HALLUCINATIONS_VERIFIED" claim without
    # actually re-checking anything - the point of this tool is that the MCP *caller* does
    # that verification itself, so the server must not pre-assert the result.
    assert "audit_verification" not in evidence_res
    assert "verification_note" in evidence_res


def test_apply_human_override_persists_via_live_api(client, mcp_server):
    live_item = client.get("/api/v1/products", params={"limit": 1}).json()["items"][0]
    live_detail = client.get(f"/api/v1/products/{live_item['id']}").json()
    attribute_name = next(a["name"] for a in live_detail["attributes"])

    override_res = mcp_server.execute_tool(
        "unihap_apply_human_override",
        {
            "identifier": live_item["mpn"],
            "attribute_name": attribute_name,
            "corrected_value": "MCP Test Override Value",
            "reviewer": "claude_desktop_auditor",
        },
    )

    assert override_res["success"] is True
    assert override_res["corrected_attribute"] == attribute_name
    assert override_res["new_value"] == "MCP Test Override Value"
    # Real post-correction status from the API, not a hardcoded "AUTO_APPROVED" fabrication.
    assert "updated_status" in override_res

    refreshed = client.get(f"/api/v1/products/{live_item['id']}").json()
    corrected = next(a for a in refreshed["attributes"] if a["name"] == attribute_name)
    assert corrected["normalized_value"] == "MCP Test Override Value"
    assert refreshed["status"] == override_res["updated_status"]


def test_apply_human_override_unknown_attribute_returns_error_not_crash(client, mcp_server):
    live_item = client.get("/api/v1/products", params={"limit": 1}).json()["items"][0]

    result = mcp_server.execute_tool(
        "unihap_apply_human_override",
        {
            "identifier": live_item["id"],
            "attribute_name": "Not A Real Attribute",
            "corrected_value": "x",
        },
    )
    assert "error" in result


def test_export_schema_org_matches_live_batch_export(client, mcp_server):
    live_item = client.get("/api/v1/products", params={"limit": 1}).json()["items"][0]
    batch = client.get("/api/v1/settings/schema-org/export").json()
    expected = next(e for e in batch["@graph"] if e["sku"] == live_item["id"])

    result = mcp_server.execute_tool("unihap_export_schema_org", {"identifier": live_item["mpn"]})

    assert result["mpn"] == expected["mpn"]
    assert result["@type"] == "Product"
    assert result["sku"] == live_item["id"]


def test_get_benchmark_metrics_default_skips_slow_scale_capacity_run(mcp_server):
    result = mcp_server.execute_tool("unihap_get_benchmark_metrics", {})

    assert "ground_truth_accuracy" in result
    assert "current_catalog_metrics" in result
    assert result["current_catalog_metrics"]["total_products"] == 4
    assert "scale_capacity" not in result


def test_get_benchmark_metrics_scale_capacity_is_opt_in_and_proxies_correctly():
    """The real scale-capacity benchmark re-runs the pipeline against the bundled
    ~1,000-row sample with live network calls - far too slow/expensive to actually
    execute in this test. A mock transport verifies the tool proxies to the right
    endpoint with the right body instead."""
    seen_paths = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append((request.method, request.url.path))
        if request.url.path == "/api/v1/benchmark/ground-truth":
            return httpx.Response(200, json={"ground_truth_total_rows": 2, "matched_evaluated_rows": 2})
        if request.url.path == "/api/v1/metrics":
            return httpx.Response(200, json={"total_products": 4})
        if request.url.path == "/api/v1/settings/scale-benchmark":
            assert json.loads(request.content)["workers"] == 8
            return httpx.Response(200, json={"meets_10x_goal": True, "records_processed": 1000})
        raise AssertionError(f"unexpected request to {request.url.path}")

    client = httpx.Client(transport=httpx.MockTransport(_handler), base_url="http://testserver")
    server = UniHAPMCPServer(api_base_url="http://testserver", client=client)

    result = server.execute_tool(
        "unihap_get_benchmark_metrics", {"include_scale_capacity": True, "workers": 8}
    )

    assert result["scale_capacity"]["meets_10x_goal"] is True
    assert ("POST", "/api/v1/settings/scale-benchmark") in seen_paths


def test_list_low_confidence_records_sorted_ascending_by_confidence(client, mcp_server):
    live_items = client.get("/api/v1/products", params={"limit": 10}).json()["items"]

    result = mcp_server.execute_tool("unihap_list_low_confidence_records", {"limit": 2})

    assert result["matched_records"] == len(live_items)
    assert len(result["records"]) == 2
    confidences = [r["confidence"] for r in result["records"]]
    assert confidences == sorted(confidences)
    assert confidences[0] == round(min(item["confidence"] for item in live_items), 3)


def test_list_low_confidence_records_scoped_to_unmatched_manufacturer_is_empty(mcp_server):
    result = mcp_server.execute_tool(
        "unihap_list_low_confidence_records", {"manufacturer": "Definitely Not A Real Manufacturer Co"}
    )
    assert result["matched_records"] == 0
    assert result["records"] == []


def test_get_catalog_summary_whole_catalog_reuses_metrics_and_computes_sourcing(client, mcp_server):
    live_items = client.get("/api/v1/products", params={"limit": 10}).json()["items"]
    live_metrics = client.get("/api/v1/metrics").json()

    result = mcp_server.execute_tool("unihap_get_catalog_summary", {})

    assert result["total_records"] == len(live_items)
    assert result["catalog_metrics"] == live_metrics
    expected_sourced = sum(1 for item in live_items if item.get("spec_source_url"))
    assert result["sourcing_breakdown"]["verified_source_count"] == expected_sourced
    assert result["sourcing_breakdown"]["abstained_or_blank_count"] == len(live_items) - expected_sourced
    assert sum(v["count"] for v in result["status_breakdown"].values()) == len(live_items)
    assert sum(result["classpath_distribution"].values()) == len(live_items)
    assert sum(result["manufacturer_distribution"].values()) == len(live_items)


def test_get_catalog_summary_scoped_by_manufacturer_excludes_metrics_reuse(client, mcp_server):
    live_items = client.get("/api/v1/products", params={"limit": 10}).json()["items"]
    target_manufacturer = live_items[0]["manufacturer"]
    expected_count = sum(1 for item in live_items if item["manufacturer"] == target_manufacturer)

    result = mcp_server.execute_tool("unihap_get_catalog_summary", {"manufacturer": target_manufacturer})

    assert result["total_records"] == expected_count
    assert "catalog_metrics" not in result


# --- API-not-running: must fail clearly, not crash or fall back to fabricated data ---------


def test_api_not_running_raises_actionable_error_not_a_crash():
    server = UniHAPMCPServer(api_base_url="http://127.0.0.1:58234", timeout=2.0)

    with pytest.raises(UniHAPAPIUnavailableError, match="unihap api"):
        server.execute_tool("unihap_search_products", {"query": "", "limit": 5})


def test_stdio_server_reports_api_not_running_as_tool_error_not_crash():
    server = UniHAPMCPServer(api_base_url="http://127.0.0.1:58234", timeout=2.0)

    [response] = _run_stdio_requests(
        server,
        [
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "unihap_search_products", "arguments": {"limit": 5}},
            }
        ],
    )

    assert response["id"] == 7
    assert response["result"]["isError"] is True
    content = json.loads(response["result"]["content"][0]["text"])
    assert "unihap api" in content["error"].lower()


# --- P1-A / P2-B: JSON-RPC error responses must preserve the request id and set isError ----


def test_stdio_server_error_response_preserves_request_id(monkeypatch, mcp_server):
    """Regression test for report.md P1-A: any error path in run_stdio_server - not just
    tool-dispatch errors - must echo back the request's real id."""

    def _boom():
        raise RuntimeError("simulated failure unrelated to tool dispatch")

    monkeypatch.setattr(mcp_server, "get_tool_definitions", _boom)

    [response] = _run_stdio_requests(mcp_server, [{"jsonrpc": "2.0", "id": 42, "method": "tools/list"}])

    assert response["id"] == 42
    assert "error" in response


def test_stdio_server_tool_errors_preserve_id_and_set_is_error_flag(client, mcp_server):
    """Regression test for report.md P1-A and P2-B: an unknown tool name, a missing
    required argument, and a wrong-typed argument must each come back as a normal
    JSON-RPC response (not a crash) that preserves the caller's id and marks
    `result.isError: true`."""
    live_item = client.get("/api/v1/products", params={"limit": 1}).json()["items"][0]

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
                "arguments": {"identifier": live_item["id"], "attribute_name": "", "corrected_value": ""},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": "req-bad-type",
            "method": "tools/call",
            "params": {"name": "unihap_search_products", "arguments": {"limit": "not_an_int"}},
        },
    ]
    responses = _run_stdio_requests(mcp_server, requests)
    by_id = {r["id"]: r for r in responses}

    for req_id in ("req-unknown-tool", "req-missing-args", "req-bad-type"):
        resp = by_id[req_id]
        assert resp["id"] == req_id
        assert resp["result"]["isError"] is True
        content = json.loads(resp["result"]["content"][0]["text"])
        assert "error" in content


def test_stdio_server_valid_call_sets_is_error_false(mcp_server):
    """A successful tool call must explicitly report `isError: false`, not just omit the
    flag, so a client can rely on its presence."""
    [response] = _run_stdio_requests(
        mcp_server,
        [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "unihap_search_products", "arguments": {"query": "", "limit": 5}},
            }
        ],
    )

    assert response["result"]["isError"] is False


# --- Notification handling: a JSON-RPC Notification has no "id" key at all and must -------
# --- never receive a response (this was the Claude Desktop connection crash). -------------


def test_stdio_server_notification_produces_no_response():
    """Regression test: `notifications/initialized` (sent by every real MCP client right
    after `initialize`, with no "id" key at all) used to fall through to the generic
    "method not found" branch and get `{"id": null, "error": ...}` written back - an
    invalid JSON-RPC response shape (id must be a string/number in any response) that
    broke Claude Desktop's client-side validator. A notification must produce zero
    response lines, per the JSON-RPC 2.0 spec."""
    server = UniHAPMCPServer()

    responses = _run_stdio_requests(
        server, [{"jsonrpc": "2.0", "method": "notifications/initialized"}]
    )

    assert responses == []


def test_stdio_server_notification_with_unrecognized_method_still_produces_no_response():
    """Any `notifications/*` method (not just `notifications/initialized`) must be
    silently swallowed - the id-key-absence check, not the method name, is what makes
    something a notification."""
    server = UniHAPMCPServer()

    responses = _run_stdio_requests(
        server, [{"jsonrpc": "2.0", "method": "notifications/cancelled"}]
    )

    assert responses == []


def test_stdio_server_notification_and_request_mixed_only_request_gets_a_response():
    server = UniHAPMCPServer()

    responses = _run_stdio_requests(
        server,
        [
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        ],
    )

    [response] = responses
    assert response["id"] == 1
    assert "result" in response


def test_stdio_server_ping_returns_well_formed_empty_result():
    """`ping` is a standard MCP request (it DOES carry an id and expects a reply) - it
    must not fall into the generic "method not found" error branch."""
    server = UniHAPMCPServer()

    [response] = _run_stdio_requests(server, [{"jsonrpc": "2.0", "id": 7, "method": "ping"}])

    assert response == {"jsonrpc": "2.0", "id": 7, "result": {}}


# --- P1-B: required arguments must be validated before dispatch, not defaulted to "" -------


def test_apply_human_override_rejects_missing_required_arguments_without_any_http_call():
    """Regression test for report.md P1-B: a missing/empty required argument must be
    rejected before dispatch - and, now that the server is a pure HTTP proxy, that
    means no request should reach the API at all."""

    def _handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no HTTP call should be made when required arguments are missing")

    client = httpx.Client(transport=httpx.MockTransport(_handler), base_url="http://testserver")
    server = UniHAPMCPServer(api_base_url="http://testserver", client=client)

    with pytest.raises(ValueError):
        server.execute_tool(
            "unihap_apply_human_override",
            {"identifier": "SKU_001", "attribute_name": "", "corrected_value": ""},
        )


# --- P1-C / P2-C: runtime type-checking and enum validation against declared schemas -------


def test_search_products_rejects_non_integer_limit():
    """Regression test for report.md P1-C: a non-numeric `limit` must be rejected as a
    clean validation error before dispatch (before any HTTP call is made)."""
    server = UniHAPMCPServer()

    with pytest.raises(ValueError):
        server.execute_tool("unihap_search_products", {"limit": "not_an_int"})


def test_search_products_coerces_numeric_string_limit(mcp_server):
    """A numeric string is a reasonable, coercible input for an integer-typed argument
    (e.g. an MCP client that only sends JSON strings) and should not be rejected."""
    results = mcp_server.execute_tool("unihap_search_products", {"query": "", "limit": "2"})
    assert len(results) <= 2


def test_search_products_rejects_invalid_status_enum():
    """Regression test for report.md P2-C: `status`'s declared enum was never enforced at
    runtime - an invalid value must now be a clean validation error."""
    server = UniHAPMCPServer()

    with pytest.raises(ValueError):
        server.execute_tool("unihap_search_products", {"status": "not-a-real-status"})


def test_search_products_accepts_valid_status_enum(mcp_server):
    results = mcp_server.execute_tool("unihap_search_products", {"status": "auto-approved", "limit": 3})
    assert isinstance(results, list)
