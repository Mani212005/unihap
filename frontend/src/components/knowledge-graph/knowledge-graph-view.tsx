"use client";

import { useState } from "react";
import { CodeBlock } from "@/components/common/code-block";
import { ErrorState } from "@/components/common/error-state";
import { ScrollReveal } from "@/components/common/scroll-reveal";
import { SchemaGraphDiagram } from "@/components/knowledge-graph/schema-graph-diagram";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { Skeleton } from "@/components/ui/skeleton";
import { useKnowledgeGraphSchemasQuery } from "@/hooks/use-knowledge-graph";

export function KnowledgeGraphView() {
  const { data, isLoading, isError } = useKnowledgeGraphSchemasQuery();
  const [selectedClasspath, setSelectedClasspath] = useState<string | null>(null);

  const schema = data?.schemas.find((s) => s.classpath === selectedClasspath) ?? data?.schemas[0];

  return (
    <div>
      <div className="mb-8">
        <h1 className="text-[32px] font-bold text-text-primary">Knowledge Graph</h1>
        <p className="mt-1 text-sm text-text-muted">
          Layer 3 schema modeling: Classpath → Attribute → Allowed Value, sourced live from the running pipeline&apos;s
          in-memory taxonomy graph.
        </p>
      </div>

      {isError ? (
        <ErrorState
          title="Can't reach the UniHAP API"
          description="Start the backend so the knowledge graph has live schema data to show."
          hint="uv run unihap api"
        />
      ) : isLoading || !data ? (
        <div className="space-y-4">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-96 w-full" />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]">
          <div className="flex min-w-0 flex-col gap-6">
            <ScrollReveal>
              <Card>
                <CardHeader>
                  <CardTitle>Category Schema</CardTitle>
                </CardHeader>
                <CardContent className="flex flex-wrap gap-2">
                  {data.schemas.map((s) => (
                    <Chip
                      key={s.classpath}
                      active={s.classpath === schema?.classpath}
                      onClick={() => setSelectedClasspath(s.classpath)}
                    >
                      {s.classpath.split(" > ").pop()}
                    </Chip>
                  ))}
                </CardContent>
              </Card>
            </ScrollReveal>

            {schema && (
              <ScrollReveal delay={0.05}>
                <Card>
                  <CardHeader>
                    <CardTitle>Target Schema Attributes ({schema.attributes.length})</CardTitle>
                  </CardHeader>
                  <CardContent className="flex flex-col gap-3 pt-0">
                    {schema.attributes.map((attr) => (
                      <div key={attr.name} className="flex flex-col gap-1.5">
                        <p className="text-sm font-semibold text-text-primary">{attr.name}</p>
                        <div className="flex flex-wrap gap-1.5">
                          {attr.allowed_values.slice(0, 6).map((v) => (
                            <Badge key={v} tone="approved">
                              {v}
                            </Badge>
                          ))}
                          {attr.allowed_values.length > 6 && (
                            <Badge tone="neutral">+{attr.allowed_values.length - 6} more</Badge>
                          )}
                        </div>
                      </div>
                    ))}
                  </CardContent>
                </Card>
              </ScrollReveal>
            )}

            {schema && (
              <ScrollReveal delay={0.1}>
                <Card>
                  <CardHeader>
                    <CardTitle>Cypher Export</CardTitle>
                  </CardHeader>
                  <CardContent className="pt-0">
                    <p className="mb-3 text-xs text-text-muted">Load this schema directly into Neo4j Browser:</p>
                    <CodeBlock code={schema.cypher_snippet} label="cypher" />
                  </CardContent>
                </Card>
              </ScrollReveal>
            )}
          </div>

          <div className="min-w-0">
            {schema && (
              <ScrollReveal delay={0.05}>
                <Card>
                  <CardHeader>
                    <CardTitle>Visual Schema Diagram</CardTitle>
                  </CardHeader>
                  <CardContent className="min-w-0 pt-0">
                    <p className="mb-3 font-mono text-xs text-text-faint">{schema.classpath}</p>
                    <SchemaGraphDiagram schema={schema} />
                  </CardContent>
                </Card>
              </ScrollReveal>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
