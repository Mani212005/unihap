"""
==============================================================================
FILE: tests/test_mcp_server.py
PURPOSE:
    Tests UniHAPMCPServer Model Context Protocol (MCP) tool registrations,
    product fuzzy search, evidence span inspection, curator human override,
    and Schema.org JSON-LD tool execution.
==============================================================================
"""

from pathlib import Path

from unihap.mcp.server import UniHAPMCPServer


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
