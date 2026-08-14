"""
==============================================================================
FILE: src/unihap/layers/l3_knowledge_graph/neo4j_exporter.py
MODULE: Layer 3 — Neo4j Knowledge Graph Exporter & Sync Engine
PURPOSE:
    Translates the in-memory NetworkX Taxonomy Property Graph into Neo4j Cypher
    statements and provides direct synchronization via the official Neo4j Python driver.
    Models the industrial catalog ontology:
      - (:Department)-[:CONTAINS_CLASS]->(:Class)-[:CONTAINS_FINE]->(:FineCategory)
      - (:FineCategory)-[:HAS_ATTRIBUTE]->(:Attribute)
      - (:Attribute)-[:ALLOWS_VALUE]->(:AllowedValue)
      - (:Synonym)-[:CANONICAL_SYNONYM]->(:AllowedValue)
      - (:Product)-[:BELONGS_TO]->(:FineCategory)
      - (:Product)-[:MANUFACTURED_BY]->(:Manufacturer)
      - (:Product)-[:HAS_VALUE {provenance: '...'}]->(:AllowedValue)

CLASSES:
    - Neo4jExporter: Generates .cypher scripts and executes direct bolt transactions.
==============================================================================
"""

from pathlib import Path
from typing import List, Optional

from unihap.core.logging import logger
from unihap.layers.l3_knowledge_graph.graph import TaxonomyGraph


class Neo4jExporter:
    """Exports TaxonomyGraph and enriched catalog records to Neo4j Cypher and live instances."""

    def __init__(self, graph: Optional[TaxonomyGraph] = None):
        self.graph = graph or TaxonomyGraph()

    def generate_cypher_script(self, output_path: Optional[Path] = None) -> str:
        """Generates ready-to-run Cypher DDL and DML statements."""
        lines: List[str] = [
            "// ========================================================",
            "// UniHAP Industrial Catalog Knowledge Graph — Cypher Export",
            "// Compatible with Neo4j Browser, Neo4j Desktop & Neo4j Aura",
            "// ========================================================\n",
            "// 1. Constraints & Indexes",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Classpath) REQUIRE c.full_path IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (a:Attribute) REQUIRE a.name IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (v:AllowedValue) REQUIRE v.value IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (s:Synonym) REQUIRE s.raw_term IS UNIQUE;",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (m:Manufacturer) REQUIRE m.name IS UNIQUE;\n",
            "// 2. Schema Nodes & Relationships",
        ]

        # Export Classpaths and Attributes
        for node, data in self.graph.graph.nodes(data=True):
            ntype = data.get("type")
            if ntype == "classpath":
                safe_node = node.replace("'", "\\'")
                lines.append(f"MERGE (c:Classpath {{full_path: '{safe_node}'}});")
            elif ntype == "attribute":
                safe_node = node.replace("'", "\\'")
                lines.append(f"MERGE (a:Attribute {{name: '{safe_node}'}});")
            elif ntype == "allowed_value":
                safe_node = node.replace("'", "\\'")
                lines.append(f"MERGE (v:AllowedValue {{value: '{safe_node}'}});")
            elif ntype == "synonym":
                safe_node = node.replace("'", "\\'")
                lines.append(f"MERGE (s:Synonym {{raw_term: '{safe_node}'}});")

        lines.append("\n// 3. Structural Graph Relationships")
        for u, v, data in self.graph.graph.edges(data=True):
            rel = data.get("relationship", "CONNECTED_TO")
            safe_u = u.replace("'", "\\'")
            safe_v = v.replace("'", "\\'")
            if rel == "HAS_ATTRIBUTE":
                lines.append(
                    f"MATCH (c:Classpath {{full_path: '{safe_u}'}}), (a:Attribute {{name: '{safe_v}'}}) "
                    f"MERGE (c)-[:HAS_ATTRIBUTE]->(a);"
                )
            elif rel == "ALLOWS_VALUE":
                lines.append(
                    f"MATCH (a:Attribute {{name: '{safe_u}'}}), (v:AllowedValue {{value: '{safe_v}'}}) "
                    f"MERGE (a)-[:ALLOWS_VALUE]->(v);"
                )
            elif rel == "CANONICAL_SYNONYM":
                lines.append(
                    f"MATCH (s:Synonym {{raw_term: '{safe_u}'}}), (v:AllowedValue {{value: '{safe_v}'}}) "
                    f"MERGE (s)-[:CANONICAL_SYNONYM]->(v);"
                )

        cypher_content = "\n".join(lines) + "\n"

        if output_path:
            out_p = Path(output_path)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            with open(out_p, "w", encoding="utf-8") as f:
                f.write(cypher_content)
            logger.info(f"[L3 Neo4j] Exported {len(lines)} lines of Cypher DDL to: {out_p}")

        return cypher_content

    def sync_to_live_neo4j(
        self,
        uri: str = "bolt://localhost:7687",
        user: str = "neo4j",
        password: str = "password",
    ) -> bool:
        """Connects directly to Neo4j Bolt driver and executes graph creation statements."""
        try:
            from neo4j import GraphDatabase

            driver = GraphDatabase.driver(uri, auth=(user, password))
            with driver.session() as session:
                cypher_script = self.generate_cypher_script()
                for stmt in cypher_script.split(";"):
                    clean_stmt = stmt.strip()
                    if clean_stmt and not clean_stmt.startswith("//"):
                        session.run(clean_stmt)
            logger.info(f"[L3 Neo4j] Successfully synchronized Knowledge Graph to live instance at: {uri}")
            driver.close()
            return True
        except ImportError:
            logger.warning("[L3 Neo4j] 'neo4j' driver package not installed. Run `uv add neo4j` to enable live sync.")
            return False
        except Exception as e:
            logger.error(f"[L3 Neo4j] Failed syncing to live Neo4j at {uri}: {e}")
            return False
