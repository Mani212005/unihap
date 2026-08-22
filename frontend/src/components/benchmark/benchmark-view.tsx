"use client";

import { AlertTriangle } from "lucide-react";
import { ErrorState } from "@/components/common/error-state";
import { NoCatalogEmptyState } from "@/components/common/no-catalog-empty-state";
import { ScrollReveal } from "@/components/common/scroll-reveal";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { StatCard } from "@/components/ui/stat-card";
import { useGroundTruthBenchmarkQuery } from "@/hooks/use-benchmark";
import { useCatalogSourceQuery } from "@/hooks/use-catalog-source";

const PARITY_ROWS = [
  { key: "manufacturer_accuracy_pct", label: "Manufacturer Match Accuracy" },
  { key: "department_accuracy_pct", label: "Department Match Accuracy" },
  { key: "class_accuracy_pct", label: "Class Match Accuracy" },
  { key: "fine_category_accuracy_pct", label: "Fine Category Accuracy" },
  { key: "invoice_desc_compliance_pct", label: "Invoice Desc (≤40 CAPS) Compliance" },
  { key: "mobile_desc_compliance_pct", label: "Mobile Desc (50-90 chars) Compliance" },
  { key: "spec_url_coverage_pct", label: "Spec Source URL Coverage" },
] as const;

export function BenchmarkView() {
  const { data, isLoading, isError } = useGroundTruthBenchmarkQuery();
  const catalogSource = useCatalogSourceQuery();
  const noCatalogLoaded = catalogSource.data ? !catalogSource.data.loaded : false;

  return (
    <div>
      <div className="mb-8">
        <h1 className="text-[32px] font-bold text-text-primary">Ground Truth Benchmark</h1>
        <p className="mt-1 text-sm text-text-muted">
          Layer 12 evaluation: validates the 252-column schema against the ground-truth delivery dataset.
        </p>
      </div>

      {noCatalogLoaded ? (
        <NoCatalogEmptyState description="Upload a catalog to evaluate it against the ground-truth delivery dataset." />
      ) : isError ? (
        <ErrorState
          title="Can't load the ground truth benchmark"
          description="Either the API is unreachable, or the ground truth dataset is not available on this server."
          hint="uv run unihap api"
        />
      ) : isLoading || !data ? (
        <div className="space-y-4">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="GT Records" value={data.ground_truth_total_rows} />
            <StatCard label="Matched to Catalog" value={data.matched_evaluated_rows} />
            <StatCard label="Department Accuracy" value={`${data.department_accuracy_pct}%`} />
            <StatCard label="Invoice Desc Compliance" value={`${data.invoice_desc_compliance_pct}%`} />
          </div>

          {data.matched_evaluated_rows < 10 && (
            <ScrollReveal>
              <div className="flex items-start gap-3 rounded-xl border border-status-pending/30 bg-status-pending-bg px-4 py-3">
                <AlertTriangle size={16} className="mt-0.5 shrink-0 text-status-pending-text" />
                <p className="text-sm text-status-pending-text">
                  Only <strong>{data.matched_evaluated_rows}</strong> of {data.ground_truth_total_rows} ground-truth
                  rows matched an MPN in the currently loaded catalog. Every percentage below is computed across just
                  those matched rows - treat this as a small, directional sample, not a statistically robust score.
                </p>
              </div>
            </ScrollReveal>
          )}

          <ScrollReveal delay={0.05}>
            <Card>
              <CardHeader>
                <CardTitle>Full Header Parity Table</CardTitle>
              </CardHeader>
              <CardContent className="pt-0">
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-border text-left text-xs font-semibold uppercase tracking-wide text-text-muted">
                        <th className="py-2 pr-4">Evaluation Metric</th>
                        <th className="py-2">Parity Score</th>
                      </tr>
                    </thead>
                    <tbody>
                      {PARITY_ROWS.map((row) => (
                        <tr key={row.key} className="border-b border-border last:border-0">
                          <td className="py-2.5 pr-4 text-text-primary">{row.label}</td>
                          <td className="py-2.5 font-mono font-semibold text-text-primary">{data[row.key]}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          </ScrollReveal>
        </div>
      )}
    </div>
  );
}
