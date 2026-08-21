import type { Metadata } from "next";
import { PageShell } from "@/components/layout/page-shell";
import { TaxonomyView } from "@/components/taxonomy/taxonomy-view";

export const metadata: Metadata = {
  title: "Taxonomy",
  description: "Upload or hand-add the Classpath/Attribute taxonomy that drives classification and extraction.",
};

export default function TaxonomyPage() {
  return (
    <PageShell>
      <TaxonomyView />
    </PageShell>
  );
}
