"""
==============================================================================
FILE: tests/test_neo4j_exporter.py
PURPOSE:
    Tests Layer 3 Neo4jExporter Cypher DDL/DML script generation and graph
    schema translation.
==============================================================================
"""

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
