"""
==============================================================================
FILE: src/unihap/api/routers/knowledge_graph.py
MODULE: REST API — Knowledge Graph Visualizer
PURPOSE:
    GET /api/v1/knowledge-graph/schemas: exposes the same in-memory `TaxonomyGraph`
    schema data Streamlit's Knowledge Graph tab reads (`app.py:360-417`) - Classpath ->
    Attribute -> AllowedValue - plus a ready-to-paste Cypher export snippet per
    Classpath. This is Layer 3's in-memory taxonomy, not a live Neo4j export; no
    Docker/Neo4j dependency is involved. Reuses the exact `TaxonomyGraph` instance the
    running pipeline's classifier/extractor already hold (`store.pipeline.graph`)
    rather than constructing a second, divergent instance.
==============================================================================
"""

from fastapi import APIRouter, Request

from unihap.api import schemas
from unihap.layers.l3_knowledge_graph.graph import TaxonomyGraph

router = APIRouter(prefix="/api/v1/knowledge-graph", tags=["knowledge-graph"])


def _cypher_snippet(classpath: str) -> str:
    return (
        f"MATCH (c:Classpath {{full_path: '{classpath}'}})-[r:HAS_ATTRIBUTE]->(a:Attribute)"
        f"-[:ALLOWS_VALUE]->(v:AllowedValue)\nRETURN c, r, a, v LIMIT 50;"
    )


@router.get("/schemas", response_model=schemas.KnowledgeGraphSchemasResponse)
def get_schemas(request: Request) -> schemas.KnowledgeGraphSchemasResponse:
    graph: TaxonomyGraph = request.app.state.store.pipeline.graph

    # Graph node iteration order matches insertion order (Building Materials, Tools,
    # Electrical, Plumbing, Appliances) - the same category grouping Streamlit's
    # `available_cps` dropdown lists, so this is left unsorted rather than alphabetized.
    classpaths = [n for n, d in graph.graph.nodes(data=True) if d.get("type") == "classpath"]

    schema_list = []
    for cp in classpaths:
        attrs = graph.get_allowed_attributes(cp)
        attribute_out = [
            schemas.TaxonomyAttributeOut(name=a, allowed_values=graph.get_allowed_values(cp, a)) for a in attrs
        ]
        schema_list.append(
            schemas.TaxonomySchemaOut(classpath=cp, attributes=attribute_out, cypher_snippet=_cypher_snippet(cp))
        )

    return schemas.KnowledgeGraphSchemasResponse(schemas=schema_list)
