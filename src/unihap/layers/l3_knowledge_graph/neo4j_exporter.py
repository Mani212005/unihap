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

CONSTRAINT_STATEMENTS: List[str] = [
    "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Classpath) REQUIRE c.full_path IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (a:Attribute) REQUIRE a.name IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (v:AllowedValue) REQUIRE v.value IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (s:Synonym) REQUIRE s.raw_term IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (m:Manufacturer) REQUIRE m.name IS UNIQUE",
]

# Maps a node "type" tag to the (Cypher variable letter, label, property key) used for that
# node kind in the generated script. The variable letter is only used in the human-readable
# .cypher text output (each MERGE is its own statement, so reuse across statements is safe).
_NODE_TYPE_TO_LABEL_PROP = {
    "classpath": ("c", "Classpath", "full_path"),
    "attribute": ("a", "Attribute", "name"),
    "allowed_value": ("v", "AllowedValue", "value"),
    "synonym": ("s", "Synonym", "raw_term"),
}

# Maps an edge "relationship" tag to the (source label/prop, target label/prop, rel type)
# used to MATCH both endpoints and MERGE the relationship between them.
_EDGE_RELATIONSHIP_SPEC = {
    "HAS_ATTRIBUTE": (("c", "Classpath", "full_path"), ("a", "Attribute", "name"), "HAS_ATTRIBUTE"),
    "ALLOWS_VALUE": (("a", "Attribute", "name"), ("v", "AllowedValue", "value"), "ALLOWS_VALUE"),
    "CANONICAL_SYNONYM": (("s", "Synonym", "raw_term"), ("v", "AllowedValue", "value"), "CANONICAL_SYNONYM"),
}


class Neo4jExporter:
    """Exports TaxonomyGraph and enriched catalog records to Neo4j Cypher and live instances."""

    def __init__(self, graph: Optional[TaxonomyGraph] = None):
        self.graph = graph or TaxonomyGraph()

    @staticmethod
    def _node_key(node, data) -> str:
        """Returns the Cypher-identifying string for a graph node.

        Attribute nodes are keyed internally as `(classpath, attribute_name)` tuples so
        that LOV lookups can be scoped per category (see `TaxonomyGraph._add_category_schema`),
        but the exported `Attribute.name` property must still be the plain attribute name -
        `data["name"]` carries that, while every other node type's key is already a string.
        """
        return data.get("name", node) if data.get("type") == "attribute" else node

    @staticmethod
    def _escape_cypher_string(value: str) -> str:
        """
        Escapes a value for safe interpolation into a single-quoted Cypher string literal
        in the human-readable .cypher script output.

        Backslashes MUST be escaped before quotes: escaping only the quote lets a value
        ending in a backslash (e.g. "A\\") absorb the escaping backslash meant for the
        following quote, so the quote closes the string literal early and any Cypher after
        it executes as attacker-controlled statements. Escaping backslashes first neutralizes
        that regardless of what follows.
        """
        return value.replace("\\", "\\\\").replace("'", "\\'")

    def generate_cypher_script(self, output_path: Optional[Path] = None) -> str:
        """Generates a ready-to-run Cypher DDL/DML script for Neo4j Browser, Desktop, or Aura import.

        This is a human/tool-facing text export, not a live query path — see
        `sync_to_live_neo4j` for direct execution, which uses real driver-level
        parameterized queries instead of string-escaped text.
        """
        lines: List[str] = [
            "// ========================================================",
            "// UniHAP Industrial Catalog Knowledge Graph — Cypher Export",
            "// Compatible with Neo4j Browser, Neo4j Desktop & Neo4j Aura",
            "// ========================================================\n",
            "// 1. Constraints & Indexes",
        ]
        lines.extend(f"{stmt};" for stmt in CONSTRAINT_STATEMENTS)
        lines.append("")
        lines.append("// 2. Schema Nodes & Relationships")

        for node, data in self.graph.graph.nodes(data=True):
            spec = _NODE_TYPE_TO_LABEL_PROP.get(data.get("type"))
            if spec is None:
                continue
            var, label, prop = spec
            safe_node = self._escape_cypher_string(self._node_key(node, data))
            lines.append(f"MERGE ({var}:{label} {{{prop}: '{safe_node}'}});")

        lines.append("\n// 3. Structural Graph Relationships")
        for u, v, data in self.graph.graph.edges(data=True):
            spec = _EDGE_RELATIONSHIP_SPEC.get(data.get("relationship"))
            if spec is None:
                continue
            (u_var, u_label, u_prop), (v_var, v_label, v_prop), rel = spec
            safe_u = self._escape_cypher_string(self._node_key(u, self.graph.graph.nodes[u]))
            safe_v = self._escape_cypher_string(self._node_key(v, self.graph.graph.nodes[v]))
            lines.append(
                f"MATCH ({u_var}:{u_label} {{{u_prop}: '{safe_u}'}}), ({v_var}:{v_label} {{{v_prop}: '{safe_v}'}}) "
                f"MERGE ({u_var})-[:{rel}]->({v_var});"
            )

        cypher_content = "\n".join(lines) + "\n"

        if output_path:
            out_p = Path(output_path)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            with open(out_p, "w", encoding="utf-8") as f:
                f.write(cypher_content)
            logger.info(f"[L3 Neo4j] Exported {len(lines)} lines of Cypher DDL to: {out_p}")

        return cypher_content

    def _iter_node_queries(self):
        """Yields (parameterized_query, params) pairs for every node, for live driver execution."""
        for node, data in self.graph.graph.nodes(data=True):
            spec = _NODE_TYPE_TO_LABEL_PROP.get(data.get("type"))
            if spec is None:
                continue
            _, label, prop = spec
            yield f"MERGE (n:{label} {{{prop}: $value}})", {"value": self._node_key(node, data)}

    def _iter_edge_queries(self):
        """Yields (parameterized_query, params) pairs for every edge, for live driver execution."""
        for u, v, data in self.graph.graph.edges(data=True):
            spec = _EDGE_RELATIONSHIP_SPEC.get(data.get("relationship"))
            if spec is None:
                continue
            (_, u_label, u_prop), (_, v_label, v_prop), rel = spec
            query = f"MATCH (u:{u_label} {{{u_prop}: $u}}), (v:{v_label} {{{v_prop}: $v}}) MERGE (u)-[:{rel}]->(v)"
            yield (
                query,
                {
                    "u": self._node_key(u, self.graph.graph.nodes[u]),
                    "v": self._node_key(v, self.graph.graph.nodes[v]),
                },
            )

    def sync_to_live_neo4j(
        self,
        uri: str = "bolt://localhost:7687",
        user: str = "neo4j",
        password: str = "password",
    ) -> bool:
        """Connects directly to the Neo4j Bolt driver and executes graph creation statements.

        Uses real driver-level parameterized queries (`session.run(query, params)`) for every
        node and edge value, rather than splicing escaped values into a Cypher string and
        parsing/splitting that text — this closes the injection class entirely rather than
        relying on escaping being correct at every call site, and as a consequence no longer
        depends on naive `;`-splitting of a combined script.
        """
        try:
            from neo4j import GraphDatabase

            driver = GraphDatabase.driver(uri, auth=(user, password))
            with driver.session() as session:
                for stmt in CONSTRAINT_STATEMENTS:
                    session.run(stmt)
                for query, params in self._iter_node_queries():
                    session.run(query, params)
                for query, params in self._iter_edge_queries():
                    session.run(query, params)
            logger.info(f"[L3 Neo4j] Successfully synchronized Knowledge Graph to live instance at: {uri}")
            driver.close()
            return True
        except ImportError:
            logger.warning("[L3 Neo4j] 'neo4j' driver package not installed. Run `uv add neo4j` to enable live sync.")
            return False
        except Exception as e:
            logger.error(f"[L3 Neo4j] Failed syncing to live Neo4j at {uri}: {e}")
            return False
