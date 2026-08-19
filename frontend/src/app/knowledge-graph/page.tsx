import type { Metadata } from "next";
import { KnowledgeGraphView } from "@/components/knowledge-graph/knowledge-graph-view";
import { PageShell } from "@/components/layout/page-shell";

export const metadata: Metadata = {
  title: "Knowledge Graph",
  description: "Visualize the Classpath → Attribute → Allowed Value taxonomy graph and export Cypher.",
};

export default function KnowledgeGraphPage() {
  return (
    <PageShell>
      <KnowledgeGraphView />
    </PageShell>
  );
}
