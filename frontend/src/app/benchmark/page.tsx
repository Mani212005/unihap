import type { Metadata } from "next";
import { BenchmarkView } from "@/components/benchmark/benchmark-view";
import { PageShell } from "@/components/layout/page-shell";

export const metadata: Metadata = {
  title: "Ground Truth Benchmark",
  description: "Precision and schema parity against the ground-truth delivery dataset.",
};

export default function BenchmarkPage() {
  return (
    <PageShell>
      <BenchmarkView />
    </PageShell>
  );
}
