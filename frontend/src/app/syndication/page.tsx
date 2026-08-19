import type { Metadata } from "next";
import { PageShell } from "@/components/layout/page-shell";
import { SyndicationView } from "@/components/syndication/syndication-view";

export const metadata: Metadata = {
  title: "Syndication",
  description: "Preview Amazon, Quick Commerce, B2B Industrial, and Shopify D2C syndication payloads.",
};

export default function SyndicationPage() {
  return (
    <PageShell>
      <SyndicationView />
    </PageShell>
  );
}
