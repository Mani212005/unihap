"""
==============================================================================
FILE: tests/test_neo4j_exporter.py
PURPOSE:
    Tests Layer 3 Neo4jExporter Cypher DDL/DML script generation and graph
    schema translation.
==============================================================================
"""

import re
import tempfile
from pathlib import Path

from unihap.layers.l3_knowledge_graph.graph import TaxonomyGraph
from unihap.layers.l3_knowledge_graph.neo4j_exporter import Neo4jExporter


def test_neo4j_cypher_export():
    graph = TaxonomyGraph()
    exporter = Neo4jExporter(graph=graph)

    with tempfile.NamedTemporaryFile(suffix=".cypher", delete=False) as tmp:
        cypher_path = Path(tmp.name)

    script = exporter.generate_cypher_script(output_path=cypher_path)

    assert "CREATE CONSTRAINT" in script
    assert "MERGE (c:Classpath" in script
    assert "MERGE (a:Attribute" in script
    assert "[:HAS_ATTRIBUTE]" in script
    assert "[:ALLOWS_VALUE]" in script
    assert "[:CANONICAL_SYNONYM]" in script

    # Clean up
    cypher_path.unlink(missing_ok=True)


# --- P0-B regression: Cypher injection via incomplete quote-only escaping -------------------
#
# report.md P0-B: `node.replace("'", "\\'")` only escaped a bare quote, so a value ending in
# a backslash right before the quote (e.g. "A\' }) MERGE (x:PWNED {p:1}) //") could absorb the
# escaping backslash and break out of the intended string literal, letting attacker-controlled
# Cypher execute. Live-confirmed against a real Neo4j 5 instance during the audit.

_INJECTION_PAYLOAD = "A\\' }) MERGE (x:PWNED {p:1}) //"


def _cypher_unescape(escaped: str) -> str:
    """Mirrors Cypher's own backslash-escape parsing (each \\X -> X, left to right) so a test
    can confirm a round trip without needing a live Neo4j instance."""
    return re.sub(r"\\(.)", r"\1", escaped)


def test_escape_cypher_string_neutralizes_backslash_before_quote():
    """Backslashes must be escaped before quotes, or a trailing backslash in the raw value
    absorbs the quote's escaping backslash and breaks out of the string literal early."""
    escaped = Neo4jExporter._escape_cypher_string(_INJECTION_PAYLOAD)

    # The naive fix (escaping only the quote) would leave the payload's own backslash
    # immediately before the escaped quote, which is exactly the vulnerable shape.
    naive_escape = _INJECTION_PAYLOAD.replace("'", "\\'")
    assert escaped != naive_escape

    # Cypher's own backslash-escape parsing must round-trip back to the original raw value,
    # proving no unescaped quote survives inside the literal to end it early.
    assert _cypher_unescape(escaped) == _INJECTION_PAYLOAD


def test_generate_cypher_script_escapes_injection_payload_in_allowed_value():
    """A malicious AllowedValue node must not be able to close its string literal and splice
    a second, attacker-controlled statement into the generated script."""
    graph = TaxonomyGraph()
    graph.graph.add_node(_INJECTION_PAYLOAD, type="allowed_value")
    exporter = Neo4jExporter(graph=graph)

    script = exporter.generate_cypher_script()

    # The correctly-escaped form (backslashes doubled before the quote is escaped) must be
    # present verbatim - this is what the fixed `_escape_cypher_string` produces for this
    # payload, and what a real Cypher parser would round-trip back to the raw value.
    expected_escaped = Neo4jExporter._escape_cypher_string(_INJECTION_PAYLOAD)
    assert f"MERGE (v:AllowedValue {{value: '{expected_escaped}'}});" in script

    # The vulnerable, naively-escaped form (quote-only escaping) must NOT appear - that shape
    # is exactly what let the payload's own backslash absorb the quote's escape and break out,
    # closing the string literal right after "A" and leaving the rest as live Cypher text
    # instead of inert string content.
    naive_escaped = _INJECTION_PAYLOAD.replace("'", "\\'")
    assert f"MERGE (v:AllowedValue {{value: '{naive_escaped}'}});" not in script


def test_live_sync_queries_are_parameterized_not_string_interpolated():
    """sync_to_live_neo4j must pass raw graph values as driver-level query parameters, never
    splice them into the Cypher query text itself - this is what actually closes the
    injection class (the escaped-text path above is a defense-in-depth belt, not the whole fix)."""
    graph = TaxonomyGraph()
    graph.graph.add_node(_INJECTION_PAYLOAD, type="allowed_value")
    exporter = Neo4jExporter(graph=graph)

    node_queries = list(exporter._iter_node_queries())
    edge_queries = list(exporter._iter_edge_queries())
    assert node_queries and edge_queries

    for query, params in node_queries + edge_queries:
        # The raw payload must never appear in the query text itself...
        assert _INJECTION_PAYLOAD not in query
        # ...every query must use a $-prefixed placeholder instead of inline values...
        assert "$" in query
        # ...and no query may be built via string interpolation containing the value's quote.
        assert "'" not in query

    # ...and the payload must actually be present as a bound parameter value somewhere,
    # proving it still gets written, just safely.
    assert any(_INJECTION_PAYLOAD in params.values() for _, params in node_queries)
