import type { Metadata } from "next";
import { PageShell } from "@/components/layout/page-shell";
import { OutputView } from "@/components/output/output-view";

export const metadata: Metadata = {
  title: "Output",
  description: "Preview and download the 252-column delivery export.",
};

export default function OutputPage() {
  return (
    <PageShell>
      <OutputView />
    </PageShell>
  );
}
